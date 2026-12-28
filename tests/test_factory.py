"""Economy, labour and active projects across career saves and winter breaks."""

import json
import unittest

from downforce.career import PRIZES, SPONSOR, Career
from downforce.factory import Factory
from tests.test_career import finish, register
from tests.test_championship import race
from tests.test_era_career import lock, winter


def reopen(c):
    return Career._decode(json.dumps(c.to_dict()))


class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.c = Career(331, "Wren Racing", laps=1, weather="dry", reliability="off")

    def test_payroll_is_reserved_then_settled_once(self):
        c = self.c
        self.assertEqual((c.factory.annual, c.factory.overhead), (15, 0))
        cash, free = c.funds, c.available
        plan = c.factory_plan("hire", 2, 2)
        self.assertEqual((plan.cost, plan.annual), (10, 18))
        self.assertEqual(c.funds, cash)
        c.manage_factory("hire", 2, 2)
        self.assertEqual(c.available, free - 13)
        c.manage_factory("upgrade", 0)
        self.assertEqual(c.available, free - 46)
        self.assertEqual(c.funds, cash - 42)
        register(c)
        c.develop("engine")
        self.assertEqual(c.pending, ("engine", 1))
        finish(c)
        director = c.technical
        self.assertEqual(c.due, 30 + 20 + 2 * 12 + 4)
        balance = c.funds - c.due
        self.assertEqual(c.review().balance, balance)
        c.advance()
        c = reopen(c)
        self.assertEqual(c.history[0].balance, balance)
        self.assertEqual(c.funds, SPONSOR + PRIZES[0] + min(100, balance))
        self.assertEqual(c.technical, director)
        self.assertEqual(c.factory.slots, 2)
        self.assertEqual(c.factory.teams[2].staff, [1, 1, 1])
        self.assertEqual(c.factory.teams[2].knowledge, 5)
        self.assertEqual(c.factory.teams[2].fatigue, 0)
        self.assertEqual(c.factory.overhead, 4)

    def test_locked_and_unaffordable_actions_are_atomic(self):
        c = self.c
        c.funds = c.reserved + 10
        for args in (("hire", 1, 2), ("upgrade", 0), ("dismiss", 2, 2), ("move", 0, 1, 0)):
            before = c.to_dict()
            with self.assertRaises(ValueError):
                c.manage_factory(*args)
            self.assertEqual(c.to_dict(), before)
        c.funds = 345
        register(c)
        for kind in ("hire", "dismiss", "upgrade"):
            self.assertIn("winter", c.factory_plan(kind, 1).issue)
        c.season.checkpoint = {"round": 1}
        with self.assertRaisesRegex(ValueError, "weekend"):
            c.manage_factory("move", 1, 1, 2)

    def test_grades_capacity_morale_and_dismissal(self):
        c = self.c
        for _ in range(4):
            c.manage_factory("hire", 1)
        self.assertEqual(c.factory.count, c.factory.capacity)
        self.assertIn("office", c.factory_plan("hire", 4).issue)
        wages = c.factory.annual
        morale = c.factory.teams[1].morale
        c.manage_factory("dismiss", 1)
        self.assertLess(c.factory.teams[1].morale, morale)
        self.assertEqual(c.factory.annual, wages - 1)
        c.manage_factory("move", 0, 1, 3)
        self.assertEqual(c.factory.teams[3].staff, [1, 2, 0])
        with self.assertRaisesRegex(ValueError, "at least one"):
            c.manage_factory("dismiss", 0)
        self.assertEqual(c.factory, reopen(c).factory)

    def test_equipment_targets_the_correct_department_and_respects_the_era(self):
        for i, targets in enumerate(((0, 1, 2, 3, 4), (1, 2), (1,), (4,), (0,), (2,), (3,))):
            with self.subTest(facility=i):
                f = Factory()
                upgraded, plan = f.proposal("upgrade", i, 0, 0, 1967)
                self.assertFalse(plan.issue)
                self.assertEqual(tuple(k for k in range(5) if upgraded.rate(k) > f.rate(k)), targets)
        c = self.c
        c.manage_factory("upgrade", 0)
        c.manage_factory("upgrade", 0)
        self.assertIn("1978", c.factory_plan("upgrade", 0).issue)
        later = winter(1988)
        for step in range(4):
            later.manage_factory("upgrade", 0)
            if step < 3:
                lock(later)
                finish(later)
                later.advance()
        self.assertEqual((later.factory.capacity, later.factory.slots), (210, 4))
        self.assertIn("maximum", later.factory_plan("upgrade", 0).issue)
        self.assertEqual(reopen(later).factory, later.factory)

    def test_parallel_builds_lock_prices_across_other_deliveries(self):
        c = self.c
        c.manage_factory("upgrade", 0)
        c.manage_factory("upgrade", 0)
        c.sign(0, 0, 30, 0, 2)
        c.sign(1, 1, 30, 0, 2)
        c.register()
        c.develop("chassis", "twin")
        with self.assertRaisesRegex(ValueError, "department"):
            c.develop("chassis")
        c.develop("engine", "fast")
        c.develop("reliability")
        self.assertEqual(len(c.factory.jobs), 3)
        funds = c.funds
        c.record(*race(c.season))
        c = reopen(c)
        self.assertEqual((c.designs[0].hp, c.designs[0].kg), (448, 600))
        self.assertEqual(len(c.factory.jobs), 2)
        self.assertEqual(c.technical.designer.projects, 1)
        c.record(*race(c.season))
        self.assertIsNone(c.pending)
        self.assertEqual(c.designs[0].kg, 592)
        self.assertEqual(c.designs[0].reliability, 1)
        self.assertEqual(c.funds, funds)
        self.assertEqual(c.technical.designer.projects, 3)
        self.assertEqual([t.knowledge for t in c.factory.teams], [0, 5, 5, 5, 5])

    def test_moves_keep_progress_and_predict_the_exact_finish(self):
        c = self.c
        register(c)
        c.develop("engine")
        c.record(*race(c.season))
        done = c.factory.jobs[0].done
        self.assertGreater(done, 0)
        self.assertGreater(c.factory.teams[2].fatigue, 0)
        plan = c.factory_plan("move", 2, 1, 0)
        self.assertIn("Engine R03 >", plan.forecast)
        c.manage_factory("move", 2, 1, 0)
        self.assertEqual(c.factory.jobs[0].done, done)
        due = c.due_round("engine")
        self.assertGreater(due, 3)
        while c.pending:
            self.assertEqual(c.due_round("engine"), due)
            c.record(*race(c.season))
            c = reopen(c)
        self.assertEqual(due, len(c.season.records) + 1)
        fatigue = c.factory.teams[2].fatigue
        c.record(*race(c.season))
        self.assertLess(c.factory.teams[2].fatigue, fatigue)

    def test_suspension_can_change_the_chassis_schedule(self):
        c = self.c
        register(c)
        c.develop("chassis")
        self.assertEqual(c.factory_status(3), c.factory_status(1))
        c.manage_factory("move", 3, 1, 4)
        self.assertGreater(c.due_round("chassis"), 3)
        self.assertIsNone(c.due_round("engine"))

    def test_transfers_cannot_strand_orders_over_the_winter(self):
        c = self.c
        register(c)
        for _ in range(9):
            c.record(*race(c.season))
        c.develop("engine")
        self.assertEqual(c.due_round("engine"), 12)
        with self.assertRaisesRegex(ValueError, "last race"):
            c.manage_factory("move", 2, 1, 0)
        finish(c)
        self.assertFalse(c.factory.jobs)
        self.assertEqual(c.designs[0].hp, 448)

    def test_career_without_a_factory_preserves_the_promised_fit_round(self):
        for method in ("standard", "fast", "twin"):
            c = Career(331)
            register(c)
            c.develop("engine", method)
            if method != "fast":
                c.record(*race(c.season))
            legacy = c.to_dict()
            del legacy["factory"]
            loaded = Career._decode(json.dumps(legacy))
            self.assertEqual(loaded.pending, c.pending)
            self.assertEqual(loaded.available, c.available)
            loaded.record(*race(loaded.season))
            self.assertEqual(loaded.designs[0].engine, 2 if method == "twin" else 1)
            self.assertIsNone(loaded.pending)

    def test_bad_factory_records_and_duplicate_jobs_fail_load(self):
        c = self.c
        c.manage_factory("upgrade", 0)
        register(c)
        c.develop("engine")
        for edit in (
            lambda f: f["teams"][0]["staff"].pop(),
            lambda f: f["teams"][1].update(fatigue=True),
            lambda f: f["teams"][2].update(knowledge=101),
            lambda f: f["teams"][3].update(staff=[0, 0, 0]),
            lambda f: f["levels"].__setitem__(3, 4),
            lambda f: f["jobs"].append(f["jobs"][0]),
            lambda f: f["jobs"][0].update(done=200),
            lambda f: f["jobs"][0]["quote"].update(cost=1),
            lambda f: f["jobs"][0].update(part="unknown"),
        ):
            raw = c.to_dict()
            edit(raw["factory"])
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
