"""Strategist identity, recruitment, round progression and career navigation."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.championship import CALENDAR, Season
from downforce.draw import H, W, font
from downforce.strategists import RATINGS, Strategist, build
from tests.test_career import finish, register
from tests.test_championship import race


class StrategistTests(unittest.TestCase):
    def test_seeded_profiles_and_record_validation(self):
        people = [build(42, team) for team in range(3)]
        self.assertEqual(people[0], build(42))
        self.assertEqual(len({p.name for p in people}), 3)
        for person in people:
            self.assertEqual(Strategist.read(person.record()), person)
            self.assertTrue(all(0 <= getattr(person, key) <= 100 for key in RATINGS))
        for invalid in (
            {"experience": True}, {"weather": -1}, {"tactics": 101}, {"name": "\n"},
            {"risk": "60"}, {"unknown": 0},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Strategist.read(people[0].record() | invalid)

    def test_fees_reserve_driver_funds_and_registration_closes_market(self):
        c = Career(42)
        offers = c.strategist_market
        offer = offers[0]
        before = c.funds
        with patch.object(c, "funds", c.reserved), self.assertRaisesRegex(ValueError, "reserves"):
            c.hire_strategist(offer.strategist.name)
        with patch.object(c.season, "checkpoint", {"round": 1}), self.assertRaisesRegex(ValueError, "weekend"):
            c.hire_strategist(offer.strategist.name)
        c.hire_strategist(offer.strategist.name)
        self.assertEqual(c.season.strategist, offer.strategist)
        self.assertEqual(c.funds, before - offer.fee)
        self.assertEqual(c.strategist_market, offers[1:])
        self.assertIn(f"-£{offer.fee}k", c.journal[-1])
        with self.assertRaisesRegex(ValueError, "available strategist"):
            c.hire_strategist(offer.strategist.name)
        register(c)
        with self.assertRaisesRegex(ValueError, "winter"):
            c.hire_strategist(offers[-1].strategist.name)

    def test_experience_is_committed_once_and_retained_in_winter(self):
        c = Career(43)
        candidate = c.strategist_market[0].strategist
        c.hire_strategist(candidate.name)
        register(c)
        first = race(c.season)
        c.record(*first)
        self.assertEqual(c.season.strategist, candidate.after_rounds(1))
        with self.assertRaises(ValueError):
            c.record(*first)
        self.assertEqual(c.season.strategist, candidate.after_rounds(1))
        finish(c)
        expected = candidate.after_rounds(len(CALENDAR))
        c.advance()
        self.assertEqual(c.season.strategist, expected)
        self.assertEqual(c.history[0].season.strategist, expected)
        self.assertFalse(c.strategist_issue(c.strategist_market[0]))
        saved = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(saved.season.strategist, expected)
        self.assertEqual(saved.strategist_market, c.strategist_market)
        self.assertEqual(saved.history[0].season.strategist, expected)

    def test_legacy_seasons_keep_the_house_profile_and_earned_experience(self):
        c = Career(42)
        founder = c.season.strategist
        register(c)
        finish(c)
        c.advance()
        c.sign(1, 1, 40, 1, 1)
        c.register()
        c.record(*race(c.season))
        data = c.to_dict()
        for saved in (*data["history"], data):
            saved["season"].pop("strategist")
        loaded = Career._decode(json.dumps(data))
        self.assertEqual(loaded.history[0].season.strategist, founder.after_rounds(len(CALENDAR)))
        self.assertEqual(loaded.season.strategist, founder.after_rounds(len(CALENDAR) + 1))

    def test_standalone_save_and_experience_limit(self):
        season = Season(800)
        initial = season.strategist
        season.record(*race(season))
        data = json.loads(json.dumps(season.to_dict()))
        self.assertEqual(Season.from_dict(data).strategist, initial.after_rounds(1))
        invalid = initial.record() | {"experience": 102}
        with patch.dict(data, strategist=invalid), self.assertRaises(ValueError):
            Season.from_dict(data)
        data.pop("strategist")
        self.assertEqual(Season.from_dict(data).strategist, initial.after_rounds(1))
        season.strategist = replace(initial, experience=100)
        season.record(*race(season))
        self.assertEqual(season.strategist.experience, 100)


class StrategistPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pg.font.get_init():
            pg.font.init()
            cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.book = CareerBook(Path(folder.name), Path(__file__).resolve().parents[1] / "circuits")
        self.book.career = self.c = Career(331, "Wren Racing")
        self.book.show("office")
        self.surface = pg.Surface((W, H))

    def press(self, *keys):
        for key in keys:
            cmd = self.book.key(key)
            self.assertIsNotNone(cmd, pg.key.name(key))
            self.book.action(cmd)

    def render(self):
        buttons = self.book.buttons()
        rects = []
        for cmd, box, *_ in buttons:
            rect = pg.Rect(box)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(rects), -1, cmd)
            rects.append(rect)
        self.book.draw(self.surface, (-1, -1))
        return [cmd for cmd, *_ in buttons]

    def test_office_and_staff_link_to_review_applicant(self):
        self.assertIn("strategists", self.render())
        self.press(pg.K_p)
        self.assertIn("strategists", self.render())
        self.press(pg.K_i, pg.K_DOWN)
        self.assertEqual(self.book.page, "strategists")
        offer = self.book.strategists.offer
        initial = self.c.season.strategist
        funds = self.c.funds
        with patch.object(self.c, "funds", self.c.reserved):
            self.assertNotIn("strategists:review", self.render())
            self.assertIsNone(self.book.key(pg.K_RETURN))
        self.press(pg.K_RETURN)
        self.assertEqual(self.render(), ["strategists:cancel", "strategists:confirm"])
        self.press(pg.K_ESCAPE)
        self.assertEqual((self.c.season.strategist, self.c.funds), (initial, funds))
        self.press(pg.K_RETURN, pg.K_KP_ENTER)
        saved = Career.load(self.book.path)
        self.assertEqual(saved.season.strategist, offer.strategist)
        self.assertEqual(saved.funds, funds - offer.fee)
        self.assertIn("joined as race strategist", self.book.notice)
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "office")

    def test_retry_after_a_failed_save_does_not_pay_twice(self):
        self.press(pg.K_i, pg.K_DOWN)
        quote = self.book.strategists.offer
        funds = self.c.funds
        self.press(pg.K_RETURN)
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.press(pg.K_RETURN)
        self.assertEqual(self.c.season.strategist, quote.strategist)
        self.assertIn("retry-save", self.render())
        self.book.action("retry-save")
        self.assertEqual(Career.load(self.book.path).funds, funds - quote.fee)
