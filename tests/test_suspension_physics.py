"""Physical and serialization invariants of the adjustable GP1 chassis."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace
from math import isfinite

from downforce.aerodynamics import Wing
from downforce.ground_effect import Floor, FloorGrid, fit_floors
from downforce.neural import DT
from downforce.suspension import (
    LIMITS,
    Axle,
    Suspension,
    SuspensionState,
    check_pair,
    factory,
    fit_suspensions,
)
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack

LEVEL = (0.0,) * 4


def configured(axle="front", **changes):
    base = factory()
    return replace(base, **{axle: replace(getattr(base, axle), **changes)})


def steady(setup, longitudinal=0.0, lateral=0.0):
    platform = SuspensionState(setup)
    for _ in range(240):
        loads = platform.step(DT, 600, longitudinal, lateral, 40, LEVEL)
    return platform, loads


class SuspensionEntryTests(unittest.TestCase):
    def test_settings_are_immutable_and_on_the_adjustment_grid(self):
        self.assertEqual(
            Suspension.from_dict(json.loads(json.dumps(factory().to_dict()))), factory()
        )
        with self.assertRaises(FrozenInstanceError):
            factory().front.height = 80
        for field, (low, high, step) in LIMITS.items():
            for value in (low, high):
                configured(**{field: value})
            for value in (True, float(low), low - step, high + step, low + 1):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    configured(**{field: value})
        obj = factory().to_dict()
        for value in (None, (), {}, {**obj, "extra": 1}, {**obj, "rear": {"spring": 10}}):
            with self.assertRaises(ValueError):
                Suspension.from_dict(value)

    def test_fit_is_atomic_and_tracks_static_floor_rules(self):
        for year in range(1977, 1983):
            for ride in range(3):
                floor = Floor(year, True, ride)
                setup = factory(floor)
                self.assertEqual(setup.front.height, floor.height_mm)
                self.assertEqual(setup.rear.height, floor.height_mm)
                setup.check(floor)
        cars = [Car(20, 20, 0) for _ in range(6)]
        entry = FloorGrid(1981, False)
        fit_floors(cars, entry)
        valid = factory(cars[0].floor)
        for pair in ((None, None), (valid,), [None, valid], (valid, factory()), (3, None)):
            with self.assertRaises(ValueError):
                fit_suspensions(cars, pair)
            self.assertTrue(all(c.suspension is None for c in cars))
        with self.assertRaises(ValueError):
            check_pair((valid, factory()), entry)
        fit_suspensions(cars, (None, valid))
        self.assertEqual(cars[1].suspension.setup, valid)
        self.assertTrue(all(c.suspension is None for c in cars[:1] + cars[2:]))
        fit_suspensions(cars)
        self.assertTrue(all(c.suspension is None for c in cars))

    def test_exact_mid_bump_continuation_and_invalid_state_rejection(self):
        state = SuspensionState(factory())
        state.step(DT, 600, -0.5, 0.7, 50, (0.03, 0, 0, 0))
        saved = json.loads(json.dumps(state.to_dict()))
        twin = SuspensionState(factory())
        twin.restore(saved)
        for _ in range(24):
            args = DT, 600, 0.4, -0.3, 49, LEVEL
            self.assertEqual(twin.step(*args), state.step(*args))
            self.assertEqual(twin.to_dict(), state.to_dict())
        for bad in (
            {},
            None,
            dict(saved, motion=[0] * 5),
            dict(saved, bumps=[0, 0, True, 0]),
            dict(saved, motion=[float("nan")] * 6),
            dict(saved, settle=0.05),
            dict(saved, bumps=[0, 0, 0.2, 0]),
            dict(saved, motion=[1000] * 6),
        ):
            with self.assertRaises(ValueError):
                twin.restore(bad)
            self.assertEqual(twin.to_dict(), state.to_dict())


class ChassisTests(unittest.TestCase):
    def test_braking_and_acceleration_use_the_corresponding_springs(self):
        for end, direction in (("front", -1), ("rear", 1)):
            soft, soft_load = steady(configured(end, spring=40), direction)
            hard, hard_load = steady(configured(end, spring=120), direction)
            index = 0 if end == "front" else 2
            self.assertAlmostEqual(soft.travel_mm[index], hard.travel_mm[index] * 3, places=3)
            self.assertAlmostEqual(sum(soft_load), 600 * 9.81, places=3)
            self.assertAlmostEqual(sum(hard_load), 600 * 9.81, places=3)
            self.assertGreater(direction * soft.pitch, direction * hard.pitch)

    def test_roll_stiffness_shifts_transfer_to_the_stiffer_end(self):
        for end in ("front", "rear"):
            soft, a = steady(configured(end, bar=0), lateral=1.0)
            hard, b = steady(configured(end, bar=100), lateral=1.0)
            index = 0 if end == "front" else 2
            self.assertGreater(soft.roll, hard.roll)
            self.assertGreater(b[index], a[index])
            self.assertAlmostEqual(a[0] + a[2], b[0] + b[2], places=3)
            self.assertAlmostEqual(a[1] + a[3], b[1] + b[3], places=3)

    def test_independent_compression_and_rebound(self):
        def pulse(setup):
            platform = SuspensionState(setup)
            impact = platform.step(DT, 600, 0, 0, 30, (0.008, 0, 0, 0))
            for _ in range(12):
                platform.step(DT, 600, 0, 0, 30, LEVEL)
            return impact[0], platform.travel_mm[0]

        self.assertGreater(pulse(configured(bump=5000))[0], pulse(configured(bump=500))[0])
        low, high = pulse(configured(rebound=500)), pulse(configured(rebound=7000))
        self.assertGreater(abs(high[1] - low[1]), 0.1)

    def test_state_and_contact_loads_stay_bounded_on_ripple_strips(self):
        for axle in (Axle(20, 500, 500, 0, 12), Axle(160, 5000, 7000, 100, 100)):
            rig = SuspensionState(Suspension(axle, axle))
            for i in range(360):
                bumps = (0.05, 0, 0, -0.05) if i % 2 else LEVEL
                loads = rig.step(DT, 560, -0.9, 1.6, 60, bumps, Wing(3, 3, 3), 5000)
                self.assertTrue(all(isfinite(value) and 0 <= value <= 7000 for value in loads))
                self.assertTrue(all(isfinite(value) for value in rig.travel_mm))
            for _ in range(720):
                rig.step(DT, 560, 0, 0, 0, LEVEL)
            self.assertLess(max(map(abs, rig.travel_mm)), 0.02)

    def test_height_override_drives_tunnel_load_and_live_scraping(self):
        floor = Floor(1982, True, 2)
        car = Car(150.0, 150.0, 0)
        car.fit_floor(floor)
        setup = factory(Floor(1982, True, 0))
        car.fit_suspension(setup)
        self.assertEqual(car.floor_reading.gap_mm, 18)
        self.assertGreater(setup.floor_reading(floor, 35).load, floor.sample(35).load)
        track = FlatTrack()
        track.bump_at = lambda x, y: 0.035 if x > 151 and y < 150 else 0.0
        car.vx = 30
        car.step(DT, 0.1, 0, 0, track)
        self.assertTrue(car.suspension.bottomed)
        self.assertEqual(car.suspension.bumps_mm, (35, 0, 0, 0))
        self.assertGreater(car.wheels[0].load, car.wheels[1].load)
        car.fit_suspension(None)
        self.assertIsNone(car.suspension)

    def test_wheel_loads_change_the_actual_trajectory(self):
        track = FlatTrack()

        def turn(setup):
            car = Car(100, 100, 0)
            car.fit_suspension(setup)
            car.vx, car.gear = 35, 2
            for _ in range(70):
                car.step(DT, 0.25, 0.2, 0.7, track)
            return car

        hard_front = turn(configured("front", bar=100))
        hard_rear = turn(configured("rear", bar=100))
        self.assertGreater(hard_front.wheels[0].load, hard_rear.wheels[0].load)
        self.assertGreater(abs(hard_front.y - hard_rear.y), 0.001)
        self.assertNotEqual(hard_front.heading, hard_rear.heading)
        self.assertGreater(hard_front.roll, 0)
