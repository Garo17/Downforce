"""Exercise acoustic measurements through the actual contact solvers."""

import unittest
from math import pi
from types import SimpleNamespace
from unittest.mock import Mock

from downforce.contact_data import Strike
from downforce.damage import Reliability
from downforce.duel import resolve
from downforce.neural import DT
from downforce.race_save import CAR
from downforce.vehicle import Car, Impact
from tests.test_vehicle import FlatTrack


class StrikeTests(unittest.TestCase):
    def setUp(self):
        self.track = FlatTrack()
        self.track.cells[:, 200] = 2

    def test_barrier_normal_slide_and_location_are_measured_before_the_bounce(self):
        for heading, end, side in (
            (0, "front", "centre"),
            (pi, "rear", "centre"),
            (pi / 2, "side", "left"),
            (-pi / 2, "side", "right"),
        ):
            car = Car(96, 25, heading)
            car.vx, car.vy = 32, 20
            for _ in range(20):
                car._move(DT, self.track)
                if car.contact:
                    break
            self.assertEqual(car.strikes, (Strike("wall", 32, 20, end, side),))
            self.assertLess(car.vx, 0)

    def test_both_cars_get_relative_contact_speeds_including_rotation(self):
        a, b = Car(10, 20, 0), Car(14, 20.5, 0)
        a.vx, a.yaw_rate = 32, -2
        b.vx, b.vy = 20, 4
        self.assertTrue(resolve(self.track, a, b))
        # The patch lies 2.35 m forward and 0.25 m right of car A.
        self.assertEqual(a.strikes, (Strike("car", 12.5, 8.7, "front", "right"),))
        self.assertEqual(b.strikes, (Strike("car", 12.5, 8.7, "rear", "left"),))
        self.assertFalse(a.contact or b.contact)

    def test_rubbing_and_separating_are_distinct_even_at_high_road_speed(self):
        for outward in (0, 1):
            a, b = Car(10, 20, 0), Car(10, 21.7, 0)
            a.vx, b.vx = 40, 48
            b.vy = outward
            self.assertTrue(resolve(self.track, a, b))
            self.assertIsNone(a.impact)
            if outward:
                self.assertFalse(a.strikes or b.strikes)
            else:
                self.assertEqual(a.strikes, (Strike("car", 0, 8, "side", "right"),))

    def test_a_crash_survives_fast_forward_and_unheard_contacts_expire(self):
        car = Car(96, 25, 0)
        car.vx = 32
        for _ in range(20):
            car.step(DT, 0, 0, 0, self.track)
            if car.contact:
                break
        (first,) = car.strikes
        self.assertGreater(first.speed, 30)
        for _ in range(34):
            car.step(DT, 0, 0, 0, self.track)
        self.assertIsNone(car.impact)
        self.assertEqual(car.strikes, (first,))
        second = Strike("car", 2, 4, "rear", "left")
        car.record_strike(second)
        for _ in range(18):
            car.step(DT, 0, 0, 0, self.track)
        self.assertEqual(car.strikes, (second,))
        for _ in range(32):
            car.step(DT, 0, 0, 0, self.track)
        self.assertFalse(car.strikes)

    def test_wall_substeps_do_not_stack_and_draining_preserves_save_state(self):
        car = Car(50, 25, 0)
        for closing in (0.1, 0.5, 21, 0.04):
            car.record_impact(closing, 0.1, -0.88, "wall", 36)
        self.assertEqual(car.strikes, (Strike("wall", 21, 36, "side", "left"),))
        self.assertEqual(car.impact, Impact(21, "side", "left"))
        for _ in range(24):
            car.step(DT, 0, 0, 0, self.track)
            car.record_impact(1.5, 0.1, -0.88, "wall", 26)
        self.assertLessEqual(len(car.strikes), 8)
        self.assertEqual(car.strikes[0].speed, 21)
        saved = {k: getattr(car, k) for k in CAR}
        pending = car.strikes
        car.strikes = ()
        self.assertFalse(car.strikes)
        self.assertEqual(pending[0].speed, 21)
        self.assertEqual(saved, {k: getattr(car, k) for k in CAR})
        car.record_impact(0.1, 0.1, -0.88, "wall", 24)
        self.assertEqual(car.strikes, (Strike("wall", 0.1, 24, "side", "left"),))

    def test_consumed_debris_hits_the_correct_tyre_once_and_oil_stays_silent(self):
        for sign, side, wheel in ((-1, "left", "FL"), (1, "right", "FR")):
            a, b = Car(10 - sign * 0.5, 20, 0), Car(10, 20, pi / 2)
            b.vy = 25
            gp = SimpleNamespace(
                cars=[a, b], race=SimpleNamespace(elapsed=0), post=Mock()
            )
            director = Reliability(gp, "off")
            director.drop(0, "oil")
            director.road([1])
            self.assertFalse(b.strikes)
            director.drop(0, "debris")
            director.road([1])
            director.road([1])
            self.assertEqual(b.puncture, wheel)
            self.assertEqual(b.strikes, (Strike("debris", 25, 0, "front", side),))
            self.assertEqual([h.kind for h in director.hazards], ["oil"])
