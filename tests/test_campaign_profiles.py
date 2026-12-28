"""Scouting uses the filed identities and observed timing evidence."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import psychology
from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.career_pages import Sheet
from downforce.grand_prix import GrandPrix
from downforce.paddock import desk, profiles, profiles_pages
from downforce.paddock.entries import Invitation
from downforce.paddock.profiles_portraits import portrait
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.relationships import History, Pair
from tests.campaign_fixture import ASSETS, campaign, result
from tests.test_campaign_safety import cases


def reload(c):
    return Career._decode(json.dumps(c.to_dict(), allow_nan=False))


def grid(c, stakes=None):
    s = c.season
    minds = psychology.for_round(s)
    if stakes is not None:
        minds = tuple((*row[:5], stakes) for row in minds)
    return GrandPrix(Practice(s.circuit(ASSETS)), s.laps, s.round_seed(),
                     weather="dry", reliability="off", relationship_setup=s.relationship_setup,
                     mind_setup=minds, **s.race_options())


class DriverFileTests(unittest.TestCase):
    def test_market_uses_the_last_classification_and_never_reads_hidden_ratings(self):
        c = campaign()
        d = c.market.drivers[c.market.seats[0].driver]
        self.assertEqual(profiles_pages.market_note(c, d), "No race record on file")
        rival = c.market.drivers[c.market.seats[2].driver]
        self.assertIn("GP1", profiles_pages.market_note(c, rival))

        def clock(gp):
            gp.race.timers[0].best = 34.329

        event = result(c, (1, 2, 0, 3, 4, 5), prepare=clock)
        expected = f"1967 {event.track}   P3   Lap 00:34.329"
        self.assertEqual(profiles_pages.market_note(c, d), expected)
        book = CareerBook(Path(), ASSETS)
        book.career, book.candidate = c, d
        sheet = Sheet(book, None)
        with patch.object(type(d), "report", new=property(lambda _: self.fail("Hidden ratings"))):
            for page in (sheet.market, sheet.offer):
                with patch.object(sheet, "t") as draw:
                    page()
                labels = [call.args[0] for call in draw.call_args_list]
                self.assertIn("LATEST RESULT", labels)
                self.assertIn(expected, labels)
        c.season.records[-1] = replace(event, finish=(None, *event.finish[1:]),
                                        reasons=("Disqualified", *event.reasons[1:]))
        self.assertIn("DSQ", profiles_pages.market_note(c, d))

    def test_gp1_salary_requests_follow_the_record_across_the_winter(self):
        c = campaign()
        for d in c.market.active:
            self.assertEqual(d.ask, d.record_ask())
        for _ in range(12):
            result(c)
        twin = reload(c)
        uid = c.market.seats[0].driver
        a, b = c.market.drivers[uid], twin.market.drivers[uid]
        a._pace, b._pace = .93, .99
        c.advance()
        twin.advance()
        self.assertNotEqual(a.report, b.report)
        self.assertEqual((a.ask, a.record_ask()), (b.ask, b.record_ask()))
        self.assertGreater(a.ask, 20)
        self.assertEqual(profiles_pages.market_note(c, a), profiles_pages.market_note(twin, b))
        self.assertIn("1967", profiles_pages.market_note(c, a))
        promoted = next(d for d in c.market.active if d.name == c.world.academy.races[-1].titles[0])
        self.assertIn("Junior", profiles_pages.market_note(c, promoted))

    def test_interviews_and_debriefs_follow_the_driver(self):
        c = campaign()
        a = c.market.drivers[c.market.seats[0].driver]
        other = next(p for p in c.market.active if profiles.temperament(c.seed, p.name)[1]
                     != profiles.temperament(c.seed, a.name)[1])
        files = c.world.profiles
        files.interview(c, a, 1)
        files.interview(c, other, 1)
        first, second = files.person(c, a), files.person(c, other)
        self.assertNotEqual(first.interviews[-1].answer, second.interviews[-1].answer)
        self.assertGreater(first.trust[c.teams[0]], .62)
        with self.assertRaisesRegex(ValueError, "already been interviewed"):
            files.interview(c, a, 0)
        c._bind()
        self.assertEqual(grid(c).relationships.trust[0], first.trust[c.teams[0]])

        def clocks(gp):
            gp.race.timers[0].best, gp.race.timers[1].best = 33.123, 32.987

        banked = result(c, (0, 2, 1, 3, 4, 5), prepare=clocks)
        p = files.person(c, a)
        self.assertEqual(p.debriefs[-1].lap, 33.123)
        self.assertIn("qualifying", p.debriefs[-1].note)
        self.assertIn(banked.track, p.debriefs[-1].memory)
        twin = reload(c)
        self.assertEqual(twin.world.profiles, files)
        for _ in range(11):
            result(c)
        c.advance()
        p = c.world.profiles.person(c, c.market.drivers[a.id])
        self.assertEqual(p.debriefs[0].date, 1)
        self.assertEqual(p.interviews[0], first.interviews[0])
        self.assertEqual(reload(c).world.profiles, c.world.profiles)

    def test_guest_and_relief_do_not_inherit_the_licence_holders_history(self):
        c = campaign()
        result(c)
        original = c.market.seats[0].driver
        c.world.profiles.people[profiles.key(c.market.drivers[original])].trust[c.teams[0]] = .21
        cases(c, {0: 1})
        candidate = next(d for d in Invitation.candidates(c) if d.id != c.world.invitation.driver)
        c.world.invitation = Invitation("Guest", candidate.id, 1)
        c._bind()
        setup = c.season.race_options()["world_setup"]
        relief, guest = setup["people"][0], setup["people"][5]
        self.assertNotEqual(relief, original)
        self.assertEqual(guest, candidate.id)
        loose = History()
        loose.trust[0], loose.trust[5] = .11, .12
        loose.pairs[0, 1] = Pair(.16, .90, 3, 2)
        c.season.relationship_setup = loose.record()
        gp = grid(c)
        self.assertEqual(gp.relationships.trust[0], .62)
        self.assertEqual(gp.relationships.trust[5], .62)
        self.assertNotEqual(gp.relationships.pair(0, 1), loose.pair(0, 1))
        records = result(c)
        self.assertEqual(c.season.register.drivers[records.entry.people[0]], relief)
        for uid in (relief, guest):
            p = c.world.profiles.person(c, c.market.drivers[uid])
            self.assertEqual(p.debriefs[-1].date, 3)
        self.assertEqual(c.world.profiles.person(c, c.market.drivers[original]).debriefs[-1].date, 2)

    def test_objectives_trust_and_championship_affect_orders_and_survive_resume(self):
        c = campaign()
        gp = grid(c, .7)
        setup = gp.world_setup["driver_profiles"]
        a, b = setup["people"][:2]
        a.update(ambition=0, fear=3, points=34)
        b.update(ambition=1, fear=0, points=11)
        gp.relationships.trust[:2] = [.55, .55]
        gp.relationships.pairs[0, 1] = Pair(.38, .69, 4, 2)
        self.assertFalse(gp.relationships.willing(gp, 0, "yield"))
        self.assertTrue(gp.relationships.willing(gp, 1, "yield"))
        self.assertGreater(profiles.pressure(gp, 0)[0], 0)
        gp.relationships.trust[0] = .91
        self.assertTrue(gp.relationships.willing(gp, 0, "yield"))
        self.assertEqual(gp.relationships.style(0, 1), 1)
        gp.relationships.battle[0] = 1
        self.assertEqual(gp.relationships.style(0, 1), 2)
        state = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = grid(c, .7)
        restore(twin, state)
        self.assertEqual(snapshot(twin), state)


class DriverDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()

    def test_personnel_tabs_and_mod_portrait_with_fallback(self):
        c = campaign()
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            folder = home / "portraits"
            folder.mkdir()
            d = c.market.drivers[c.market.seats[0].driver]
            filename = "Test driver.png"
            image = pg.Surface((36, 36))
            image.fill((204, 31, 48))
            pg.image.save(image, folder / filename)
            c.world.home = home
            c.world.config = replace(c.world.config, portraits={d.name: filename})
            self.assertEqual(portrait(c, d.name, d.age).get_at((120, 119))[:3], (204, 31, 48))
            c.world.config = replace(c.world.config, portraits={d.name: "../Test driver.png"})
            self.assertNotEqual(portrait(c, d.name, d.age).get_at((120, 119))[:3], (204, 31, 48))
        result(c)
        b = SimpleNamespace(career=c, page="paddock", group=0, tab=0, dirty=False, notice="", knobs={})
        b.group = next(i for i, (name, _) in enumerate(desk.GROUPS) if name == "Personnel")
        b.knobs["profile-driver"] = profiles.key(d)
        surface = pg.Surface((1280, 768))
        hit = desk.render(b, surface)
        self.assertIn("world:profile-interview-1", {row[0] for row in hit.items})
        for i, _ in enumerate(profiles.TABS):
            b.tab = i
            desk.render(b, surface)
        _, _, _, current = profiles_pages._selection(b)
        self.assertEqual(current.driver, d)
        self.assertEqual(profiles_pages._outings(c, current)[0].stamp, 1)
        profiles.action(b, "profile-role+", "Driver file")
        self.assertEqual(profiles_pages._selection(b)[1], 1)
        profiles.action(b, "profile-role+", "Driver file")
        self.assertEqual(profiles_pages._selection(b)[1], 2)
        self.assertTrue(profiles_pages._outings(c, profiles_pages._selection(b)[3]))


if __name__ == "__main__":
    unittest.main()
