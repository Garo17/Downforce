"""Hierarchy, private agreements and political consequences in the live simulation."""
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pygame as pg

from downforce import politics
from downforce.career import Career
from downforce.championship import Season
from downforce.engine_pool import EnginePool
from downforce.engine_tuning import Tune
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.strategy import Stop
from downforce.track import Track
from tests import test_weekend

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def wall(gp):
    return SimpleNamespace(gp=gp, phase="live")


def career():
    c = Career(142)
    c.sign(0, 0, 20, 0, 1)
    c.sign(1, 1, 40, 0, 1)
    c.market.leader = 1
    c.register()
    return c


class WeekendPolitics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))

    def build(self, policy=None, **kwargs):
        return GrandPrix(self.practice, 3, 1994, reliability="off",
                         politics_setup=policy.to_dict() if policy else None, **kwargs)

    def test_equal_unrestricted_grid_and_no_free_career_upgrade(self):
        gp = self.build()
        self.assertEqual(gp.politics.priority, -1)
        self.assertEqual(gp.politics.bias(0), 0)
        self.assertFalse(politics.order(wall(gp), 0, "upgrade"))
        self.assertFalse(politics.order(wall(gp), 0, "lead"))
        for i in (2, -1, True):
            self.assertFalse(politics.order(wall(gp), i, "warn"))
        self.assertEqual(gp.politics, politics.Politics())

    def test_signed_status_drives_weekend_policy_and_pay_concerns(self):
        c = career()
        p = politics.for_round(c.season)
        self.assertEqual((p.leader, p.agreement, p.pay), (1, 1, [20, 40]))
        p.leader = 0
        gp = self.build(p)
        self.assertEqual(gp.politics.reply, ["paid", "demoted"])
        self.assertLess(gp.relationships.trust[1], gp.relationships.trust[0])
        self.assertEqual(c.market.leader, 1)
        self.assertEqual(politics.for_round(c.season).leader, 1)

    def test_different_order_response_for_the_same_disputed_place(self):
        first = self.build(politics.Politics(leader=0))
        second = self.build(politics.Politics(leader=1))
        for gp in (first, second):
            gp.relationships.trust[0] = 0.14
            gp.order(0, "yield")
        self.assertEqual(first.relationships.signal[0], "refuse_yield")
        self.assertEqual(first.tactics[0], "race")
        self.assertEqual(second.tactics[0], "yield")

    def test_delegation_uses_agreed_priority_without_forcing_a_swap(self):
        for leader, tactics in [(-1, ["race", "race"]), (0, ["race", "hold"]), (1, ["hold", "race"])]:
            gp = self.build(politics.Politics(leader=leader), delegate=True)
            self.assertEqual(gp.tactics[:2], tactics)
            self.assertEqual(gp.race.order, gp.start)
        gp = self.build(politics.Politics(leader=1))
        self.assertEqual(gp.tactics[:2], ["race", "race"])

    def test_meetings_affect_the_right_driver_once(self):
        gp = self.build()
        gp.cars[0].mind.frustration = 0.8
        self.assertTrue(politics.order(wall(gp), 0, "reassure"))
        self.assertFalse(politics.order(wall(gp), 0, "title"))
        self.assertAlmostEqual(gp.cars[0].mind.frustration, 0.48)
        self.assertGreater(gp.relationships.trust[0], gp.relationships.trust[1])
        before = gp.politics.bias(1)
        self.assertTrue(politics.order(wall(gp), 1, "warn"))
        self.assertGreater(gp.politics.bias(1), before)
        self.assertLess(gp.politics.satisfaction[1], politics.BASE)
        self.assertEqual(gp.politics.meeting, ["reassure", "warn"])

    def test_demand_professionalism_and_aggression(self):
        gp = self.build(politics.Politics(satisfaction=[0.22, 0.65]))
        self.assertEqual(gp.politics.style(0, 1), 2)
        politics.order(wall(gp), 0, "standards")
        self.assertEqual(gp.politics.style(0, 1), 0)
        self.assertEqual(gp.politics.style(1, 1), 1)

    def test_accepted_hold_costs_title_support_once(self):
        gp = self.build()
        w = wall(gp)
        self.assertTrue(politics.order(w, 0, "title"))
        self.assertFalse(politics.order(w, 1, "free"))
        self.assertEqual(gp.politics.priority, 0)
        before = gp.relationships.trust[0]
        gp.order(0, "hold")
        self.assertEqual(gp.politics.priority, -1)
        self.assertEqual(gp.politics.verdict, ["broken", ""])
        self.assertLess(gp.relationships.trust[0], before)
        loss = gp.politics.record()
        gp.order(0, "hold")
        gp.politics.finish(gp)
        self.assertEqual(gp.politics.record(), loss)

    def test_refusal_and_withdrawal_do_not_break_a_promise(self):
        gp = self.build()
        politics.order(wall(gp), 0, "title")
        gp.relationships.trust[0] = 0
        gp.order(0, "hold")
        self.assertEqual(gp.relationships.signal[0], "refuse_hold")
        gp.relationships.trust[0] = 0.9
        gp.order(0, "yield")
        gp.order(0, "race")
        self.assertEqual(gp.politics.verdict[0], "")
        gp.politics.finish(gp)
        self.assertEqual(gp.politics.verdict[0], "kept")

    def test_free_racing_releases_both_cars_and_protects_either_driver(self):
        gp = self.build(politics.Politics(leader=0))
        gp.order(0, "defend")
        gp.order(1, "hold")
        politics.order(wall(gp), 0, "free")
        self.assertEqual(gp.tactics[:2], ["race", "race"])
        self.assertEqual(gp.politics.priority, -1)
        gp.order(1, "hold")
        self.assertEqual(gp.politics.verdict[0], "broken")
        self.assertFalse(politics.available(wall(gp), 1, "title"))

    def test_only_unreturned_loan_breaks_free_racing(self):
        for kept in (False, True):
            with self.subTest(kept=kept):
                gp = self.build()
                politics.order(wall(gp), 1, "free")
                gp.order(0, "yield", loan=True)
                gp.race.distance[:2] = [100, 95]
                gp._orders()
                gp.race.distance[1] = 109
                gp._orders()
                self.assertEqual(gp.relationships.owed, 1)
                self.assertFalse(gp.politics.verdict[1])
                gp.race.order[:2] = [0, 1] if kept else [1, 0]
                gp.race.active = ()
                gp.relationships.check_promise(gp)
                gp.politics.finish(gp)
                self.assertEqual(gp.politics.verdict[1], "kept" if kept else "broken")

    def test_private_calls_protect_pending_loan_and_closed_channels(self):
        gp = self.build()
        gp.order(0, "yield", loan=True)
        self.assertFalse(politics.order(wall(gp), 1, "free"))
        gp.race.retire(1)
        self.assertFalse(politics.order(wall(gp), 1, "reassure"))
        self.assertFalse(politics.order(wall(gp), 0, "title"))
        self.assertFalse(politics.order(SimpleNamespace(phase="result", gp=gp), 0, "warn"))

    def test_team_contact_and_real_pit_queue(self):
        gp = self.build(politics.Politics(leader=1))
        gp._incident((0, 2), "Rival", True)
        self.assertEqual(gp.politics.satisfaction, [politics.BASE] * 2)
        gp._incident((0, 1), "Contact", True)
        gp._incident((0, 1), "Contact", True)
        self.assertEqual(gp.politics.reply, ["clash", "clash"])
        self.assertAlmostEqual(gp.politics.satisfaction[0], politics.BASE - 0.07)
        gp.pits._arrive(0, Stop(1, 1, 3))
        gp.pits._arrive(1, Stop(1, 1, 3))
        self.assertEqual(gp.politics.queued, [False, True])
        self.assertEqual(gp.politics.reply[1], "queue")
        self.assertLess(gp.politics.satisfaction[1], gp.politics.satisfaction[0])

    def test_upgrade_requires_a_fitted_revision_on_the_race_car(self):
        c = Career(142)
        c.commission_engine(c.test_engine(Tune(1, 1, 0)))
        c.fit_spec(0, 1, 1)
        p = politics.Politics(agreement=0, pay=[30, 20], round_no=4, due=[4, 0], target=[1, 0])
        missed = self.build(p, engines=c.stock.pool)
        self.assertEqual(missed.politics.reply[0], "late")
        pool = c.stock.pool.copy()
        pool.work(0, 1, "Fit")
        met = self.build(p, engines=pool)
        self.assertEqual(met.politics.reply, ["delivered", "spec"])
        self.assertEqual(met.politics.target, [0, 0])
        self.assertGreater(met.relationships.trust[0], missed.relationships.trust[0])

    def test_upgrade_respects_round_limit_and_is_carried_to_deadline(self):
        p = politics.Politics(agreement=1, pay=[20, 20], round_no=9)
        gp = self.build(p, engines=EnginePool())
        self.assertTrue(politics.order(wall(gp), 0, "upgrade"))
        self.assertEqual(gp.politics.due, [12, 0])
        following = politics.Politics(**gp.politics.record(), agreement=1, pay=[20, 20], round_no=10)
        second = self.build(following, engines=EnginePool())
        self.assertFalse(politics.available(wall(second), 1, "upgrade"))
        self.assertTrue(politics.order(wall(second), 0, "title"))
        self.assertIn("R12", politics.view(wall(second), 0).promise)
        self.assertIn("Title", politics.view(wall(second), 0).promise)

    def test_active_meeting_survives_restore_and_replay(self):
        gp = self.build()
        politics.order(wall(gp), 1, "title")
        gp.order(0, "hold")
        for _ in range(533):
            gp.step()
        recovered = self.build()
        restore(recovered, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        self.assertFalse(politics.available(wall(recovered), 1, "warn"))
        for _ in range(240):
            gp.step()
            recovered.step()
        self.assertEqual(snapshot(gp), snapshot(recovered))

    def test_corruption_rejected_atomically_and_legacy_defaults(self):
        gp = self.build()
        saved = snapshot(gp)
        for key, value in [("leader", 0), ("leader", True), ("satisfaction", [0.6, float("nan")]),
                           ("points", [0, -3]), ("queued", [0, 1]), ("meeting", ["title", "free"]),
                           ("target", [1, 0]), ("verdict", ["kept", ""]), ("reply", ["ghost", ""])]:
            invalid = deepcopy(saved)
            invalid["politics"]["state"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                restore(gp, invalid)
            self.assertEqual(snapshot(gp), saved)
        old = deepcopy(saved)
        del old["politics"]
        politics.order(wall(gp), 0, "warn")
        restore(gp, old)
        self.assertEqual(gp.politics, politics.Politics())

    def test_history_reloads_by_driver_not_seat(self):
        season = Season(142)
        season.politics_setup = politics.History(satisfaction=[0.23, 0.9]).record()
        old = Season.from_dict(season.to_dict())
        year = SimpleNamespace(season=old, contracts=[{"driver": 5}, {"driver": 2}])
        result = politics.winter(year, [SimpleNamespace(driver=9), SimpleNamespace(driver=5)])
        self.assertEqual(result["satisfaction"][0], politics.BASE)
        self.assertLess(result["satisfaction"][1], politics.BASE)
        self.assertGreater(result["satisfaction"][1], 0.23)
        invalid = season.to_dict()
        invalid["politics"]["satisfaction"][1] = False
        with self.assertRaises(ValueError):
            Season.from_dict(invalid)


class PoliticsPanel(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_garage_shortcut_and_two_way_at_the_pit_wall(self):
        a = self.app
        a.action("garage")
        settings = a.gp_weather, a.gp_reliability, a.gp_laps
        a.key(pg.K_PAGEDOWN)
        d = a.desk
        self.assertEqual((d.menu, d.era.year, d.politics.agreement), ("politics", 1991, 1))
        self.click("politics-equal-0")
        self.click("politics-title-0")
        self.click("politics-reassure-1")
        a.key(pg.K_ESCAPE)
        a.key(pg.K_r)
        self.assertTrue(a.practice.done.wait(60))
        a.update(0, {})
        a.key(pg.K_PAGEDOWN)
        self.assertEqual(d.gp.politics.priority, 0)
        self.click("relations")
        self.click("relations-hold-0")
        self.click("politics")
        self.assertEqual(politics.view(d, 0).mood, "Alienated")
        self.assertEqual(d.gp.politics.verdict[0], "broken")
        a.key(pg.K_ESCAPE)
        a.action("garage")
        self.assertEqual((a.gp_weather, a.gp_reliability, a.gp_laps), settings)

    def test_registered_career_reopens_pre_grid_and_mid_race(self):
        c = career()
        d = open_round(c.season, ASSETS)
        politics.order(d, 0, "equal")
        politics.order(d, 1, "upgrade")
        c.season.checkpoint = checkpoint(d)
        loaded = Career._decode(json.dumps(c.to_dict()))
        desk = open_round(loaded.season, ASSETS)
        self.assertEqual(desk.politics, d.politics)
        self.assertEqual(desk.politics.due[1], 4)
        desk.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        politics.order(desk, 0, "free")
        loaded.season.checkpoint = checkpoint(desk)
        resumed = open_round(Career._decode(json.dumps(loaded.to_dict())).season, ASSETS)
        self.assertEqual(snapshot(resumed.gp), snapshot(desk.gp))
        self.assertEqual(resumed.gp.politics.meeting, ["free", "upgrade"])
        resumed.start()
        self.assertEqual(resumed.gp.politics.meeting, ["", "upgrade"])
        self.assertEqual(resumed.gp.politics.leader, -1)
