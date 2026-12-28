"""Navigation, confirmation, charging and race release through the career book."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from tests.test_career import register


class PartsPageTests(unittest.TestCase):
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
        self.b = CareerBook(Path(folder.name), circuits)
        self.b.career = self.c = Career(331, "Wren Racing")
        self.b.show("office")
        self.surface = pg.Surface((W, H))

    def press(self, *keys):
        for key in keys:
            cmd = self.b.key(key)
            self.assertIsNotNone(cmd, pg.key.name(key))
            self.b.action(cmd)

    def render(self):
        hits = {}
        for cmd, box, *_ in self.b.buttons():
            rect = pg.Rect(box)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(list(hits.values())), -1, cmd)
            hits[cmd] = rect
        self.b.draw(self.surface, (-1, -1))
        return hits

    def click(self, command):
        boxes = self.render()
        self.assertIn(command, boxes)
        pos = boxes[command].center
        self.b.draw(self.surface, pos)
        self.b.action(command)

    def test_browse_all_categories_and_cancel_orders(self):
        for origin in ("office", "works", "factory"):
            self.b.show(origin)
            self.click("parts")
            for i in range(4):
                self.click(f"parts:type-{i}")
                self.assertEqual(self.b.parts.family, i)
            self.assertIsNone(self.b.key(pg.K_n))
            self.press(pg.K_1, pg.K_n)
            self.click("parts:method-1")
            self.assertEqual(self.b.parts.order.method, 1)
            self.assertIsNone(self.b.key(pg.K_8))
            self.press(pg.K_ESCAPE, pg.K_ESCAPE)
            self.assertEqual(self.b.page, origin)
            self.assertFalse(self.c.parts.orders)

    def test_inspect_failed_build_rework_pack_and_fit(self):
        self.press(pg.K_F7, pg.K_n, pg.K_LEFT)
        self.click("parts:confirm")
        self.click("parts:inspect")
        self.assertNotIn("parts:fit7", self.render())
        self.press(pg.K_k, pg.K_RETURN)
        self.click("parts:pack7")
        self.assertEqual(self.c.parts.box(0).serial, "GB-04")
        self.press(pg.K_u, pg.K_8)
        self.assertEqual(self.c.parts.find(0, "08").serial, "GB-04")
        self.assertEqual(Career.load(self.b.path).parts, self.c.parts)

    def test_scrap_requires_confirmation_and_order_charges_once_on_save_retry(self):
        self.press(pg.K_F7, pg.K_x)
        self.assertIn("parts:confirm", self.render())
        self.press(pg.K_ESCAPE)
        self.assertEqual(len(self.b.parts.units), 3)
        self.press(pg.K_x, pg.K_RETURN)
        self.assertEqual(len(self.b.parts.units), 2)
        register(self.c)
        self.press(pg.K_n)
        with patch.object(self.c, "save", side_effect=OSError):
            self.assertRaises(OSError, self.press, pg.K_RETURN)
        balance = self.c.funds
        self.assertIsNone(self.b.parts.order)
        self.click("retry-save")
        self.assertEqual(self.c.funds, balance)
        self.assertEqual(Career.load(self.b.path).parts, self.c.parts)

    def test_rush_option_remains_available_when_standard_delivery_is_too_late(self):
        from tests.test_championship import race

        register(self.c)
        for _ in range(10):
            self.c.record(*race(self.c.season))
        self.press(pg.K_F7, pg.K_n)
        self.assertIsNone(self.b.key(pg.K_RETURN))
        self.press(pg.K_LEFT, pg.K_RETURN)
        self.assertEqual(self.c.due_round("gear-sets"), 12)
