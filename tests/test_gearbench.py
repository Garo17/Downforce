"""Exercise the transmission test stand through both input mechanisms."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import gearbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class GearBenchTests(unittest.TestCase):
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

    def test_gears_and_operating_states_are_seekable(self):
        car = Car(0, 0, 0)
        shifts = []
        for t in np.arange(0, gearbench.DURATION, 0.01):
            speed, gear = car.speed, car.gear
            gas, condition = gearbench.demo(car, t)
            self.assertTrue(0 <= gas <= 1)
            self.assertTrue(car.IDLE_RPM <= car.rpm <= car.REDLINE_RPM)
            self.assertLess(abs(speed - car.speed), 0.17)
            if gear != car.gear:
                self.assertGreater(car._shift_time, 0)
                shifts.append(car.gear)
        self.assertEqual(shifts, [2, 3, 2, 1, 0, -1, 0])
        gas, condition = gearbench.demo(car, 13.5)
        self.assertGreater(gas, 0.5)
        self.assertGreater(car.wheels[3].speed - car.wheels[2].speed, 1.4)
        angle = car.wheel_spin
        _, condition = gearbench.demo(car, 16.5)
        self.assertGreater(condition.clutch, 0.75)
        self.assertGreater(car.rpm - car.vx / car.REDLINE_SPEED[1] * car.REDLINE_RPM, 3000)
        _, condition = gearbench.demo(car, 19.5)
        self.assertEqual(condition.clutch, 0)
        self.assertLess(car.speed, 0)
        gearbench.demo(car, 22.75)
        self.assertEqual(car.speed, 0)
        self.assertGreater(car.rpm, 9500)
        gas, _ = gearbench.demo(car, 7.5)
        self.assertEqual(gas, 0)
        self.assertGreater(car.rpm, 7000)
        gearbench.demo(car, 13.5)
        self.assertEqual(angle, car.wheel_spin)

    def test_faders_isolate_drivetrain_and_reset_only_its_mix(self):
        self.click(*_CONTROLS["drivetrain"][0].center)
        lab = self.lab
        self.assertEqual(lab.tab, "drivetrain")
        self.motor.levels["tyres"] = 0.35
        lab.draw(self.window, (-1, -1), False)
        for i, name in enumerate(("gearbox", "clutch", "differential", "mechanics")):
            self.click(793, 361 + i * 62)
            self.assertEqual(self.motor.levels[name], 0)
        self.click(296, 649)
        self.assertEqual(lab.preset, 5)
        lab.update(1.5, {}, False)
        self.assertFalse(np.any(self.motor.last_block))
        self.assertGreater(lab.condition.clutch, 0)
        self.click(1211, 423)
        self.assertEqual(self.motor.levels["clutch"], 1.5)
        lab.update(0.04, {}, False)
        self.assertTrue(np.any(self.motor.last_block))
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[name] == 1 for name in lab.faders))
        self.assertEqual(self.motor.levels["tyres"], 0.35)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "airflow")
        self.assertIsNone(self.motor.last_block)

    def test_sweep_loops_focus_and_mute(self):
        lab = self.lab
        lab.key(pg.K_TAB)
        lab.key(pg.K_TAB)
        lab.key(pg.K_SPACE)
        for name in gearbench.PRESETS:
            with self.subTest(name=name):
                lab.update(gearbench.SPAN / 2, {}, False)
                self.assertTrue(np.any(self.motor.last_block))
                lab.draw(self.window, (-1, -1), False)
                lab.update(gearbench.SPAN / 2, {}, False)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_7)
        lab.update(gearbench.SPAN + 1.5, {}, True)
        self.assertEqual(lab.car.gear, -1)
        self.assertIsNone(self.motor.last_block)
        lab.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        lab.update(1, {}, False)
        self.assertAlmostEqual(lab.elapsed, 19.5)
        lab.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
        lab.key(pg.K_RIGHT)
        lab.update(0.5, {}, False)
        self.assertEqual(lab.preset, 7)
        self.assertEqual(lab.car.gear, 0)
        self.assertTrue(np.any(self.motor.last_block))
        lab.key(pg.K_8)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
