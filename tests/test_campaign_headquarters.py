"""The full campaign office preserves its controls as its work surfaces change."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce import draw
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from downforce.paddock import headquarters
from downforce.paddock.sheet import PARCHMENT, TERMINAL, WORKSTATION
from tests.campaign_fixture import ASSETS, campaign, result


def _register(c):
    for i, seat in enumerate(c.market.seats[:2]):
        if seat is None:
            signed = {deal.driver for deal in c.market.seats if deal}
            driver = next(d for d in c.world.invitation.candidates(c) if d.id not in signed)
            c.sign(i, driver.id, max(30, driver.ask), 0, 1)
    c.register()


class HeadquartersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.book = CareerBook(self.home, ASSETS)
        self.dst = pg.Surface((W, H))

    def test_arrow_keys_are_distinct_without_system_fonts(self):
        font.cache_clear()
        self.addCleanup(font.cache_clear)
        with patch.object(pg.font, "match_font", return_value=None):
            for spacing in (0, 1):
                symbols = [
                    draw._label.__wrapped__(symbol, 16, "code", draw.INK, None, spacing)
                    for symbol in "←↑→↓"
                ]
                self.assertTrue(all(min(glyph.get_size()) > 0 for glyph in symbols))
                self.assertEqual(
                    len({(glyph.get_size(), pg.image.tobytes(glyph, "RGBA")) for glyph in symbols}), 4
                )

    def sheet(self):
        return headquarters.render(self.book, self.dst)

    def assertEnter(self, sheet, expected):
        primary = [item[0] for item in sheet.items if item[3:] == ("ENTER",)]
        self.assertEqual(primary, [expected])
        self.assertEqual(sheet.keys[pg.K_RETURN], expected)

    def test_entry_contracts_and_weekend_controls(self):
        c = self.book.career = campaign(self.home, sign=False)
        self.book.show("office")
        sheet = self.sheet()
        self.assertEnter(sheet, "market")
        self.assertTrue({"recruit-0", "recruit-1"} <= {item[0] for item in sheet.items})
        self.book.action(sheet.keys[pg.K_RETURN])
        self.assertEqual(self.book.page, "market")
        self.book.show("office")
        driver = c.world.invitation.candidates(c)[0]
        c.sign(0, driver.id, max(30, driver.ask), 0, 1)
        sheet = self.sheet()
        self.assertTrue({f"candidate-{driver.id}", "recruit-1"} <= {item[0] for item in sheet.items})
        second = c.world.invitation.candidates(c)[1]
        c.sign(1, second.id, max(30, second.ask), 0, 1)
        sheet = self.sheet()
        self.assertEnter(sheet, "register")
        self.book.action(sheet.keys[pg.K_RETURN])
        self.assertEqual(self.book.page, "register")
        self.book.action("lock")
        self.assertEqual(self.book.page, "calendar")
        self.book.show("office")
        self.assertEnter(self.sheet(), "calendar")
        self.assertIn("delegate", {item[0] for item in self.sheet().items})

        c.season.checkpoint = {"timed": {"qualifying": {}}}
        sheet = self.sheet()
        self.assertEnter(sheet, "calendar")
        commands = {item[0] for item in sheet.items}
        self.assertTrue({"delegate", "suspension", "brake-setup", "gear-setup"}.isdisjoint(commands))
        self.assertIn("inspect", commands)

    def test_period_layouts_and_season_end(self):
        c = self.book.career = campaign(self.home)
        self.book.show("office")
        themes = {1967: PARCHMENT, 1978: TERMINAL, 1990: WORKSTATION}
        for year in range(1967, 2000):
            if c.winter:
                _register(c)
            if year in themes:
                with self.subTest(year=year):
                    self.assert_period_office(themes[year], year == 1978)
            for _ in c.season.calendar:
                result(c, order=(0, 1, 2, 3, 4, 5))
            if year == 1967:
                self.assertEnter(self.sheet(), "close-year")
            if year < 1999:
                c.advance()
        self.assertEnter(self.sheet(), "retrospective")

    def assert_period_office(self, theme, ground):
        sheet = self.sheet()
        self.assertIs(sheet.theme, theme)
        self.assertEqual(sheet.items[0][0], "garage")
        self.assertEqual(sheet.keys[pg.K_ESCAPE], "garage")
        self.assertEqual(sheet.keys[pg.K_F4], "paddock")
        self.assertEqual(sheet.keys[pg.K_F12], "files")
        self.assertEqual(sheet.keys[pg.K_a], "retrospective")
        self.assertEqual(sheet.keys[pg.K_f], "ground" if ground else "factory")
        self.assertEqual(sheet.keys[pg.K_v], "factory")
        self.assertEqual(sheet.keys[pg.K_j], "inspect")
        self.assertEqual(headquarters.render(self.book).items, sheet.items)
        self.assertNotIn("world:", " ".join(item[0] for item in sheet.items))
        self.assertEnter(sheet, "calendar")
        regions = [pg.Rect(item[1]) for item in sheet.items]
        self.assertTrue(all(self.dst.get_rect().contains(rect) for rect in regions))
        for i, rect in enumerate(regions):
            self.assertEqual(rect.collidelist(regions[i + 1 :]), -1)
        ambition = next(pg.Rect(rect) for cmd, rect, *_ in sheet.items if cmd == "retrospective")
        self.assertFalse(sheet.pointer)
        self.assertTrue(headquarters.render(self.book, self.dst, ambition.center).pointer)

    def test_dirty_notice_and_retry_keep_main_navigation(self):
        self.book.career = campaign(self.home)
        self.book.show("office")
        self.book.dirty = True
        sheet = self.sheet()
        self.assertIn("retry-save", {item[0] for item in sheet.items})
        self.assertEnter(sheet, "calendar")
        self.assertEqual(sheet.keys[pg.K_a], "retrospective")
        self.book.dirty = False
        self.book.notice = "A workshop order was filed."
        self.assertNotIn("retry-save", {item[0] for item in self.sheet().items})
