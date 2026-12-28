"""Season development, supplier lead times and engine-specific installation."""

import json
import unittest

from downforce.career import Career
from downforce.engine_lab import FIT_COST, TEST_COST, build_terms
from downforce.engine_tuning import Tune
from tests.test_career import finish, register
from tests.test_championship import race
from tests.test_era_career import winter

PROTOTYPE = Tune(1, 1, 0)


def reload_career(c):
    loaded = Career._decode(json.dumps(c.to_dict(), allow_nan=False))
    assert loaded.to_dict() == c.to_dict()
    return loaded


class DevelopmentTests(unittest.TestCase):
    def test_winter_test_and_build_are_separate_from_fitting(self):
        c = Career(142)
        initial, stock = c.funds, c.stock.to_dict()
        test = c.test_engine(PROTOTYPE)
        self.assertEqual(c.funds, initial - TEST_COST)
        self.assertEqual(c.stock.to_dict(), stock)
        c.commission_engine(test)
        self.assertFalse(c.lab.pending)
        self.assertEqual(c.stock.to_dict(), stock)
        self.assertEqual(c.lab.specs, [Tune(), PROTOTYPE])
        unit = c.stock.pool.current(0)
        unit.block, unit.km = 0.29, 45.0
        c.fit_spec(0, 0, 1)
        self.assertEqual((unit.spec, unit.block, unit.km), ("B", 0.29, 45))
        self.assertEqual(c.funds, initial - TEST_COST - build_terms(c, PROTOTYPE)[0] - FIT_COST)
        self.assertEqual(c.stock.pool.current(1).spec, "A")
        c = reload_career(c)
        self.assertEqual(c.lab.proofs[0].report, test.report)
        with self.assertRaises(ValueError):
            c.sign_supplier("hartwell")
        with self.assertRaises(ValueError):
            c.fit_spec(0, 0, 1)
        c.fit_spec(0, 0, 0)
        self.assertEqual(c.stock.pool.current(0).tune, Tune())

    def test_second_build_does_not_overwrite_first_or_rewrite_old_pulls(self):
        c = Career(1066)
        first = c.test_engine(PROTOTYPE)
        c.commission_engine(first)
        c.fit_spec(0, 0, 1)
        c.develop("engine")
        second = c.test_engine(Tune(-1, 0, -2))
        c.commission_engine(second)
        c.fit_spec(1, 0, 2)
        for _ in range(17):
            c.test_engine(Tune(0, 1, 0))
        c = reload_career(c)
        self.assertEqual(len(c.lab.tests), 16)
        self.assertEqual(c.lab.proofs, [first, second])
        self.assertEqual(first.base_hp + 8, second.base_hp)
        self.assertEqual([c.stock.pool.current(i).spec for i in (0, 1)], ["B", "C"])

    def test_reject_failed_diagnostic_unfunded_and_stale_requests(self):
        c = Career(2)
        for test in (c.test_engine(Tune(2, 2, 2)), c.test_engine(PROTOTYPE, 0), c.test_engine(Tune())):
            before = json.dumps(c.to_dict())
            with self.assertRaises(ValueError):
                c.commission_engine(test)
            self.assertEqual(json.dumps(c.to_dict()), before)
        test = c.test_engine(PROTOTYPE)
        c.sign_supplier("adler")
        with self.assertRaises(ValueError):
            c.commission_engine(test)
        current = c.test_engine(PROTOTYPE)
        c.develop("reliability")
        with self.assertRaises(ValueError):
            c.commission_engine(current)
        c = reload_career(c)
        trial = c.test_engine(PROTOTYPE)
        c.funds = c.reserved
        with self.assertRaises(ValueError):
            c.test_engine(PROTOTYPE)
        with self.assertRaises(ValueError):
            c.commission_engine(trial)
        self.assertEqual(c.available, 0)

    def test_works_and_customer_delivery_windows(self):
        for key, wait in (("bellini", 2), ("bellini-w", 1)):
            c = Career(42)
            c.sign_supplier(key)
            register(c)
            test = c.test_engine(PROTOTYPE)
            c.commission_engine(test)
            self.assertEqual(c.lab.pending.due, wait)
            for _ in range(wait):
                c = reload_career(c)
                with self.assertRaises(ValueError):
                    c.fit_spec(0, 0, 1)
                gp, q = race(c.season)
                gp.race.done = False
                with self.assertRaises(ValueError):
                    c.record(gp, q)
                self.assertEqual(c.lab.specs, [Tune()])
                gp.race.done = True
                c.record(gp, q)
            self.assertIsNone(c.lab.pending)
            c.fit_spec(0, 0, 1)
            c.order_engine(0, 0, "Replace")
            with self.assertRaises(ValueError):
                c.fit_spec(0, 0, 0)
            while c.stock.jobs:
                c.record(*race(c.season))
            self.assertEqual(c.stock.pool.current(0).tune, test.tune)
            self.assertEqual(c.stock.retired[0].tune, test.tune)
            c.exchange_engines(0, 0, 2)
            self.assertEqual(c.stock.pool.units[1][2].spec, "B")
            finish(c)
            self.assertTrue(any(u.revision for u in c.stock.pool.units[2]))
            c.advance()
            c = reload_career(c)
            self.assertEqual(c.lab.specs, [Tune()])
            self.assertEqual(c.history[0].season.stock.pool.units[1][2].spec, "B")
            self.assertEqual(c.history[0].laboratory["proofs"][0], test.to_dict())

    def test_season_cutoff_and_suspended_round(self):
        c = Career(1)
        c.sign_supplier("hartwell")
        built = c.test_engine(PROTOTYPE)
        c.commission_engine(built)
        register(c)
        other = c.test_engine(Tune(-1))
        c.season.checkpoint = {"round": 1}
        for act in (lambda: c.test_engine(PROTOTYPE), lambda: c.commission_engine(other),
                    lambda: c.fit_spec(1, 0, 1)):
            with self.assertRaises(ValueError):
                act()
        c.season.checkpoint = None
        for _ in range(10):
            c.record(*race(c.season))
        with self.assertRaises(ValueError):
            c.commission_engine(other)

    def test_approved_design_locks_turbo_until_winter(self):
        c = winter(1988)
        c.set_turbo(True)
        c.commission_engine(c.test_engine(Tune(-1)))
        with self.assertRaises(ValueError):
            c.set_turbo(False)
        self.assertTrue(reload_career(c).lab.proofs[0].report.peak.boost > 0)

    def test_reject_unproven_or_corrupt_parts(self):
        c = Career(4)
        c.commission_engine(c.test_engine(PROTOTYPE))
        c.fit_spec(0, 1, 1)
        for edit in (
            lambda d: d.pop("engine_lab"),
            lambda d: d["engine_lab"]["proofs"][0].update(mode=0),
            lambda d: d["engine_lab"]["proofs"][0]["tune"].update(cam=True),
            lambda d: d["engine_lab"]["proofs"][0].update(engine=7),
            lambda d: d["season"]["engine_stock"]["pool"]["units"][0][1].update(revision=4),
            lambda d: d["season"]["engine_stock"]["pool"]["units"][0][1]["tune"].update(cam=0),
        ):
            data = json.loads(json.dumps(c.to_dict()))
            edit(data)
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(data))
