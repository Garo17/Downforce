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
from tests.test_championship import race


class ResearchPageTests(unittest.TestCase):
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

    def test_navigation_and_cancel(self):
        for origin in ("office", "works", "factory"):
            self.b.show(origin)
            self.click("research")
            self.assertEqual(self.b.page, "research")
            for i in range(5):
                self.click(f"research:topic-{i}")
                self.assertEqual(self.b.research.i, i)
            self.press(pg.K_LEFT, pg.K_RETURN)
            self.assertIsNone(self.b.key(pg.K_1))
            self.assertIn("research:confirm", self.render())
            self.press(pg.K_ESCAPE, pg.K_ESCAPE)
            self.assertEqual(self.b.page, origin)
            self.assertFalse(any(self.c.research.studies))

    def test_cancel_test_free_and_fit_control_then_second_copy(self):
        self.press(pg.K_r, pg.K_3, pg.K_TAB, pg.K_RETURN, pg.K_RETURN)
        funds = self.c.funds
        self.click("research:test")
        self.assertIsNone(self.b.key(pg.K_7))
        self.assertIn("research:cancel", self.render())
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.c.funds, funds)
        self.press(pg.K_7)
        self.assertIsNone(self.b.key(pg.K_8))
        self.assertEqual(Career.load(self.b.path).research.fitted, [2, None])
        self.click("research:fit-0")
        self.press(pg.K_8)
        register(self.c)
        self.c.record(*race(self.c.season))
        self.click("research:fit-0")
        self.assertEqual(Career.load(self.b.path).research.fitted, [2, 2])

    def test_transient_save_failure_keeps_accepted_build(self):
        register(self.c)
        self.press(pg.K_r, pg.K_2, pg.K_RETURN)
        with patch.object(self.c, "save", side_effect=OSError):
            self.assertRaises(OSError, self.press, pg.K_RETURN)
        funds = self.c.funds
        self.assertIsNone(self.b.research.pending)
        self.assertIsNone(self.b.key(pg.K_RETURN))
        self.click("retry-save")
        loaded = Career.load(self.b.path)
        self.assertEqual(loaded.funds, funds)
        self.assertEqual(len(loaded.factory.jobs), 1)
        self.assertEqual(loaded.research, self.c.research)
