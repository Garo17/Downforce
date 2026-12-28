"""Transmission instruments and per-driver orders on the paused pit wall."""

import unittest
from dataclasses import replace
from unittest.mock import patch

import pygame as pg

from downforce import clutch_board
from downforce.clutch import Clutch
from downforce.draw import GOLD, RED, H, W, text
from downforce.gear_setup import factory
from downforce.grand_prix import GrandPrix
from downforce.timed_runs import TimedRun
from tests import test_weekend


class ClutchBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_snapshot_reads_the_fitted_gears_and_all_three_health_values(self):
        gp = GrandPrix(self.practice, 3, 1967)
        a, b = gp.cars[:2]
        a.fit_gears(factory(4))
        a.gear, a.rpm, a.gear_wear = 3, 8174, 0.81
        a.clutch = Clutch(
            temperature=323,
            wear=0.54,
            slip=0.47,
            engagement=0.64,
            shaft=0.37,
            differential=0.08,
            misses=12,
            lost=2,
            event="GEAR 2 LOST",
        )
        b.fit_gears(replace(factory(6), paddles=True))
        b.clutch = Clutch(temperature=260, wear=0.0005, shaft=0.999, stalled=True)
        before = a.clutch.to_dict(), b.clutch.to_dict()
        with patch.object(clutch_board, "text", wraps=text) as spy:
            sheet = clutch_board.report(gp, "GOLDSTONE")
        self.assertEqual(sheet.get_size(), (W, H))
        self.assertEqual((a.clutch.to_dict(), b.clutch.to_dict()), before)
        left = [c.args for c in spy.call_args_list if c.args[2] < W // 2]
        right = [c.args[1] for c in spy.call_args_list if c.args[2] > W // 2]
        for label in (
            "KIT ARDEN",
            "4-SPEED MANUAL",
            "8,174",
            "323°C",
            "FADING",
            "54%",
            "47%",
            "64%",
            "12",
            "GEAR 2 LOST",
            "19%",
            "63%",
            "92%",
        ):
            self.assertIn(label, [c[1] for c in left])
        for label in ("LUCA BELLINI", "6-SPEED PADDLES", "6", "HOT", "<1%", "STALLED"):
            self.assertIn(label, right)
        # Read the background beside the glyph, away from the lost-gear slash.
        for label, colour in (("2", RED), ("3", GOLD)):
            x, y = next(c[2:4] for c in left if c[1] == label)
            self.assertEqual(sheet.get_at((x - 14, y - 10)), colour)
        self.assertNotIn("5", [c[1] for c in left])

    def test_order_map_respects_bite_limits_and_inactive_cars(self):
        run = TimedRun(self.practice, 1967, human=1)
        items = clutch_board.buttons(run)
        self.assertEqual(len(items), 10)
        rects = [pg.Rect(box) for _, box, _ in items]
        for i, rect in enumerate(rects):
            self.assertEqual(rect.collidelist(rects[:i]), -1)
            self.assertLessEqual(rect.bottom, 690)
        run.cars[0].clutch.bite = 30
        run.cars[1].clutch.bite = 70
        commands = {cmd for cmd, *_ in clutch_board.buttons(run)}
        self.assertIn("bite-0-up", commands)
        self.assertIn("bite-1-down", commands)
        self.assertNotIn("bite-0-down", commands)
        self.assertNotIn("bite-1-up", commands)
        run.status[1] = "STOP"
        run.cars[0].clutch = None
        self.assertFalse(clutch_board.buttons(run))
        with patch.object(clutch_board, "text", wraps=text) as spy:
            clutch_board.report(run, "GOLDSTONE")
        labels = [c.args[1] for c in spy.call_args_list]
        self.assertIn("YOU", labels)
        self.assertIn("NO CLUTCH READINGS", labels)

    def test_race_orders_update_only_the_selected_car_while_paused(self):
        self.click("lights")
        self.app.update(5, {})
        gp = self.d.gp
        a, b = gp.cars[:2]
        before = gp.steps, a.clutch.to_dict(), b.clutch.to_dict()
        self.app.key(pg.K_F4)
        self.assertEqual(self.d.menu, "clutch")
        self.click("shift-0-2")
        self.click("bite-1-down")
        self.app.update(4, {})
        self.assertEqual(gp.steps, before[0])
        self.assertEqual(a.clutch.to_dict(), dict(before[1], mode=2))
        self.assertEqual(b.clutch.to_dict(), dict(before[2], bite=45))
        self.click("brakes")
        self.assertEqual(self.d.menu, "brakes")
        self.app.key(pg.K_F4)
        self.app.key(pg.K_F4)
        self.assertFalse(self.d.menu)
        self.app.update(0.1, {})
        self.assertGreater(gp.steps, before[0])

    def test_practice_and_qualifying_allow_orders_before_release(self):
        for qualifying in (False, True):
            self.w.briefing(qualifying)
            self.w.start()
            run = self.w.run
            self.click("clutch")
            self.click("bite-0-up")
            self.click("shift-1-0")
            self.app.update(1, {})
            self.assertEqual(run.elapsed, 0)
            self.assertEqual(run.cars[0].clutch.bite, 55)
            self.assertEqual(run.cars[1].clutch.mode, 0)
            self.assertIsNone(self.d.key(pg.K_b))
            self.app.key(pg.K_ESCAPE)
            self.assertFalse(self.d.menu)
            self.app.update(0.1, {})
            self.assertGreater(run.elapsed, 0)
