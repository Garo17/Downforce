"""Controlled contacts and fixed-step tyre degradation checks."""

import unittest
from math import pi

from downforce.neural import DT
from downforce.rubber import Rubber
from downforce.stint import Stint
from downforce.vehicle import Car
from downforce.wheel_data import Wheel
from tests.test_geometry_wear import DRIVER, STRAIGHT


class TyreDefects(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)
        self.car.vx = 35
        self.stint = Stint(1, 8)
        self.r = self.stint.rubber

    def roll(self, seconds, first, pace=1):
        self.car.wheels = (first,) + (Wheel(speed=35),) * 3
        for _ in range(round(seconds / DT)):
            self.stint.step(self.car, STRAIGHT, DRIVER, pace)

    def test_cold_sliding_builds_grain_only_on_cold_loaded_strips(self):
        self.stint.tread.temps[1:3] = [90, 90]
        self.roll(5, Wheel(speed=35, lateral=1.15))
        self.assertGreater(self.r.grain[0], 0.05)
        self.assertFalse(any(self.r.grain[1:]))
        self.stint.temp = 90
        self.roll(10, Wheel(speed=35))
        self.assertFalse(any(self.r.grain))

    def test_blisters_progress_with_exposure_and_survive_cooling(self):
        self.stint.tread.temps[1] = 160
        self.roll(2, Wheel(speed=35))
        first = self.r.blister[1]
        self.assertGreater(first, 0)
        self.roll(1, Wheel(speed=35))
        self.assertGreater(self.r.blister[1], first)
        hot = self.r.blister[:]
        self.stint.temp = 90
        self.roll(2, Wheel(speed=35))
        self.assertEqual(self.r.blister, hot)
        self.assertEqual(hot[0], 0)
        self.assertFalse(any(hot[2:]))

    def test_transient_braking_spin_and_unloaded_tyres_cannot_shave_a_flat(self):
        lock = Wheel(speed=35, brake=1, longitudinal=-1.5)
        self.roll(0.2, lock)
        self.roll(1, Wheel(speed=35, longitudinal=1.5))
        self.roll(1, Wheel(speed=35, brake=1, longitudinal=-1.5, load=0))
        self.assertFalse(any(self.r.spots))
        self.roll(0.7, lock)
        self.assertGreater(self.r.spots[0], 0.4)
        self.assertEqual(self.r.spots[1:], [0.0] * 3)
        self.assertEqual(self.car.spots, tuple(self.r.spots))

    def test_braking_on_a_bend_selects_the_unloaded_side(self):
        self.car.vx, self.car.gear = 48, 4
        self.stint.apply(self.car)
        for _ in range(85):
            self.car.step(DT, 0, 0.75, 0.70, STRAIGHT)
            self.stint.step(self.car, STRAIGHT, DRIVER, 1)
        self.assertGreater(self.r.spots[1], 0.1)
        self.assertEqual(self.r.spots[0], 0)

    def test_vibration_depends_on_contact_phase_and_speed(self):
        self.r.spots[1] = 0.8

        def loads(phase, speed):
            car = Car(0, 0, 0)
            self.stint.apply(car)
            car.wheel_spin, car.vx = phase, speed
            car.step(DT, 0, 0.6, 0, STRAIGHT)
            return car.wheels

        low = loads(0, 30)
        high = loads(pi, 30)
        self.assertGreater(low[1].load, 0)
        self.assertLess(low[1].load, high[1].load)
        self.assertGreater(abs(low[1].longitudinal), abs(high[1].longitudinal))
        self.assertEqual(low[0].load, high[0].load)
        self.assertEqual(loads(0, 0), loads(pi, 0))

    def test_fatigue_accumulates_from_the_worst_strip_only_until_replaced(self):
        self.stint.tread.wear[1] = 1
        self.r.blister[8] = 0.7
        self.r.spots[3] = 0.8
        self.roll(3, Wheel(speed=35, bump=0.035))
        self.assertGreater(self.r.risk[0], 0)
        self.assertEqual(self.r.risk[1], 0)
        self.assertGreater(self.r.risk[2], 0)
        self.assertGreater(self.r.risk[3], 0)
        self.stint.service(None, 20, 1)
        self.assertIs(self.stint.rubber, self.r)
        self.stint.service(1, 10, 1)
        self.stint.apply(self.car)
        self.assertEqual(self.stint.rubber, Rubber())
        self.assertEqual(self.car.spots, (0, 0, 0, 0))

    def test_defects_reduce_local_grip_ai_speed_and_remaining_life(self):
        reference = Stint(1, 8)
        self.r.grain[0:3] = [0.8] * 3
        self.r.blister[3] = 0.9
        self.r.spots[2] = 0.8
        self.assertLess(self.stint.pace_factor, reference.pace_factor)
        grip = reference._grips()[0]
        for value in self.stint._grips()[:3]:
            self.assertLess(value, grip)
        self.assertEqual(self.stint._grips()[3], grip)
        self.roll(1, Wheel(speed=35))
        for _ in range(120):
            reference.step(self.car, STRAIGHT, DRIVER, 1)
        self.assertLess(self.stint.life, reference.life)
        self.assertGreater(self.stint.wear, reference.wear)

    def test_roundtrip_is_strict_and_includes_partial_lock_time(self):
        self.roll(0.2, Wheel(speed=35, brake=1, longitudinal=-1.5))
        row = self.r.to_dict()
        copy = Rubber.from_dict(row)
        self.assertEqual(copy, self.r)
        self.assertGreater(copy.lock[0], 0)
        row["lock"][0] = 1.0
        self.assertEqual(copy, self.r)
        for value in (
            [],
            [0] * 3,
            [True] * 4,
            [float("nan")] * 4,
            [-1] * 4,
            [1.01] * 4,
        ):
            with self.assertRaises(ValueError):
                Rubber.from_dict({**row, "risk": value})
        with self.assertRaises(ValueError):
            Rubber.from_dict({**row, "unknown": 0})
