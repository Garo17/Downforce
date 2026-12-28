"""Career dyno controls, combustion readouts and release of a calibrated engine."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.career_pages import Sheet
from downforce.draw import H, W, font
from downforce.engine_tuning import Tune


class CalibrationPageTests(unittest.TestCase):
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
        self.book.career = self.c = Career(31, "Wren Racing")
        self.book.show("office")
        self.surface = pg.Surface((W, H))

    def press(self, *keys):
        for key in keys:
            cmd = self.book.key(key)
            self.assertIsNotNone(cmd, pg.key.name(key))
            self.book.action(cmd)

    def click(self, cmd):
        self.assertIn(cmd, [row[0] for row in self.book.buttons()])
        self.book.action(cmd)

    def labels(self, mouse=(-1, -1)):
        with patch.object(Sheet, "t", autospec=True, side_effect=Sheet.t) as printed:
            self.book.draw(self.surface, mouse)
        return [call.args[1] for call in printed.call_args_list]

    def test_switch_controls_clamp_and_reset(self):
        self.press(pg.K_F9, pg.K_RIGHT)
        self.click("lab:calibration")
        self.assertEqual(self.book.lab.field, 3)
        rects = []
        for cmd, rect, *_ in self.book.buttons():
            rect = pg.Rect(rect)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(rects), -1, cmd)
            rects.append(rect)
        self.press(pg.K_LEFT, pg.K_LEFT, pg.K_LEFT)
        self.click("lab:set-4-4")
        self.press(pg.K_RIGHT, pg.K_UP, pg.K_3, pg.K_c)
        self.assertEqual(self.book.lab.tune, Tune(cam=1, mixture=-2, ignition=2))
        self.assertEqual(self.book.lab.field, 0)
        self.press(pg.K_c, pg.K_r)
        self.assertEqual((self.book.lab.tune, self.book.lab.mode), (Tune(), 1))

    def test_combustion_at_run_speed_and_released_spec(self):
        self.c.sign_supplier("bellini-w")
        self.press(pg.K_F9, pg.K_c, pg.K_RIGHT, pg.K_DOWN, pg.K_RIGHT,
                   pg.K_RETURN, pg.K_RETURN)
        lab = self.book.lab
        test = lab.test
        self.assertEqual(test.tune, Tune(mixture=1, ignition=1))
        self.assertIsNone(self.book.key(pg.K_c))
        lab.tick(3)
        self.assert_point_labels(test.report.points[12], test.baseline.points[12], self.labels())
        self.press(pg.K_SPACE)
        labels = self.labels((844, 350))
        self.assert_point_labels(test.report.points[12], test.baseline.points[12], labels)
        self.assertTrue(any(label.startswith("PASS ") for label in labels))
        self.press(pg.K_TAB)
        self.assertIn("Fuel trim +3%   /   Spark +2°", self.labels())
        self.press(pg.K_e)
        self.assertEqual(lab.test, test)
        self.assertIn(lab.field, (3, 4))
        self.press(pg.K_RETURN, pg.K_RETURN)
        labels = self.labels()
        self.assertIn("SPEC B", labels)
        self.assertIn("+3%", labels)
        self.assertIn("+2°", labels)
        self.assertIn(f"{test.report.peak.combustion.efficiency:.1%}", labels)
        self.press(pg.K_RETURN, pg.K_RETURN)
        saved = Career.load(self.book.path)
        self.assertEqual(saved.stock.pool.current(0).tune, test.tune)
        self.assertEqual(saved.stock.pool.current(1).tune, Tune())

    def assert_point_labels(self, point, baseline, labels):
        burn = point.combustion
        self.assertIn(f"{point.rpm:,} RPM", labels)
        self.assertIn(f"{burn.afr:.2f}", labels)
        self.assertIn(f"Spec A {baseline.combustion.afr:.2f}", labels)
        self.assertIn(f"{burn.advance:.1f}° BTDC", labels)
        self.assertIn(f"{burn.efficiency:.1%}", labels)
        self.assertIn("KNOCK INDEX", labels)
