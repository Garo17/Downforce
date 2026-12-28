"""Factory turnarounds and custody of serialized engines through a championship."""

import json
import unittest
from copy import deepcopy

from downforce.engine_pool import BUDGET, MINUTES, ROLES, EnginePool
from downforce.season_engines import GAPS, SeasonEngines, day_at
from downforce.suppliers import lookup

CUSTOMER = lookup(1967, "hartwell")
WORKS = lookup(1967, "hartwell-w")


def clone(stock):
    return SeasonEngines.from_dict(json.loads(json.dumps(stock.to_dict(), allow_nan=False)))


class SeasonEngineTests(unittest.TestCase):
    def setUp(self):
        self.stock = SeasonEngines()

    def test_transfer_moves_only_the_metal_between_cars(self):
        s = self.stock
        a, b = s.pool.current(0), s.pool.units[1][2]
        a.block, a.km, b.pump = 0.48, 204.5, 0.17
        b.internals.damage("Rods", 0.31)
        s.pool.modes[0] = 2
        s.exchange(0, 0, 2)
        self.assertIs(s.pool.current(0), b)
        self.assertIs(s.pool.units[1][2], a)
        self.assertEqual((a.role, b.role, s.pool.modes[:2]), ("Race", "Practice", [2, 1]))
        twin = clone(s)
        self.assertEqual(s.to_dict(), twin.to_dict())
        self.assertEqual(twin.pool.current(0).serial, "08-3")
        self.assertEqual(twin.pool.units[1][2].km, 204.5)
        self.assertEqual(twin.pool.current(0).wear["Rods"], 0.31)
        self.assertEqual(twin.pool.units[1][2].block, 0.48)
        self.assertTrue(s.matches(twin.pool))
        self.assertFalse(s.matches(EnginePool()))

    def test_failed_units_cannot_be_fitted_by_exchange(self):
        s = self.stock
        s.pool.units[0][1].pump = 1
        for args in ((0, 1, 0), (1, 0, 1), (2, 0, 0), (0, -1, 1), (False, 1, 1), (0, 1, 3)):
            before = s.to_dict()
            self.assertTrue(s.exchange_issue(*args))
            with self.assertRaises(ValueError):
                s.exchange(*args)
            self.assertEqual(before, s.to_dict())
        s.exchange(0, 1, 2)
        self.assertEqual(s.pool.units[1][2].failure, "Oil pump failure")

    def test_only_completed_weekend_spends_fresh_time_and_money(self):
        s = self.stock
        result = s.pool.copy()
        result.work(0, 1, "Fit")
        result.modes[0] = 3
        u = result.current(0)
        u.km, u.overrevs, u.bearings = 12.4, 1, 0.57
        self.assertEqual(s.pool.current(0).km, 0)
        with self.assertRaises(ValueError):
            s.advance(result, 2)
        self.assertEqual(s.day, 0)
        s.advance(result, 1)
        self.assertEqual(s.day, 14)
        self.assertEqual((s.pool.funds[0], s.pool.minutes[0]), (BUDGET, MINUTES))
        self.assertEqual((s.pool.modes[0], s.pool.fitted[0]), (1, 1))
        self.assertEqual(s.pool.current(0).to_dict(), u.to_dict())
        u.km = 0
        self.assertEqual(s.pool.current(0).km, 12.4)
        self.assertFalse(s.matches(result))
        with self.assertRaises(ValueError):
            s.advance(result, 2)
        self.assertEqual(s.day, 14)

    def test_order_validation_is_atomic(self):
        s = self.stock
        s.pool.current(0).block = 0.6
        s.pool.units[0][1].block = 0.4
        for args in ((0, 0, "Rebuild"), (1, 1, "Rebuild"), (0, 2, "Other"), (2, 2, "Replace"),
                     (0, 3, "Replace"), (1, False, "Replace")):
            before = s.to_dict()
            with self.assertRaises(ValueError):
                s.order(*args)
            self.assertEqual(before, s.to_dict())
        self.assertEqual(s.quote(0, 1, "Rebuild", WORKS), (5, 7))
        self.assertEqual(s.order(0, 1, "Rebuild", WORKS), 5)
        before = s.to_dict()
        with self.assertRaises(ValueError):
            s.exchange(1, 2, 1)
        with self.assertRaises(ValueError):
            s.order(0, 1, "Replace", CUSTOMER)
        self.assertEqual(before, s.to_dict())
        s.advance(s.pool, 1)
        self.assertFalse(s.jobs)
        s.day = day_at(11)
        with self.assertRaisesRegex(ValueError, "last Grand Prix"):
            s.order(1, 1, "Replace", CUSTOMER)

    def test_customer_rebuild_spans_short_gap_and_preserves_metres(self):
        s = self.stock
        s.day = day_at(1)
        unit = s.pool.units[0][1]
        unit.block, unit.pump, unit.bearings = 0.39, 0.1, 0.06
        unit.km, unit.seconds, unit.overrevs = 188.4, 10802, 13
        unit.internals.damage("Pistons", 0.41)
        self.assertEqual(s.quote(0, 1, "Rebuild", CUSTOMER), (7, 10))
        s.order(0, 1, "Rebuild", CUSTOMER)
        self.assertEqual(s.pool.away, {unit.serial})
        self.assertEqual(s.jobs[0].due, 24)
        s.advance(s.pool, 2)
        self.assertEqual((s.day, s.pool.away), (21, {"07-2"}))
        next_round = clone(s)
        self.assertEqual(s.to_dict(), next_round.to_dict())
        next_round.advance(next_round.pool, 3)
        renewed = next_round.pool.units[0][1]
        self.assertEqual((renewed.serial, renewed.km, renewed.seconds, renewed.overrevs),
                         ("07-2", 188.4, 10802, 13))
        self.assertEqual(renewed.severity, 0)
        self.assertIn("Factory rebuild complete", renewed.history[-1])
        self.assertFalse(next_round.jobs)
        self.assertFalse(next_round.pool.away)
        next_round.pool.work(0, 1, "Fit")
        self.assertIs(next_round.pool.current(0), renewed)

    def test_unavailable_for_manual_service_delegation_and_emergency_recovery(self):
        s = self.stock
        for j in (1, 2):
            s.pool.units[0][j].block = 0.1
            s.order(0, j, "Rebuild")
            for job in ("Fit", "Engine"):
                with self.assertRaisesRegex(ValueError, "Away"):
                    s.pool.work(0, j, job)
        p = clone(s).pool
        p.current(0).pump = 1
        p.funds[0] = 0
        for stage in ROLES:
            p.begin(stage, delegate=True)
            self.assertEqual(p.current(0).serial, "07-1")
            self.assertFalse(p.current(0).failure)
        self.assertTrue(s.matches(p))
        p.units[0][2].block = 0
        self.assertFalse(s.matches(p))

    def test_replacement_arrives_with_new_identity_and_archives_the_actual_trade_in(self):
        s = self.stock
        deal = lookup(1967, "bellini")
        self.assertEqual(s.quote(0, 0, "Replace", deal), (deal.price, deal.days))
        self.assertEqual(s.order(0, 0, "Replace", deal), deal.price)
        self.assertFalse(s.pool.away)
        p = s.pool.copy()
        p.current(0).km = 18
        s.advance(p, 1)
        self.assertEqual(s.pool.current(0).serial, "07-1")
        self.assertFalse(s.retired)
        p = clone(s).pool
        p.current(0).km = 36
        s.advance(p, 2)
        twin = clone(s)
        self.assertEqual(s.to_dict(), twin.to_dict())
        self.assertEqual((s.retired[0].serial, s.retired[0].km), ("07-1", 36))
        self.assertEqual((s.pool.current(0).serial, s.pool.current(0).km), ("07-4", 0))
        self.assertIn("07-4", s.retired[0].history[-1])
        self.assertFalse(s.jobs)

    def test_replacement_numbers_do_not_recycle_after_sister_team_trades(self):
        s = self.stock
        for n in range(1, 5):
            for j in range(3):
                s.exchange(0, j, j)
                s.order(0, j, "Replace", WORKS)
            s.advance(s.pool, n)
            s = clone(s)
            self.assertEqual(len(s.retired), 3 * n)
        seen = [u.serial for row in s.pool.units for u in row] + [u.serial for u in s.retired]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(s.pool.units[0][2].serial, "07-15")

    def test_outstanding_orders_match_supplier_terms_at_time_of_purchase(self):
        s = self.stock
        s.order(0, 2, "Replace", lookup(1967, "bellini"))
        s.pool.current(2).block = 0.9
        lineup = (lookup(1967, "bellini"), lookup(1967, "westbrook"), WORKS)
        gp = s.pool.copy()
        before = gp.to_dict()
        s.advance(gp, 1, lineup)
        self.assertEqual(gp.to_dict(), before)
        self.assertEqual(len(s.jobs), 2)
        clone(s).validate_orders(lineup)
        for bad in (None, (WORKS, *lineup[1:]), (lineup[0], CUSTOMER, WORKS)):
            with self.assertRaises(ValueError):
                s.validate_orders(bad)
        raw = s.to_dict()
        raw["jobs"][0]["due"] += 1
        with self.assertRaises(ValueError):
            SeasonEngines.from_dict(raw).validate_orders(lineup)
        unsigned = SeasonEngines()
        unsigned.order(0, 2, "Replace")
        unsigned.validate_orders()

    def test_rivals_rebuild_and_replace_with_contract_lead_times(self):
        s = self.stock
        s.day = day_at(1)
        s.pool.current(2).block = 0.7
        s.pool.current(3).block = 0.42
        s.pool.current(4).block = 0.42
        s.pool.current(5).block = 1
        twin = clone(s)
        for stock in (s, twin):
            stock.advance(stock.pool, 2, (None, WORKS, CUSTOMER))
            self.assertEqual([stock.pool.units[i][0].severity for i in (2, 3, 4)], [0, 0, 0.42])
            self.assertEqual([job.serial for job in stock.jobs], ["12-1"])
            stock.advance(stock.pool, 3, (None, WORKS, CUSTOMER))
            self.assertEqual(stock.pool.current(5).serial, "12-4")
            self.assertEqual(stock.retired[0].serial, "12-1")
        self.assertEqual(twin.to_dict(), s.to_dict())

    def test_full_campaign_round_trips_and_legacy_fixed_stock(self):
        s = self.stock
        raw = s.pool.to_dict()
        self.assertNotIn("away", raw)
        self.assertEqual(EnginePool.from_dict(raw).to_dict(), raw)
        for n in range(1, len(GAPS) + 1):
            s.pool.begin("Race", delegate=True)
            for i in range(6):
                unit = s.pool.current(i)
                unit.km += 10
                unit.block = min(unit.block + 0.32, 1)
            s.advance(s.pool, n)
            self.assertEqual(s.day, day_at(n))
            self.assertEqual(clone(s).to_dict(), s.to_dict())
        self.assertFalse(s.jobs)
        self.assertEqual(sum(u.km for u in s.pool.units[0]), 120)

    def test_reject_corrupted_factory_orders_and_mismatched_trade_history(self):
        s = self.stock
        s.order(0, 0, "Replace", WORKS)
        s.advance(s.pool, 1)
        s.pool.units[1][2].block = 0.2
        s.order(1, 2, "Rebuild")
        raw = s.to_dict()
        self.assertEqual(clone(s).to_dict(), raw)
        for change in (
            lambda d: d.update(day=True),
            lambda d: d.update(day=16),
            lambda d: d.update(retired=[]),
            lambda d: d.update(extra=True),
            lambda d: d["retired"][0].update(serial="07-4"),
            lambda d: d["pool"].update(away=[]),
            lambda d: d["pool"].update(away=["07-4"]),
            lambda d: d["pool"].update(away=["08-3", "08-3"]),
            lambda d: d["pool"]["units"][0][2].update(serial="09-4"),
            lambda d: d["pool"]["units"][1][2].update(role="Practice"),
            lambda d: d["pool"]["units"][1][2].update(block=0),
            lambda d: d["pool"]["units"][0][2].update(serial="07-04"),
            lambda d: d["jobs"].append(d["jobs"][0]),
            lambda d: d["jobs"][0].update(kind="Replace"),
            lambda d: d["jobs"][0].update(cost=-2),
            lambda d: d["jobs"][0].update(due=13),
            lambda d: d["jobs"][0].update(due=23),
            lambda d: d["jobs"][0].update(serial="07-1"),
        ):
            invalid = deepcopy(raw)
            change(invalid)
            with self.assertRaises(ValueError):
                SeasonEngines.from_dict(invalid)
