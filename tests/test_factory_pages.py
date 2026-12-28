"""Factory orders, navigation, hitboxes and saving through the Career Book."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font, text
from downforce.factory import DEPARTMENTS, FACILITIES


class FactoryPageTests(unittest.TestCase):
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
        boxes = {}
        drawn = []
        for cmd, box, *_ in self.book.buttons():
            rect = pg.Rect(box)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(drawn), -1, cmd)
            drawn.append(rect)
            boxes[cmd] = rect
        self.book.draw(self.surface, (-1, -1))
        return boxes

    def click(self, command):
        boxes = self.render()
        self.assertIn(command, boxes)
        pos = boxes[command].center
        hits = [cmd for cmd, rect, *_ in self.book.buttons() if pg.Rect(rect).collidepoint(pos)]
        self.assertEqual(hits, [command])
        self.book.draw(self.surface, pos)
        self.book.action(hits[0])

    def test_department_orders_cancel_and_save_grade_changes(self):
        self.assertIn("factory", self.render())
        self.press(pg.K_f, pg.K_3, pg.K_LEFT)
        desk = self.book.factory
        self.assertEqual((desk.department, desk.grade), (2, 2))
        departments = [cmd for cmd in self.render() if cmd.startswith("factory:department-")]
        self.assertEqual(len(departments), len(DEPARTMENTS))
        initial = self.c.factory.teams[2].staff[2]
        self.press(pg.K_RETURN)
        self.assertEqual(list(self.render()), ["factory:cancel", "factory:confirm"])
        self.assertIsNone(self.book.key(pg.K_TAB))
        self.click("factory:cancel")
        self.assertEqual(self.c.factory.teams[2].staff[2], initial)
        self.press(pg.K_RETURN, pg.K_KP_ENTER)
        self.assertEqual(Career.load(self.book.path).factory.teams[2].staff[2], initial + 1)
        self.press(pg.K_x, pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(Career.load(self.book.path).factory.teams[2].staff[2], initial)
        self.press(pg.K_d)
        self.assertEqual(self.book.page, "works")
        self.assertIn("factory", self.render())

    def test_facilities_can_be_browsed_and_upgraded_with_mouse(self):
        self.click("factory")
        self.click("factory:facilities")
        facilities = [cmd for cmd in self.render() if cmd.startswith("factory:facility-")]
        self.assertEqual(len(facilities), len(FACILITIES))
        self.press(pg.K_7, pg.K_DOWN)
        self.assertEqual(self.book.factory.facility, 0)
        self.click("factory:facility-4")
        old = self.c.factory.levels[4]
        self.click("factory:review")
        labels = self.labels()
        row = next(label[2] for label in labels if label[0] == "Available after approval")
        self.click("factory:confirm")
        saved = Career.load(self.book.path)
        self.assertIn(f"\u00a3{saved.available:,}k", [label[0] for label in labels if label[2] == row])
        self.assertEqual(saved.factory.levels[4], old + 1)
        self.press(pg.K_TAB)
        self.assertIn("factory:department-0", self.render())
        self.click("office")
        self.assertEqual(self.book.page, "office")


    def labels(self):
        with patch("downforce.career_pages.text", wraps=text) as drawn:
            self.render()
        return [call.args[1:4] for call in drawn.call_args_list]

    def test_transfer_remains_available_during_simultaneous_builds(self):
        self.c.manage_factory("upgrade", 0)
        self.c.manage_factory("hire", 2, 2)
        self.c.sign(0, 2, 70, 0, 1)
        self.c.sign(1, 5, 70, 0, 1)
        self.c.register()
        self.c.develop("engine")
        self.c.develop("chassis")
        self.press(pg.K_f, pg.K_h)
        labels = [label[0] for label in self.labels()]
        self.assertIn("Engine  0%  R02", labels)
        self.assertIn("Chassis  0%  R03", labels)
        self.assertNotIn("factory:review", self.render())
        self.assertIsNone(self.book.key(pg.K_RETURN))
        self.press(pg.K_TAB)
        self.assertNotIn("factory:review", self.render())
        self.press(pg.K_TAB, pg.K_3, pg.K_LEFT, pg.K_m, pg.K_RIGHTBRACKET)
        self.assertEqual(self.book.factory.target, 3)
        self.click("factory:target-1")
        self.press(pg.K_RETURN)
        self.assertTrue(any("Engine R02 > R03" in label[0] for label in self.labels()))
        self.press(pg.K_RETURN)
        saved = Career.load(self.book.path)
        self.assertEqual((saved.factory.teams[2].staff[2], saved.factory.teams[1].staff[2]), (0, 1))
        self.assertEqual(saved.due_round("engine"), 3)

    def test_retry_save_does_not_pay_twice(self):
        self.press(pg.K_f, pg.K_TAB, pg.K_RETURN)
        level = self.c.factory.levels[0]
        expected = self.c.funds - self.c.factory_plan("upgrade", 0).cost
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.press(pg.K_RETURN)
        self.assertIsNone(self.book.factory.pending)
        self.assertEqual(self.c.factory.levels[0], level + 1)
        self.click("retry-save")
        saved = Career.load(self.book.path)
        self.assertEqual((saved.factory.levels[0], saved.funds), (level + 1, expected))

