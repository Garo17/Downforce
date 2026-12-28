"""Career dyno interaction, from an empty test bed to two different race engines."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.draw import H, W, font
from downforce.engine_lab import FIT_COST, TEST_COST, build_terms
from downforce.engine_tuning import Tune
from tests.test_career import register
from tests.test_championship import race


class DevelopmentPageTests(unittest.TestCase):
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
        b = CareerBook(Path(folder.name), Path(__file__).resolve().parents[1] / "circuits")
        b.career = self.c = Career(31, "Wren Racing")
        b.show("office")
        self.book = b
        self.surface = pg.Surface((W, H))

    def press(self, *keys):
        for k in keys:
            cmd = self.book.key(k)
            self.assertIsNotNone(cmd, pg.key.name(k))
            self.book.action(cmd)

    def render(self, mouse=(-1, -1)):
        entries = self.book.buttons()
        rects = []
        for cmd, box, *_ in entries:
            rect = pg.Rect(box)
            self.assertTrue(self.surface.get_rect().contains(rect), cmd)
            self.assertEqual(rect.collidelist(rects), -1, cmd)
            rects.append(rect)
        self.book.draw(self.surface, mouse)
        return [row[0] for row in entries]

    def test_sweep_review_skip_and_fit_one_serial(self):
        c = self.c
        c.sign_supplier("bellini-w")
        start = c.funds
        self.assertIn("lab", self.render())
        self.press(pg.K_F9, pg.K_RIGHT, pg.K_DOWN, pg.K_RIGHT)
        lab = self.book.lab
        self.assertEqual(lab.tune, Tune(1, 1, 0))
        self.press(pg.K_RETURN)
        self.assertEqual(self.render(), ["lab:cancel", "lab:confirm"])
        self.press(pg.K_ESCAPE)
        self.assertEqual(c.funds, start)
        self.press(pg.K_RETURN, pg.K_KP_ENTER)
        self.assertTrue(lab.running)
        self.assertEqual(lab.point, lab.test.report.points[0])
        self.assertEqual(Career.load(self.book.path).lab.tests, c.lab.tests)
        lab.tick(3)
        self.assertEqual(lab.point, lab.test.report.points[12])
        self.assertIsNone(self.book.key(pg.K_TAB))
        self.assertEqual(set(self.render()), {"lab:skip"})
        self.press(pg.K_SPACE)
        self.assertFalse(lab.running)
        self.assertIn("lab:build", self.render((677, 393)))
        self.assertGreater(lab.test.report.peak.hp, lab.test.baseline.peak.hp)
        fee, wait = build_terms(c, lab.tune)
        self.assertEqual(wait, 0)
        self.press(pg.K_RETURN, pg.K_RETURN)
        self.assertIn("lab:fit", self.render())
        self.assertEqual(c.stock.pool.current(0).revision, 0)
        self.press(pg.K_RETURN)
        self.assertEqual(self.render(), ["lab:cancel", "lab:confirm"])
        self.press(pg.K_RETURN)
        self.assertNotIn("lab:fit", self.render())
        saved = Career.load(self.book.path)
        self.assertEqual(saved.funds, start - TEST_COST - fee - FIT_COST)
        self.assertEqual(saved.stock.pool.current(0).tune, lab.tune)
        self.assertEqual(saved.stock.pool.current(1).tune, Tune())
        self.press(pg.K_LEFT)
        self.assertIn("lab:fit", self.render())

    def test_unsafe_run_history_paging_and_edit(self):
        c, b = self.c, self.book
        for i in range(15):
            c.test_engine(Tune(i % 5 - 2), i % 4)
        self.press(pg.K_F9)
        for cmd in ("lab:set-0-4", "lab:set-1-4", "lab:map-3", "lab:run", "lab:confirm"):
            self.assertIn(cmd, self.render())
            b.action(cmd)
        b.lab.tick(20)
        self.assertIsNone(b.lab.point)
        self.assertFalse(b.lab.test.report.safe)
        self.assertNotIn("lab:build", self.render())
        self.assertIsNone(b.key(pg.K_RETURN))
        self.press(pg.K_TAB)
        self.assertIn("lab:log-9", self.render())
        b.action("lab:log-9")
        self.assertIn("lab:log-3", self.render())
        b.action("lab:log-3")
        self.assertEqual(b.lab.test, c.lab.tests[3])
        self.press(pg.K_e)
        self.assertEqual((b.lab.tune, b.lab.mode), (c.lab.tests[3].tune, c.lab.tests[3].mode))
        self.press(pg.K_t)
        self.assertIn("lab:confirm", self.render())
        self.press(pg.K_ESCAPE)
        self.assertEqual(len(c.lab.tests), 16)

    def test_order_during_season_and_checkpoint_lock(self):
        c, b = self.c, self.book
        c.sign_supplier("hartwell-w")
        register(c)
        b.show("calendar")
        self.press(pg.K_F9, pg.K_RIGHT, pg.K_RETURN, pg.K_RETURN, pg.K_SPACE)
        self.press(pg.K_RETURN, pg.K_RETURN)
        self.assertIsNotNone(c.lab.pending)
        self.assertNotIn("lab:fit", self.render())
        self.press(pg.K_ESCAPE)
        self.assertEqual(b.page, "calendar")
        c.record(*race(c.season))
        self.assertEqual(len(c.lab.specs), 2)
        self.press(pg.K_F9)
        with patch.object(c.season, "checkpoint", {"round": 2}):
            self.assertNotIn("lab:run", self.render())
            self.press(pg.K_TAB, pg.K_TAB)
            self.assertNotIn("lab:fit", self.render())
        self.assertIn("lab:fit", self.render())
        c.order_engine(0, 0, "Replace")
        self.assertNotIn("lab:fit", self.render())

    def test_historical_test_keeps_its_original_trace_until_retested(self):
        c, b = self.c, self.book
        first = c.test_engine(Tune(1))
        c.sign_supplier("hartwell")
        self.press(pg.K_F8, pg.K_F9, pg.K_TAB)
        self.assertEqual(b.lab.test, first)
        self.assertNotIn("lab:build", self.render())
        self.press(pg.K_e)
        self.assertIsNone(b.lab.test)
        self.assertIn("lab:run", self.render())
        self.press(pg.K_RETURN, pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(b.lab.test.layout, "V8")
        self.assertIn("lab:build", self.render())
        self.press(pg.K_ESCAPE)
        self.assertEqual(b.page, "supply")
        self.assertTrue(b.supply.factory)
        self.press(pg.K_ESCAPE)
        self.assertEqual(b.page, "office")

    def test_save_retry_does_not_buy_another_pull(self):
        b = self.book
        self.press(pg.K_F9, pg.K_LEFT, pg.K_RETURN)
        with patch.object(self.c, "save", side_effect=OSError), self.assertRaises(OSError):
            self.press(pg.K_RETURN)
        self.assertIn("retry-save", self.render())
        funds = self.c.funds
        b.action("retry-save")
        saved = Career.load(b.path)
        self.assertEqual(saved.funds, funds)
        self.assertEqual(len(saved.lab.tests), 1)
        self.assertFalse(b.dirty)

