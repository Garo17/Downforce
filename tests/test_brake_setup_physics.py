"""Brake setup validation, per-wheel work, driver response and pit continuity."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace

from downforce.brake_setup import (
    BrakeSetup,
    check_pair,
    read_setup,
    setup_at,
    setup_entry,
)
from downforce.brakes import Brakes, fit_brakes
from downforce.neural import DT
from downforce.pack import Pack
from downforce.rubber import Rubber
from downforce.tread import Tread
from tools.benchmark_brake_setup import coast, rig, stop
from tools.benchmark_brakes import Straight


class SetupTests(unittest.TestCase):
    def test_strict_bounds_steps_and_immutable_values(self):
        setup = BrakeSetup()
        self.assertEqual(setup, BrakeSetup(60, 100, 3, 3))
        with self.assertRaises(FrozenInstanceError):
            setup.bias = 63
        for key, bad in (
            ("bias", (47, 73, 60.0)),
            ("pressure", (65, 125, 99, 102, "100")),
            ("front", (True, 0, 6)),
            ("rear", (False, 0, 6, None)),
        ):
            for value in bad:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    replace(setup, **{key: value})

    def test_setup_pair_and_json_shape(self):
        a, b = BrakeSetup(48, 70, 1, 5), BrakeSetup(72, 120, 5, 1)
        pair = a, b
        check_pair(None)
        self.assertEqual(setup_at(None, 0), BrakeSetup())
        self.assertEqual(setup_at(pair, 5), BrakeSetup())
        for entry in (pair, (BrakeSetup(), BrakeSetup())):
            self.assertEqual(
                read_setup(json.loads(json.dumps(setup_entry(entry)))), entry
            )
        for invalid in ((a,), (None, b), [a, b], (a, b, a), (a, b.to_dict())):
            with self.assertRaises(ValueError):
                check_pair(invalid)
        raw = a.to_dict()
        for invalid in (
            None,
            [],
            [raw],
            (raw, raw),
            [raw, None],
            [raw, {}],
            [raw, dict(raw, front=True)],
            [raw, dict(raw, heat=0)],
        ):
            with self.assertRaises(ValueError):
                read_setup(invalid)

    def test_legacy_run_and_invalid_team_fit_is_atomic(self):
        run = SimpleNamespace(
            cars=[SimpleNamespace() for _ in range(6)],
            era=None,
            climate=SimpleNamespace(ambient=19),
            designs=[SimpleNamespace(reliability=0)] * 3,
        )
        fit_brakes(run)
        old = [c.brakes for c in run.cars]
        self.assertTrue(all(b.setup == BrakeSetup() for b in old))
        run.brake_setup = BrakeSetup(62), None
        with self.assertRaises(ValueError):
            fit_brakes(run)
        self.assertEqual([c.brakes for c in run.cars], old)
        run.brake_setup = BrakeSetup(62), BrakeSetup(57)
        fit_brakes(run)
        self.assertEqual(
            tuple(c.brakes.setup for c in run.cars),
            run.brake_setup + (BrakeSetup(),) * 4,
        )

    def test_thermal_reload_and_cold_replacement_keep_the_settings(self):
        setup = BrakeSetup(54, 105, 2, 4)
        brakes = Brakes("Carbon", setup=setup)
        brakes.temperature[0], brakes.rim[0], brakes.pad_wear[0] = 1050, 125, 0.77
        brakes.refresh()
        data = brakes.to_dict()
        self.assertNotIn("setup", data)
        other = Brakes.from_dict(data, "Carbon", setup)
        for assembly in (brakes, other):
            assembly.step(DT, (5000,) * 4, speed=60)
        self.assertEqual(brakes.to_dict(), other.to_dict())
        self.assertEqual(brakes.margin, other.margin)
        other.replace(23)
        self.assertEqual(other.setup, setup)
        self.assertEqual(other.rim, brakes.rim)
        self.assertEqual(other.temperature, [23.0] * 4)
        self.assertEqual(other.damage, 0)
        with self.assertRaises(ValueError):
            Brakes.from_dict(data, "Carbon", setup.to_dict())


class BrakePhysicsTests(unittest.TestCase):
    def test_work_before_lockup_follows_bias_and_total_is_conserved(self):
        rear, _ = stop(BrakeSetup(48), 0.45)
        front, _ = stop(BrakeSetup(72), 0.45)
        self.assertAlmostEqual(front.x, rear.x)
        for attr in ("temperature", "disc_wear", "pad_wear"):
            f, r = getattr(front.brakes, attr), getattr(rear.brakes, attr)
            self.assertGreater(f[0], r[0])
            self.assertLess(f[2], r[2])
        for car in (front, rear):
            b = car.brakes
            self.assertAlmostEqual(
                sum(b.pad_wear[:2]) / sum(b.pad_wear), b.setup.bias / 100
            )
        self.assertAlmostEqual(sum(front.brakes.disc_wear), sum(rear.brakes.disc_wear))

    def test_pressure_affects_stopping_lockup_and_static_hold(self):
        low, low_lock = stop(BrakeSetup(pressure=70), 0.75)
        high, high_lock = stop(BrakeSetup(pressure=120), 0.75)
        self.assertGreater(low.x, high.x)
        self.assertEqual(sum(low_lock), 0)
        self.assertGreater(min(high_lock), 1.0)
        for speed in (0.11, -0.11):
            car = rig(BrakeSetup(pressure=120), speed)
            car.step(DT, 0, 1, 0, Straight())
            self.assertEqual(car.speed, 0)

    def test_extreme_bias_flat_spots_the_overloaded_axle(self):
        for bias, axle in ((72, 0), (48, 2)):
            car = rig(BrakeSetup(bias))
            tread, rubber = Tread.uniform(90, 0), Rubber()
            for _ in range(120):
                car.step(DT, 0, 0.80, 0, Straight())
                rubber.advance(tread, car._contacts, car.speed * DT / 1000, False, 1)
            self.assertGreater(rubber.spots[axle], 0)
            self.assertEqual(rubber.spots[2 - axle], 0)

    def test_cooling_is_local_drag_is_shared_and_stationary_cooling_is_unchanged(self):
        small, large = coast(1, 1), coast(5, 5)
        self.assertGreater(small.speed, large.speed)
        front, rear = coast(5, 1), coast(1, 5)
        self.assertEqual(front.speed, rear.speed)
        self.assertLess(front.brakes.temperature[0], rear.brakes.temperature[0])
        self.assertGreater(front.brakes.temperature[2], rear.brakes.temperature[2])
        self.assertLess(front.brakes.rim[0], rear.brakes.rim[0])
        for car in (front, rear):
            b = Brakes(setup=car.brakes.setup)
            b.temperature[:] = [500] * 4
            b.step(DT, water=0.7)
            self.assertEqual(b.temperature[0], b.temperature[2])

    def test_low_pressure_makes_a_driver_anticipate_a_braking_zone(self):
        road = SimpleNamespace(
            nearest=lambda car, previous=None: 0,
            points=[(i, 0) for i in range(60)],
            tangent=[(1, 0)] * 60,
            limits=[40] * 10 + [32] * 50,
            n=60,
            track=SimpleNamespace(surface_at=lambda x, y, h: 1),
        )
        stock, low = rig(BrakeSetup()), rig(BrakeSetup(pressure=70))
        a, b = Pack(road, [stock, low], [1, 1]).drivers
        self.assertEqual(stock.brakes.margin, 0)
        self.assertGreater(low.brakes.margin, stock.brakes.margin)
        self.assertLess(b.observe(low, None)[2], a.observe(stock, None)[2])
