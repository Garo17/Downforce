"""Technical Office controls and recruitment through the Career Book."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font


class TechnicalPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pg.font.get_init():
            pg.font.init()
            cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        circuits = Path(__file__).resolve().parents[1] / "circuits"
        self.book = CareerBook(Path(folder.name), circuits)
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

    def test_both_appointments_can_be_compared_reviewed_and_saved(self):
        self.assertIn("technical", self.render())
        self.press(pg.K_g)
        self.assertEqual(self.book.page, "technical")
        desk = self.book.technical
        for key, role in ((pg.K_1, "director"), (pg.K_2, "designer")):
            with self.subTest(role=role):
                self.press(key, pg.K_DOWN)
                self.assertEqual(desk.role, role)
                self.assertIn("technical:review", self.render())
                initial, funds = desk.incumbent, self.c.funds
                offer = desk.offer
                cohesion = self.c.technical.cohesion
                self.press(pg.K_RETURN)
                self.assertEqual(self.render(), ["technical:cancel", "technical:confirm"])
                self.press(pg.K_ESCAPE)
                self.assertEqual((desk.incumbent, self.c.funds), (initial, funds))
                self.press(pg.K_RETURN, pg.K_KP_ENTER)
                saved = Career.load(self.book.path)
                self.assertEqual(getattr(saved.technical, role), offer.person)
                self.assertEqual(saved.funds, funds - offer.fee)
                self.assertEqual(saved.technical.cohesion, max(0, cohesion - 12))
                self.assertIsNone(desk.offer)
                self.assertIn("works", self.render())
        self.press(pg.K_d)
        self.assertEqual(self.book.page, "works")

    def test_ineligible_hires_keep_the_comparison_available(self):
        self.press(pg.K_g, pg.K_DOWN)
        incumbent = self.c.technical.director
        with patch.object(self.c, "funds", self.c.reserved):
            self.assertNotIn("technical:review", self.render())
            self.assertIsNone(self.book.key(pg.K_RETURN))
            self.book.action("technical:review")
            self.assertFalse(self.book.technical.review)

        self.c.sign(0, 2, 70, 0, 1)
        self.c.sign(1, 5, 70, 0, 1)
        self.c.register()
        self.assertNotIn("technical:review", self.render())
        self.assertIsNone(self.book.key(pg.K_RETURN))
        self.assertIn("technical:row-1", self.render())
        self.assertEqual(self.c.technical.director, incumbent)

    def test_retrying_save_keeps_one_hire_fee(self):
        self.press(pg.K_g, pg.K_2, pg.K_DOWN, pg.K_RETURN)
        offer, funds = self.book.technical.offer, self.c.funds
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.press(pg.K_RETURN)
        self.assertEqual(self.c.technical.designer, offer.person)
        self.assertIn("retry-save", self.render())
        self.book.action("retry-save")
        saved = Career.load(self.book.path)
        self.assertEqual(saved.technical.designer, offer.person)
        self.assertEqual(saved.funds, funds - offer.fee)
