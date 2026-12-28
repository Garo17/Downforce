"""Rear-contact smoke and its lifetime during a DF-89 standing start."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.stint import Stint
from downforce.track import ROAD
from downforce.trails import Trails
from downforce.wheel_data import Wheel


class Straight:
    width, height = 103, 46
    cells = np.full((92, 206), ROAD, "u1")

    def surface_at(self, x, y, z=None):
        return ROAD


class LaunchSmoke(unittest.TestCase):
    def test_each_stationary_rear_can_smoke_with_varying_aggregate_slip(self):
        for wheel in (2, 3):
            with self.subTest(wheel=wheel):
                car = Car1989(10, 20, 0)
                contacts = [Wheel()] * 4
                contacts[wheel] = Wheel(longitudinal=1.6)
                car.wheels = contacts
                trails = Trails(Straight())
                for i in range(43):
                    trails.capture(0, car, i / 120, False, slip=i % 2)
                    self.assertEqual(trails.emissions[7][-1], 0)
                smoke = trails.lockups.snapshot(0.35)
                y = car.y + (1 if wheel == 3 else -1) * car.HALF_TRACK
                self.assertGreater(len(smoke), 1)
                self.assertLess(abs(smoke[-1].x - (car.x - car.REAR)), 0.4)
                self.assertTrue(all(abs(p.y - y) < 0.4 for p in smoke))

    def test_crawling_slide_samples_consistently_and_fades_after_grip_returns(self):
        def launch(rate):
            car = Car1989(10, 20, 0)
            car.vx = 0.2
            rolling = Wheel(speed=car.vx, longitudinal=0.7)
            car.wheels = [rolling, rolling, replace(rolling, longitudinal=1.6), rolling]
            trails = Trails(Straight())
            trails._mark = Mock()
            for i in range(rate // 2 + 1):
                car.x = 10 + car.vx * i / rate
                trails.capture(0, car, i / rate, False, slip=1, wind=(2, 0))
            y = car.y - car.HALF_TRACK
            self.assertTrue(trails._mark.called)
            for mark in trails._mark.call_args_list:
                self.assertAlmostEqual(mark.args[1].y, y)
            car.wheels = [rolling] * 4
            trails.capture(0, car, 0.51, False, slip=0, wind=(2, 0))
            return trails

        trails = launch(120)
        before = trails.lockups.snapshot(0.51)
        slower = launch(60).lockups.snapshot(0.51)
        self.assertGreater(len(before), 1)
        self.assertGreater(len(slower), 1)
        self.assertLessEqual(abs(len(before) - len(slower)), 1)
        self.assertAlmostEqual(before[-1].age, slower[-1].age, delta=1 / 60)
        after = trails.lockups.snapshot(0.76)
        self.assertEqual(len(after), len(before))
        self.assertGreater(after[-1].x, before[-1].x)
        self.assertGreater(after[-1].radius, before[-1].radius)
        self.assertLess(after[-1].alpha, before[-1].alpha)
        self.assertFalse(trails.lockups.snapshot(3))
        trails.restart()
        self.assertIsNone(trails.lockups)

    def test_launch_continues_into_first_gear_and_ends_at_the_upshift(self):
        car = Car1989(10, 20, 0)
        trails = Trails(Straight())
        trails.capture(0, car, 0, False)
        car.vx = 12
        car.wheels = [Wheel(12)] * 3 + [Wheel(12, longitudinal=1.6)]
        for i in range(1, 16):
            car.x += 0.2
            trails.capture(0, car, i / 60, False, slip=1)
            self.assertEqual(trails.emissions[7][-1], 0)
        smoke = trails.lockups.snapshot(0.25)
        self.assertTrue(smoke)
        car.gear = 2
        for i in range(16, 31):
            car.x += 0.2
            trails.capture(0, car, i / 60, False, slip=1)
        self.assertEqual(len(trails.lockups.snapshot(0.5)), len(smoke))
        self.assertEqual(trails.emissions[7][-1], 1)

    def test_ineligible_contacts_do_not_smoke(self):
        driven = Wheel(longitudinal=1.6)
        for reason, wheel, speed, gear, patch in (
            ("front", 0, 0, 1, driven),
            ("gripped", 2, 0, 1, replace(driven, longitudinal=1.0)),
            ("unloaded", 2, 0, 1, replace(driven, load=0)),
            ("flat", 2, 0, 1, replace(driven, flat=True)),
            ("grass", 2, 0, 1, replace(driven, grass=True)),
            ("braking", 2, 0, 1, replace(driven, brake=0.6)),
            ("overrun", 2, 0, 1, replace(driven, longitudinal=-1.6)),
            ("reverse gear", 2, -0.2, -1, driven),
            ("second gear", 2, 0, 2, driven),
        ):
            with self.subTest(reason=reason):
                car = Car1989(10, 20, 0)
                car.vx, car.gear = speed, gear
                contacts = [Wheel(speed=speed)] * 4
                contacts[wheel] = replace(patch, speed=speed)
                car.wheels = contacts
                trails = Trails(Straight())
                for i in range(43):
                    trails.capture(0, car, i / 120, False, slip=1)
                self.assertFalse(trails.lockups.snapshot(0.35))

    def test_fleet_full_throttle_smokes_on_dry_road_but_clean_launch_does_not(self):
        def launch(throttle, water):
            track = Straight()
            car = Car1989(10, 20, 0)
            stint = Stint(1, 20)
            stint.set_water(water, 0)
            gp = SimpleNamespace(cars=[car], stints=[stint], surface=None)
            trails = Trails(track)
            for i in range(1, 43):
                car.step(1 / 120, throttle, 0, 0, track)
                car.slip = 0
                trails.fleet(gp, (0,), i / 120)
            self.assertGreater(car.speed, 0)
            return trails.lockups.snapshot(0.35)

        smoke = launch(1, 0)
        self.assertTrue(any(p.y < 20 for p in smoke))
        self.assertTrue(any(p.y > 20 for p in smoke))
        self.assertFalse(launch(0.4, 0))
        self.assertFalse(launch(1, 0.6))
