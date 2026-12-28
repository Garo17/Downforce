"""Gear and differential effects through the on-track 120 Hz solver."""

import unittest
from dataclasses import replace
from itertools import pairwise
from typing import ClassVar

from downforce.boost import RACE
from downforce.engine_specs import V12
from downforce.gear_setup import GearSetup, factory
from downforce.neural import DT
from downforce.stint import Stint
from downforce.vehicle import Car
from tests.test_geometry_wear import DRIVER, STRAIGHT
from tests.test_vehicle import FlatTrack


class NativeCar(Car):
    """A chassis with its own historical transmission."""

    REDLINE_SPEED: ClassVar[dict[int, float]] = {**Car.REDLINE_SPEED, 6: 90.0, 7: 100.0}
    SHIFT_TIME = 0.080


def rolling(setup, gear=2, speed=21):
    car = Car(20, 20, 0)
    car.fit_gears(setup)
    car.gear, car.vx = gear, speed
    return car


def corner(setup, gas, turn=1):
    """Enter the same loaded bend with the same initial roll and yaw."""
    car = rolling(setup)
    car._lat_g, car.yaw_rate, car.vy = turn * 1.1, turn * 0.55, turn * 0.3
    car.step(DT, gas, 0, turn * 0.6, STRAIGHT)
    return car


class GearPhysics(unittest.TestCase):
    def test_per_car_forward_ratios_restore_native_transmission(self):
        for car in (Car(0, 0, 0), NativeCar(0, 0, 0)):
            original, shift = car.REDLINE_SPEED.copy(), car.SHIFT_TIME
            car.fit_gears(replace(factory(6), paddles=True))
            car.gear = 5
            car.shift(1)
            self.assertEqual(car.gear, 6)
            self.assertNotIn(6, Car.REDLINE_SPEED)
            car.fit_gears(factory(4))
            car.shift(1)
            self.assertEqual(car.gear, 4)
            self.assertEqual(car.REDLINE_SPEED[-1], original[-1])
            self.assertEqual(car.REDLINE_SPEED[0], 0)
            car.fit_gears(None)
            self.assertEqual(car.REDLINE_SPEED, original)
            self.assertEqual(car.SHIFT_TIME, shift)
            with self.assertRaises(ValueError):
                car.fit_gears(factory().to_dict())

    def test_standard_setup_matches_original_under_load_and_on_lift(self):
        a, b = rolling(None), rolling(factory())
        for gas, steer in ((0.8, 1), (0, -1), (0.6, 1)):
            for _ in range(40):
                a.step(DT, gas, 0, steer, STRAIGHT)
                b.step(DT, gas, 0, steer, STRAIGHT)
                self.assertEqual(a.wheels, b.wheels)
                self.assertEqual((a.speed, a.rpm, a.yaw_rate), (b.speed, b.rpm, b.yaw_rate))
                self.assertEqual(b.diff_scrub, 0)

    def test_one_shorter_ratio_increases_thrust_only_in_that_gear(self):
        a = rolling(factory(), 4, 40)
        b = rolling(GearSetup(ratios=(379, 268, 204, 183, 134)), 4, 40)
        for gear in (1, 2, 3, 5):
            self.assertEqual(a.REDLINE_SPEED[gear], b.REDLINE_SPEED[gear])
        for car in (a, b):
            # Stay below the rear tyres' traction ceiling in both cars.
            car.step(DT, 0.65, 0, 0, STRAIGHT)
        self.assertGreater(b.speed, a.speed)
        self.assertGreater(b.rpm, a.rpm)

    def test_shorter_final_loads_turbo_earlier_and_limits_top_speed(self):
        tall, short = (rolling(GearSetup(final=f), 4, 37) for f in (300, 410))
        for car in (tall, short):
            car.fit_engine(replace(V12, turbo=RACE))
            for _ in range(240):
                car._drive(DT, car.speed, 1)
        self.assertGreater(short.rpm, tall.rpm)
        self.assertGreater(short.turbo.boost, tall.turbo.boost)

        track = FlatTrack()
        tall, short = (rolling(GearSetup(final=f), 5, 60) for f in (400, 450))
        for car in (tall, short):
            for _ in range(480):
                car.step(DT, 1, 0, 0, track)
            self.assertAlmostEqual(car.speed, car.REDLINE_SPEED[5], delta=0.8)
            self.assertEqual(car.gear_wear, 0)
        self.assertLess(short.speed, tall.speed)

    def test_paddles_shorten_the_actual_torque_cut(self):
        manual, paddles = (rolling(GearSetup(paddles=p)) for p in (False, True))
        for car in (manual, paddles):
            car.shift(1)
            for _ in range(8):
                car.step(DT, 1, 0, 0, STRAIGHT)
        self.assertGreater(manual._shift_time, 0)
        self.assertEqual(paddles._shift_time, 0)
        self.assertGreater(paddles.speed, manual.speed)

    def test_harsh_engagement_and_sustained_overrev_cost_torque(self):
        for setup in (None, GearSetup(final=375)):
            car = rolling(setup)
            top = car.REDLINE_SPEED[1]
            car.vx = 1.11 * top
            car.shift(-1)
            self.assertEqual(car.gear, 2)
            car.vx = 0.9 * top
            car.shift(-1)
            self.assertEqual(car.gear_wear, 0)
            car.shift(1)
            car.vx = 1.08 * top
            car.shift(-1)
            shock = car.gear_wear
            self.assertGreater(shock, 0)
            for _ in range(120):
                car._drive(DT, car.speed, 0)
            self.assertGreater(car.gear_wear, shock)
            car.gear_wear = 0.9999
            car._drive(DT, car.speed, 0)
            car.fit_gears(setup)
            self.assertEqual(car.gear_wear, 1)
            worn = car._drive(DT, top * 0.75, 1)
            car.gear_wear = 0
            self.assertLess(worn, car._drive(DT, top * 0.75, 1))

    def test_disabled_failures_and_historical_transmission_do_not_wear(self):
        car = rolling(factory())
        car.gear_failures = False
        for c in (car, NativeCar(0, 0, 0)):
            c.gear, c.vx = 2, 1.08 * c.REDLINE_SPEED[1]
            c.shift(-1)
            for _ in range(120):
                c._drive(DT, c.speed, 0)
            self.assertEqual(c.gear_wear, 0)


class DifferentialPhysics(unittest.TestCase):
    def test_power_lock_redirects_inside_spin_to_the_loaded_wheel(self):
        for turn, inside in ((1, 3), (-1, 2)):
            cars = [corner(GearSetup(power=p), 0.55, turn) for p in (0, 25, 30, 35, 65)]
            for loose, tight in pairwise(cars):
                self.assertGreater(loose.wheels[inside].longitudinal, 1)
                self.assertGreater(loose.wheels[inside].longitudinal, tight.wheels[inside].longitudinal)
                self.assertGreater(loose._spin, tight._spin)
                self.assertLess(loose.speed, tight.speed)

    def test_coast_stabilises_lift_and_preload_acts_on_both_ramps(self):
        for turn in (-1, 1):
            free = corner(GearSetup(coast=0), 0, turn)
            tight = corner(GearSetup(coast=100), 0, turn)
            self.assertGreater(abs(free.yaw_rate), abs(tight.yaw_rate))
        self.assertEqual(corner(GearSetup(power=100), 0).wheels, corner(None, 0).wheels)
        self.assertEqual(corner(GearSetup(coast=100), 0.55).wheels, corner(None, 0.55).wheels)
        for gas in (0, 0.2):
            free = corner(GearSetup(preload=0), gas)
            tight = corner(GearSetup(preload=200), gas)
            self.assertGreater(free.yaw_rate, tight.yaw_rate)

    def test_excess_lock_scrubs_rear_tread_only_in_turns(self):
        def tread(car):
            # Hold the exit telemetry fixed to isolate work at the axle.
            stint = Stint(1, 10)
            for _ in range(120):
                stint.step(car, STRAIGHT, DRIVER, 1)
            return stint.tread

        tight = GearSetup(coast=100, preload=200)
        reference, locked = tread(corner(factory(), 0)), tread(corner(tight, 0))
        for a, b in ((reference.temps, locked.temps), (reference.wear, locked.wear)):
            self.assertEqual(a[:6], b[:6])
            self.assertGreater(sum(b[6:]), sum(a[6:]))
        self.assertEqual(tread(corner(tight, 0, 0)), tread(corner(factory(), 0, 0)))
