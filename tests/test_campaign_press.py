"""Campaign press coverage, interview decisions and identity across race entries."""

import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.commentary import Commentary
from downforce.grand_prix import FIELD, GrandPrix
from downforce.paddock import desk, press
from downforce.paddock.entries import Invitation
from downforce.paddock.records import load
from downforce.paddock.sheet import Sheet
from downforce.practice import Practice
from downforce.track import Track
from tests.campaign_fixture import ASSETS, campaign, result


class PressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.book = CareerBook(Path(home.name), ASSETS)
        self.c = self.book.career = campaign()

    def sponsor(self):
        c = self.c
        sponsors = c.world.sponsors
        sponsors.sign(c, sponsors.quote(c, 0, 0, False, 0))
        return c.world.config.sponsors[0].name

    def interviews(self):
        b = self.book
        b.show("office")
        b.action("paddock")
        index = next(i for i, (_, mod) in enumerate(desk.GROUPS) if mod is press)
        b.action(f"world:group-{index}")
        b.action("world:tab-1")
        self.assertEqual(desk.GROUPS[b.group][1].TABS[b.tab], "Interviews")

    def test_verified_claim_offers_a_saved_reply_and_affects_sponsor_terms(self):
        c = self.c
        sponsor = self.sponsor()
        result(c, order=(5, 3, 2, 1, 4, 0), retired=(0,))
        state = c.world.press
        self.assertTrue(state.interview.accurate)
        self.assertEqual(state.archive[-1].kind, "Rumour")
        balance = c.world.sponsors.reputation[sponsor]
        self.assertLess(balance, 0)
        self.assertLess(state.morale, 0)
        self.interviews()
        c.season.checkpoint = {"attempt": 1}
        sheet = desk.render(self.book)
        self.assertNotIn("world:press-reply-records", [item[0] for item in sheet.items])
        with self.assertRaisesRegex(ValueError, "between weekends"):
            self.book.action("world:press-reply-records")
        self.assertIsNotNone(state.interview)
        c.season.checkpoint = None
        restored = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(restored.world.press, state)
        self.book.action("world:press-reply-records")
        self.assertIsNone(state.interview)
        self.assertEqual([e.kind for e in state.archive[-3:]], ["Rumour", "Interview", "Confirmation"])
        self.assertEqual(c.world.sponsors.reputation[sponsor], balance + 3)
        self.assertIn(sponsor, self.book.notice)
        self.assertEqual(Career.load(self.book.path).world.press, state)

    def test_inaccurate_story_has_a_later_correction_and_distinct_crew_reply(self):
        c = self.c
        sponsor = self.sponsor()
        with patch.object(press, "Random", return_value=SimpleNamespace(randrange=lambda n: n - 1)):
            result(c)
        state = c.world.press
        q = state.interview
        self.assertEqual(state.archive[-1].kind, "Rumour")
        self.assertFalse(q.accurate)
        before = state.archive[-1]
        reporter = state.reporters[q.reporter]
        reputation = reporter.reputation
        mood = state.morale
        goodwill = c.world.treasury.goodwill
        press.action(self.book, "press-reply-crew", "Interviews")
        self.assertEqual(state.morale, mood + 6)
        self.assertEqual(c.world.treasury.goodwill, goodwill + 1)
        self.assertEqual(q.reply, "crew")
        c._bind()
        options = c.season.race_options()
        self.assertEqual(options["world_setup"]["press_morale"], state.morale)
        baseline = dict(options, world_setup={**options["world_setup"], "press_morale": 0})
        spoken = GrandPrix(self.practice, c.season.laps, c.season.round_seed(), **options)
        quiet = GrandPrix(self.practice, c.season.laps, c.season.round_seed(), **baseline)
        self.assertAlmostEqual(spoken.cars[0].mind.morale - quiet.cars[0].mind.morale, state.morale / 200)
        self.assertEqual(spoken.cars[3].mind.morale, quiet.cars[3].mind.morale)
        with self.assertRaisesRegex(ValueError, "closed"):
            press.respond(c, "decline")
        result(c)
        self.assertIsNone(state.interview)
        self.assertEqual(reporter.errors, 1)
        self.assertEqual(reporter.reputation, reputation - 8)
        self.assertEqual(state.archive[q.edition], before)
        self.assertEqual(state.archive[-2].kind, "Correction")
        self.assertIn("no engine-related retirement", state.archive[-2].body[-1])
        self.assertEqual(c.world.sponsors.reputation[sponsor], -2)
        self.assertEqual(load(press.Press, json.loads(json.dumps(asdict(state)))), state)

    def test_guest_result_is_attributed_to_the_driver_and_entrant_for_both_media(self):
        c = self.c
        guest = Invitation.candidates(c)[0]
        c.world.invitation = Invitation("Customer", guest.id, privateer="Palmer Sport")
        c._bind()
        result(c)
        report = next(e for e in reversed(c.world.press.archive) if e.kind == "Race report")
        self.assertIn(guest.name, report.headline)
        self.assertIn("Palmer Sport takes the flag", report.body[0])
        self.assertNotIn(guest.name, report.body[2])
        c.world.invitation = Invitation("Guest", guest.id)
        c._bind()
        result(c)
        first = c.season.records[0]
        c.world.invitation = Invitation()
        c._bind()
        gp = GrandPrix(self.practice, 1, 13, field=c.season.register.field(c.market))
        commentary = Commentary(c.season, c)
        commentary.prepare(gp)
        self.assertNotEqual(gp.field[5].name, guest.name)
        self.assertIsNone(commentary.finishes[0][0])
        self.assertIsNone(commentary.finishes[1][0])
        names = list(gp.field)
        names[0] = guest.entry
        gp = GrandPrix(self.practice, 1, 14, field=names)
        commentary.prepare(gp)
        self.assertEqual(commentary.finishes[1][0], 0)
        other = c.season.register.names[first.entry.people[3]]
        rival = next(i for i, entry in enumerate(gp.field) if entry.name == other)
        self.assertIn("Old rivals!", commentary._memory([0, rival]))

    def test_turnover_retains_published_editions_and_booth_generation(self):
        c = self.c
        result(c)
        state = c.world.press
        original = state.archive.copy()
        former = {state.reporters[i].name for i in press.active(c)}
        later = SimpleNamespace(world=c.world, year=1991, seed=c.seed)
        press.open_season(later)
        current = {state.reporters[i].name for i in press.active(later)}
        self.assertTrue(current)
        self.assertFalse(current & former)
        self.assertEqual(state.archive[:-1], original)
        self.assertIn("Max Rowe and Eva Kent", state.archive[-1].body[0])
        self.assertIn("Bert Vale and Jo Finch", original[0].body[0])
        sheet = Sheet(None, (-1, -1), later.year)
        press.render(self.book, sheet, "Press archive")
        self.assertIn("world:press-year-", [item[0] for item in sheet.items])
        press.action(self.book, "press-year-", "Press archive")
        self.assertEqual(self.book.knobs["press-year"], 1967)

    def test_broadcast_can_speak_a_pre_gp1_memory(self):
        c = self.c
        prior = next(r for r in reversed(c.world.past.races) if r.track == "Goldstone")
        field = (replace(FIELD[0], name=prior.winner), *FIELD[1:])
        gp = GrandPrix(self.practice, 1, 4, field=field, order=range(6))
        gp.countdown = 0
        gp.race.elapsed = 9
        b = Commentary(c.season, c)
        b.prepare(gp)
        b.next_slip = 100
        line = b.update(gp, 9)
        self.assertEqual(line.presenter, b.analyst)
        self.assertEqual(line.text, f"Remember the old race? {b.names[0]} won here.")
        self.assertEqual(b._place("Surtees_Hill"), "in another race")


if __name__ == "__main__":
    unittest.main()
