"""Oil system rig, damage isolation, engine response and pressure history."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace

from downforce.lubrication import (
    MAX_PRESSURE,
    PROTECT,
    RESET,
    Lubrication,
    OilSetup,
    check_pair,
    read_setup,
    setup_at,
    setup_entry,
)
from downforce.neural import DT, Driver
from downforce.stint import Stint
from tools.benchmark_lubrication import ENDURANCE, LIGHT, rig, run


class OilSetupTests(unittest.TestCase):
    def test_validation_and_team_only_selection(self):
        stock = OilSetup()
        self.assertEqual(stock, OilSetup(1, 10, 1, 1))
        with self.assertRaises(FrozenInstanceError):
            stock.grade = 0
        for key, bad in (
            ("capacity", (7, 13, 9.5, None)),
            ("pump", (-1, 3, 0.0, "1")),
            ("grade", (-1, 3, False, None)),
            ("scavenge", (3, -1, True, 0.0)),
        ):
            for value in bad:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    replace(stock, **{key: value})
        pair = LIGHT, ENDURANCE
        self.assertEqual(read_setup(json.loads(json.dumps(setup_entry(pair)))), pair)
        self.assertEqual([setup_at(pair, i) for i in (-1, 0, 1, 2)], [stock, *pair, stock])
        self.assertIsNone(setup_entry(None))
        for bad in ([*pair], (LIGHT,), (LIGHT, None)):
            with self.assertRaises(ValueError):
                check_pair(bad)
        for bad in (None, [stock.to_dict()], [stock.to_dict(), {}]):
            with self.assertRaises(ValueError):
                read_setup(bad)

    def test_lighter_fill_saves_mass_and_pump_consumes_power(self):
        cars = [rig(LIGHT), rig(), rig(ENDURANCE)]
        stint = Stint(1, 6)
        for car in cars:
            stint.apply(car)
            stint.apply(car)
        small, stock, large = cars
        self.assertAlmostEqual(large.MASS - small.MASS, 4 * 0.85)
        self.assertGreater(large.YAW_INERTIA, stock.YAW_INERTIA)
        self.assertEqual(stock.lube.extra_mass, 0)
        self.assertEqual(stock.lube.power, 1)
        small, large = (rig(OilSetup(pump=p)) for p in (0, 2))
        self.assertLess(run(small, 1).pressure, run(large, 1).pressure)
        self.assertLess(small.lube.heat, large.lube.heat)
        self.assertGreater(small._drive(DT, 20, 1), large._drive(DT, 20, 1))
        retained = stock.MASS
        stock.lube.litres -= 1.0
        stint.apply(stock)
        self.assertAlmostEqual(stock.MASS, retained - 0.85)

    def test_exact_serialisation_and_invalid_readings(self):
        source = rig(LIGHT, lateral=1.8, year=1971)
        source.lube.save = True
        raw = json.loads(json.dumps(run(source, 3).to_dict(), allow_nan=False))
        self.assertGreater(raw["starvation"], 0)
        clone = rig(lateral=1.8)
        clone.lube = Lubrication.from_dict(raw)
        self.assertEqual(run(source, 2).to_dict(), run(clone, 2).to_dict())
        for key, value in (
            ("grade", 1), ("setup", None), ("year", True), ("year", 2000),
            ("pump_wear", -0.1), ("leak", 1.1), ("pressure", MAX_PRESSURE + 0.1),
            ("required", float("nan")), ("surge", False), ("litres", 9),
            ("bearing_wear", float("inf")), ("save", 1), ("failure", "Missing"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Lubrication.from_dict({**raw, key: value})


class LubricationTests(unittest.TestCase):
    def test_pressure_follows_shaft_speed_grade_and_temperature(self):
        idle = run(rig(rpm=1800), 2, throttle=0.0)
        hot = run(rig(temp=130), 2)
        warm = run(rig(), 2)
        self.assertLess(idle.pressure, warm.pressure)
        self.assertLess(idle.required, warm.required)
        self.assertLess(hot.pressure, warm.pressure)
        self.assertLess(run(rig(OilSetup(grade=0), temp=130), 2).pressure, hot.pressure)
        self.assertGreater(run(rig(OilSetup(grade=2), temp=130), 2).pressure, hot.pressure)
        self.assertLessEqual(run(rig(rpm=11800, temp=15), 10).pressure, MAX_PRESSURE)
        self.assertGreater(run(rig(temp=130, year=1999), 2).pressure, hot.pressure)

    def test_cold_lubricant_can_damage_bearings_despite_relief_pressure(self):
        hard = run(rig(temp=30, rpm=9900), 4)
        gentle = run(rig(temp=30, rpm=4500), 4)
        self.assertGreater(hard.pressure, MAX_PRESSURE - 0.01)
        self.assertGreater(hard.bearing_wear, 0.02)
        self.assertLess(gentle.bearing_wear, 0.001)
        self.assertGreater(hard.pump_wear, gentle.pump_wear)

    def test_sustained_g_and_braking_uncover_pickup_in_either_direction(self):
        for lat, lon in ((1.8, 0.0), (-1.8, 0.0), (0.0, -1.75)):
            with self.subTest(lateral=lat, longitudinal=lon):
                car = rig(LIGHT, lateral=lat, longitudinal=lon)
                self.assertFalse(run(car, 0.1).warning)
                oil = run(car, 3.9)
                self.assertTrue(oil.warning and oil.protected)
                self.assertGreaterEqual(oil.starvation, PROTECT)
                self.assertLess(oil.pressure, oil.required)
                self.assertLess(oil.power, 0.75)
                self.assertGreater(oil.bearing_wear, 0)
                car._lat_g = car._long_g = 0
                run(car, 1)
                self.assertGreater(oil.pressure, oil.required)
                self.assertTrue(oil.protected)
                run(car, 5)
                self.assertLessEqual(oil.starvation, RESET)
                self.assertFalse(oil.protected or oil.warning)

    def test_larger_reservoir_return_stage_and_later_year_prevent_surge(self):
        def loaded(setup, year=1967):
            return run(rig(setup, year=year, lateral=1.8), 4)

        light = loaded(LIGHT)
        for oil in (
            loaded(replace(LIGHT, capacity=12)),
            loaded(replace(LIGHT, scavenge=2)),
            loaded(LIGHT, 1999),
        ):
            self.assertLess(oil.surge, light.surge)
            self.assertGreater(oil.pressure, light.pressure)
            self.assertFalse(oil.protected)

    def test_oil_loss_distinguishes_wear_consumption_and_external_leaks(self):
        normal = run(rig(), 60)
        hard = run(rig(temp=132), 60, pace=2)
        leak = rig()
        leak.lube.leak = 0.75
        oil = run(leak, 60)
        self.assertLess(normal.litres, 10)
        self.assertLess(hard.litres, normal.litres)
        self.assertLess(oil.litres, hard.litres - 2)
        self.assertTrue(oil.warning)
        oil.bearing_wear, oil.pump_wear = 0.40, 0.66
        oil.service(("Oil",))
        self.assertEqual((oil.litres, oil.leak, oil.pump_wear), (10, 0, 0.66))
        self.assertTrue(oil.warning)
        oil.service(("Pump",))
        self.assertFalse(oil.warning)
        self.assertEqual((oil.pump_wear, oil.bearing_wear), (0, 0.40))
        oil.service(("Engine",))
        self.assertEqual(oil.bearing_wear, 0)

    def test_stall_and_pit_stop_do_not_continue_a_high_g_corner(self):
        car = rig(LIGHT, lateral=2.1, rpm=9700)
        oil = run(car, 0.5)
        before = oil.bearing_wear, oil.pump_wear, oil.litres
        car.rpm = 0
        run(car, 10)
        self.assertEqual(before, (oil.bearing_wear, oil.pump_wear, oil.litres))
        self.assertEqual(oil.required, 0)
        self.assertLess(oil.pressure, 0.01)
        self.assertFalse(oil.warning)
        car.rpm = 9700
        run(car, 5, in_pit=True)
        self.assertLess(oil.surge, 0.001)
        self.assertLess(oil.required, 1.2)
        self.assertFalse(oil.protected)

    def test_starvation_and_pump_failures_are_distinct_and_terminal(self):
        for cause in ("Oil pump failure", "Engine seizure"):
            car = rig()
            if cause == "Oil pump failure":
                car.lube.pump_wear = 0.999999
            else:
                car.lube.litres = 0.3
            oil = run(car, 20)
            self.assertEqual(oil.failure, cause)
            self.assertEqual(oil.power, 0)
            self.assertEqual(oil.to_dict(), run(car, 2).to_dict())
            oil.service(("Engine", "Pump", "Oil"))
            self.assertEqual(oil.failure, cause)

    def test_failures_off_still_monitors_pressure_without_accumulating_damage(self):
        car = rig(LIGHT, lateral=2.4)
        oil = run(car, 30, failures=False)
        self.assertTrue(oil.protected)
        self.assertFalse(oil.failure or oil.pump_wear or oil.bearing_wear)

    def test_short_shifts_also_lower_the_return_threshold_and_free_rev_limit(self):
        for save, protected, ceiling in ((True, False, 0.85), (True, True, 0.75)):
            car = rig()
            car.lube.save, car.lube.protected = save, protected
            car.vx = car.REDLINE_SPEED[1] * ceiling * 0.95
            Driver.shift_for_speed(car, car.speed)
            self.assertEqual(car.gear, 2)
            car._shift_time = 0
            car.vx = car.REDLINE_SPEED[1] * ceiling * 0.80
            Driver.shift_for_speed(car, car.speed)
            self.assertEqual(car.gear, 2)
            car.gear = 0
            for _ in range(120):
                car._drive(DT, 0, 1)
            self.assertEqual(car.rpm, ceiling * car.REDLINE_RPM)
            car.gear = 1
            for _ in range(120):
                f = car._drive(DT, car.REDLINE_SPEED[1] * 0.92, 1)
            self.assertEqual(f, 0)
            self.assertGreater(car.rpm, ceiling * car.REDLINE_RPM)
