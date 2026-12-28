"""Physical behaviour checks at the same 120 Hz step as the driving view."""

import unittest
from math import cos, hypot, pi, sin

import numpy as np

from downforce.vehicle import Car


class FlatTrack:
    def __init__(self):
        self.cells = np.ones((800, 1200), dtype=np.uint8)

    def surface_at(self, x, y):
        if 0 <= x < 600 and 0 <= y < 400:
            return int(self.cells[int(y * 2), int(x * 2)])
        return 2


class TestVehicle(unittest.TestCase):
    def setUp(self):
        self.track = FlatTrack()

    def advance(self, car, ticks, throttle=0, brake=0, steer=0):
        for _ in range(ticks):
            car.step(1 / 120, throttle, brake, steer, self.track)

    def test_manual_shifts_and_braking_from_speed(self):
        car = Car(10, 30, 0)
        self.advance(car, 480, throttle=1)
        self.assertEqual(car.gear, 1)
        self.assertAlmostEqual(car.speed, 29, delta=1)
        for gear in range(2, 6):
            car.shift(1)
            self.assertEqual(car.gear, gear)
            self.advance(car, 120, throttle=1)
        self.assertGreater(car.speed, 50)
        start = car.x
        self.advance(car, 600, brake=1)
        self.assertEqual(car.speed, 0)
        self.assertTrue(50 < car.x - start < 160)
        self.assertFalse(car.contact)
        stopped = car.x
        self.advance(car, 120, brake=1)
        self.assertEqual(car.x, stopped)

    def test_neutral_reverse_and_braking_in_both_turns(self):
        for turn in (-1, 1):
            with self.subTest(turn=turn):
                car = Car(100, 50, 0)
                car.shift(-1)
                self.advance(car, 60, throttle=1)
                self.assertEqual(car.gear, 0)
                self.assertEqual(car.speed, 0)
                car.shift(-1)
                self.advance(car, 85, throttle=1, steer=turn)
                self.assertEqual(car.gear, -1)
                self.assertLess(car.speed, -2)
                self.assertLess(car.x, 100)
                self.assertLess(turn * car.heading, -0.1)
                self.assertGreater(turn * car.steering, 0)
                self.advance(car, 120, brake=1)
                self.assertEqual(car.speed, 0)
                self.assertEqual(car.steering, 0)
                car.shift(1)
                car.shift(1)
                self.advance(car, 120, throttle=1)
                self.assertGreater(car.speed, 5)

    def test_steering_builds_progressively_and_recentres(self):
        car = Car(20, 30, 0)
        self.advance(car, 1, steer=1)
        initial = car.steering
        self.assertGreater(initial, 0)
        self.advance(car, 40, throttle=1, steer=1)
        self.assertGreater(car.steering, initial * 5)
        self.assertGreater(car.heading, 0)
        self.advance(car, 30)
        self.assertEqual(car.steering, 0)

    def test_runoff_has_less_grip_but_is_traversable(self):
        road = Car(100, 50, 0)
        self.advance(road, 120, throttle=1)
        self.track.cells[:] = 0
        runoff = Car(100, 50, 0)
        self.advance(runoff, 120, throttle=1)
        self.assertGreater(runoff.speed, 0)
        self.assertLess(runoff.speed, road.speed)
        self.assertFalse(runoff.contact)

    def test_high_speed_impacts_do_not_cross_a_single_pixel_wall(self):
        self.track.cells[:, 200] = 2
        for angle in (0, pi / 6, pi / 2, pi):
            car = Car(96, 25, angle)
            car.vx = 84
            touched = False
            for _ in range(60):
                self.advance(car, 1)
                touched |= car.contact
                self.assertLess(car.x, 100)
            self.assertTrue(touched)
            self.assertLess(car.vx, 0)

    def test_glancing_contact_preserves_tangential_motion(self):
        self.track.cells[:, 200] = 2
        car = Car(96, 25, pi * 4 / 9)
        car.vx, car.vy = 40 * cos(car.heading), 40 * sin(car.heading)
        touched = False
        for _ in range(240):
            self.advance(car, 1)
            touched |= car.contact
            self.assertLess(car.x, 100)
        self.assertTrue(touched)
        self.assertGreater(car.y, 80)
        self.assertGreater(hypot(car.vx, car.vy), 20)
