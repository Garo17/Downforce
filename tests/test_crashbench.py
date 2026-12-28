"""Verify the repeatable contact rig through its inputs and the garage UI."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import crashbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class CrashBenchInputs(unittest.TestCase):
    def test_onset_stays_on_the_visual_cue_frame(self):
        car = Car(0, 0, 0)
        for i in range(len(crashbench.PRESETS)):
            elapsed = i * crashbench.SPAN
            crashbench.seek(car, elapsed)
            for frame in range(1, 13):
                elapsed += 0.04
                crashbench.demo(car, elapsed)
                # The scrape receives a new reading every 40 ms.
                self.assertEqual(
                    bool(car.strikes), frame == 11 or (i == 2 and frame == 12)
                )

    def test_crossed_contacts_survive_skipped_frames_and_never_repeat(self):
        car = Car(0, 0, 0)
        crashbench.demo(car, 0)
        crashbench.demo(car, 1.6)
        self.assertEqual([s.speed for s in car.strikes], [2.5, 3.4])
        crashbench.demo(car, 1.6)
        self.assertFalse(car.strikes)
        crashbench.demo(car, 1.61)
        self.assertFalse(car.strikes)
        crashbench.demo(car, 0.46)
        self.assertEqual(len(car.strikes), 1)
        self.assertEqual(car.strikes[0].speed, 2.5)
        self.assertIsNone(car.impact)
        self.assertFalse(car.contact)

    def test_sweep_includes_repeated_scrapes_realistic_speeds_and_side_changes(self):
        car = Car(0, 0, 0)
        events = [[] for _ in crashbench.PRESETS]
        for n in range(round(crashbench.DURATION * 60)):
            t = n / 60
            crashbench.demo(car, t)
            events[int(t / crashbench.SPAN)].extend(car.strikes)
        self.assertTrue(all(events))
        tap, wheels, scrape, rear, crush, barrier, debris, rebound = events
        self.assertLess(max(s.speed for s in tap), 4)
        self.assertEqual([s.side for s in wheels], ["left", "right"])
        self.assertGreater(len(scrape), 40)
        self.assertEqual(sum(hit.speed >= 1 for hit in scrape), 1)
        self.assertGreater(scrape[0].slide, scrape[-1].slide)
        self.assertEqual(rear[0].end, "rear")
        self.assertGreater(crush[0].speed, rear[0].speed)
        self.assertEqual(barrier[0].kind, "wall")
        self.assertGreater(barrier[0].speed, 25)
        self.assertTrue(all(s.kind == "debris" for s in debris))
        self.assertEqual([s.end for s in rebound], ["side", "front", "rear"])


class CrashBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.lab = Dyno(self.motor)

    def click(self, x, y):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.lab.event(pg.event.Event(kind, pos=(x, y), button=1))

    def test_each_preset_plays_and_the_complete_sweep_stops(self):
        lab = self.lab
        for _ in range(4):
            lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "crash")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for name in crashbench.PRESETS:
            with self.subTest(name=name):
                loudest = 0
                for n in range(75):
                    lab.update(0.04, {}, False)
                    self.assertFalse(lab.car.strikes)
                    if self.motor.last_block is not None:
                        loudest = max(loudest, np.abs(self.motor.last_block).max())
                    if n == 12:
                        lab.draw(self.window, (-1, -1), False)
                self.assertGreater(loudest, 100)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "weather")

    def test_seek_mute_loop_and_independent_mix(self):
        self.motor.levels["wind"] = 0.45
        self.click(*_CONTROLS["crash"][0].center)
        lab = self.lab
        self.assertEqual(lab.tab, "crash")
        for i, key in enumerate(("impact", "crumple", "scrape", "debris")):
            self.click(793, 361 + i * 62)
            self.assertEqual(self.motor.levels[key], 0)
        lab.key(pg.K_8)
        lab.update(0.46, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in lab.faders))
        self.assertEqual(self.motor.levels["wind"], 0.45)
        lab.key(pg.K_6)
        lab.update(0.48, {}, True)
        self.assertFalse(lab.car.strikes)
        lab.update(0.1, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.update(crashbench.SPAN - 0.58, {}, False)
        self.assertEqual(lab.elapsed, 15)
        lab.update(0.48, {}, False)
        self.assertTrue(self.motor.last_block.any())
        lab.key(pg.K_RIGHT)
        self.assertEqual(lab.preset, 6)
        lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_SPACE)
        self.assertIsNone(self.motor.last_block)
