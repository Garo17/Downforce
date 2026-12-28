"""Torsion Rig controls, comparison and read-only virtual testing."""

import json
import tempfile
import unittest
from pathlib import Path

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font


class TorsionPageTests(unittest.TestCase):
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
        self.book.career = self.career = Career(331, "Wren Racing")
        self.book.show("office")
        self.surface = pg.Surface((W, H))

    def press(self, *keys):
        for key in keys:
            command = self.book.key(key)
            self.assertIsNotNone(command, pg.key.name(key))
            self.book.action(command)

    def controls(self):
        hits = {}
        for cmd, box, *_ in self.book.buttons():
            rect = pg.Rect(box)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(list(hits.values())), -1, cmd)
            hits[cmd] = rect
        return hits

    def click(self, command):
        hits = self.controls()
        self.assertIn(command, hits)
        self.book.draw(self.surface, hits[command].center)
        self.book.action(command)

    def pixels(self, area):
        self.book.draw(self.surface, (-1, -1))
        return pg.image.tobytes(self.surface.subsurface(area), "RGB")

    def test_keyboard_entry_and_return_preserve_selected_car(self):
        self.press(pg.K_F6, pg.K_8, pg.K_v)
        desk = self.book.materials
        self.assertEqual((desk.rig.seat, desk.rig.torque, desk.rig.cycles), (1, 3000, 5000))
        self.press(pg.K_7, pg.K_ESCAPE)
        self.assertIsNone(desk.rig)
        self.assertEqual(desk.seat, 0)
        self.click("materials:rig")
        self.click("materials:rig-car-1")
        self.click("materials:rig-back")
        self.assertEqual(desk.seat, 1)
        self.press(pg.K_ESCAPE)
        self.assertEqual(self.book.page, "office")

    def test_signed_load_bounds_and_cycle_controls(self):
        self.press(pg.K_F6, pg.K_v)
        desk = self.book.materials.rig
        self.click("materials:rig-load-up")
        self.assertEqual(desk.torque, 3500)
        self.click("materials:rig-load-down")
        self.assertEqual(desk.torque, 3000)
        self.press(*([pg.K_RIGHT] * 20))
        self.assertEqual(desk.torque, 6000)
        self.assertNotIn("materials:rig-load-up", self.controls())
        self.press(*([pg.K_LEFT] * 12))
        self.assertEqual(desk.torque, 0)
        self.press(*([pg.K_LEFT] * 20))
        self.assertEqual(desk.torque, -6000)
        self.assertNotIn("materials:rig-load-down", self.controls())
        for key, expected in ((pg.K_UP, 10000), (pg.K_UP, 1000), (pg.K_DOWN, 10000)):
            self.press(key)
            self.assertEqual(desk.cycles, expected)
        for n in (1000, 5000, 10000):
            self.click(f"materials:rig-cycles-{n}")
            self.assertEqual(desk.cycles, n)

    def test_render_comparison_and_endurance_without_wear_or_charge(self):
        lab = self.career.materials
        lab.test(self.career, 1, 1)
        lab.build(self.career, 1, 1, 1)
        lab.fitted[1].condition = 520
        lab.fitted[1].peak = 1.15
        state = json.dumps(self.career.to_dict())
        self.press(pg.K_F6, pg.K_v)
        rig_art = (68, 211, 540, 258)
        standard = self.pixels(rig_art)
        self.press(pg.K_8)
        fitted = self.pixels(rig_art)
        self.assertNotEqual(standard, fitted)
        self.press(*([pg.K_LEFT] * 12))
        self.assertNotEqual(fitted, self.pixels(rig_art))
        endurance = (651, 579, 557, 68)
        before = self.pixels(endurance)
        self.click("materials:rig-cycles-10000")
        self.assertNotEqual(before, self.pixels(endurance))
        self.press(pg.K_ESCAPE)
        self.assertEqual(state, json.dumps(self.career.to_dict()))
        self.assertFalse(self.book.dirty)

