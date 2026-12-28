"""Dynamometer acceptance, fresh test hardware and the race torque curve."""

import json
import math
import unittest
from dataclasses import FrozenInstanceError

from downforce.boost import torque_factor
from downforce.engine_pool import POWER, WEAR
from downforce.engine_specs import SPECS, V12
from downforce.engine_tuning import Tune, dyno
from downforce.gear_setup import torque_curve
from downforce.internals import EngineInternals
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class TuningTests(unittest.TestCase):
    def test_default_is_neutral_and_serialization_is_strict(self):
        stock = Tune()
        self.assertEqual((stock.fuel, stock.heat, stock.wear), (1, 1, 1))
        self.assertTrue(all(stock.torque(rev) == 1 for rev in (0, 0.6, 1, 1.3)))
        tune = Tune(-2, 1, 2)
        self.assertEqual(Tune.from_dict(json.loads(json.dumps(tune.to_dict()))), tune)
        with self.assertRaises(FrozenInstanceError):
            tune.cam = 1
        for bad in (3, -3, True, 0.0, "1", None):
            for name in tune.to_dict():
                with self.assertRaises(ValueError):
                    Tune.from_dict({**tune.to_dict(), name: bad})
        for bad in (None, [], {}, {**tune.to_dict(), "gain": 1}):
            with self.assertRaises(ValueError):
                Tune.from_dict(bad)

    def test_cam_moves_peak_torque_and_friction_trades_service_life_for_fuel(self):
        early = dyno(V12, 440, Tune(cam=-2))
        late = dyno(V12, 440, Tune(cam=2))
        self.assertGreater(early.points[9].nm, late.points[9].nm)
        self.assertLess(early.torque.rpm, late.torque.rpm)
        self.assertLess(early.peak.hp, late.peak.hp)
        strong = dyno(V12, 440, Tune(friction=-2))
        light = dyno(V12, 440, Tune(friction=2))
        self.assertLess(strong.wear, light.wear)
        self.assertGreater(strong.peak.fuel, light.peak.fuel)
        self.assertLess(strong.peak.hp, light.peak.hp)

    def test_crank_output_matches_vehicle_at_part_and_high_speed(self):
        car = Car(0, 0, 0)
        car.gear, car.clutch = 4, None
        car.internals = EngineInternals()
        car.engine_tune = Tune(1, 1, 0)
        for mode in range(4):
            car.engine_mode = mode
            report = dyno(V12, car.POWER / 745.7, car.engine_tune, mode=mode)
            for point in report.points[4:-1]:
                speed = car.REDLINE_SPEED[4] * (point.rpm / car.REDLINE_RPM)
                force = car._drive(1 / 120, speed, 1)
                self.assertAlmostEqual(force * speed / 0.92 / 745.7, point.hp)
                self.assertAlmostEqual(point.nm * math.tau * point.rpm / 60, point.hp * 745.7)

    def test_report_is_immutable_and_spans_the_selected_engine(self):
        for engine in SPECS:
            report = dyno(engine, 446, Tune())
            rpm = [p.rpm for p in report.points]
            self.assertEqual(len(report.points), 25)
            self.assertEqual(rpm, sorted(set(rpm)))
            self.assertEqual(rpm[0], max(engine.idle, round(engine.redline / 5)))
            self.assertEqual(rpm[-1], engine.redline)
            self.assertEqual(report.peak.hp, max(p.hp for p in report.points))
            self.assertEqual(report.torque.nm, max(p.nm for p in report.points))
            self.assertTrue(all(p.fuel > 0 and p.boost == 0 for p in report.points))
            self.assertTrue(report.safe)
            with self.assertRaises(FrozenInstanceError):
                report.peak.hp = 999

    def test_map_and_supplier_modify_wear_independently(self):
        baseline = dyno(V12, 440, Tune())
        for mode in range(4):
            report = dyno(V12, 440, Tune(), mode=mode, wear=0.84)
            self.assertAlmostEqual(report.wear, baseline.wear * WEAR[mode] * 0.84)
            self.assertAlmostEqual(report.peak.hp, baseline.peak.hp * POWER[mode])
            self.assertTrue(report.safe)

    def test_turbo_spools_from_rest_on_each_pull_and_respects_the_formula(self):
        for year in (1977, 1986, 1988):
            grid = EraGrid(year, True)
            engine = grid.engines[0]
            power = 440 * grid.power_factor(0)
            report = dyno(engine, power, Tune())
            self.assertEqual(report, dyno(engine, power, Tune()))
            self.assertTrue(report.safe)
            self.assertLess(report.points[0].boost, report.peak.boost)
            for point in report.points:
                self.assertLessEqual(point.boost, engine.turbo.boost)
                rev = point.rpm / engine.redline
                self.assertAlmostEqual(point.hp, power * rev * torque_curve(rev) * torque_factor(point.boost))

    def test_hot_pull_and_excessive_torque_give_separate_reasons(self):
        stock = dyno(V12, 440, Tune())
        moderate = dyno(V12, 440, Tune(1, 1, 0))
        self.assertTrue(moderate.safe)
        self.assertGreater(moderate.peak.hp, stock.peak.hp)
        self.assertGreater(moderate.peak.coolant, stock.peak.coolant)
        self.assertGreater(moderate.peak.oil, stock.peak.oil)
        self.assertGreater(moderate.peak.fuel, stock.peak.fuel)
        over = dyno(V12, 440, Tune(2, 2, 2))
        self.assertFalse(over.safe)
        self.assertIn("Torque", over.warning)
        hot = dyno(EraGrid(1986, True).engines[0], 440, Tune(2, 2, 0))
        self.assertFalse(hot.safe)
        self.assertIn("Temperature", hot.warning)

    def test_invalid_pulls_have_no_results(self):
        for bad in (None, 0, -1, True, math.inf, math.nan):
            with self.assertRaises(ValueError):
                dyno(V12, bad, Tune())
            with self.assertRaises(ValueError):
                dyno(V12, 440, Tune(), wear=bad)
        for bad in (None, True, 0.0, -1, 4):
            with self.assertRaises(ValueError):
                dyno(V12, 440, Tune(), mode=bad)
        with self.assertRaises(ValueError):
            dyno(None, 440, Tune())
        with self.assertRaises(ValueError):
            dyno(V12, 440, (1, 1, 0))
