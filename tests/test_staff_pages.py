"""Personnel navigation and confirmed changes through the career book."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from tests.test_career import register


class StaffPageTests(unittest.TestCase):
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

    def test_confirm_hire_for_car_08_and_return_to_office(self):
        self.assertIn("staff", self.render())
        self.press(pg.K_p, pg.K_8, pg.K_DOWN, pg.K_RIGHT, pg.K_RIGHT)
        desk = self.book.staff
        uid = self.c.staff.candidates[0].uid
        old = tuple(self.c.staff.engineers)
        funds = self.c.funds
        self.assertEqual(desk.terms, (1, uid, 3))
        quote = self.c.staff_quote(*desk.terms)
        self.assertFalse(quote.issue)
        buttons = self.render()
        for i in range(1, 5):
            self.assertIn(f"staff:row-{i}", buttons)
        self.press(pg.K_RETURN)
        self.assertEqual(self.render(), ["staff:cancel", "staff:confirm"])
        self.assertIsNone(self.book.key(pg.K_LEFT))
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.c.funds, funds)
        self.assertEqual(tuple(self.c.staff.engineers), old)
        self.press(pg.K_RETURN, pg.K_KP_ENTER)
        saved = Career.load(self.book.path)
        self.assertEqual(saved.staff.engineers[0], old[0])
        self.assertEqual(saved.staff.engineers[1].uid, uid)
        self.assertEqual(saved.staff.engineers[1].years, 3)
        self.assertEqual(saved.funds, funds - quote.cost)
        self.assertIn("signed for car 08", self.book.notice)
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "office")

    def test_extension_failed_save_can_be_retried_without_second_payment(self):
        self.book.action("staff")
        self.book.action("staff:term-2")
        uid = self.c.staff.engineers[0].uid
        quote = self.c.staff_quote(0, uid, 2)
        self.assertFalse(quote.issue)
        self.book.action("staff:review")
        funds = self.c.funds
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.book.action("staff:confirm")
        self.assertEqual(self.c.funds, funds - quote.cost)
        self.assertEqual(self.book.staff.engineer.uid, uid)
        self.assertIn("retry-save", self.render())
        self.book.action("retry-save")
        saved = Career.load(self.book.path)
        self.assertEqual(saved.funds, funds - quote.cost)
        self.assertEqual(saved.staff.engineers[0].uid, uid)
        self.assertEqual(saved.staff.engineers[0].years, 2)
        self.assertFalse(self.book.dirty)

    def test_budget_and_weekend_restrictions_and_between_race_swap(self):
        self.press(pg.K_p, pg.K_DOWN)
        with patch.object(self.c, "funds", self.c.reserved):
            self.assertNotIn("staff:review", self.render())
            self.assertIsNone(self.book.key(pg.K_RETURN))
        register(self.c)
        old = tuple(e.uid for e in self.c.staff.engineers)
        with patch.object(self.c.season, "checkpoint", {"round": 1}):
            self.assertNotIn("staff:swap", self.render())
            self.assertIsNone(self.book.key(pg.K_s))
        self.assertNotIn("staff:review", self.render())
        self.assertIsNone(self.book.key(pg.K_LEFT))
        self.press(pg.K_s)
        self.assertEqual(self.render(), ["staff:cancel", "staff:confirm"])
        self.press(pg.K_RETURN)
        saved = Career.load(self.book.path)
        self.assertEqual(tuple(e.uid for e in saved.staff.engineers), old[::-1])
        self.assertIn("swapped between cars", self.book.notice)
