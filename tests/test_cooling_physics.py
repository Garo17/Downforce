"""Bench checks for the water jacket, oil circuit and chassis feedback."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace

from downforce.boost import RACE, TurboState
from downforce.cooling import (
    Cooling,
    CoolingSetup,
    check_pair,
    read_setup,
    setup_at,
    setup_entry,
)
from downforce.neural import DT
from downforce.vehicle import Car
from tools.benchmark_cooling import coast, rig, run


class SetupTests(unittest.TestCase):
    def test_integer_steps_bounds_and_pair(self):
        standard = CoolingSetup()
        self.assertEqual(standard, CoolingSetup(1, 75, 1))
        with self.assertRaises(FrozenInstanceError):
            standard.radiator = 2
        for field, invalid in (
            ("radiator", (-1, 3, True, 1.0)),
            ("opening", (35, 105, 57, 75.0, "75")),
            ("oil", (-1, 3, False, None)),
        ):
            for value in invalid:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    replace(standard, **{field: value})
        pair = CoolingSetup(0, 40, 0), CoolingSetup(2, 100, 2)
        self.assertEqual(read_setup(json.loads(json.dumps(setup_entry(pair)))), pair)
        self.assertEqual([setup_at(pair, i) for i in range(3)], [*pair, standard])
        self.assertEqual(setup_at(None, 1), standard)
        self.assertIsNone(setup_entry(None))
        for value in (list(pair), (standard,), (None, standard)):
            with self.assertRaises(ValueError):
                check_pair(value)
        for data in (None, [], [standard.to_dict()] * 3, [{}, standard.to_dict()]):
            with self.assertRaises(ValueError):
                read_setup(data)
        with self.assertRaises(ValueError):
            CoolingSetup.from_dict({**standard.to_dict(), "fan": True})

    def test_state_validation_and_exact_continuation_under_load(self):
        a, b = rig(CoolingSetup(0, 65, 1)), rig()
        a.thermal.damage = 0.5
        a.thermal.blockage = 0.2
        a.thermal.coolant = 122
        saved = run(a, 1, wake=0.1).to_dict()
        self.assertGreater(saved["exposure"], 0)
        self.assertTrue(saved["protected"])
        b.thermal = Cooling.from_dict(json.loads(json.dumps(saved)))
        self.assertEqual(run(a, 4).to_dict(), run(b, 4).to_dict())
        for field, bad in (
            ("setup", None), ("level", True), ("oil", float("nan")),
            ("coolant", 301), ("damage", -0.01), ("airflow", 1.1), ("wake", 2),
            ("warning", 1), ("protected", 0), ("blockage", None),
            ("exposure", float("inf")), ("failure", "Random"), ("extra", 0),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                Cooling.from_dict({**saved, field: bad})


class ThermalTests(unittest.TestCase):
    def test_radiator_oil_cooler_and_opening_trade_drag_for_heat_rejection(self):
        standard = run(rig())
        self.assertEqual(standard.drag, 0)
        for field, lo, hi, fluid in (
            ("radiator", 0, 2, "coolant"), ("oil", 0, 2, "oil"),
            ("opening", 60, 90, "coolant"),
        ):
            with self.subTest(field=field):
                small = run(rig(CoolingSetup(**{field: lo})))
                large = run(rig(CoolingSetup(**{field: hi})))
                self.assertGreater(getattr(small, fluid), getattr(standard, fluid))
                self.assertLess(getattr(large, fluid), getattr(standard, fluid))
                self.assertLess(small.drag, standard.drag)
                self.assertGreater(large.drag, standard.drag)
        self.assertGreater(coast(CoolingSetup(0, 40, 0)), coast(CoolingSetup(2, 100, 2)))

    def test_load_mixture_revs_and_boost(self):
        stock = run(rig(), 30)
        turbo = rig()
        turbo.turbo = TurboState(RACE)
        turbo.turbo.step(4, 0.98, 1)
        for hotter in (
            run(rig(), 30, pace=2), run(rig(), 30, mixture=2), run(rig(), 30, throttle=1),
            run(rig(rpm=10000), 30), run(turbo, 30),
        ):
            self.assertGreater(hotter.coolant, stock.coolant)
            self.assertGreater(hotter.oil, stock.oil)
        self.assertLess(run(rig(), 30, pace=0, mixture=0).coolant, stock.coolant)

    def test_air_speed_wake_weather_and_stopped_heat_soak(self):
        dry = run(rig(), 30)
        wake = run(rig(), 30, wake=0.30)
        self.assertAlmostEqual(wake.airflow, dry.airflow * 0.70)
        self.assertGreater(wake.coolant, dry.coolant)
        self.assertGreater(run(rig(), 30, ambient=35).coolant, dry.coolant)
        self.assertLess(run(rig(), 30, rain=1).coolant, dry.coolant)
        self.assertLess(run(rig(speed=70), 30).coolant, dry.coolant)
        stationary = run(rig(speed=45, rpm=1800), 10, throttle=0, in_pit=True)
        self.assertEqual(stationary.airflow, 0)
        self.assertGreater(stationary.coolant, 85)
        self.assertGreater(stationary.oil, 90)

    def test_oil_lags_coolant_on_lift(self):
        car = rig(rpm=4800)
        car.thermal.coolant, car.thermal.oil = 108, 125
        heat = run(car, 10, pace=0, throttle=0)
        self.assertGreater(108 - heat.coolant, 125 - heat.oil)
        self.assertGreater(125 - heat.oil, 0)

    def test_oil_can_trip_protection_with_normal_water_and_both_must_recover(self):
        car = rig(CoolingSetup(2, 85, 0), speed=46, rpm=10300)
        heat = run(car, 180, throttle=0.60)
        self.assertTrue(heat.warning)
        self.assertFalse(heat.protected)
        self.assertLess(heat.coolant, 94)
        run(car, 65, throttle=0.60)
        self.assertTrue(heat.protected)
        self.assertLess(heat.power, 1)
        heat.oil, heat.coolant = 116, 93
        self.assertTrue(run(car, 0.1).protected)
        heat.oil, heat.coolant = 114, 95
        self.assertTrue(run(car, 0.1).protected)
        heat.coolant = 93
        self.assertFalse(run(car, 0.1).protected)
        self.assertFalse(heat.warning)
        self.assertEqual(heat.power, 1)

    def test_protection_cuts_thrust_only_preserving_wear_and_engine_braking(self):
        plain, stock, hot = Car(0, 0, 0), rig(), rig()
        self.assertIsNone(plain.thermal)
        hot.thermal.coolant = 115
        run(hot, 0.1)
        for car in (plain, stock, hot):
            car.gear = 5
            car.drive_factor = 0.75
        for throttle in (0, 1):
            torque = plain._drive(DT, 50, throttle)
            self.assertEqual(stock._drive(DT, 50, throttle), torque)
            actual = hot._drive(DT, 50, throttle)
            self.assertAlmostEqual(actual, torque * hot.thermal.power if throttle else torque)
        self.assertEqual(hot.drive_factor, 0.75)

    def test_damage_leaks_blockage_restricts_and_service_keeps_hardware(self):
        car = rig(CoolingSetup(1, 85, 2))
        stock = run(rig(car.thermal.setup), 30)
        car.thermal.damage = 0.7
        car.thermal.blockage = 0.3
        heat = run(car, 30)
        self.assertLess(heat.level, 1)
        self.assertAlmostEqual(heat.airflow, 0.70 * stock.airflow)
        self.assertGreater(heat.coolant, stock.coolant)
        before = heat.coolant
        heat.service(20)
        self.assertEqual((heat.damage, heat.blockage, heat.level), (0, 0, 1))
        self.assertEqual(heat.setup, stock.setup)
        self.assertLess(heat.coolant, before)
        self.assertEqual(run(car, 5).level, 1)

    def test_critical_heat_has_grace_period_and_retirement_is_terminal(self):
        for name, value, reason in (
            ("blockage", 0.95, "Overheating"), ("oil", 190, "Oil failure"),
            ("level", 0.05, "Coolant loss"),
        ):
            with self.subTest(reason=reason):
                car = rig()
                setattr(car.thermal, name, value)
                self.assertFalse(run(car, 1).failure)
                heat = run(car, 120)
                self.assertEqual(heat.failure, reason)
                self.assertEqual(heat.power, 0)
                state = heat.to_dict()
                self.assertEqual(run(car, 30).to_dict(), state)
                self.assertEqual(Cooling.from_dict(state).failure, reason)
        car = rig()
        car.thermal.coolant = 133
        self.assertGreater(run(car, 1).exposure, 0)
        self.assertEqual(run(car, 30, pace=0).exposure, 0)

    def test_disabling_failures_keeps_temperatures_and_power_protection(self):
        car = rig()
        car.thermal.blockage = 0.95
        heat = run(car, 180, failures=False)
        self.assertFalse(heat.failure)
        self.assertGreater(heat.coolant, 120)
        self.assertTrue(heat.protected)
        self.assertGreater(heat.power, 0)
        self.assertLess(heat.power, 1)
