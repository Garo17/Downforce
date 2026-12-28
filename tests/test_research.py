"""Funding, main works conflicts, trials, annual renewal and save integrity."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from downforce.career import Career
from downforce.factory import STUDIES
from downforce.research import Research, brief, propose
from tests.test_career import finish, register
from tests.test_championship import race

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


def reload(c):
    return Career._decode(json.dumps(c.to_dict()))


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.c = Career(331, "Wren Racing", weather="dry")
        self.r = self.c.research

    def test_winter_price_and_results_survive_staff_changes_and_reload(self):
        c, r = self.c, self.r
        cash = c.funds
        safe, bold = (propose(c, 2, method) for method in (0, 1))
        self.assertLess(safe.risk, bold.risk)
        self.assertLess(safe.upside, bold.upside)
        self.assertGreater(bold.target(c.year).hp, safe.target(c.year).hp)
        r.fund(c, bold)
        self.assertEqual(c.funds, cash - bold.cost)
        self.assertEqual(c.factory.teams[2].knowledge, 5)
        self.assertEqual(c.technical.designer.projects, 1)
        self.assertFalse(c.pending)
        self.assertEqual(r.studies[2].ready, 1)
        self.assertRaises(ValueError, r.fund, c, propose(c, 2, 0))
        c.manage_factory("hire", 2, 2)
        self.assertGreater(propose(c, 2, 1).skill, bold.skill)
        other = reload(c)
        self.assertEqual(other.research, r)
        self.assertEqual(other.research.studies[2].plan, bold)
        self.assertEqual(other.research.studies[2].modification(other), r.studies[2].modification(c))

    def test_reserves_stale_terms_locked_weekend_and_season_end(self):
        c, r = self.c, self.r
        r.fund(c, propose(c, 3, 0))
        plan = propose(c, 1, 0)
        c.manage_factory("hire", 1, 2)
        self.assertRaises(ValueError, r.fund, c, plan)
        register(c)
        plan = propose(c, 1, 0)
        cash = c.funds
        c.funds = c.reserved + plan.cost - 1
        self.assertRaises(ValueError, r.fund, c, plan)
        c.funds = cash
        c.season.checkpoint = {}
        for _ in range(2):
            self.assertRaises(ValueError, r.fund, c, plan)
            self.assertRaises(ValueError, r.fit, c, 0, 3)
            self.assertRaises(ValueError, r.track_test, c, 3, CIRCUITS)
            c.season.checkpoint = None
            if not c.season.complete:
                finish(c)
                plan = propose(c, 1, 0)
        self.assertIsNone(r.studies[1])
        self.assertEqual(r.fitted, [None, None])

    def test_workshop_shares_slots_and_all_affected_departments(self):
        c, r = self.c, self.r
        c.manage_factory("upgrade", 0)
        register(c)
        r.fund(c, propose(c, 3, 1))
        self.assertIsNone(c.due_round("chassis"))
        self.assertTrue(c.blockers("chassis"))
        self.assertRaises(ValueError, c.develop, "chassis")
        self.assertEqual(c.due_round(STUDIES[3]), 3)
        c.develop("engine")
        self.assertRaises(ValueError, r.fund, c, propose(c, 4, 0))
        self.assertRaises(ValueError, r.fit, c, 0, 3)
        c.record(*race(c.season))
        c = reload(c)
        self.assertEqual(len(c.factory.jobs), 2)
        self.assertIn("Research", c.factory_status(3))
        c.record(*race(c.season))
        self.assertEqual(c.research.studies[3].ready, 3)
        self.assertEqual(c.designs[0].engine, 1)
        self.assertEqual(c.technical.director.projects, 2)
        self.assertFalse(c.pending)
        self.assertEqual(reload(c).research, c.research)

    def test_sign_off_requires_a_finish_and_does_not_install_automatically(self):
        c, r = self.c, self.r
        r.fund(c, propose(c, 0, 1))
        r.fit(c, 1, 0)
        register(c)
        self.assertRaises(ValueError, r.fit, c, 0, 0)
        self.assertLess(c.design_for(1).kg, c.design_for(0).kg)
        gp, grid = race(c.season)
        gp.designs = tuple(c.designs)
        self.assertRaises(ValueError, c.record, gp, grid)
        self.assertFalse(c.season.records)
        c.record(*race(c.season, (0, 2, 3, 4, 5, 1), (1,)))
        self.assertFalse(r.studies[0].proven)
        self.assertRaises(ValueError, r.fit, c, 0, 0)
        wear = c.design_for(1).wear
        c.record(*race(c.season))
        self.assertEqual((r.studies[0].tester, r.studies[0].proven), (1, 2))
        self.assertAlmostEqual(c.design_for(1).wear, wear - 0.03)
        self.assertIs(c.design_for(0), c.designs[0])
        r.fit(c, 0, 0)
        self.assertEqual(c.design_for(0), c.design_for(1))
        self.assertEqual(reload(c).season.race_options(), c.season.race_options())
        for i in (0, 1):
            r.fit(c, i, None)
        self.assertEqual(c.season.race_options()["designs"], tuple(c.designs))

    def test_controlled_laps_pay_once_and_leave_car_choice_alone(self):
        c, r = self.c, self.r
        r.fund(c, propose(c, 2, 1))
        r.fit(c, 0, 2)
        before, funds = c.design_for(0), c.funds
        trial = r.track_test(c, 2, CIRCUITS)
        self.assertRaises(ValueError, r.validate, c, 2, trial)
        self.assertEqual(c.funds, funds)
        while not trial.run_slice(0.25):
            pass
        r.validate(c, 2, trial)
        self.assertLess(r.studies[2].test.delta, 0)
        self.assertAlmostEqual(c.design_for(0).wear, before.wear - 0.04)
        self.assertEqual(c.design_for(0).hp, before.hp)
        self.assertEqual(c.design_for(1), c.designs[0])
        self.assertRaises(ValueError, r.validate, c, 2, trial)
        self.assertEqual(c.funds, funds - 4)
        self.assertEqual(reload(c).research, r)

    def test_retooling_retains_expertise_and_archive_but_reopens_every_brief(self):
        c, r = self.c, self.r
        r.fund(c, propose(c, 4, 0))
        r.fit(c, 0, 4)
        register(c)
        finish(c)
        c.advance()
        self.assertEqual(reload(c).research, Research())
        self.assertEqual(c.factory.teams[4].knowledge, 5)
        self.assertEqual(c.technical.director.projects, 1)
        self.assertNotEqual(brief(1967, 0), brief(c.year, 0))
        self.assertNotEqual(brief(1967, 1), brief(1990, 1))

    def test_late_build_and_invalid_orders_do_not_spend(self):
        c, r = self.c, self.r
        register(c)
        for _ in range(10):
            c.record(*race(c.season))
        funds = c.funds
        self.assertRaises(ValueError, r.fund, c, propose(c, 1, 1))
        self.assertRaises(ValueError, r.fund, c, replace(propose(c, 1, 0), skill=100))
        self.assertRaises(ValueError, propose, c, -1, 0)
        self.assertRaises(ValueError, r.fit, c, 2, None)
        self.assertEqual(c.funds, funds)
        self.assertFalse(c.pending)

    def test_corrupt_or_missing_research_records(self):
        c, r = self.c, self.r
        old = c.to_dict()
        del old["research"]
        self.assertEqual(Career._decode(json.dumps(old)).research, Research())
        register(c)
        r.fund(c, propose(c, 0, 1))
        raw = c.to_dict()
        del raw["research"]
        self.assertRaises(ValueError, Career._decode, json.dumps(raw))
        for _ in range(2):
            c.record(*race(c.season))
        r.fit(c, 0, 0)
        for field, bad in (("ready", 0), ("proven", 1), ("tester", 0), ("test", {})):
            raw = c.to_dict()
            raw["research"]["studies"][0][field] = bad
            self.assertRaises(ValueError, Career._decode, json.dumps(raw))
        for fit in ([0, 0], [3, None], [None], [False, 0], [None, -1]):
            raw = c.to_dict()
            raw["research"]["fitted"] = fit
            self.assertRaises(ValueError, Career._decode, json.dumps(raw))

