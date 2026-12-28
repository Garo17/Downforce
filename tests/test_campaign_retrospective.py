"""The principal can keep going or close the original 33-season career."""

import json
import tempfile
import unittest
from pathlib import Path

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.paddock import desk
from downforce.paddock.legacy import DEFAULTS, GOALS, assess
from downforce.paddock.ruleset import AMBITIONS
from tests.campaign_fixture import ASSETS, campaign, result


def race_year(c):
    if c.winter:
        for i in (0, 1):
            if c.market.seats[i] is None:
                d = min(c.world.invitation.candidates(c), key=lambda p: p.ask)
                c.sign(i, d.id, d.ask, 0, 1)
        c.register()
    for _ in range(12):
        result(c, order=(0, 1, 3, 2, 4, 5))


class RetrospectiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()
        c = campaign()
        c.world.academy.patron = 0
        c.world.motors.install(c, "In-house")
        c.world.safety.sponsor(c)
        for year in range(1967, 2000):
            if year != 1967:
                c.advance()
                if year == 1968:
                    d = next(p for p in c.world.academy.people if p.titles)
                    c.sign(0, d.market_id, 30, 0, 1)
            race_year(c)
        cls.raw = json.dumps(c.to_dict(), allow_nan=False)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.b = CareerBook(self.home, ASSETS)
        self.c = self.b.career = Career._decode(self.raw)
        self.b.open()

    def key(self, key):
        cmd = self.b.key(key)
        self.assertIsNotNone(cmd)
        self.b.action(cmd)

    def test_measure_goals_from_the_archive_and_our_operating_history(self):
        c, b = self.c, self.b
        r = assess(c)
        self.assertEqual((r.rounds, r.seasons, r.wins, r.best_run), (396, 33, 396, 33))
        self.assertEqual((r.independent, r.teams), (33, list(range(1967, 2000))))
        self.assertEqual(len(r.drivers), 33)
        self.assertIn(c.world.academy.races[2].titles[0], r.graduates)
        self.assertEqual(r.engine_wins, 12)
        self.assertEqual(r.protection, 1)
        self.assertEqual(len(AMBITIONS), len(DEFAULTS))
        self.assertEqual(len(AMBITIONS), len(GOALS))
        self.assertEqual(len(AMBITIONS), len(r.progress))
        self.key(pg.K_a)
        self.key(pg.K_RIGHT)
        self.key(pg.K_UP)
        self.assertEqual((b.goal, b.target), (1, 2))
        self.assertEqual(c.world.ambition, 0)
        self.key(pg.K_g)
        twin = Career.load(b.path)
        self.assertEqual((twin.world.ambition, twin.world.legacy.target), (1, 2))
        self.assertEqual(assess(twin), r)

    def test_retiring_freezes_the_records_but_allows_archival_links(self):
        b, c = self.b, self.c
        b.show("honours")
        self.key(pg.K_RETURN)
        self.assertEqual(b.page, "retrospective")
        self.key(pg.K_r)
        self.key(pg.K_ESCAPE)
        self.assertFalse(c.retired)
        self.key(pg.K_r)
        self.key(pg.K_RETURN)
        self.assertTrue(c.retired)
        self.assertTrue(all(p.closed for p in c.world.federation.motions))
        self.assertTrue(all(a.state != "Signed" for a in c.world.contracts.agreements))
        original = c.to_dict()
        with self.assertRaises(ValueError):
            c.advance()
        with self.assertRaises(ValueError):
            c.retire()
        self.b = b = CareerBook(self.home, ASSETS)
        b.open()
        self.assertTrue(b.career.retired)
        self.assertEqual(b.page, "retrospective")
        self.key(pg.K_h)
        canvas = pg.Surface((1280, 768))
        for number, group in enumerate(desk.READING):
            self.key(pg.K_1+number)
            self.assertEqual(b.group, group)
            for tab in desk.READING[group][1]:
                b.action(f"world:tab-{tab}")
                b.draw(canvas, (0, 0))
                self.assertFalse(any(x[0].startswith(("world:profile-interview", "world:brief-run", "world:brief-fit"))
                                     for x in b.buttons()))
        self.key(pg.K_1)
        b.action("world:arc-support:0:1:papers")
        self.assertTrue(b.knobs["cup-entries"])
        b.action("world:group-4")
        with self.assertRaises(ValueError):
            b.action("world:profile-interview-0")
        self.key(pg.K_ESCAPE)
        self.assertEqual(b.page, "retrospective")
        self.assertEqual(b.key(pg.K_ESCAPE), "garage")
        self.assertEqual(b.career.to_dict(), original)

    def test_future_brings_new_entries_designs_drivers_and_votes(self):
        b, c = self.b, self.c
        prior = c.teams
        old = list(c.world.innovation.concepts)
        people = len(c.market.drivers)
        for _ in range(2):
            self.key(pg.K_RETURN)
        self.assertEqual((c.year, b.confirmation), (1999, "future"))
        self.key(pg.K_RETURN)
        self.assertEqual((b.page, c.year, c.retired), ("office", 2000, False))
        self.assertNotEqual(prior[1:], c.teams[1:])
        self.assertEqual(prior, tuple(c.history[-1].season.register.teams[:3]))
        self.assertEqual(c.world.innovation.concepts[:-1], old)
        self.assertGreater(len(c.market.drivers), people)
        f = c.world.federation
        self.assertTrue(f.active(c))
        race_year(c)
        rule = "Ban fuel stops" if c.era.rules.refuelling else "Permit fuel stops"
        motion = f.table(c, rule, "New century", c.world.base)
        motion.vote = 1
        for i in range(1, len(c.season.register.teams)):
            f.lobby(c, motion, i)
        c.advance()
        self.assertTrue(motion.carried)
        self.assertEqual(c.era.rules.refuelling, rule == "Permit fuel stops")
        self.assertEqual(Career._decode(json.dumps(c.to_dict())).year, 2001)

    def test_forged_finale_and_early_retirement_are_rejected(self):
        c = campaign()
        with self.assertRaises(ValueError):
            c.retire()
        raw = c.to_dict()
        raw["campaign"]["legacy"]["retired"] = True
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
        raw = self.c.to_dict()
        raw["campaign"]["legacy"]["holdings"].pop()
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
