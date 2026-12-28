"""Manufacturing accuracy, workshop commitments and the serial-number ledger."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace

from downforce.career import Career
from downforce.damage import Health
from downforce.production import (
    BOXES,
    CARS,
    LIMIT,
    RACK,
    SCRAP,
    SHOP,
    Stores,
    distance_readings,
    quote,
    specification,
)
from downforce.research import propose
from tests.test_career import finish, register
from tests.test_championship import race
from tests.test_technology import winter_1968


def reload(c):
    return Career._decode(json.dumps(c.to_dict()))


class StoresTests(unittest.TestCase):
    def setUp(self):
        self.c = Career(331, "Wren Racing")
        self.store = self.c.parts

    def test_rushed_gearbox_reject_and_certification(self):
        c, s = self.c, self.store
        standard, precision, rush = (quote(c, 0, i) for i in range(3))
        self.assertLess(rush.work, standard.work)
        self.assertLess(standard.work, precision.work)
        self.assertLess(precision.reject_rate, standard.reject_rate)
        self.assertLess(standard.reject_rate, rush.reject_rate)
        funds = c.funds
        s.place(c, rush)
        p = s.rows[0][3]
        self.assertEqual(p.grade, "Untested")
        self.assertEqual(p.deviation, 44)
        self.assertEqual(reload(c).parts, s)
        s.act(c, p, "Inspect")
        self.assertTrue(p.failed)
        self.assertGreater(p.deviation, LIMIT)
        self.assertEqual(c.funds, funds - rush.cost - 2)
        for target in ("Inspect", *CARS, *BOXES):
            self.assertRaises(ValueError, s.act, c, p, target)
        s.place(c, quote(c, 0, 3, p))
        self.assertEqual((p.grade, p.rebuilds, p.serial), ("Pass", 1, "GB-04"))
        s.act(c, p, "07")
        self.assertEqual(s.rows[0][0].location, RACK)
        self.assertEqual(reload(c).parts, s)

    def test_untested_part_can_run_but_inspection_withdraws_a_defective_build(self):
        c, s = self.c, self.store
        s.place(c, quote(c, 2, 2))
        p = s.rows[2][3]
        s.act(c, p, "08")
        self.assertFalse(p.inspected)
        self.assertLess(p.index, 65)
        s.act(c, p, "Inspect")
        self.assertEqual((p.location, p.grade), (RACK, "Reject"))
        self.assertTrue(s.find(2, "08").usable)

    def test_parallel_jobs_rework_and_forecasts(self):
        c, s = self.c, self.store
        c.manage_factory("upgrade", 0)
        p = s.rows[0][2]
        p.wear(60, 0.1)
        old = p.km
        register(c)
        s.place(c, quote(c, 0, 3, p))
        self.assertEqual(p.location, SHOP)
        self.assertTrue(c.blockers("engine"))
        self.assertRaises(ValueError, s.act, c, p, "07")
        s.place(c, quote(c, 1, 1))
        self.assertTrue(c.blockers("chassis"))
        self.assertTrue(c.research.issue(c, propose(c, 3, 0)))
        self.assertRaises(ValueError, s.place, c, quote(c, 2, 0))
        self.assertEqual(c.due_round("uprights"), 4)
        c = reload(c)
        c.record(*race(c.season))
        repaired = c.parts.rows[0][2]
        self.assertEqual((repaired.location, repaired.km, repaired.rebuilds), (RACK, old, 1))
        self.assertGreater(repaired.condition, p.condition)
        self.assertEqual(len(c.parts.orders), 1)
        c.record(*race(c.season))
        c.record(*race(c.season))
        self.assertFalse(c.parts.orders)
        self.assertEqual(c.parts.rows[1][3].method, 1)
        self.assertEqual(reload(c).parts, c.parts)

    def test_one_travel_case_per_car_no_duplicate_fits(self):
        c, s = self.c, self.store
        p, other = s.rows[0][2], s.rows[2][2]
        s.act(c, p, BOXES[0])
        self.assertRaises(ValueError, s.act, c, other, BOXES[0])
        self.assertIs(s.box(0), p)
        self.assertRaises(ValueError, s.act, c, p, SCRAP)
        s.act(c, p, RACK)
        s.act(c, p, "08")
        self.assertRaises(ValueError, s.act, c, p, "07")
        self.assertIsNone(s.box(0))
        self.assertIs(s.find(0, "08"), p)
        s.act(c, other, SCRAP)
        self.assertRaises(ValueError, s.act, c, other, "07")
        self.assertEqual(reload(c).parts, s)

    def test_formula_development_and_winter(self):
        c = winter_1968()
        self.assertRaises(ValueError, c.parts.place, c, quote(c, 3, 0))
        c.aero.commission(c, "aero")
        self.assertEqual(len(c.parts.rows[3]), 3)
        c.parts.place(c, quote(c, 3, 1))
        self.assertEqual(c.parts.rows[3][-1].spec, c.aero.stage + 1)
        c.research.fund(c, propose(c, 2, 0))
        c.research.fit(c, 0, 2)
        spec = specification(c, 0)
        c.register()
        c.record(*race(c.season))
        self.assertEqual(specification(c, 0), spec + 1)
        finish(c)
        c.advance()
        self.assertEqual(c.parts, Stores.start(True))
        self.assertEqual(reload(c).parts, c.parts)

    def test_locks_quotes_funds_and_final_delivery(self):
        c, s = self.c, self.store
        order = quote(c, 1, 0)
        self.assertRaises(ValueError, s.place, c, replace(order, skill=100))
        register(c)
        funds = c.funds
        c.funds = c.reserved + 1
        self.assertRaises(ValueError, s.place, c, order)
        c.funds = funds
        c.season.checkpoint = {"round": 1}
        self.assertRaises(ValueError, s.place, c, order)
        self.assertRaises(ValueError, s.act, c, s.rows[1][2], "07")
        c.season.checkpoint = None
        for _ in range(10):
            c.record(*race(c.season))
        self.assertTrue(s.issue(c, quote(c, 1, 0)))
        s.place(c, quote(c, 1, 2))
        c.record(*race(c.season))
        self.assertFalse(s.orders)
        self.assertTrue(s.issue(c, quote(c, 1, 2)))
        self.assertEqual(reload(c).parts, s)

    def test_engine_deltas_include_changed_units_and_ignore_prior_mileage(self):
        c = self.c
        c.stock.pool.units[0][0].km = 100
        pool = c.stock.pool.copy()
        pool.units[0][0].km += 3
        pool.units[0][2].km += 11
        pool.units[1][1].km += 7
        self.assertEqual(distance_readings(c, SimpleNamespace(engines=pool)), (14, 7))

    def test_damage_cover_then_loan_when_supplies_are_exhausted(self):
        c, s = self.c, self.store
        gp = SimpleNamespace(health=[Health(), Health()], wings=c.aero.wings)
        for h in gp.health:
            h.damage["Front"] = 0.9
        s.finish(c, gp, (105, 105))
        self.assertEqual(s.find(1, "07").number, 3)
        self.assertIsNone(s.find(1, "08"))
        self.assertIn((1, 0, 33), s.lineup(c)[1][0])
        self.assertTrue(any("Loan Suspension" in entry for entry in c.journal))
        self.assertEqual(reload(c).parts, s)

    def test_schema_migration_and_invalid_registers(self):
        c, s = self.c, self.store
        data = c.to_dict()
        del data["parts"]
        self.assertEqual(Career._decode(json.dumps(data)).parts, s)
        s.act(c, s.rows[2][2], BOXES[1])
        for key, value in (
            ("number", 9), ("condition", -1), ("km", float("inf")), ("location", BOXES[1]),
            ("location", "07"), ("location", SHOP), ("inspected", 1), ("family", True),
        ):
            data = c.to_dict()
            data["parts"]["rows"][0][2][key] = value
            with self.subTest(key=key, value=value):
                self.assertRaises(ValueError, Career._decode, json.dumps(data))
        register(c)
        s.place(c, quote(c, 2, 0))
        data = c.to_dict()
        data["parts"]["orders"][0]["method"] = 1
        self.assertRaises(ValueError, Career._decode, json.dumps(data))
        del data["parts"]
        self.assertRaises(ValueError, Career._decode, json.dumps(data))
