"""Alignment, caster kinematics and contact-patch behaviour at 120 Hz."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace
from math import degrees, isfinite, radians

from downforce.geometry import FIELDS, LIMITS, Geometry
from downforce.neural import DT
from downforce.suspension import Suspension, factory
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack

RACE = Geometry(-150, -100, 600, -10, 15)


def configured(geometry, speed=30):
    car = Car(160, 160, 0)
    car.gear, car.vx = 0, speed
    car.fit_suspension(replace(factory(), geometry=geometry))
    return car


class AlignmentTests(unittest.TestCase):
    def test_bounds_grid_and_strict_roundtrip(self):
        for key in FIELDS:
            lo, hi, step = LIMITS[key]
            for value in range(lo, hi + 1, step):
                entry = replace(RACE, **{key: value})
                self.assertEqual(Geometry.from_dict(json.loads(json.dumps(entry.to_dict()))), entry)
            for bad in (lo - step, lo + 1, hi + step, True, float(lo), "0", None):
                with self.subTest(key=key, value=bad), self.assertRaises(ValueError):
                    replace(RACE, **{key: bad})
        for bad in (None, [], {}, dict(RACE.to_dict(), extra=0)):
            self.assertRaises(ValueError, Geometry.from_dict, bad)
        with self.assertRaises(FrozenInstanceError):
            RACE.front_toe = 5

    def test_old_entries_keep_original_encoding_and_no_alignment(self):
        original = factory()
        raw = original.to_dict()
        self.assertEqual(set(raw), {"front", "rear"})
        self.assertEqual(Suspension.from_dict(raw), original)
        car = configured(None)
        self.assertIsNone(car.alignment)
        car.fit_suspension(replace(original, geometry=RACE))
        self.assertEqual(car.alignment, RACE.sample(0))
        car.fit_suspension(None)
        self.assertIsNone(car.alignment)
        self.assertRaises(ValueError, Suspension.from_dict, {**raw, "geometry": None})

    def test_per_wheel_signs_and_caster_under_steer(self):
        fl, fr, rl, rr = RACE.sample(0)
        self.assertAlmostEqual(degrees(fl.camber), -1.5)
        self.assertAlmostEqual(degrees(rl.camber), -1.0)
        self.assertAlmostEqual(degrees(fl.steer), -0.1)
        self.assertAlmostEqual(degrees(fr.steer), 0.1)
        self.assertAlmostEqual(degrees(rl.steer), 0.15)
        self.assertAlmostEqual(degrees(rr.steer), -0.15)
        self.assertEqual(fl.toe, fr.toe)
        self.assertEqual(rl.toe, rr.toe)
        right = RACE.sample(radians(15))
        left = RACE.sample(radians(-15))
        self.assertLess(right[0].camber, fl.camber)
        self.assertGreater(right[1].camber, fr.camber)
        self.assertEqual(left[0].camber, right[1].camber)
        self.assertEqual(left[1].camber, right[0].camber)
        self.assertEqual(right[2:], (rl, rr))
        self.assertAlmostEqual(degrees(right[0].steer), 14.9)
        self.assertAlmostEqual(degrees(right[1].steer), 15.1)

    def test_roll_and_individual_wishbone_gain(self):
        still = RACE.sample(0)
        rolled = RACE.sample(0, radians(1.0))
        compressed = RACE.sample(0, radians(1.0), (12.57, 0, 0, 0))
        self.assertGreater(rolled[0].camber, still[0].camber)
        self.assertLess(rolled[1].camber, still[1].camber)
        self.assertLess(still[0].camber, compressed[0].camber)
        self.assertLess(compressed[0].camber, rolled[0].camber)
        self.assertEqual(compressed[1:], rolled[1:])

    def test_tyre_patch_and_thrust_at_rest_and_on_the_move(self):
        fl, fr, _, _ = Geometry(front_camber=-200).sample(0)
        self.assertEqual(fl.tyre(True, 0, 0)[1], 0)
        grip, thrust = fl.tyre(True, 30, 0)
        self.assertLess(grip, 1)
        self.assertGreater(thrust, 0)
        self.assertEqual(fr.tyre(False, 30, 0)[1], -thrust)
        self.assertGreater(fl.tyre(True, 30, 1)[0], 1)
        self.assertLess(fl.tyre(True, 30, -1)[0], grip)


class ContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pad = FlatTrack()

    def coast(self, spec, steer=0, speed=30, ticks=120):
        car = configured(spec, speed)
        for _ in range(ticks):
            car.step(DT, 0, 0, steer, self.pad)
        return car

    def test_scrub_slows_both_roll_directions_without_yaw(self):
        for speed in (-10, 30):
            blank = self.coast(Geometry(), speed=speed)
            for spec in (Geometry(front_toe=-50), Geometry(front_toe=50), Geometry(rear_toe=50)):
                car = self.coast(spec, speed=speed)
                self.assertLess(abs(car.speed), abs(blank.speed))
                self.assertAlmostEqual(car.heading, 0)
                self.assertAlmostEqual(car.y, 160)
                wheels = car.wheels
                i = 2 if spec.rear_toe else 0
                self.assertGreater(abs(wheels[i].lateral), 0.01)
                self.assertAlmostEqual(wheels[i].lateral, -wheels[i + 1].lateral)
        self.assertEqual(self.coast(RACE, speed=0).speed, 0)

    def test_corner_balance_and_mirrored_motion(self):
        base = self.coast(Geometry(), 0.85)
        front = self.coast(Geometry(front_camber=-200), 0.85)
        rear = self.coast(Geometry(rear_camber=-200), 0.85)
        self.assertGreater(front.heading, base.heading)
        self.assertLess(rear.heading, base.heading)
        self.assertGreater(
            self.coast(Geometry(front_toe=50), 0.85).heading,
            self.coast(Geometry(front_toe=-50), 0.85).heading,
        )
        right, left = self.coast(RACE, 0.7), self.coast(RACE, -0.7)
        self.assertAlmostEqual(left.heading, -right.heading)
        self.assertAlmostEqual(left.y - 160, 160 - right.y)
        self.assertAlmostEqual(left.x, right.x)
        self.assertAlmostEqual(left.alignment[1].camber, right.alignment[0].camber)
        self.assertAlmostEqual(left.alignment[1].steer, -right.alignment[0].steer)

    def test_caster_recentres_on_release_but_is_neutral_in_a_straight_line(self):
        caster = Geometry(caster=1000)
        self.assertEqual(self.coast(Geometry()).speed, self.coast(caster).speed)
        base, tilted = self.coast(Geometry(), 0.6), self.coast(caster, 0.6)
        self.assertGreater(tilted.heading, base.heading)
        for car in (base, tilted):
            car.step(DT, 0, 0, 0, self.pad)
        self.assertLess(tilted._steer_input, base._steer_input)

    def test_maximal_steering_and_uneven_road_are_bounded(self):
        rough = FlatTrack()
        rough.bump_at = lambda x, y: 0.04 if int(x * 2 + y) % 4 == 0 else 0
        for extreme in (0, 1):
            spec = Geometry(*(LIMITS[name][extreme] for name in FIELDS))
            car = configured(spec)
            for n in range(480):
                car.step(DT, 0, 0, 1 if n % 120 < 60 else -1, rough)
                self.assertTrue(all(isfinite(w.lateral) and w.load >= 0 for w in car.wheels))
                self.assertTrue(all(abs(a.camber) < radians(30) for a in car.alignment))
                self.assertLessEqual(car.speed, 30.0)
