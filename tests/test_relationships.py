"""Rivalries, disputed team orders and promises carried between weekends."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce import relationships as rel
from downforce.championship import Season
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.track import Track
from tests import test_weekend


class TeamHistory(unittest.TestCase):
    def test_grid_is_detached_and_symmetric(self):
        data = rel.exhibition()
        h = rel.History(data)
        self.assertEqual(len(h.pairs), 15)
        self.assertIs(h.pair(2, 0), h.pair(0, 2))
        self.assertEqual(h.pair(2, 0).bond, "Sporting rivals")
        self.assertEqual(h.pair(1, 0).bond, "Fierce rivals")
        h.pair(2, 0).contact()
        h.trust[0] = 1
        self.assertEqual(data, rel.exhibition())

    def test_winter_uses_market_ids_and_cools_absent_pairs(self):
        def season(ids, source):
            return SimpleNamespace(contracts=[{"driver": d} for d in ids],
                                   season=SimpleNamespace(relationship_setup=source))

        years = [season("abcdef", rel.exhibition()), season("afcdge", rel.History().record())]
        deals = [SimpleNamespace(driver=d) for d in "fadbgh"]
        current = rel.History(rel.winter(years, deals))
        self.assertAlmostEqual(current.pair(1, 3).rivalry, 0.84 * 0.8**2)
        self.assertEqual(current.pair(1, 3).clashes, 2)
        self.assertEqual(current.trust[3], rel.INITIAL)
        self.assertEqual(current.pair(1, 5), rel.Pair())
        self.assertEqual(current.pair(1, 2), rel.Pair())
        same = rel.History(rel.winter(years[:1], deals))
        self.assertAlmostEqual(same.trust[1], rel.INITIAL + (0.15 - rel.INITIAL) * 0.78)

    def test_season_archive_and_legacy_default(self):
        s = Season(1994)
        self.assertIsNone(Season.from_dict(s.to_dict()).relationship_setup)
        s.relationship_setup = rel.exhibition()
        data = s.to_dict()
        self.assertEqual(Season.from_dict(data).relationship_setup, rel.exhibition())
        data["relationships"]["pairs"][0]["assists"] = -1
        with self.assertRaises(ValueError):
            Season.from_dict(data)


class TeamOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def create(self, setup=None):
        return GrandPrix(self.practice, 3, 1994, reliability="off", relationship_setup=setup)

    def setUp(self):
        self.gp = self.create()
        self.r = self.gp.relationships
        self.w = SimpleNamespace(phase="live", gp=self.gp)

    def swap(self, i):
        gp = self.gp
        other = 1 - i
        gp.race.distance[i], gp.race.distance[other] = 100, 97
        gp._orders()
        self.assertEqual(self.r.engaged, i)
        gp.race.distance[other] = 108
        gp.race.order[:2] = [other, i]
        gp._orders()

    def test_order_refusal_and_talk_once_per_driver(self):
        gp = self.w.gp = self.create(rel.exhibition())
        r = gp.relationships
        for job in ("hold", "yield"):
            gp.order(0, job)
            gp.order(0, job)
            self.assertEqual(gp.tactics[0], "race")
            self.assertEqual(r.signal[0], "refuse_" + job)
        self.assertEqual(r.serial[0], 2)
        rel.order(self.w, 0, "talk")
        rel.order(self.w, 0, "talk")
        self.assertAlmostEqual(r.trust[0], 0.33)
        self.assertEqual(r.talked, [True, False])
        self.assertTrue(rel.available(self.w, 1, "talk"))
        rel.order(self.w, 0, "loan")
        self.assertEqual(r.loan, 0)

    def test_talk_changes_advice_under_pressure(self):
        responses = []
        for trust in (0, 1):
            m = self.create().cars[0].mind
            m.pressure = 0.9
            m.tell("press", trust)
            responses.append(m.response)
        self.assertEqual(responses, ["Reluctant", "Understood"])

    def test_loan_requires_a_physical_pass_and_a_return(self):
        g, r = self.gp, self.r
        original = g.race.order.copy()
        rel.order(self.w, 0, "loan")
        self.assertEqual(g.race.order, original)
        self.assertEqual((r.loan, r.owed), (0, -1))
        self.assertFalse(rel.available(self.w, 1, "return"))
        self.swap(0)
        self.assertEqual((r.loan, r.owed), (-1, 1))
        self.assertTrue(rel.available(self.w, 1, "return"))
        r.trust[1] = 0
        rel.order(self.w, 1, "return")
        self.assertFalse(r.settled)
        self.swap(1)
        self.assertEqual(r.signal[:2], ["kept", "returned"])
        self.assertGreater(r.trust[0], rel.INITIAL)
        self.assertTrue(r.settled)
        self.assertFalse(rel.available(self.w, 0, "loan"))

    def test_cancel_before_the_pass_costs_nothing(self):
        rel.order(self.w, 0, "loan")
        rel.order(self.w, 0, "race")
        self.assertEqual((self.r.loan, self.r.owed, self.r.signal[0]), (-1, -1, "cancelled"))
        self.assertEqual(self.r.record(), rel.History().record())

    def test_pit_lane_pass_does_not_count(self):
        g = self.gp
        g.order(0, "yield", loan=True)
        g.race.distance[:2] = [100, 93]
        g._orders()
        self.assertEqual(self.r.engaged, 0)
        g.pits.visits[1] = object()
        g._orders()
        g.pits.visits[1] = None
        g.race.distance[1] = 110
        g._orders()
        self.assertEqual((self.r.owed, self.r.loan), (-1, -1))
        self.assertEqual(self.r.given, [0, 0])

    def test_broken_promise_scored_once_at_the_flag(self):
        g, r = self.gp, self.r
        g.order(0, "yield", loan=True)
        self.swap(0)
        mood = g.cars[0].mind.morale
        g.race.active = ()
        r.check_promise(g)
        r.check_promise(g)
        self.assertEqual(r.signal[:2], ["broken", "missed"])
        self.assertAlmostEqual(r.trust[0], rel.INITIAL - 0.36)
        self.assertLess(g.cars[0].mind.morale, mood)
        self.assertGreater(r.pair(0, 1).rivalry, 0.35)

    def test_classified_ahead_without_a_return_call(self):
        self.gp.order(0, "yield", loan=True)
        self.swap(0)
        self.gp.race.active = ()
        self.gp.race.order[:2] = [0, 1]
        self.r.check_promise(self.gp)
        self.assertEqual(self.r.signal[0], "kept")

    def test_retirement_voids_outstanding_loan(self):
        self.gp.order(0, "yield", loan=True)
        self.swap(0)
        self.gp.race.retire(0)
        self.r.check_promise(self.gp)
        self.assertEqual(self.r.owed, -1)
        self.assertEqual(self.r.signal[:2], ["cancelled"] * 2)
        self.assertEqual(self.r.trust, [rel.INITIAL] * 6)

    def test_permanent_swap_costs_trust(self):
        self.gp.order(0, "yield")
        self.swap(0)
        self.assertLess(self.r.trust[0], rel.INITIAL)
        self.assertEqual(self.r.owed, -1)
        self.assertEqual(self.r.pair(0, 1).assists, 1)

    def test_overlapping_duels_and_contact_cooldown(self):
        g, r = self.gp, self.r
        g.race.elapsed = 12
        g.race.distance[:] = [100, 400, 110, 420, 700, 300]
        for c in g.cars:
            c.heading = 0
            c.vx = 30
        for _ in range(15):
            r.sample(g)
        self.assertEqual((r.pair(0, 2).battles, r.pair(1, 3).battles), (1, 1))
        self.assertGreater(r.pair(0, 2).respect, 0.5)
        g._incident((0, 2), "Contact", True)
        g._incident((0, 2), "Contact", True)
        self.assertEqual(r.pair(0, 2).clashes, 1)
        self.assertLess(r.pair(0, 2).respect, 0.5)
        g.pits.visits[2] = object()
        r.sample(g)
        self.assertEqual(r.battle[0], -1)

    def test_rival_only_changes_style_and_pressure_when_near(self):
        r = rel.Relations(rel.exhibition())
        self.assertEqual((r.style(0, 1), r.pressure(0)), (1, 0))
        r.battle[0] = 1
        self.assertEqual(r.style(0, 1), 2)
        self.assertGreater(r.pressure(0), 0.15)
        r.battle[1] = 4
        self.assertEqual(r.style(1, 1), 0)

    def test_sign_off_rewards_close_finish_on_same_lap_only(self):
        result = SimpleNamespace(finish=[80, 81, 85, 86, 87, None], order=list(range(6)), laps=[3, 3, 3, 3, 2, 1])
        stored = rel.History(self.r.after_race(result))
        self.assertAlmostEqual(stored.pair(0, 1).rivalry, 0.18)
        self.assertAlmostEqual(stored.pair(0, 2).rivalry, 0.10)
        self.assertEqual(stored.pair(3, 4).rivalry, 0)
        self.assertEqual(self.r.record(), rel.History().record())

    def test_resume_pending_and_completed_swaps(self):
        rel.order(self.w, 0, "loan")
        for stage in ("agreed", "owed", "returned"):
            with self.subTest(stage=stage):
                other = self.create()
                saved = json.loads(json.dumps(snapshot(self.gp), allow_nan=False))
                restore(other, saved)
                self.assertEqual(snapshot(other), saved)
            if stage == "agreed":
                self.swap(0)
            elif stage == "owed":
                rel.order(self.w, 1, "return")
                self.swap(1)

    def test_bad_state_rejected_before_mutation_and_legacy_defaults(self):
        saved = snapshot(self.gp)
        for key, bad in (("loan", 0), ("engaged", True), ("owed", 1), ("talked", [1, 0]),
                         ("trust", [float("nan")] * 6), ("pairs", []), ("battle", [0] * 6)):
            data = deepcopy(saved)
            data["relationships"][key] = bad
            with self.subTest(key), self.assertRaises(ValueError):
                restore(self.gp, data)
            self.assertEqual(saved, snapshot(self.gp))
        with self.assertRaises(ValueError):
            restore(self.create(rel.exhibition()), saved)
        del saved["relationships"]
        self.r.contact(0, 1)
        restore(self.gp, saved)
        self.assertEqual(self.gp.relationships.to_dict(), rel.Relations().to_dict())


class TeamPanel(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp

    def test_broken_promise_is_audible_over_the_result(self):
        d = self.d
        d.classic = True
        d.start()
        gp = d.gp
        gp.relationships.owed = 1
        gp.relationships.given[0] = 1
        gp.race.order[:] = [1, 0, 2, 3, 4, 5]

        def cross_line():
            gp.race.active = ()
            gp.relationships.check_promise(gp)

        motor = Mock()
        with patch.object(gp, "step", side_effect=cross_line), patch("downforce.pit_wall.results"):
            d.update(0.02, motor, False)
        self.assertEqual(d.phase, "result")
        # A race commentator may finish a line before yielding the channel.
        for _ in range(100):
            d.update(0.1, motor, False)
            sent = motor.update.call_args
            if sent and sent.kwargs.get("radio"):
                break
        self.assertEqual(sent.kwargs["radio"].text, "SEVEN, WE HAD A DEAL.")
        d.update(10, motor, False)
        self.assertIsNone(d.final_reply)
        self.assertIsNone(d.radio.active)

    def test_garage_exhibition_and_live_orders(self):
        a = self.app
        a.action("garage")
        settings = a.gp_weather, a.gp_reliability, a.gp_laps
        a.key(pg.K_PAGEUP)
        d = a.desk
        self.assertEqual((d.menu, d.era.year), ("relations", 1989))
        self.assertIsNone(d.season)
        a.key(pg.K_ESCAPE)
        a.key(pg.K_r)
        self.assertTrue(a.practice.done.wait(60))
        a.update(0, {})
        a.key(pg.K_PAGEUP)
        a.action("relations-yield-0")
        self.assertEqual(d.gp.relationships.signal[0], "refuse_yield")
        a.action("relations-talk-0")
        a.action("relations-loan-0")
        self.assertEqual(d.gp.relationships.loan, 0)
        a.action("mind")
        self.assertEqual(d.menu, "mind")
        a.action("relations")
        self.assertEqual(d.menu, "relations")
        a.key(pg.K_ESCAPE)
        self.assertFalse(d.menu)
        a.action("garage")
        self.assertEqual((a.gp_weather, a.gp_reliability, a.gp_laps), settings)
