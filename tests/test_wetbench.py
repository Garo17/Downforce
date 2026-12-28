"""Seek through the isolated weather rig and exercise its mixer controls."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import wetbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class WeatherInputs(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)

    def sample(self, name, t):
        elapsed = wetbench.PRESETS.index(name) * wetbench.SPAN + t
        return wetbench.demo(self.car, elapsed)[1]

    def test_rain_at_rest_then_visor_and_road_spray_in_isolation(self):
        light = self.sample("DRIZZLE", 1.5)
        heavy = self.sample("DOWNPOUR", 1.5)
        self.assertGreater(heavy.rain, light.rain)
        self.assertGreater(light.rain, 0)
        self.assertEqual(self.car.speed, 0)
        self.assertFalse(any(heavy.patches))
        start = self.sample("VISOR", 0.1)
        self.assertLess(self.car.speed, 1)
        end = self.sample("VISOR", 2.5)
        self.assertEqual(start.rain, end.rain)
        self.assertEqual(end.water, 0)
        self.assertGreater(self.car.speed, 50)
        edge = self.sample("VISOR", 2.90)
        self.assertLess(edge.rain, end.rain)
        self.assertGreater(edge.water, 0)
        spray = self.sample("SPRAY", 1.7)
        self.assertEqual(spray.rain, 0)
        self.assertTrue(all(p > 0.5 for p in spray.patches))
        self.assertFalse(spray.aquaplaning)
        self.assertTrue(all(w.speed == self.car.speed for w in self.car.wheels))

    def test_puddles_start_left_then_right_one_wheelbase_apart(self):
        for side, time in enumerate((0.64, 1.84)):
            strike = self.sample("PUDDLES", time)
            self.assertGreater(strike.patches[side], 0.9)
            self.assertLess(strike.patches[side + 2], 0.1)
            dt = (self.car.FRONT + self.car.REAR) / self.car.speed
            rear = self.sample("PUDDLES", time + dt)
            self.assertAlmostEqual(rear.patches[side + 2], strike.patches[side])
            self.assertLess(max(rear.patches[1 - side :: 2]), 0.1)
            self.assertEqual(strike, self.sample("PUDDLES", time))

    def test_lift_recovers_plume_changes_side_and_line_drains(self):
        self.assertFalse(self.sample("AQUAPLANE", 0.1).aquaplaning)
        self.assertTrue(self.sample("AQUAPLANE", 1.5).aquaplaning)
        self.assertFalse(self.sample("AQUAPLANE", 2.9).aquaplaning)
        left = self.sample("TRAFFIC", 0.8)
        speed = self.car.speed
        right = self.sample("TRAFFIC", 2.2)
        self.assertEqual(self.car.speed, speed)
        self.assertEqual(left.water, right.water)
        self.assertEqual(left.plume, right.plume)
        self.assertGreater(left.plume, 0.8)
        self.assertLess(left.plume_side, -0.8)
        self.assertGreater(right.plume_side, 0.8)
        dry = self.sample("DRYING LINE", 2.95)
        self.assertFalse(dry.rain or dry.plume or any(dry.patches))
        self.assertEqual(self.car.speed, speed)


class WeatherLabTests(unittest.TestCase):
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

    def test_sweep_plays_all_eight_then_stops(self):
        lab = self.lab
        for _ in range(5):
            lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "weather")
        self.assertEqual(lab.position, "cockpit")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for name in wetbench.PRESETS:
            with self.subTest(name=name):
                peak = 0
                for n in range(75):
                    lab.update(0.04, {}, False)
                    if self.motor.last_block is not None:
                        peak = max(peak, np.abs(self.motor.last_block).max())
                    if n == 18:
                        lab.draw(self.window, (-1, -1), False)
                self.assertGreater(peak, 100)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "pits")

    def test_visor_only_in_cockpit_and_mix_persists_until_reset(self):
        self.motor.levels["debris"] = 0.3
        self.click(*_CONTROLS["weather"][0].center)
        lab = self.lab
        self.assertEqual(lab.tab, "weather")
        for i in (0, 2, 3):
            self.click(793, 361 + i * 62)
        self.assertEqual([self.motor.levels[k] for k in lab.faders], [0, 1, 0, 0])
        lab.key(pg.K_3)
        lab.update(2.0, {}, False)
        self.assertTrue(self.motor.last_block.any())
        lab.key(pg.K_v)
        for _ in range(3):
            lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_RIGHT)
        lab.update(wetbench.SPAN + 0.2, {}, False)
        self.assertAlmostEqual(lab.elapsed, 9.2)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in lab.faders))
        self.assertEqual(self.motor.levels["debris"], 0.3)
        lab.update(0.9, {}, False)
        self.assertTrue(self.motor.last_block.any())
