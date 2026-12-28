"""Supplier controls, confirmed purchases, read-only views and logbook navigation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from tests.test_career import finish, register
from tests.test_championship import race


class SupplyPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pg.font.get_init():
            pg.font.init()
            cls.addClassCleanup(pg.font.quit)
        font.cache_clear()
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.book = CareerBook(Path(folder.name), Path(__file__).resolve().parents[1] / "circuits")
        self.book.career = self.c = Career(331, "Wren Racing")
        self.book.show("office")

    def press(self, *keys):
        for k in keys:
            cmd = self.book.key(k)
            self.assertIsNotNone(cmd, pg.key.name(k))
            self.book.action(cmd)

    def buttons(self):
        controls = self.book.buttons()
        viewport = pg.Rect(0, 0, W, H)
        rects = []
        for cmd, box, *_ in controls:
            rect = pg.Rect(box)
            self.assertTrue(viewport.contains(rect), cmd)
            self.assertEqual(rect.collidelist(rects), -1, cmd)
            rects.append(rect)
        self.book.draw(pg.Surface((W, H)), (-1, -1))
        return [item[0] for item in controls]

    def test_choose_works_review_cancel_sign_and_reopen(self):
        self.assertIn("supply", self.buttons())
        self.press(pg.K_F8, pg.K_DOWN, pg.K_RIGHT, pg.K_RETURN)
        self.assertEqual(self.buttons(), ["supply:cancel", "supply:confirm"])
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.c.funds, 345)
        self.assertIsNone(self.c.supplier)
        self.assertIn("supply:sign", self.buttons())
        self.press(pg.K_RETURN, pg.K_KP_ENTER)
        self.assertTrue(self.c.supplier.works)
        self.assertEqual(self.c.funds, 345 - self.c.supplier.fee)
        self.assertEqual(Career.load(self.book.path).supplier_keys, self.c.supplier_keys)
        self.assertNotIn("supply:sign", self.buttons())
        self.assertIsNone(self.book.key(pg.K_RETURN))
        self.press(pg.K_ESCAPE, pg.K_F8)
        self.assertIn("supply:Replace", self.buttons())

    def test_rebuild_exchange_and_replacement_survive_reopening(self):
        self.c.sign_supplier("hartwell-w")
        register(self.c)
        self.c.stock.pool.units[0][1].block = 0.45
        self.press(pg.K_F8, pg.K_DOWN, pg.K_r)
        self.assertIn("supply:confirm", self.buttons())
        self.press(pg.K_ESCAPE)
        self.assertFalse(self.c.stock.jobs)
        self.press(pg.K_r, pg.K_RETURN)
        self.assertIn("07-2", self.c.stock.pool.away)
        self.assertNotIn("supply:Replace", self.buttons())
        self.press(pg.K_DOWN, pg.K_2, pg.K_RETURN)
        self.assertEqual(self.c.stock.pool.units[0][2].serial, "08-2")
        self.press(pg.K_UP, pg.K_UP, pg.K_n, pg.K_RETURN)
        self.assertEqual(Career.load(self.book.path).stock.to_dict(), self.c.stock.to_dict())
        self.c.record(*race(self.c.season))
        self.assertFalse(self.c.stock.jobs)
        self.assertEqual(self.c.stock.pool.units[0][1].severity, 0)
        self.press(pg.K_l, pg.K_LEFT)
        desk = self.book.supply
        self.assertEqual(desk.engines[desk.log].serial, "07-1")
        self.assertNotIn("supply:Replace", self.buttons())
        self.press(pg.K_ESCAPE, pg.K_ESCAPE)
        self.assertEqual(self.book.page, "office")

    def test_unsigned_budget_and_locked_weekend(self):
        with patch.object(self.c, "funds", self.c.reserved):
            self.press(pg.K_F8)
            self.assertNotIn("supply:sign", self.buttons())
            self.press(pg.K_ESCAPE)
        register(self.c)
        self.book.show("calendar")
        with patch.object(self.c.season, "checkpoint", {"round": 1}):
            self.press(pg.K_F8)
            self.assertIn("supply:log", self.buttons())
            self.assertIsNone(self.book.key(pg.K_r))
            self.assertNotIn("supply:Replace", self.buttons())
            self.press(pg.K_TAB)
            self.assertNotIn("supply:sign", self.buttons())
            self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "calendar")
        self.c.record(*race(self.c.season))
        self.press(pg.K_F8)
        self.assertIn("supply:Replace", self.buttons())
        self.press(pg.K_TAB)
        self.assertNotIn("supply:sign", self.buttons())

    def test_all_era_layouts_and_review(self):
        for year in (1967, 1982, 1986, 1989, 1999):
            with self.subTest(year=year), patch.object(self.c.market, "year", year):
                self.c.turbo = year == 1986
                self.press(pg.K_F8)
                for _ in self.book.supply.bids:
                    self.buttons()
                    self.press(pg.K_DOWN)
                self.press(pg.K_ESCAPE)
        self.c.sign_supplier("westbrook-w")
        register(self.c)
        finish(self.c)
        self.book.show("annual")
        self.buttons()
        self.book.show("office")
        self.press(pg.K_F8)
        self.assertNotIn("supply:Replace", self.buttons())

    def test_failed_save_uses_retry_without_double_spend(self):
        self.press(pg.K_F8, pg.K_RETURN)
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.press(pg.K_RETURN)
        funds = self.c.funds
        self.assertIn("retry-save", self.buttons())
        self.book.action("retry-save")
        self.assertEqual(Career.load(self.book.path).funds, funds)
        self.assertFalse(self.book.dirty)
