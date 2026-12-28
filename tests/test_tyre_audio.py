"""The same contact patches drive the tyre stand and the Grand Prix."""

import os
import unittest
from dataclasses import replace
from multiprocessing.reduction import ForkingPickler
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import tyrebench
from downforce.acoustics import Listener
from downforce.audio_stream import LiveAudio
from downforce.damage import FLAT_LIMIT, Health
from downforce.draw import H, W, font
from downforce.dyno import Dyno
from downforce.failure_audio import retirements
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.road_audio import Chassis
from downforce.sound import Motor
from downforce.track import Track
from downforce.tyre_audio import CORNERS, LAYERS, Blowout
from downforce.vehicle import Car
from downforce.wheel_data import Condition, Wheel, conditions


def contact(synth, state, layer, wheel=None, index=0, hz=44100):
    levels = dict.fromkeys(("tyres", "brakes", "suspension", *LAYERS), 0)
    levels[layer] = 1
    wheels = [Wheel()] * 4
    wheels[index] = wheel or Wheel(speed=24, flat=True)
    return synth.render(wheels, state, levels, "chase", 1, hz // 25, hz)


class PunctureTests(unittest.TestCase):
    def test_distance_is_read_only_and_service_needs_new_rubber(self):
        car = Car(0, 0, 0)
        health = Health()
        health.puncture = "RR"
        health.flat_distance = FLAT_LIMIT * 0.8
        gp = SimpleNamespace(cars=[car], health=[health])
        health.service(car, ("Rear",), False, 1)
        self.assertAlmostEqual(conditions(gp, [0])[car].flat_run, 0.8)
        self.assertEqual(health.flat_distance, FLAT_LIMIT * 0.8)
        health.service(car, (), True, 2)
        self.assertIsNone(conditions(gp, [0])[car].flat_run)

    def test_new_puncture_after_pause_and_reload_on_old_flat(self):
        levels = dict.fromkeys(("tyres", "brakes", "suspension", *LAYERS), 0)
        levels.update(tyres=1, **{"air loss": 1})
        wheels = (Wheel(flat=True),) + (Wheel(),) * 3

        def block(synth, run):
            return synth.render(
                wheels, Condition(flat_run=run), levels, "cockpit", 1, 1920, 48000
            )

        synth = Chassis(7)
        onset = block(synth, 0)
        self.assertGreater(onset.std(), 2 * block(synth, 0.002).std())
        self.assertFalse(block(Chassis(7), 0.84).any())

    def test_corner_load_speed_and_rim_contact(self):
        base = Condition(tyre_test="rolling", flat_run=0.36)
        self.assertFalse(contact(Chassis(1), base, "rim").any())
        state = replace(base, flat_run=0.91)
        for i in range(4):
            near, far = i % 2, 1 - i % 2
            signal = contact(Chassis(1), state, "rim", index=i)
            self.assertGreater(signal[near].std(), 2.9 * signal[far].std())

        def flap(load, speed):
            return contact(
                Chassis(11), base, "carcass", Wheel(flat=True, load=load, speed=speed)
            )

        self.assertGreater(flap(2400, 23).std(), 1.9 * flap(600, 23).std())
        self.assertFalse(flap(2000, 0).any())

    def test_one_revolution_per_fold_and_different_axle_radii(self):
        state = Condition(tyre_test="rolling", flat_run=0.3)
        for idx, radius in ((0, 0.306), (2, 0.344)):
            synth = Chassis(42)
            data = np.concatenate(
                [
                    contact(synth, state, "carcass", index=idx, hz=22050)[0]
                    for _ in range(50)
                ]
            )
            spectrum = np.abs(np.fft.rfft(data**2))
            peak = (1 + np.argmax(spectrum[1:])) / 2
            self.assertAlmostEqual(peak, 24 / (2 * np.pi * radius), delta=0.35)

    def test_blowout_fires_once_and_is_rearmed_by_fresh_set(self):
        for hz in (22050, 44100, 48000, 96000):
            synth = Chassis(20)
            state = Condition(tyre_test="rolling", flat_run=1)
            pop = contact(synth, state, "blowout", hz=hz)
            self.assertGreater(pop.std(), 0.02)
            for _ in range(30):
                last = contact(synth, state, "blowout", hz=hz)
            self.assertFalse(last.any())
            self.assertTrue(
                contact(synth, replace(state, set_id=1), "blowout", hz=hz).any()
            )


class TyreLab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.screen = pg.display.set_mode((W, H))

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.lab = Dyno(self.motor)
        self.lab.action("failures")
        self.lab.key(pg.K_TAB)

    def test_all_eight_loops_direction_and_faders(self):
        lab = self.lab
        self.assertEqual(lab.tab, "tyres")
        self.assertEqual(tuple(lab.faders), LAYERS)
        lab.draw(self.screen, (-1, -1), False)
        self.motor.levels["tyres"] = 0
        for i, layer in enumerate((0, 0, 1, 1, 2, 2, 3, 3)):
            with self.subTest(preset=tyrebench.PRESETS[i]):
                lab.key(pg.K_1 + i)
                self.motor.levels.update({k: float(k == LAYERS[layer]) for k in LAYERS})
                lab.update((1, 0.4, 2, 2, 3.8, 1, 3.2, 3.2)[i], {}, False)
                self.assertEqual(lab.preset, i)
                lab.draw(self.screen, (-1, -1), False)
                side = CORNERS.index(lab.car.puncture) % 2
                left, right = self.motor.last_block.astype(float).std(axis=0)
                self.assertGreater((left, right)[side], 2 * (left, right)[1 - side])
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        lab.update(2, {}, False)
        self.assertEqual(lab.loops, 1)
        for box in lab.faders.values():
            lab.event(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=box.midleft, button=1))
        lab.update(3, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in LAYERS))
        self.assertEqual(self.motor.levels["tyres"], 0)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "engine")

    def test_pit_stop_and_end_of_sweep_clear_sound(self):
        lab = self.lab
        lab.key(pg.K_SPACE)
        lab.update(26, {}, False)
        self.assertTrue(self.motor.last_block.any())
        lab.update(3.5, {}, False)
        self.assertIsNone(lab.car.puncture)
        self.assertGreater(lab.car.speed, 0)
        lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.update(11, {}, False)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)

    def test_real_retirement_survives_camera_change_and_a_busy_worker(self):
        practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        practice.run()
        wall = PitWall(practice, 5, 1970, mode="dry")
        wall.start()
        gp = wall.gp
        gp.countdown = 0
        i = wall.focus
        gp.reliability.flat(i, "RR")
        gp.health[i].flat_distance = FLAT_LIMIT + 0.01
        proxy = Mock(team_engine=None)
        wall.update(0.12, proxy, False)
        self.assertNotEqual(wall.focus, i)
        self.assertEqual(gp.reasons[i], "Tyre failure")
        events = proxy.update.call_args.kwargs["breakdowns"]
        self.assertEqual(len(events), 1)
        self.assertIsInstance(events[0], Blowout)
        self.assertGreater(events[0].right, events[0].left)
        self.assertFalse(
            retirements(gp, (i,), i, Listener("trackside", (99999, 0, 1)), 0)
        )
        m = self.motor
        live = LiveAudio.__new__(LiveAudio)
        live.local, live.levels, live.pipe = None, m.levels, Mock()
        live.update(
            gp.cars[wall.focus], 0, False, bench=True, crash=True, breakdowns=events
        )
        args, opts, _ = ForkingPickler.loads(
            ForkingPickler.dumps(live.pipe.send.call_args.args[0])
        )
        m.levels["breakdown"] = 0
        m.output.get_queue.return_value = True
        m.update(*args, **opts)
        self.assertIsNone(m.last_block)
        m.output.get_queue.return_value = None
        opts["breakdowns"] = ()
        m.update(*args, **opts)
        left, right = m.last_block.astype(float).std(axis=0)
        self.assertGreater(right, 2 * left)
        m.levels["blowout"] = 0
        m.update(*args, **opts)
        self.assertFalse(m.last_block.any())
        wall.update(0.04, proxy, False)
        self.assertFalse(proxy.update.call_args.kwargs["breakdowns"])
