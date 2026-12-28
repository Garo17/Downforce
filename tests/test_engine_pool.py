"""Engine inventory, service accounts and continuity for all three constructors."""

import json
import unittest
from copy import deepcopy

from downforce.damage import Health
from downforce.engine_pool import BUDGET, COSTS, MINUTES, ROLES, EnginePool
from downforce.lubrication import Lubrication, OilSetup
from downforce.vehicle import Car


def prepared_car():
    car = Car(0, 0, 0)
    car.lube = Lubrication(OilSetup(capacity=9))
    return car


class EnginePoolTests(unittest.TestCase):
    def setUp(self):
        self.pool = EnginePool()
        self.unit = self.pool.current(0)

    def test_numbered_units_return_to_the_same_car(self):
        pool = self.pool
        self.assertEqual(len({u.serial for row in pool.units for u in row}), 18)
        self.assertEqual([u.role for u in pool.units[0]], list(ROLES))
        self.assertEqual(pool.fitted, [0] * 6)
        pool.begin("Practice")
        self.unit.internals.damage("Pistons", 0.53)
        pool.work(0, 1, "Fit")
        pool.modes[0] = 3
        pool.begin("Qualifying")
        self.assertEqual(pool.current(0).severity, 0)
        pool.work(0, 0, "Fit")
        pool.begin("Race")
        self.assertIs(pool.current(0), self.unit)
        self.assertEqual(self.unit.severity, 0.53)
        self.assertEqual(self.unit.worst, "Pistons")
        self.assertAlmostEqual(self.unit.life_km, 340 * 0.47)
        self.assertEqual(pool.current(1).severity, 0)
        self.assertIn("Qualifying", self.unit.history[-1])
        self.assertEqual(pool.modes[0], 3)

    def test_install_preserves_fluids_and_distinguishes_supplier_condition_from_block(self):
        car, health = prepared_car(), Health()
        self.unit.block, self.unit.bearings, self.unit.pump = 0.5, 0.7, 0.28
        self.pool.modes[0] = 2
        self.pool.install(0, car, health)
        self.assertIs(car.engine_unit, self.unit)
        self.assertIs(car.internals, self.unit.internals)
        self.assertEqual(car.engine_mode, 2)
        self.assertEqual((car.lube.litres, car.lube.bearing_wear, car.lube.pump_wear), (9, 0.7, 0.28))
        self.assertTrue(car.lube.warning)
        self.assertLess(car.drive_factor, 1)
        self.assertEqual(health.damage["Pump"], 0.28)
        health.damage["Engine"] += 0.14
        health.defect_share = 0.14
        self.unit.capture(car, health)
        self.assertAlmostEqual(self.unit.block, 0.50)

    def test_running_clock_and_overrev_latch_survive_a_save(self):
        car = prepared_car()
        self.pool.install(0, car)
        car.rpm = car.REDLINE_RPM * 1.09
        car.vx = 55
        car.lube.bearing_wear = 0.34
        self.unit.tick(car, 0.1)
        saved = json.loads(json.dumps(self.pool.to_dict(), allow_nan=False))
        unit = EnginePool.from_dict(saved).current(0)
        unit.tick(car, 0.1)
        self.assertEqual(unit.overrevs, 1)
        car.clutch.stalled = True
        unit.tick(car, 1.0)
        self.assertAlmostEqual(unit.km, 0.011)
        self.assertAlmostEqual(unit.seconds, 0.2)
        car.clutch.stalled = False
        unit.tick(car, 0.1)
        self.assertEqual(unit.overrevs, 2)
        self.assertEqual(unit.bearings, 0.34)
        self.assertEqual(self.unit.overrevs, 1)

    def test_grid_review_keeps_failure_while_sunday_gets_a_spare(self):
        self.unit.block = 0.6
        self.unit.pump = 1.0
        sheet = EnginePool.from_dict(self.pool.to_dict())
        car = prepared_car()
        sheet.install(0, car)
        self.assertEqual(car.lube.failure, "Oil pump failure")
        self.assertEqual(car.lube.pressure, 0)
        self.assertLess(car.drive_factor, 1.0)
        self.pool.begin("Race")
        self.assertTrue(sheet.current(0).failure)
        self.assertFalse(self.pool.current(0).failure)

    def test_selective_service_on_spare_and_rebuild_keep_lifetime_readings(self):
        pool, u = self.pool, self.unit
        u.internals.damage("Rings", 0.67)
        u.internals.damage("Valves", 0.36)
        u.pump, u.bearings, u.block = 0.52, 0.41, 0.22
        u.km, u.seconds, u.overrevs = 82.5, 1742, 3
        pool.work(0, 2, "Fit")
        pool.work(0, 0, "Rings")
        self.assertEqual(u.wear["Rings"], 0)
        self.assertEqual(u.wear["Valves"], 0.36)
        self.assertEqual((u.pump, u.bearings, u.block), (0.52, 0.41, 0.22))
        pool.work(0, 0, "Bearings")
        self.assertEqual((u.pump, u.bearings), (0.52, 0))
        pool.work(0, 0, "Engine")
        self.assertEqual(u.severity, 0)
        self.assertEqual((u.km, u.seconds, u.overrevs), (82.5, 1742, 3))
        self.assertIn("Rebuilt", u.history[-1])
        self.assertEqual(pool.fitted[0], 2)

    def test_team_shares_workshop_time_and_money_and_refusals_are_atomic(self):
        pool = self.pool
        pool.work(0, 2, "Fit")
        pool.work(1, 1, "Fit")
        cost, prep = COSTS["Fit"]
        self.assertEqual(pool.funds, [BUDGET - 2 * cost, BUDGET, BUDGET])
        self.assertEqual(pool.minutes, [MINUTES - 2 * prep, MINUTES, MINUTES])
        for i, j, job in ((-1, 2, "Fit"), (True, 2, "Fit"), (0, 2, "Fit"), (1, 2, "Pump"), (1, 0, "Turbo")):
            before = pool.to_dict()
            with self.assertRaises(ValueError):
                pool.work(i, j, job)
            self.assertEqual(before, pool.to_dict())
        for funds, minutes in ((0, MINUTES), (BUDGET, 0)):
            pool.funds[0], pool.minutes[0] = funds, minutes
            before = pool.to_dict()
            with self.assertRaises(ValueError):
                pool.work(1, 2, "Fit")
            self.assertEqual(before, pool.to_dict())

    def test_failed_component_remains_repairable_without_block_rebuild(self):
        car, health = prepared_car(), Health()
        self.unit.block = 0.21
        self.pool.install(0, car, health)
        car.internals.damage("Valves", 1)
        health.damage["Engine"] = 1
        self.unit.capture(car, health, "Dropped valve")
        before = self.unit.history.copy()
        self.unit.capture(car, health)
        self.assertEqual(self.unit.history, before)
        self.assertIn("Dropped valve", self.unit.history[-1])
        self.assertEqual(self.unit.failure, "Dropped valve")
        self.assertEqual(self.unit.life_km, 0)
        self.pool.work(0, 0, "Valves")
        self.assertFalse(self.unit.failure)
        self.assertEqual(self.unit.severity, 0.21)

    def test_automatic_recovery_preserves_history_and_cannot_overdraw(self):
        pool = self.pool
        pool.funds[0] = pool.minutes[0] = 0
        self.unit.pump = 1
        for unit in pool.units[1]:
            unit.bearings = 1
        self.assertEqual(self.unit.failure, "Oil pump failure")
        self.assertEqual(pool.current(1).failure, "Engine seizure")
        pool.begin("Race")
        self.assertIsNot(self.unit, pool.current(0))
        self.assertTrue(self.unit.failure)
        for i in range(2):
            self.assertFalse(pool.current(i).failure)
            self.assertIn("Emergency", pool.current(i).history[-2])
        self.assertEqual((pool.funds[0], pool.minutes[0]), (0, 0))

    def test_rivals_reserve_a_race_unit_and_delegate_uses_the_same_policy(self):
        pool = self.pool
        pool.begin("Practice", delegate=True)
        self.assertEqual(pool.modes, [0] * 6)
        pool.units[3][1].block = 1
        pool.begin("Qualifying", delegate=True)
        self.assertEqual(pool.fitted, [1, 1, 1, 0, 1, 1])
        self.assertEqual(pool.modes, [3] * 6)
        pool.begin("Race", delegate=True)
        self.assertEqual(pool.fitted, [2] * 6)
        self.assertEqual(pool.modes, [1] * 6)
        self.assertLess(pool.funds[0], BUDGET)

    def test_stock_is_detached_and_rejects_invalid_history_identity_and_wear(self):
        self.pool.begin("Practice")
        data = self.pool.to_dict()
        restored = EnginePool.from_dict(data)
        self.assertEqual(data, restored.to_dict())
        copy = self.pool.copy()
        copy.current(0).internals.damage("Pistons", 0.55)
        self.assertEqual(self.unit.severity, 0)
        for mutate in (
            lambda d: d["units"].pop(),
            lambda d: d["units"][2][1].update(serial="07-1"),
            lambda d: d["units"][2][1].update(km=float("inf")),
            lambda d: d["units"][2][1].update(block=True),
            lambda d: d["units"][2][1].update(overrevs=-1),
            lambda d: d["units"][2][1].update(history=["n\n"]),
            lambda d: d["units"][2][1]["internals"]["wear"].update(Rods=1.1),
            lambda d: d.update(funds=[1, 2, BUDGET + 1]),
            lambda d: d.update(minutes=[1, -1, 3]),
            lambda d: d.update(fitted=[False] * 6),
            lambda d: d.update(modes=[4] * 6),
        ):
            bad = deepcopy(data)
            mutate(bad)
            with self.assertRaises(ValueError):
                EnginePool.from_dict(bad)
        data["units"][0][0]["history"].clear()
        self.assertEqual(restored.to_dict(), self.pool.to_dict())
