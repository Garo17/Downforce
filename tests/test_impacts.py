"""Damage telemetry and the per-corner mechanical effects in the car model."""

import unittest
from math import cos, pi, sin

from downforce.duel import resolve
from downforce.neural import DT
from downforce.stint import Stint
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.track = FlatTrack()

    def wall_hit(self, heading, vx, vy=0.0):
        car = Car(96, 25, heading)
        car.vx, car.vy = vx, vy
        for _ in range(80):
            car.step(DT, 0, 0, 0, self.track)
            if car.impact:
                self.assertTrue(car.contact)
                return car.impact
        self.fail("No wall impact")

    def test_wall_speed_uses_normal_and_body_orientation(self):
        self.track.cells[:, 200] = 2
        straight = self.wall_hit(0, 32)
        self.assertEqual(straight.end, "front")
        self.assertAlmostEqual(straight.speed, 32, delta=0.5)
        self.assertEqual(self.wall_hit(pi, 32).end, "rear")
        for sign, side in ((1, "left"), (-1, "right")):
            with self.subTest(side=side):
                flank = self.wall_hit(sign * pi / 2, 32)
                self.assertEqual((flank.end, flank.side), ("side", side))
                angle = sign * pi / 3
                glance = self.wall_hit(angle, 32 * cos(angle), 32 * sin(angle))
                self.assertEqual((glance.end, glance.side), ("front", side))
                self.assertAlmostEqual(glance.speed, straight.speed / 2, delta=0.8)

    def test_local_barrier_strikes_opposite_corners_of_nose(self):
        for row, side in ((48, "left"), (51, "right")):
            self.track.cells[row, 200] = 2
            impact = self.wall_hit(0, 24)
            self.assertEqual((impact.end, impact.side), ("front", side))
            self.track.cells[row, 200] = 1

    def test_relative_speed_and_hardest_contact_reset_next_tick(self):
        a, b = Car(10, 20, 0), Car(14, 20.5, 0)
        a.vx, b.vx = 32, 20
        self.assertTrue(resolve(self.track, a, b))
        self.assertEqual(a.impact.speed, 12)
        self.assertEqual(a.impact.speed, b.impact.speed)
        self.assertEqual((a.impact.end, a.impact.side), ("front", "right"))
        self.assertEqual((b.impact.end, b.impact.side), ("rear", "left"))
        self.assertFalse(a.contact or b.contact)
        first = a.impact
        c = Car(a.x - 4, a.y, 0)
        c.vx = a.vx + 2
        self.assertTrue(resolve(self.track, c, a))
        self.assertIs(a.impact, first)
        self.assertAlmostEqual(c.impact.speed, 2)
        a.step(DT, 0, 0, 0, self.track)
        self.assertIsNone(a.impact)

    def test_crossing_cars_transfer_normal_speed_only(self):
        a, b = Car(10, 20, 0), Car(12.9, 20, pi / 2)
        a.vx, b.vy = 15, 40
        self.assertTrue(resolve(self.track, a, b))
        self.assertEqual((a.impact.end, b.impact.end), ("front", "side"))
        self.assertEqual(b.impact.side, "right")
        self.assertAlmostEqual(b.impact.speed, 15)

    def test_separating_contact_has_no_impact(self):
        a, b = Car(10, 10, 0), Car(11, 11.7, 0)
        a.vy, b.vy = -2, 1
        self.assertTrue(resolve(self.track, a, b))
        self.assertIsNone(a.impact)
        self.assertIsNone(b.impact)

    def test_contact_speed_includes_rotation(self):
        a, b = Car(10, 20, 0), Car(14, 20.5, 0)
        a.vx = b.vx = 30
        a.yaw_rate = -2
        self.assertTrue(resolve(self.track, a, b))
        # A quarter-metre lateral arm and two radians per second.
        self.assertAlmostEqual(a.impact.speed, 0.5)
        self.assertAlmostEqual(b.impact.speed, 0.5)

    def test_near_miss_does_not_generate_contact(self):
        self.track.cells[:, 200] = 2
        a = Car(97.59, 25, 0)
        a.step(DT, 0, 0, 0, self.track)
        self.assertTrue(a.clear_of_barriers(self.track))
        self.assertFalse(a.contact)
        self.assertIsNone(a.impact)


class LossTests(unittest.TestCase):
    def setUp(self):
        self.track = FlatTrack()

    def run_car(self, throttle=0.0, brake=0.0, steer=0.0, **losses):
        car = Car(20, 30, 0)
        car.vx = 20
        car.gear = 2
        for name, value in losses.items():
            setattr(car, name, value)
        # Simulate the ordinary stints refreshing their fuel and grip values.
        Stint(1, 10).apply(car)
        for _ in range(60):
            car.step(DT, throttle, brake, steer, self.track)
        return car

    def test_power_and_brake_loss(self):
        self.assertLess(
            self.run_car(throttle=0.6, drive_factor=0.4).speed,
            self.run_car(throttle=0.6).speed - 1,
        )
        healthy = self.run_car(brake=0.8)
        for loss in ("brake_factor", "surface_factor"):
            self.assertGreater(self.run_car(brake=0.8, **{loss: 0.45}).speed, healthy.speed + 1)

    def test_front_and_rear_grip_change_balance_in_opposite_directions(self):
        normal = self.run_car(steer=0.4).heading
        self.assertLess(self.run_car(steer=0.4, front_grip=0.7).heading, normal)
        self.assertGreater(self.run_car(steer=0.4, rear_grip=0.7).heading, normal)

    def test_flat_drags_toward_failed_corner(self):
        healthy = self.run_car()
        for axle in ("F", "R"):
            left, right = (self.run_car(puncture=axle + side) for side in ("L", "R"))
            self.assertLess(left.speed, healthy.speed)
            self.assertAlmostEqual(left.speed, right.speed)
            self.assertLess(left.heading, 0)
            self.assertAlmostEqual(left.heading, -right.heading)
        self.assertIsNone(healthy.puncture)
