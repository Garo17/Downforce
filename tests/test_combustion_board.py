"""Combustion controls follow each car through a race weekend."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import combustion_board as board
from downforce.combustion import reading, settings
from downforce.draw import H, W, text
from downforce.engine_tuning import Tune
from tests import test_weekend


class CombustionBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp

    def labels(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_entry_orders_change_each_car_and_respect_trim_limits(self):
        w = self.d
        w.engines.current(0).tune = Tune(mixture=2)
        w.engines.current(1).tune = Tune(ignition=-2)
        targets = board.buttons(w)
        self.assertEqual(len(targets), 14)
        page = board.report(w)
        used = []
        for cmd, box, _ in targets:
            rect = pg.Rect(box)
            self.assertLess(rect.bottom, 695)
            self.assertEqual(rect.collidelist(used), -1)
            board.control(page, w, cmd, True)
            used.append(rect)
        for cmd in ("comb-map-0-2", "comb-map-1-0", "comb-mixture-0-up", "comb-ignition-1-down"):
            self.assertTrue(board.action(w, cmd))
        self.assertTrue(board.action(w, "comb-mixture-0-up"))
        self.assertTrue(board.action(w, "comb-ignition-1-down"))
        for cmd in ("comb-mixture-0-up", "comb-ignition-1-down", "comb-map-2-0", "comb-map-0-3", "comb-ignition-0-2"):
            self.assertFalse(board.action(w, cmd))
        self.assertEqual(settings(w, 0), (2, 2, 0, 2, 0))
        self.assertEqual(settings(w, 1), (0, 0, -2, 0, -2))
        labels = self.labels()
        self.assertIn("+12%", labels)
        self.assertIn("-8°", labels)
        self.assertIsNone(w.weekend.run)

    def test_briefing_and_timed_sessions_use_standard_with_active_trim_orders(self):
        w = self.d
        w.mixes[0] = 0
        w.weekend.briefing(False)
        self.assertEqual(settings(w, 0)[0], 1)
        self.assertFalse(board.action(w, "comb-map-0-2"))
        self.assertTrue(board.action(w, "comb-mixture-0-up"))
        self.assertIn("FREE PRACTICE", self.labels())
        w.classic = True
        w.weekend.human = 0
        w.weekend.start()
        run = w.weekend.run
        self.assertEqual(w.phase, "timed")
        self.assertEqual(settings(w, 0), (1, 0, 0, 1, 0))
        self.assertIn(0, run.active)
        self.assertNotIn(1, run.active)
        self.assertTrue(board.action(w, "comb-ignition-0-down"))
        self.assertFalse(board.action(w, "comb-ignition-1-down"))
        self.assertFalse(board.action(w, "comb-map-0-2"))
        self.assertEqual(run.cars[0].engine_trim, (1, -1))
        self.assertEqual(run.cars[1].engine_trim, (0, 0))
        self.assertEqual(w.mixes, [0, 1])
        run.finish()
        w.weekend._classify()
        self.assertEqual(w.phase, "times")
        self.assertFalse(board.buttons(w))
        self.assertFalse(board.action(w, "comb-mixture-0-down"))
        self.assertIn("TRIM LOCKED", self.labels())

    def test_live_orders_use_driver_order_and_stop_on_retirement(self):
        w = self.d
        w.classic = True
        w.start()
        gp = w.gp
        gp.race.order.reverse()
        self.assertTrue(board.action(w, "comb-map-1-2"))
        self.assertTrue(board.action(w, "comb-mixture-1-down"))
        self.assertTrue(board.action(w, "comb-ignition-0-up"))
        self.assertEqual(gp.stints[1].mixture, 2)
        self.assertEqual(gp.cars[1].engine_trim, (-1, 0))
        self.assertEqual(gp.cars[0].engine_trim, (0, 1))
        gp.cars[0].rpm = 8000
        gp.pack.drivers[0].gas = 1.0
        sample = reading(w, 0)
        labels = self.labels()
        for label in (
            f"{sample.afr:.2f}:1", f"{sample.advance:.1f}°", f"TARGET  {sample.target:.1f}°",
            f"{sample.efficiency:.0%}", f"{sample.knock * 100:.0f}/100", "8,000 RPM", "LOAD  100%",
        ):
            self.assertIn(label, labels)
        self.assertEqual(gp.steps, 0)
        gp.race.retire(0)
        self.assertFalse(board.action(w, "comb-map-0-2"))
        self.assertFalse(board.action(w, "comb-ignition-0-up"))
        self.assertEqual(len(board.buttons(w)), 7)
        w.phase = "result"
        self.assertIn("RETIRED", self.labels())
        self.assertFalse(board.buttons(w))
        self.assertFalse(board.action(w, "comb-ignition-1-up"))
