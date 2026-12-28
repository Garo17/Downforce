"""Charge, spark and engine durability from the test cell to race checkpoints."""

import json
import unittest
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from downforce.combustion import KNOCK_LIMIT, order, solve
from downforce.cooling import Cooling
from downforce.engine_pool import EnginePool
from downforce.engine_specs import V12
from downforce.engine_tuning import Tune, dyno
from downforce.grand_prix import GrandPrix
from downforce.internals import EngineInternals
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import Stint
from downforce.strategy import load_for
from downforce.strategy_sheet import StrategySheet
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class CombustionModel(unittest.TestCase):
    def test_legacy_high_compression_turbo_stays_approved_at_zero_trim(self):
        # A v0.14.33 drawing that passes within a hundredth of the water limit.
        grid = EraGrid(1986, True)
        report = dyno(grid.engines[0], 440 * grid.power_factor(0), Tune(-1, 2, 1))
        self.assertTrue(report.safe)
        for point in report.points:
            burn = point.combustion
            self.assertEqual((burn.knock, burn.power, burn.heat, burn.wear), (0, 1, 1, 1))

    def test_neutral_maps_and_bounds_including_stacked_offsets(self):
        for coarse, mixture, ignition, load in product(range(3), range(-4, 5), range(-4, 5), (0, 0.5, 1)):
            reading = solve(9450, 10500, load, 2.5, 92, coarse, mixture, ignition)
            self.assertTrue(0 < reading.efficiency <= 1)
            self.assertTrue(0 <= reading.knock <= 1)
            self.assertTrue(0.45 < reading.power < 1.2)
            if mixture == ignition == 0:
                self.assertEqual((reading.power, reading.fuel, reading.heat, reading.wear), (1, 1, 1, 1))

    def test_energy_per_charge_and_best_torque_timing(self):
        def fire(fuel, spark):
            return solve(9450, 10500, 1, 0, 94, 1, fuel, spark)

        stock, lean, rich = fire(0, 0), fire(-1, 0), fire(1, 0)
        self.assertGreater(lean.afr, stock.afr)
        self.assertLess(rich.afr, stock.afr)
        self.assertAlmostEqual(rich.afr * rich.fuel, stock.afr)
        self.assertLess(lean.power, stock.power)
        self.assertLess(rich.efficiency, stock.efficiency)
        self.assertGreater(rich.power, stock.power)
        self.assertAlmostEqual(rich.power, rich.fuel * rich.efficiency / stock.efficiency)
        self.assertLess(rich.heat, lean.heat)
        early, late = fire(0, 1), fire(0, -1)
        self.assertEqual(early.advance - late.advance, 4)
        self.assertEqual(early.fuel, late.fuel)
        self.assertGreater(early.power, stock.power)
        self.assertLess(late.power, stock.power)
        self.assertLess(fire(0, 2).power, early.power)
        self.assertLess(fire(4, 0).power, rich.power)

    def test_hot_boosted_engine_needs_less_advance(self):
        cool = solve(9300, 10500, 1, 0, 94, 1, 0, 1)
        hot = solve(9300, 10500, 1, 3, 109, 1, 0, 1, 2)
        backed_off = solve(9300, 10500, 1, 3, 109, 1, 0, 0, 2)
        self.assertLess(hot.target, cool.target)
        self.assertGreater(hot.knock, KNOCK_LIMIT)
        self.assertLess(backed_off.knock, hot.knock)
        self.assertLess(backed_off.wear, hot.wear)
        self.assertLess(backed_off.heat, hot.heat)
        self.assertGreater(backed_off.power, hot.power)
        for engine in (V12, EraGrid(1986, True).engines[0]):
            rejected = dyno(engine, 440, Tune(mixture=-2, ignition=2))
            self.assertIn("Knock", rejected.warning)
            self.assertTrue(dyno(engine, 440, Tune(mixture=1, ignition=1)).safe)

    def test_same_charge_and_crank_output_on_bench_and_track(self):
        car = Car(0, 0, 0)
        car.gear, car.clutch = 4, None
        car.engine_tune = Tune(1, 0, 0, 1, 1)
        report = dyno(V12, car.POWER / 745.7, car.engine_tune)
        for point in report.points[3:-1]:
            speed = car.REDLINE_SPEED[4] * (point.rpm / car.REDLINE_RPM)
            force = car._drive(1 / 120, speed, 1)
            self.assertAlmostEqual(force * speed / 0.92 / 745.7, point.hp)
            self.assertAlmostEqual(car.combustion.efficiency, point.combustion.efficiency)
            self.assertAlmostEqual(car.combustion.advance, point.combustion.advance)

    def test_knock_reaches_piston_inspection_and_cooling(self):
        def run(trim):
            car = Car(0, 0, 0)
            car.gear, car.clutch = 4, None
            car.engine_tune = Tune(ignition=2)
            car.engine_trim = trim
            car.internals, car.thermal = EngineInternals(), Cooling()
            for _ in range(80):
                car._drive(0.1, car.REDLINE_SPEED[4] * 0.91, 1)
                car.internals.step(car, 0.1, pace=1, mixture=1, throttle=1)
                car.thermal.step(car, 0.1, pace=1, mixture=1, throttle=1, ambient=20, rain=0)
            return car

        hot, cool = run((-2, 2)), run((0, -2))
        self.assertGreater(hot.thermal.coolant, cool.thermal.coolant)
        self.assertGreater(hot.internals.wear["Pistons"], cool.internals.wear["Pistons"])
        self.assertEqual(hot.internals.cause["Pistons"], "Knock")
        hot.gear = 0
        hot._drive(0.1, 0, 0)
        self.assertIsNone(hot.combustion)

    def test_tune_and_pool_validate_both_legacy_and_new_shapes(self):
        legacy = {"cam": 0, "compression": 1, "friction": 0}
        self.assertEqual(Tune.from_dict(legacy), Tune(compression=1))
        raw = Tune(mixture=-2, ignition=1).to_dict()
        self.assertEqual(Tune.from_dict(raw), Tune(mixture=-2, ignition=1))
        for value in (True, False, 0.0, -3, 3, None):
            with self.assertRaises(ValueError):
                Tune.from_dict(dict(raw, ignition=value))
        raw.pop("ignition")
        with self.assertRaises(ValueError):
            Tune.from_dict(raw)
        pool = EnginePool()
        self.assertNotIn("trims", pool.to_dict())
        pool.trims[1] = (1, -1)
        data = pool.to_dict()
        self.assertEqual(EnginePool.from_dict(data).trims, pool.trims)
        for bad in ([], [[1, 2]] * 5, [[1, False]] * 6, [1] * 6, [[0, -3]] * 6):
            with self.assertRaises(ValueError):
                EnginePool.from_dict(dict(data, trims=bad))

    def test_strategy_forecast_counts_the_combined_trim_once(self):
        pool = EnginePool()
        pool.trims[0] = (2, 1)
        pool.current(0).tune = Tune(mixture=2)
        sheet = StrategySheet.__new__(StrategySheet)
        sheet.gp = sheet.allowance = sheet.era = None
        sheet.desk, sheet.i, sheet.mixes = SimpleNamespace(engines=pool), 0, [1, 1]
        self.assertAlmostEqual(sheet._burn(0), 1.12)
        self.assertGreater(load_for(20, spec_fuel=sheet.spec_fuel), load_for(20))
        car = Car(0, 0, 0)
        car.engine_tune, car.engine_trim = pool.current(0).tune, pool.trims[0]
        stint = Stint(0, 10)
        stint.apply(car)
        self.assertEqual(stint.burn, sheet._burn(0))
        sheet.gp = SimpleNamespace(stints=[stint], pace=[1], cars=[car])
        for _ in range(3):
            stint.apply(car)
            self.assertEqual(stint.burn, sheet._burn(0))
        sheet.i, sheet.gp = 1, None
        self.assertEqual(sheet._burn(0), 1.0)

    def test_mid_race_order_survives_restore_without_rewriting_the_approved_spec(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        practice = Practice(track)
        pool = EnginePool()
        unit = pool.current(0)
        unit.revision, unit.tune = 1, Tune(mixture=1, ignition=1)
        gp = GrandPrix(practice, 3, 91, engines=pool)
        for _ in range(600):
            gp.step()
        desk = SimpleNamespace(tyre_run=gp, phase="live")
        self.assertTrue(order(desk, 0, "mixture", -2))
        self.assertTrue(order(desk, 0, "ignition", 1))
        self.assertFalse(order(desk, 2, "mixture", 1))
        self.assertFalse(order(desk, 0, "ignition", True))
        self.assertEqual(pool.trims[0], (0, 0))
        data = json.loads(json.dumps(snapshot(gp)))
        other = GrandPrix(practice, 3, 91, engines=pool)
        restore(other, data)
        self.assertEqual(other.cars[0].engine_tune, unit.tune)
        self.assertEqual(other.cars[0].engine_trim, (-2, 1))
        self.assertAlmostEqual(other.stints[0].spec_fuel, 0.97)
        for _ in range(180):
            gp.step()
            other.step()
        self.assertEqual(snapshot(gp), snapshot(other))
