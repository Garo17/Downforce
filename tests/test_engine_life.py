"""Managed weekend engines across session boundaries, race restarts and saves."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

import pygame as pg

from downforce import engine_life
from downforce.championship import Season
from downforce.engine_pool import BUDGET, COSTS, POWER, WEAR, EnginePool
from downforce.grand_prix import GrandPrix
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.timed_runs import TimedRun
from tests import test_weekend

TRACKS = Path(__file__).resolve().parents[1] / "circuits"


class EngineLifeTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def race(self, engines=None, **options):
        return GrandPrix(self.practice, 3, 1967, engines=engines or EnginePool(), **options)

    def test_load_modes_change_drive_and_wear_without_speeding_up_the_clock(self):
        pulls = []
        rates = []
        for mode in range(4):
            pool = EnginePool()
            pool.modes[0] = mode
            gp = self.race(pool)
            c = gp.cars[0]
            motor = deepcopy(c)
            motor.clutch = None
            motor.gear = 2
            pulls.append(motor._drive(1 / 120, motor.REDLINE_SPEED[2] * 0.72, 1.0))
            c.rpm, c.clutch.throttle = 8000, 0.8
            gp._temperature()
            self.assertAlmostEqual(c.engine_unit.seconds, 0.1)
            self.assertEqual(gp.cars[1].engine_mode, 1)
            rates.append(c.internals.wear["Valves"])
        self.assertGreater(pulls[1], 0)
        self.assertGreater(rates[1], 0)
        for mode in range(4):
            self.assertAlmostEqual(pulls[mode] / pulls[1], POWER[mode])
            self.assertAlmostEqual(rates[mode] / rates[1], WEAR[mode])

    def test_engine_store_and_live_mode_controls_are_isolated(self):
        a, d = self.app, self.d
        a.key(pg.K_F8)
        self.click("stock-unit-1")
        self.click("stock-fit")
        self.click("stock-confirm")
        self.click("stock-mode-3")
        self.click("stock-close")
        self.click("practice")
        self.click("stock")
        self.click("stock-driver-1")
        self.click("stock-mode-0")
        self.click("stock-close")
        self.click("launch")
        run = self.w.run
        self.assertEqual([c.engine_unit.serial for c in run.cars[:2]], ["07-2", "08-1"])
        self.assertEqual(run.engines.modes[:2], [3, 0])
        a.key(pg.K_F8)
        self.click("internal-mode-0-2")
        self.assertEqual(run.cars[0].engine_mode, 2)
        self.assertEqual(run.engines.modes[:2], [2, 0])
        a.key(pg.K_ESCAPE)
        a.update(4, {})
        self.assertGreater(run.cars[0].engine_unit.km, 0)
        self.w.run.finish()
        self.w._classify()
        self.assertEqual(d.engines.modes[0], 2)
        self.click("stock")
        self.assertIs(d.store.pool, d.engines)
        self.click("stock-close")

    def test_rerun_and_sunday_swap_preserve_the_old_report(self):
        d, w = self.d, self.w
        w.briefing(False)
        w.start()
        first = w.run
        unit = first.engines.current(0)
        unit.internals.damage("Valves", 0.5)
        first.cars[0].lube.bearing_wear = 0.35
        first.cars[0].lube.pump_wear = 0.11
        first.finish()
        w._classify()
        self.assertEqual(d.engines.current(0).bearings, 0.35)
        w.briefing(True)
        w.start()
        grid = w.run
        self.assertEqual(grid.cars[0].internals.wear["Valves"], 0.5)
        self.assertEqual(grid.cars[0].lube.pump_wear, 0.11)
        grid.finish_sets()
        w._classify()
        d.engines.work(0, 0, "Valves")
        self.assertEqual(grid.cars[0].internals.wear["Valves"], 0.5)
        self.assertEqual(d.engines.current(0).internals.wear["Valves"], 0)
        self.assertEqual(d.engines.current(0).bearings, 0.35)
        d.engines.work(0, 2, "Fit")
        d.start()
        self.assertEqual(d.gp.cars[0].engine_unit.serial, "07-3")
        self.assertEqual(d.gp.cars[0].lube.bearing_wear, 0)
        d.gp.cars[0].internals.damage("Rods", 0.6)
        engine_life.set_mode(d.gp, 0, 3)
        d.start()
        self.assertEqual(d.gp.cars[0].internals.severity, 0)
        self.assertEqual(d.gp.cars[0].engine_mode, 1)
        self.assertEqual(d.gp.engines.funds[0], BUDGET - COSTS["Valves"][0] - COSTS["Fit"][0])

    def test_rival_uses_fresh_race_unit_and_backs_off_when_worn(self):
        practice = TimedRun(self.practice, 1967, engines=EnginePool())
        self.assertEqual(practice.cars[3].engine_mode, 0)
        qual = TimedRun(self.practice, 1967, True, engines=practice.engines)
        self.assertEqual(qual.cars[3].engine_mode, 3)
        gp = self.race(qual.engines)
        self.assertEqual(gp.cars[3].engine_unit.role, "Race")
        self.assertEqual(gp.cars[3].engine_mode, 1)
        gp.cars[3].internals.damage("Rods", 0.4)
        gp.cars[3].rpm = 7500
        gp._temperature()
        self.assertEqual(gp.cars[3].engine_mode, 0)
        self.assertEqual(gp.engines.modes[3], 0)

    def test_in_race_valve_change_and_failure_enter_the_correct_logs(self):
        gp = self.race()
        for car in gp.cars[:2]:
            car.internals.damage("Valves", 0.93)
        gp.health[0].service(gp.cars[0], ("Valves",), False, 1)
        gp.cars[1].internals.damage("Valves", 0.07)
        gp.reliability.advance([0, 1])
        self.assertIn("Valves service", gp.engines.current(0).history[-1])
        self.assertIn("Dropped valve", gp.engines.current(1).history[-1])
        self.assertLess(gp.engines.current(1).block, 1)
        self.assertEqual(gp.engines.current(0).severity, 0)

    def test_checkpoint_round_trip_and_corruption(self):
        gp = self.race()
        engine_life.set_mode(gp, 0, 3)
        for _ in range(570):
            gp.step()
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race()
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        self.assertIs(twin.cars[0].internals, twin.engines.current(0).internals)
        self.assertEqual(twin.cars[0].engine_mode, 3)
        for _ in range(120):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))
        for change in (
            lambda x: x["modes"].__setitem__(0, 4),
            lambda x: x["units"][0][0].update(block=0.48),
            lambda x: x["units"][0][0]["internals"]["wear"].update(Rings=0.8),
            lambda x: x["units"][1][2].update(serial="08-1"),
        ):
            bad = deepcopy(data)
            change(bad["engine_pool"])
            before = snapshot(twin)
            with self.assertRaises(ValueError):
                restore(twin, bad)
            self.assertEqual(snapshot(twin), before)

    def test_legacy_checkpoint_retains_measured_wear(self):
        gp = GrandPrix(self.practice, 3, 1967)
        gp.cars[0].internals.damage("Pistons", 0.41)
        gp.cars[0].lube.pump_wear = 0.21
        gp.health[0].damage["Engine"] = 0.17
        data = snapshot(gp)
        self.assertNotIn("engine_pool", data)
        twin = self.race()
        restore(twin, data)
        unit = twin.engines.current(0)
        self.assertEqual((unit.block, unit.pump, unit.internals.wear["Pistons"]), (0.17, 0.21, 0.41))
        self.assertEqual(unit.km, 0)
        self.assertIs(unit, twin.cars[0].engine_unit)

    def test_abandoned_practice_banks_mileage_but_no_lap(self):
        s = Season(1967, 3, "dry")
        d = open_round(s, TRACKS)
        d.engines.work(0, 1, "Fit")
        d.weekend.briefing(False)
        d.weekend.start()
        for _ in range(360):
            d.weekend.run.step()
        s.checkpoint = checkpoint(d)
        twin = open_round(s, TRACKS)
        self.assertEqual(twin.weekend.attempt, 0)
        self.assertGreater(twin.engines.current(0).km, 0)
        self.assertEqual(twin.engines.to_dict(), d.weekend.run.engines.to_dict())
        self.assertEqual(twin.engines.funds[0], BUDGET - COSTS["Fit"][0])
