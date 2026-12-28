"""Historical championship handover, one-off entries and classification."""

import json
import tempfile
import unittest
from pathlib import Path

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.paddock.entries import Invitation
from downforce.paddock.ruleset import configure
from tests.campaign_fixture import ASSETS, campaign, result


class CampaignTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.b = CareerBook(self.home, ASSETS)

    def test_charter_and_resume_history(self):
        b = self.b
        b.open()
        for key in (pg.K_F4, pg.K_RIGHT, pg.K_UP, pg.K_2, pg.K_RETURN):
            b.action(b.key(key))
        self.assertEqual(b.page, "wire")
        self.assertTrue(b.career.world.ironman)
        self.assertEqual(b.career.world.base, 1)
        self.assertEqual(b.career.world.ambition, 6)
        other = CareerBook(self.home, ASSETS)
        other.open()
        self.assertEqual(other.page, "wire")
        self.assertEqual(other.career.world.record(), b.career.world.record())

    def test_generated_teams_and_durable_legacy(self):
        c = campaign()
        d = campaign(seed=750)
        self.assertNotEqual(c.teams, d.teams)
        self.assertEqual(len(c.world.past.races), 40)
        self.assertEqual(sum(p.titles for p in c.world.past.people), 20)
        self.assertEqual(sum(p.starts for p in c.world.past.people), 240)
        self.assertTrue(set(c.teams[1:]) <= {x.name for x in c.world.past.clubs})
        self.assertTrue(c.world.past.done)
        self.assertEqual(c.world.record(), Career._decode(json.dumps(c.to_dict())).world.record())

    def test_guest_wins_and_keeps_driver_points(self):
        b = self.b
        c = b.career = campaign()
        b.show("office")
        b.action("paddock")
        b.action("world:tab-1")
        b.action("world:lic-1")
        r = result(c)
        self.assertEqual(r.entry.owners, [0, 0, 1, 1, 2, 0])
        self.assertEqual(r.entry.scoring(r, 0), 4+2)
        self.assertEqual(r.points[5], 9)
        self.assertEqual(c.season.standings()[0].index, r.entry.people[5])
        b.action("world:lic-1")
        b.action("world:omit-1")
        second = result(c)
        self.assertEqual(second.entry.scoring(second, 0), 4+9)
        self.assertEqual(r.entry.scoring(r, 0), 6)
        b.action("world:lic-2")
        third = result(c)
        team = third.entry.owners[5]
        self.assertGreaterEqual(team, 3)
        self.assertEqual(third.entry.scoring(third, team), 9)
        for _ in range(9):
            b.action("world:lic-1")
            result(c)
        b.save()
        twin = Career.load(b.path)
        self.assertEqual(c.season.standings(), twin.season.standings())
        self.assertEqual(c.season.standings(True), twin.season.standings(True))
        self.assertGreaterEqual(len(twin.season.standings()), 7)
        self.assertEqual(sum(r.points for r in twin.season.standings(True)), 25*12-9*10-2)
        self.assertTrue(all(len(row.dropped) == 2 for row in twin.season.standings()))

    def test_tampering_and_lock(self):
        b = self.b
        c = b.career = campaign()
        b.show("paddock")
        b.action("world:tab-1")
        drivers = Invitation.candidates(c)
        self.assertTrue(drivers)
        b.action("world:lic-1")
        result(c)
        raw = c.to_dict()
        raw["season"]["records"][0]["entry"]["nominated"][5] = True
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
        c.season.checkpoint = {"attempt": 1}
        with self.assertRaises(ValueError):
            b.action("world:lic-0")

    def test_local_mod_is_frozen_in_save(self):
        file = self.home / "gp1.json"
        cfg = configure()
        file.write_text(json.dumps({"rivals": ["Red Arrow", "Lilac"],
                        "calendar": cfg.calendar[::-1], "rules": {"points": [10, 7, 6, 4, 2, 0]},
                        "liveries": [[11, 86, 44], [155, 45, 20], [15, 45, 122]]}))
        c = campaign(self.home)
        self.assertEqual(c.season.calendar[0], cfg.calendar[-1])
        self.assertEqual(c.teams[1], "Red Arrow")
        self.assertEqual(result(c).points[5], 10)
        c.save(self.b.path)
        file.write_text('{"rules": {"points": [true]}}')
        with self.assertRaises(ValueError):
            configure(self.home)
        twin = Career.load(self.b.path)
        self.assertEqual(twin.season.calendar, c.season.calendar)
        self.assertEqual(twin.world.config, c.world.config)
