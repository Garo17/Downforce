"""Powered rear-contact smoke as the DF-89 unwinds out of a corner."""

import unittest
from dataclasses import replace
from math import cos, sin
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.contact_data import footprints
from downforce.stint import Stint
from downforce.track import ROAD
from downforce.trails import Trails
from downforce.wheel_data import Wheel


class Road:
    width, height = 103, 46
    cells = np.full((92, 206), ROAD, "u1")

    def surface_at(self, x, y, z=None):
        return ROAD


def drive_exit(
    trails, car, speed, rear, patch, *, turning=True, braking=False, lateral=0.95, stint=None,
):
    points, haze = [], []
    direction = 1 if rear == 2 else -1
    for tick in range(43):
        corner = min(1.0, max(0.0, (28 - tick) / 16)) if turning else 0.0
        car.steering = direction * 0.09 * corner
        car.yaw_rate = direction * 0.48 * corner
        car.heading += car.yaw_rate / 120
        car.vx, car.vy = speed * cos(car.heading), speed * sin(car.heading)
        car.x += car.vx / 120
        car.y += car.vy / 120
        rolling = Wheel(speed, lateral=direction * lateral * corner, longitudinal=0.75)
        contacts = [rolling] * 4
        brake_on = braking and tick >= 12
        if tick >= 12:
            contacts[rear] = replace(patch, speed=speed, lateral=rolling.lateral)
            points.append(footprints(car)[rear])
        if brake_on:
            contacts[0] = replace(rolling, brake=0.65)
        car.wheels = contacts
        trails.capture(0, car, tick / 120, brake_on, slip=float(12 <= tick < 18), stint=stint)
        haze.append(trails.emissions[7][-1])
    return points, haze


class ExitSmoke(unittest.TestCase):
    def test_unwinding_in_second_or_third_smokes_only_the_spinning_rear(self):
        for gear, speed, rear in ((2, 26, 2), (3, 36, 3)):
            with self.subTest(gear=gear, rear=rear):
                car = Car1989(10, 20, 0)
                car.gear = gear
                trails = Trails(Road())
                trails._mark = Mock()
                points, haze = drive_exit(trails, car, speed, rear, Wheel(longitudinal=1.65))

                self.assertFalse(any(haze))
                marks = [call.args[1] for call in trails._mark.call_args_list]
                np.testing.assert_allclose(marks, points[1:], atol=1e-9)
                smoke = trails.lockups.snapshot(0.35)
                self.assertGreater(len(smoke), 1)
                self.assertLess(smoke[-1].age, 0.03)
                ys = [y for _, y in points]
                lo, hi = min(ys), max(ys)
                self.assertTrue(all(lo - 0.4 < puff.y < hi + 0.4 for puff in smoke))

                car.wheels = [Wheel(speed)] * 4
                trails.capture(0, car, 0.36, False, slip=0)
                self.assertEqual(len(trails.lockups.snapshot(0.36)), len(smoke))
                self.assertFalse(trails.lockups.snapshot(2.0))

    def test_long_slide_keeps_its_side_until_grip_returns(self):
        trails = Trails(Road())
        car = Car1989(10, 20, 0)
        car.gear, car.vx = 2, 26
        car.yaw_rate = -0.5
        rolling = Wheel(26, longitudinal=0.6)
        spinning = replace(rolling, longitudinal=1.7)
        car.wheels = [rolling] * 4
        trails.capture(0, car, 0, False)
        car.yaw_rate = 0
        car.wheels = [rolling, rolling, spinning, rolling]
        for tick in range(1, 91):
            car.x += 26 / 60
            trails.capture(0, car, tick / 60, False, slip=1)
            self.assertEqual(trails.emissions[7][-1], 0)
        self.assertLess(trails.lockups.snapshot(1.5)[-1].age, 0.02)

        # Turn history is local to this car and expires once the slide ends.
        trails.capture(1, car, 1.5, False, slip=1)
        self.assertEqual(trails.emissions[8][-1], 1)
        car.wheels = [rolling] * 4
        trails.capture(0, car, 1.52, False)
        car.wheels = [rolling, rolling, spinning, rolling]
        trails.capture(0, car, 1.7, False, slip=1)
        self.assertEqual(trails.emissions[7][-1], 1)

    def test_no_corner_exit_smoke_without_eligible_rear_wheelspin(self):
        driven = Wheel(longitudinal=1.65)
        for reason, patch in (
            ("straight", driven),
            ("lateral load only", replace(driven, longitudinal=0.75)),
            ("overrun", replace(driven, longitudinal=-1.65)),
            ("grass", replace(driven, grass=True)),
            ("flat", replace(driven, flat=True)),
            ("braking", driven),
            ("wet", driven),
        ):
            with self.subTest(reason=reason):
                car = Car1989(10, 20, 0)
                car.gear = 3
                stint = None
                if reason == "wet":
                    stint = Stint(1, 20)
                    stint.set_water(0.6, 36)
                trails = Trails(Road())
                drive_exit(
                    trails, car, 36, 2, patch,
                    turning=reason != "straight", braking=reason == "braking",
                    lateral=1.6 if reason == "lateral load only" else 0.95, stint=stint,
                )
                self.assertFalse(trails.lockups.snapshot(0.35))
