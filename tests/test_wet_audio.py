"""Check rain, individual tyre impacts and the spray reaching the driver."""

import os
import time
import unittest
from dataclasses import replace
from math import pi
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.sound import Motor
from downforce.vehicle import Car
from downforce.wet_audio import LAYERS, WetAudio, plume_at
from downforce.wheel_data import Condition

DRY = Condition()
SHOWER = Condition(rain=0.9)
FILM = Condition(water=0.47, wet=True)
POOL = replace(FILM, patches=(0.98, 0, 0, 0))


def block(
    car,
    state,
    layer=None,
    *,
    mic="cockpit",
    bus=None,
    others=None,
    hz=44100,
    ms=40,
    rain=None,
):
    bus = bus or WetAudio()
    water = bus.observe(car, {car: state, **(others or {})}, 0, Listener(mic))
    out = np.zeros((round(ms * hz / 1000), 2))
    levels = {k: float(layer is None or k == layer) for k in LAYERS}
    bus.mix(
        out, levels, hz, car, state, mic, state.rain if rain is None else rain, water
    )
    return out


class WetTests(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)

    def test_rain_on_grid_and_wet_road_under_clear_sky(self):
        car = self.car
        self.assertFalse(block(car, POOL).any())
        self.assertTrue(block(car, SHOWER, "rain").any())
        self.assertFalse(block(car, SHOWER, "spray").any())
        car.vx = 45
        self.assertFalse(block(car, DRY).any())
        self.assertFalse(block(car, FILM, "rain").any())
        self.assertTrue(block(car, FILM, "spray").any())
        self.assertFalse(block(car, FILM, "splash").any())

    def test_downpour_is_louder_and_fades_to_silence(self):
        drizzle = block(self.car, Condition(rain=0.1), "rain", ms=800)
        heavy = block(self.car, SHOWER, "rain", ms=800)
        self.assertGreater(heavy.std(), 3 * drizzle.std())
        self.assertGreater((heavy[:, 0] - heavy[:, 1]).std(), heavy.std() * 0.6)
        bus = WetAudio()
        block(self.car, SHOWER, bus=bus)
        self.assertTrue(block(self.car, DRY, bus=bus).any())
        self.assertFalse(block(self.car, DRY, bus=bus).any())

    def test_visor_needs_cockpit_and_follows_relative_speed_and_wind(self):
        car = self.car
        idle = block(car, SHOWER, "visor", ms=300)
        car.vx = 58
        fast = block(car, SHOWER, "visor", ms=300)
        self.assertGreater(fast.std(), 2.5 * idle.std())
        following = replace(SHOWER, wind_x=58)
        np.testing.assert_array_equal(idle, block(car, following, "visor", ms=300))
        for mic in ("broadcast", "chase", "trackside"):
            self.assertFalse(block(car, SHOWER, "visor", mic=mic).any())
        gust = block(car, replace(SHOWER, wind_y=22), "visor", ms=350)
        self.assertGreater(gust[:, 0].std(), 1.6 * gust[:, 1].std())

    def test_fixed_microphone_can_be_dry_under_another_cars_shower(self):
        car = self.car
        self.assertFalse(block(car, SHOWER, mic="trackside", rain=0).any())
        rain = block(car, DRY, mic="trackside", rain=0.7)
        car.vx, car.vy, car.heading = 47, 15, 1.2
        np.testing.assert_array_equal(
            rain, block(car, SHOWER, mic="trackside", rain=0.7)
        )

    def test_spray_tracks_speed_film_depth_and_tread(self):
        car = self.car
        car.vx = 9
        slow = block(car, FILM, "spray")
        car.vx = 42
        fast = block(car, FILM, "spray")
        self.assertGreater(fast.std(), 3 * slow.std())
        self.assertGreater(
            fast.std(), block(car, replace(FILM, wet=False), "spray").std()
        )
        self.assertGreater(
            fast.std(), 2 * block(car, replace(FILM, water=0.1), "spray").std()
        )

    def test_entering_each_puddle_sends_a_single_wash_to_that_side(self):
        car = self.car
        car.vx = 32
        for i in range(4):
            bus = WetAudio()
            water = replace(
                FILM, patches=tuple(0.54 if j == i else 0 for j in range(4))
            )
            block(car, DRY, "splash", bus=bus)
            wave = block(car, water, "splash", bus=bus, ms=100)
            self.assertGreater(wave[:, i % 2].std(), 2 * wave[:, 1 - i % 2].std())
            self.assertLess(wave[:100].std(), 0.3 * wave[1600:2000].std())
            for _ in range(20):
                block(car, water, "splash", bus=bus, ms=100)
            self.assertFalse(block(car, water, "splash", bus=bus).any())

    def test_aquaplaning_wash_and_decay_at_each_rate(self):
        car = self.car
        car.vx = 51
        pool = replace(FILM, water=0.94)
        for hz in (22050, 44100, 48000, 96000):
            bus = WetAudio()
            partial = block(car, pool, "splash", hz=hz, bus=bus)
            full = block(car, replace(pool, aquaplaning=True), "splash", hz=hz, bus=bus)
            self.assertGreater(full.std(), 2 * partial.std())
            for ms in [60, 100, 40] * 10:
                tail = block(car, DRY, "splash", hz=hz, ms=ms, bus=bus)
                self.assertTrue(np.isfinite(tail).all())
            self.assertFalse(tail.any())

    def test_plume_excludes_dry_distant_crossing_and_other_deck_traffic(self):
        car = self.car
        car.vx = 43
        leader = Car(7, 1, 0)
        leader.vx = 45
        wet = replace(FILM, water=0.95)
        amount, side = plume_at(car, {leader: wet})
        self.assertGreater(amount, 0.55)
        self.assertGreater(side, 0)
        # Individual droplets land at random. Measure a full second on
        # each side of the driver's head, using the live 40 ms block size.
        for y, ear in ((1, 1), (-1, 0)):
            leader.y = y
            bus = WetAudio()
            spray = np.concatenate(
                [
                    block(car, DRY, "visor", others={leader: wet}, bus=bus)
                    for _ in range(25)
                ]
            )
            self.assertGreater(spray[:, ear].std(), spray[:, 1 - ear].std() * 1.3)
        self.assertEqual(plume_at(car, {leader: DRY}), (0, 0))
        for x, y, heading, z in [
            (-6, 0, 0, 0),
            (40, 0, 0, 0),
            (6, 7, 0, 0),
            (7, 0, pi / 2, 0),
            (8, 0, 0, 6),
        ]:
            leader.x, leader.y, leader.heading, leader.road_height = x, y, heading, z
            self.assertEqual(plume_at(car, {leader: wet}), (0, 0))

    def test_trackside_spray_moves_across_the_microphone(self):
        car = self.car
        other = Car(-9, 0, 0)
        other.vx = 44
        left = block(car, DRY, "spray", mic="trackside", others={other: FILM})
        other.x = 9
        right = block(car, DRY, "spray", mic="trackside", others={other: FILM})
        self.assertGreater(left[:, 0].std(), 3 * left[:, 1].std())
        self.assertGreater(right[:, 1].std(), 3 * right[:, 0].std())
        other.x = 200
        self.assertFalse(block(car, DRY, mic="trackside", others={other: FILM}).any())

    def test_stems_are_independent_and_mute_during_a_splash(self):
        car = self.car
        car.vx = 42
        state = replace(SHOWER, water=0.9, wet=True, plume=0.53)
        parts = [block(car, state, k) for k in LAYERS]
        self.assertTrue(all(x.any() for x in parts))
        np.testing.assert_allclose(sum(parts), block(car, state))
        bus = WetAudio()
        block(car, DRY, bus=bus)
        block(car, POOL, bus=bus)
        block(car, POOL, "none", bus=bus)
        self.assertFalse(block(car, POOL, "none", bus=bus).any())
        self.assertTrue(block(car, POOL, "splash", bus=bus).any())


class WetMixerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        self.addCleanup(env.stop)
        pg.mixer.quit()
        self.addCleanup(pg.mixer.quit)
        self.car = Car(0, 0, 0)
        self.car.vx = 32

    def test_splash_survives_a_full_queue_without_changing_the_car(self):
        m = Motor()
        m.output = Mock()
        m.output.get_queue.return_value = None

        def sample(state):
            m.update(
                self.car,
                0,
                False,
                conditions={self.car: state},
                weather=True,
                bench=True,
            )

        sample(DRY)
        m.output.get_queue.return_value = object()
        sample(POOL)
        sample(DRY)
        self.assertFalse(m.last_block.any())
        m.output.get_queue.return_value = None
        sample(DRY)
        self.assertGreater(m.last_block[:, 0].std(), m.last_block[:, 1].std() * 1.8)
        self.assertEqual(self.car.vx, 32)
        self.assertFalse(m.voices)
        m.silence()
        sample(DRY)
        self.assertFalse(m.last_block.any())

    def test_weather_controls_isolate_water_in_the_full_mixer(self):
        m = Motor()
        m.output = Mock()
        m.output.get_queue.return_value = None
        for key in m.levels:
            m.levels[key] = float(key == "spray")
        m.update(self.car, 1, False, rain=1, listener=Listener("cockpit"))
        self.assertFalse(m.last_block.any())
        m.update(self.car, 1, False, water=0.75, listener=Listener("cockpit"))
        self.assertTrue(m.last_block.any())

    def test_live_worker_carries_plume_and_stops_on_pause(self):
        m = LiveAudio(Motor())
        self.addCleanup(m.close)
        self.assertIsNone(m.local)
        for key in m.levels:
            m.levels[key] = float(key == "visor")
        leader = Car(7, 0, 0)
        leader.vx = 44
        m.update(
            self.car,
            0,
            False,
            leader,
            listener=Listener("cockpit"),
            bench=True,
            weather=True,
            conditions={leader: FILM},
        )
        deadline = time.monotonic() + 4
        while not m.last_block.any() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(m.last_block.any())
        m.silence()
        self.assertFalse(any(m.scope))
