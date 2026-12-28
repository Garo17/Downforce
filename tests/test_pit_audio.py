"""Exercise the pit clock, independent stems and the live audio path."""

import os
import time
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce.app import App
from downforce.audio_stream import LiveAudio
from downforce.damage import REPAIR_TIME
from downforce.draw import font
from downforce.engine_specs import DF89, ENGINES, rpm_for
from downforce.pit_audio import LAYERS, PitAudio
from downforce.pit_data import PitPass, PitState
from downforce.sound import Motor
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car

WORK = PitState("service", tyre=0.0)
QUEUE = PitState("queue", number=8)
FILL = PitState("service", fuel=0.5, added=15)


def block(state, layer=None, *, bus=None, mate=None, inside=False, hz=44100, ms=40):
    bus = bus or PitAudio()
    bus.observe((state,) if mate is None else (state, mate))
    out = np.zeros((round(hz * ms / 1000), 2))
    levels = {k: float(layer is None or layer == k) for k in LAYERS}
    bus.mix(out, levels, hz, inside, bench=True)
    return out


class PitSoundTests(unittest.TestCase):
    def test_guns_finish_before_wheel_removal_and_restart_after_seating(self):
        bus = PitAudio()

        def advance(fraction):
            bus.observe((replace(WORK, tyre=fraction),))
            names = [name for _, name, _ in bus.cues]
            bus.cues.clear()
            return names

        advance(0)
        self.assertEqual(advance(0.22), ["lift"] * 2 + ["loosen"] * 4)
        transfer = advance(0.77)
        self.assertEqual(transfer.count("rubber"), 4)
        self.assertEqual(transfer[-4:], ["hub"] * 4)
        self.assertNotIn("tighten", transfer)
        self.assertEqual(advance(0.88), ["tighten"] * 4)
        self.assertEqual(advance(0.93), ["lower"])

    def test_queued_car_reaches_the_box_before_jacks_take_its_weight(self):
        bus = PitAudio()
        bus.observe((QUEUE,))
        for age in (0.0, 0.4, 0.75, 0.95, 1.6):
            state = replace(WORK, number=8, wait=1.0, service_age=age, tyre=age / 7)
            bus.observe((state,))
            if age <= 0.75:
                self.assertFalse(bus.cues)
        self.assertEqual([tool for _, tool, _ in bus.cues], ["lift"] * 2 + ["loosen"] * 4)

    def test_guns_retain_midrange_without_broadband_hiss(self):
        for hz in (22050, 44100, 48000, 96000):
            for position in (0.18, 0.846):
                with self.subTest(hz=hz, position=position):
                    gun = block(replace(WORK, tyre=position), "wheels", hz=hz, ms=600)
                    power = (abs(np.fft.rfft(gun, axis=0)) ** 2).sum(axis=1)
                    freq = np.fft.rfftfreq(len(gun), 1 / hz)
                    mid = power[(freq > 1000) & (freq < 4000)].sum()
                    self.assertGreater(mid, 0.15 * power.sum())
                    self.assertLess(power[freq > 10000].sum(), 0.03 * power.sum())

    def test_tool_decay_and_reflections_continue_across_block_boundaries(self):
        state = replace(WORK, tyre=0.18)
        whole = block(state, "wheels", ms=800, hz=48000)
        bus = PitAudio()
        pieces = [
            block(state, "wheels", bus=bus, hz=48000, ms=ms) for ms in (20, 40, 100, 40, 200, 400)
        ]
        np.testing.assert_array_equal(np.concatenate(pieces), whole)

    def test_exit_revs_wait_for_the_end_of_fuel_service(self):
        def revs(progress, fuel):
            bus = PitAudio()
            state = replace(
                FILL,
                tyre=1,
                progress=progress,
                service_age=10 * progress,
                fuel=fuel,
                team_engine=DF89,
            )
            block(state, "lane", bus=bus)
            return bus.engines[(7, 0)].engine.rev

        idle = revs(0.7, 0.1)
        self.assertEqual(revs(0.99, 0.91), idle)
        self.assertGreater(revs(0.999, 0.998), idle + 500)

    def test_nearest_car_change_blends_both_passing_engines(self):
        def render(first, second):
            bus = PitAudio()
            start = PitState("service", passing=first)
            block(start, "lane", bus=bus)
            return block(replace(start, passing=second), "lane", bus=bus)

        a, b = PitPass(9, 2, 51, 8500, 3), PitPass(11, -2, 50, 8950, 4)
        quiet = render(None, None)
        outgoing = render(a, None) - quiet
        incoming = render(None, b) - quiet
        self.assertTrue(outgoing.any() and incoming.any())
        np.testing.assert_allclose(render(a, b) - quiet, outgoing + incoming, atol=1e-6)

    def test_1989_lane_has_more_body_on_release_but_leaves_room_for_the_guns(self):
        for spec in (*EraGrid(1989, False).engines[:2], DF89):
            for inside in (False, True):
                with self.subTest(spec=spec.code, redline=spec.redline, inside=inside):
                    bus = PitAudio()
                    idle = replace(WORK, team_engine=spec, tyre=0.18)
                    release = PitState("out", 0.52, team_engine=spec)
                    parked = block(idle, "lane", bus=bus, inside=inside, ms=250)
                    guns = block(idle, "wheels", inside=inside, ms=250)
                    power = block(release, "lane", inside=inside, ms=250)
                    self.assertEqual(
                        bus.engines[(7, 0)].engine.df89_exterior, not inside
                    )
                    self.assertGreater(guns.std(), 1.6 * parked.std())
                    self.assertGreater(power.std(), 2 * parked.std())

    def test_1989_pit_pass_has_a_stronger_exhaust_on_departure(self):
        def level(grid, number, offset):
            passing = PitPass(number, offset, 54, 9140, 4)
            state = PitState("garage", grid_engines=grid, passing=passing)
            bus = PitAudio()
            for _ in range(4):
                audio = block(state, "lane", bus=bus)
            return bus.passer[0], audio.std()

        for number in (7, 9):
            with self.subTest(number=number):
                grid = EraGrid(1989, False).engines
                car, before = level(grid, number, -14)
                _, after = level(grid, number, 14)
                self.assertTrue(car.df89_exterior)
                self.assertGreater(after, 1.3 * before)
                later, _ = level(EraGrid(1990, False).engines, number, 14)
                self.assertFalse(later.df89_exterior)

    def test_wheel_tools_only_run_for_a_change(self):
        fuel = replace(FILL, fuel=0.055)
        self.assertFalse(block(fuel, "wheels").any())
        self.assertTrue(block(fuel, "service").any())
        self.assertFalse(block(replace(fuel, added=0), "service").any())
        jack = replace(WORK, tyre=0.055)
        self.assertFalse(block(jack, "service").any())
        self.assertTrue(block(jack, "wheels").any())
        self.assertFalse(block(QUEUE, "wheels").any())
        self.assertFalse(block(QUEUE, "service").any())

    def test_crew_crossings_survive_skipped_updates_once_per_visit(self):
        bus = PitAudio()
        bus.observe((WORK,))
        late = replace(WORK, tyre=0.97)
        for _ in range(3):
            bus.observe((late,))
        jobs = [name for _, name, _ in bus.cues]
        self.assertEqual(jobs.count("lift"), 2)
        self.assertEqual(jobs.count("loosen"), 4)
        self.assertEqual(jobs.count("tighten"), 4)
        self.assertEqual(jobs[-1], "lower")
        self.assertTrue(block(late, "wheels", bus=bus).any())
        for _ in range(21):
            final = block(late, "wheels", bus=bus)
        self.assertFalse(final.any())

    def test_restore_mid_job_does_not_replay_past_actions(self):
        late = replace(WORK, tyre=0.55)
        self.assertFalse(block(late, "wheels").any())
        self.assertTrue(block(FILL, "service").any())
        bus = PitAudio()
        bus.observe((WORK,))
        self.assertFalse(block(replace(late, key=81), "wheels", bus=bus).any())

    def test_repair_uses_service_channel_and_changes_tools(self):
        for part in REPAIR_TIME:
            with self.subTest(part=part):
                work = PitState("service", repair=part)
                bus = PitAudio()
                for i in range(40):
                    bus.observe((replace(work, repair_age=i / 10),))
                self.assertGreaterEqual(len({cue[1] for cue in bus.cues}), 2)
                self.assertTrue(block(work, "service", bus=bus).any())
                self.assertFalse(block(replace(work, repair_age=0.13), "wheels").any())

    def test_stereo_tools_are_quieter_from_the_seat(self):
        at_hub = replace(WORK, tyre=0.18)
        wall = block(at_hub, "wheels")
        seat = block(at_hub, "wheels", inside=True)
        self.assertGreater(wall[:, 1].std(), wall[:, 0].std())
        self.assertGreater(wall.std(), seat.std())

    def test_garage_has_no_engine_or_service_and_its_tools_vary(self):
        for name in ("lane", "wheels", "service"):
            self.assertFalse(block(PitState(), name, ms=600).any())
        shop = PitAudio()
        outputs = [block(PitState(), "garage", ms=600, bus=shop) for _ in range(5)]
        self.assertTrue(all(a.any() for a in outputs))
        self.assertFalse(np.array_equal(outputs[0], outputs[1]))
        np.testing.assert_array_equal(outputs[0], block(PitState(), "garage", ms=600))

    def test_stems_recombine_before_output_limiting(self):
        def render(layer):
            bus = PitAudio()
            return np.concatenate(
                [
                    block(state, layer, bus=bus)
                    for state in (WORK, replace(WORK, tyre=0.18), FILL, PitState())
                ]
            )

        np.testing.assert_allclose(render(None), sum(render(name) for name in LAYERS), atol=1e-6)

    def test_lane_pans_in_and_out_and_keeps_both_visits(self):
        entering = block(PitState("in", 0.24), "lane")
        leaving = block(PitState("out", 0.91), "lane")
        self.assertGreater(entering[:, 0].std(), entering[:, 1].std())
        self.assertGreater(leaving[:, 1].std(), leaving[:, 0].std())
        bus = PitAudio()
        pair = block(WORK, "lane", mate=QUEUE, bus=bus)
        self.assertFalse(np.array_equal(pair, block(WORK, "lane")))
        self.assertEqual(len(bus.engines), 2)
        block(QUEUE, "lane", bus=bus)
        self.assertEqual(len(bus.engines), 1)

    def test_straight_passes_left_to_right_and_fades_on_departure(self):
        waiting = PitState("merge")
        plain = PitAudio()
        bus = PitAudio()

        def difference(offset):
            traffic = PitPass(9, offset, 45, 9380, 4) if offset is not None else None
            actual = block(replace(waiting, passing=traffic), "lane", bus=bus)
            return actual - block(waiting, "lane", bus=plain)

        before = difference(-14)
        self.assertGreater(before[:, 0].std(), before[:, 1].std())
        self.assertGreater(bus.passer[0].pitch, 1)
        for _ in range(4):
            after = difference(14)
        self.assertGreater(after[:, 1].std(), after[:, 0].std())
        self.assertLess(bus.passer[0].pitch, 1)
        self.assertTrue(difference(None).any())
        for _ in range(4):
            tail = difference(None)
        self.assertFalse(tail.any())

    def test_lane_and_passing_engines_keep_their_own_layout_and_rev_range(self):
        bus = PitAudio()
        team = ENGINES["I4"]
        passing = PitPass(11, 0, 52, 8750, 3)
        waiting = replace(QUEUE, team_engine=team, passing=passing)
        mate = replace(WORK, team_engine=team)
        block(waiting, "lane", bus=bus, mate=mate)
        self.assertEqual([v.engine.spec for v in bus.engines.values()], [team, team])
        self.assertEqual(bus.passer[0].spec, ENGINES["I6"])
        self.assertEqual(bus.passer[0].rev, rpm_for(ENGINES["I6"], 8750))

        # Switch to Vela's box and listen to the player accelerate past.
        arrival = replace(passing, number=8)
        rival = replace(waiting, number=9, passing=arrival)
        block(rival, "lane", bus=bus)
        self.assertEqual(next(iter(bus.engines.values())).engine.spec, ENGINES["V8"])
        self.assertEqual(bus.passer[0].spec, team)
        self.assertEqual(bus.passer[0].rev, rpm_for(team, 8750))
        self.assertEqual(arrival.rpm, 8750)

    def test_sample_rates_fast_forward_and_changing_block_size(self):
        for hz in (22050, 44100, 48000, 96000):
            bus = PitAudio()
            for ms, phase in ((40, 0), (60, 0.21), (100, 0.81), (40, 0.94)):
                mixed = block(replace(WORK, tyre=phase), hz=hz, bus=bus, ms=ms)
                self.assertEqual(mixed.shape, (round(hz * ms / 1000), 2))
                self.assertTrue(mixed.any() and np.isfinite(mixed).all())


class PitMixerTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SDL_AUDIODRIVER="dummy")
        env.start()
        self.addCleanup(env.stop)
        pg.mixer.quit()
        self.addCleanup(pg.mixer.quit)
        self.car = Car(0, 0, 0)
        self.car.vx = 41
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None

    def only(self, layer):
        for name in self.motor.levels:
            self.motor.levels[name] = float(layer == name)

    def sample(self, *states, **kwargs):
        self.motor.update(self.car, 0, False, pits=states, **kwargs)
        return self.motor.last_block

    def test_queue_latches_a_tool_and_silence_clears_it(self):
        self.only("wheels")
        self.assertFalse(self.sample(WORK).any())
        self.motor.output.get_queue.return_value = object()
        self.assertFalse(self.sample(replace(WORK, tyre=0.18)).any())
        self.motor.output.get_queue.return_value = None
        late = replace(WORK, tyre=0.20)
        self.assertTrue(self.sample(late).any())
        self.motor.silence()
        self.assertFalse(self.sample(late).any())

    def test_rejoin_restores_road_voice_without_altering_car(self):
        car = self.car
        before = car.rpm, car.gear, car.vx
        self.only("exhaust")
        self.assertTrue(self.sample().any())
        self.assertFalse(self.sample(PitState("in", 0.5)).any())
        self.assertFalse(self.motor.voices)
        self.assertTrue(self.sample().any())
        self.assertFalse(self.motor.pit.last)
        self.assertEqual(before, (car.rpm, car.gear, car.vx))

    def test_rain_is_audible_without_frozen_wheel_spray(self):
        self.only("rain")
        self.assertTrue(self.sample(QUEUE, rain=1).any())
        self.motor.silence()
        self.only("spray")
        self.assertFalse(self.sample(QUEUE, rain=1, water=0.9).any())

    def test_mono_driver_and_fast_forward(self):
        self.motor.channels = 1
        with patch("pygame.sndarray.make_sound") as convert:
            data = self.sample(FILL, fast=True)
        self.assertEqual(data.shape, (round(self.motor.hz * 0.06),))
        self.assertTrue(data.any())
        convert.assert_called_once_with(data)

    def test_live_worker_hears_service_and_stops(self):
        self.only("service")
        live = LiveAudio(self.motor)
        self.addCleanup(live.close)
        self.assertIsNone(live.local)
        live.update(self.car, 0, False, pits=(FILL, QUEUE))
        deadline = time.monotonic() + 4
        while not live.last_block.any() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(live.last_block.any())
        live.silence()
        self.assertFalse(any(live.scope))

    def test_garage_respects_focus_mute_and_leaving_for_lab(self):
        with (
            TemporaryDirectory() as home,
            patch.dict(os.environ, SDL_VIDEODRIVER="dummy"),
        ):
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            app = App(pg.display.set_mode((1280, 768)), Path(home))
            app.motor = self.motor
            app.update(0.04, {})
            self.assertTrue(self.motor.last_block.any())
            app.key(pg.K_j)
            self.assertEqual(app.state, "inspect")
            app.update(0.04, {})
            self.assertTrue(self.motor.last_block.any())
            app.key(pg.K_ESCAPE)
            self.assertEqual(app.state, "garage")
            app.event(pg.event.Event(pg.WINDOWFOCUSLOST))
            app.update(0.04, {})
            self.assertIsNone(self.motor.last_block)
            app.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
            app.update(0.04, {})
            self.assertTrue(self.motor.last_block.any())
            app.key(pg.K_m)
            app.update(0.04, {})
            self.assertIsNone(self.motor.last_block)
            app.key(pg.K_m)
            app.update(0.04, {})
            app.key(pg.K_b)
            self.assertEqual(app.state, "dyno", app.notice)
            self.assertIsNone(self.motor.last_block)
