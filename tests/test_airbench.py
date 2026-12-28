"""Check the wind tunnel's fixtures, sweep and microphone controls."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import airbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class AirBenchInputs(unittest.TestCase):
    def test_matched_wing_tests_change_only_the_hardware_and_loads(self):
        car = Car(0, 0, 0)
        readings = []
        for t in (7.5, 10.5, 13.5):
            gas, air = airbench.demo(car, t)
            readings.append((car.speed, gas, car.rpm, air, car.wing, car.wheels))
        bare, high, low = readings
        self.assertEqual(bare[:4], high[:4])
        self.assertEqual(high[:4], low[:4])
        self.assertEqual([r[4].stage for r in readings], [0, 1, 3])
        self.assertEqual(high[5][0].load, bare[5][0].load)
        self.assertGreater(high[5][2].load, bare[5][2].load)
        self.assertGreater(low[5][0].load, bare[5][0].load)

    def test_seekable_gusts_wake_and_shocks(self):
        car = Car(0, 0, 0)
        previous = 0
        for t in np.arange(0, airbench.DURATION, 0.01):
            gas, air = airbench.demo(car, t)
            self.assertTrue(0 <= gas <= 1)
            self.assertTrue(0 <= air.wake <= 1)
            self.assertTrue(car.IDLE_RPM <= car.rpm <= car.REDLINE_RPM)
            self.assertLess(abs(car.speed - previous), 0.6)
            previous = car.speed
        first = airbench.demo(car, 3.75)
        self.assertGreater(first[1].wind_y, 15)
        self.assertAlmostEqual(airbench.demo(car, 5.25)[1].wind_y, -first[1].wind_y)
        self.assertEqual(airbench.demo(car, 16.5)[1].wake, 1)
        self.assertLess(airbench.demo(car, 19.5)[1].wind_x, -10)
        self.assertNotEqual(car.yaw_rate, 0)
        airbench.demo(car, 21.48)
        fl, fr, rl, _ = car.wheels
        self.assertGreater(fl.bump, rl.bump)
        self.assertEqual(fr.bump, 0)
        airbench.demo(car, 21.48 + (car.FRONT + car.REAR) / car.speed)
        self.assertAlmostEqual(car.wheels[2].bump, fl.bump)
        self.assertGreater(car.wheels[0].strike, fl.strike)
        self.assertEqual(first, airbench.demo(car, 3.75))
        self.assertEqual(car.yaw_rate, 0)
        self.assertFalse(any(w.bump or w.strike for w in car.wheels))


class AirBenchTests(unittest.TestCase):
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

    def test_cockpit_is_the_default_and_sweep_stops_after_all_eight_tests(self):
        lab = self.lab
        for _ in range(3):
            lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "airflow")
        self.assertEqual(lab.position, "cockpit")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for label in airbench.PRESETS:
            with self.subTest(preset=label):
                lab.update(airbench.SPAN / 2, {}, False)
                lab.draw(self.window, (-1, -1), False)
                self.assertTrue(self.motor.last_block.any())
                lab.update(airbench.SPAN / 2, {}, False)
        self.assertIsNone(self.motor.last_block)
        self.assertIsNone(lab.elapsed)

    def test_mouse_faders_and_mic_switch_isolate_the_dash(self):
        lab = self.lab
        self.motor.levels["mechanics"] = 0.32
        self.click(*_CONTROLS["airflow"][0].center)
        self.assertEqual(lab.tab, "airflow")
        for i, name in enumerate(("wind", "aero", "buffeting", "cockpit")):
            self.click(793, 361 + i * 62)
            self.assertEqual(self.motor.levels[name], 0)
        self.click(655, 647)
        self.assertEqual(lab.preset, 7)
        lab.update(airbench.SPAN + 0.48, {}, False)
        self.assertAlmostEqual(lab.elapsed, 21.48)
        self.assertFalse(self.motor.last_block.any())
        self.click(1211, 547)
        self.assertEqual(self.motor.levels["cockpit"], 1.5)
        lab.update(0.04, {}, False)
        self.assertTrue(self.motor.last_block.any())
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "chase")
        lab.draw(self.window, (-1, -1), False)
        # The audio thread fades out the cockpit over one mixer block.
        lab.update(0.04, {}, False)
        lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[name] == 1.0 for name in lab.faders))
        self.assertEqual(self.motor.levels["mechanics"], 0.32)
        lab.key(pg.K_RIGHT)
        self.assertEqual(lab.preset, 0)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "crash")
        self.assertIsNone(self.motor.last_block)
