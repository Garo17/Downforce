"""Materials desk navigation, sign-off and retry after a failed save."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from tests.test_career import register


class MaterialsPageTests(unittest.TestCase):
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

    def test_all_materials_layups_and_navigation(self):
        for origin in ("office", "factory"):
            self.b.show(origin)
            self.click("materials")
            for i in range(4):
                self.click(f"materials:type-{i}")
                for j in range(3):
                    self.click(f"materials:skin-{j}")
                    self.assertEqual((self.b.materials.material, self.b.materials.layup), (i, j))
                    self.assertEqual("materials:test" in self.render(), i < 2)
            self.assertIsNone(self.b.key(pg.K_RETURN))
            self.press(pg.K_ESCAPE)
            self.assertEqual(self.b.page, origin)
        for origin in ("works", "research", "parts"):
            self.b.show("office")
            self.b.show(origin)
            self.press(pg.K_F6, pg.K_ESCAPE)
            self.assertEqual(self.b.page, origin)
            self.press(pg.K_ESCAPE)
            self.assertEqual(self.b.page, "office")

    def test_test_trace_cancel_and_sign_for_each_seat(self):
        self.press(pg.K_F6, pg.K_LEFT)
        self.click("materials:test")
        self.click("materials:trace")
        self.assertTrue(self.b.materials.trace)
        self.render()
        self.press(pg.K_t, pg.K_RETURN)
        self.assertIsNone(self.b.key(pg.K_8))
        self.assertIsNone(self.b.key(pg.K_RIGHT))
        self.click("materials:cancel")
        self.assertIsNone(self.c.materials.fitted[0])
        self.click("materials:car-1")
        self.click("materials:build")
        self.click("materials:confirm")
        self.assertEqual(self.c.materials.fitted[1].recipe, 3)
        self.assertIsNone(self.b.key(pg.K_RETURN))
        self.press(pg.K_7, pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(self.c.materials.fitted[0].recipe, 3)
        self.assertEqual(Career.load(self.b.path).materials, self.c.materials)

    def test_retry_only_saves_and_never_recharges(self):
        register(self.c)
        self.press(pg.K_F6, pg.K_RETURN, pg.K_RETURN)
        with patch.object(self.c, "save", side_effect=OSError):
            self.assertRaises(OSError, self.press, pg.K_RETURN)
        self.assertTrue(self.b.dirty)
        self.assertFalse(self.b.materials.pending)
        funds = self.c.funds
        self.click("retry-save")
        self.assertEqual(self.c.funds, funds)
        self.assertEqual(Career.load(self.b.path).materials, self.c.materials)
        self.assertEqual(len(self.c.factory.jobs), 1)

    def test_service_after_a_weekend(self):
        from tests.test_championship import race

        self.press(pg.K_F6, pg.K_RETURN, pg.K_RETURN, pg.K_RETURN)
        register(self.c)
        gp, grid = race(self.c.season)
        gp.race.distance = [120000, 120000]
        self.c.record(gp, grid)
        self.click("materials:repair")
        self.click("materials:confirm")
        self.assertTrue(self.c.materials.fitted[0].repaired)
        self.assertNotIn("materials:repair", self.render())
        self.assertEqual(Career.load(self.b.path).materials, self.c.materials)
