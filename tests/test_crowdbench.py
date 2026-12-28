"""Seek, loop and mix the animated grandstand in the Sound Lab."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import crowdbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class CrowdReadings(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)

    def at(self, name, offset):
        t = crowdbench.PRESETS.index(name) * crowdbench.SPAN + offset
        return crowdbench.demo(self.car, t)[1]

    def test_position_weather_occupancy_and_seek(self):
        self.assertLess(self.at("BANK", 1).occupancy, self.at("GRID", 1).occupancy)
        self.assertLess(self.at("FLYBY", 0).pan, -0.7)
        self.assertGreater(self.at("FLYBY", 2.5).pan, 0.7)
        self.assertLess(self.at("RAIN", 0).rain, self.at("RAIN", 2).rain)
        self.assertGreater(
            self.at("CHEQUERED", 1.6).excitement, self.at("GRID", 0).excitement
        )
        self.assertEqual(crowdbench.demo(self.car, -1)[1], self.at("BANK", 0))
        self.assertEqual(crowdbench.demo(self.car, 65)[1], self.at("RAIN", 3))
        self.assertEqual(self.car.speed, 0)

    def test_one_reaction_window_per_cue(self):
        events = []
        previous = ""
        for n in range(int(crowdbench.DURATION * 25)):
            _, state = crowdbench.demo(self.car, n / 25)
            if state.event and state.event != previous:
                events.append(state.event)
            previous = state.event
        self.assertEqual(events, ["start", "flyby", "pass", "applause", "finish"])
        self.assertEqual(self.at("OVERTAKE", 1.2).event, "pass")
        self.assertEqual(self.at("OVERTAKE", 2.0).event, "")


class CrowdStand(unittest.TestCase):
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

    def test_keyboard_cycle_and_complete_sweep(self):
        lab = self.lab
        for tab in (
            "chassis",
            "drivetrain",
            "airflow",
            "crash",
            "weather",
            "pits",
            "crowd",
        ):
            lab.key(pg.K_TAB)
            self.assertEqual(lab.tab, tab)
        self.assertEqual(lab.position, "chase")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for name in crowdbench.PRESETS:
            with self.subTest(name=name):
                peak = 0
                for n in range(75):
                    lab.update(0.04, {}, False)
                    if self.motor.last_block is not None:
                        peak = max(peak, np.abs(self.motor.last_block).max())
                    if n in (18, 31, 43):
                        lab.draw(self.window, (-1, -1), False)
                self.assertGreater(peak, 100)
                self.assertFalse(self.motor.voices)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "radio")

    def test_faders_loop_and_listener(self):
        lab = self.lab
        self.motor.levels["garage"] = 0.4
        self.click(*_CONTROLS["crowd"][0].center)
        self.assertEqual(lab.tab, "crowd")
        self.assertEqual(tuple(lab.faders), ("crowd", "cheers", "claps", "trackside"))
        for i in range(4):
            self.click(793, 361 + 62 * i)
        self.assertTrue(all(self.motor.levels[k] == 0 for k in lab.faders))
        self.click(655, 649)
        self.assertEqual(lab.preset, 7)
        lab.update(0.25, {}, False)
        self.assertFalse(self.motor.last_block.any())
        self.click(1211, 547)
        self.assertEqual(self.motor.levels["trackside"], 1.5)
        lab.update(crowdbench.SPAN + 0.3, {}, False)
        self.assertTrue(self.motor.last_block.any())
        self.assertAlmostEqual(lab.elapsed, 21.55)
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        lab.key(pg.K_RIGHT)
        self.assertEqual(lab.preset, 0)
        lab.update(0.3, {}, True)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in lab.faders))
        self.assertEqual(self.motor.levels["garage"], 0.4)
        lab.key(pg.K_5)
        lab.update(1.16, {}, False)
        self.assertEqual(lab.condition.event, "pass")
        lab.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        self.assertIsNone(self.motor.last_block)
        lab.update(0.1, {}, False)
        self.assertAlmostEqual(lab.elapsed, 13.16)
