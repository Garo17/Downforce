"""Ignition board hit targets and the isolation of its per-car orders."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import ignition_board as board
from downforce import ignition_service
from downforce.draw import H, W, text
from downforce.ignition import Ignition
from tests import test_weekend


class IgnitionBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp

    def labels(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_physical_cylinders_fit_and_inspect_independently(self):
        w = self.d
        first, second = Ignition(16), Ignition(4)
        first.miss_mask = 1 << 15
        first.power = 0.80
        plug = first.plugs[15]
        plug.wear, plug.fouling, plug.damage = 0.71, 0.48, 0.13
        plug.knock, plug.preignition, plug.temp, plug.misses = 0.32, 0.17, 927.0, 3721
        with patch.object(ignition_service, "state", side_effect=lambda _, i: (first, second)[i]):
            page = board.report(w)
            boxes = []
            buttons = board.buttons(w)
            self.assertEqual(sum(cmd.startswith("spark-cylinder-") for cmd, *_ in buttons), 20)
            for cmd, box, _ in buttons:
                rect = pg.Rect(box)
                self.assertLess(rect.bottom, 695)
                self.assertEqual(rect.collidelist(boxes), -1)
                boxes.append(rect)
                board.control(page, w, cmd, True)
            labels = self.labels()
            for label in ("CYLINDER 16", "15 / 16", "71%", "48%", "13%", "32%", "17%", "927°C", "3,721", "20.0%"):
                self.assertIn(label, labels)
            self.assertTrue(board.action(w, "spark-cylinder-0-7"))
            self.assertTrue(board.action(w, "spark-cylinder-1-4"))
            self.assertFalse(board.action(w, "spark-cylinder-1-5"))
            self.assertFalse(board.action(w, "spark-cylinder-2-1"))
            self.assertFalse(board.action(w, "spark-cylinder-0-0"))
            labels = self.labels()
            self.assertIn("CYLINDER 07", labels)
            self.assertIn("CYLINDER 04", labels)
            self.assertNotIn("CYLINDER 16", labels)

    def test_garage_grade_orders_affect_only_the_selected_car(self):
        w = self.d
        self.assertFalse(board.action(w, "spark-standard-0"))
        self.assertTrue(board.action(w, "spark-cold-0"))
        self.assertEqual([ignition_service.state(w, i).grade for i in range(2)], [0, 1])
        self.assertFalse(board.action(w, "spark-cold-0"))
        w.weekend.briefing(False)
        self.assertTrue(board.action(w, "spark-hot-1"))
        self.assertEqual([ignition_service.state(w, i).grade for i in range(2)], [0, 2])
        self.assertIn("FREE PRACTICE", self.labels())

    def test_timed_and_results_lock_orders_but_allow_inspection(self):
        w = self.d
        w.weekend.briefing(False)
        w.weekend.start()
        for phase in ("timed", "times"):
            self.assertEqual(w.phase, phase)
            controls = board.buttons(w)
            self.assertTrue(controls)
            self.assertTrue(all(cmd.startswith("spark-cylinder-") for cmd, *_ in controls))
            self.assertTrue(board.action(w, "spark-cylinder-0-2"))
            self.assertFalse(board.action(w, "spark-hot-0"))
            self.assertFalse(board.action(w, "spark-plugs-0"))
            self.assertFalse(board.action(w, "spark-electrics-0"))
            self.assertFalse(board.action(w, "spark-retire-confirm-0"))
            self.assertIn("SERVICE LOCKED", self.labels())
            if phase == "timed":
                w.weekend.run.finish()
                w.weekend._classify()

    def test_retirement_requires_a_fresh_confirmation_for_the_same_car(self):
        w = self.d
        w.classic = True
        w.formation = False
        w.start()
        self.assertFalse(board.action(w, "spark-retire-0"))
        w.gp.countdown = 0
        w.gp.step()
        self.assertFalse(board.action(w, "spark-retire-confirm-0"))
        self.assertTrue(board.action(w, "spark-retire-0"))
        self.assertIn(0, w.gp.race.active)
        self.assertIn("RETIREMENT ORDER", self.labels())
        self.assertFalse(board.action(w, "spark-retire-confirm-1"))
        self.assertTrue(board.action(w, "spark-retire-cancel-0"))
        self.assertFalse(board.action(w, "spark-retire-confirm-0"))
        self.assertTrue(board.action(w, "spark-retire-1"))
        self.assertTrue(board.action(w, "spark-retire-confirm-1"))
        self.assertIn(0, w.gp.race.active)
        self.assertNotIn(1, w.gp.race.active)
        self.assertFalse(board.action(w, "spark-retire-1"))
        self.assertIn("RETIRED", self.labels())

    def test_f12_books_ignition_work_as_a_draft(self):
        w = self.d
        w.classic = True
        w.laps = 5
        w.start()
        self.app.key(pg.K_F12)
        self.assertEqual(w.menu, "ignition")
        self.app.action("spark-plugs-0")
        self.assertEqual(w.menu, "strategy")
        self.assertTrue(w.editor.engine_work)
        self.assertIn("Plugs", w.editor.selected.repairs)
        self.assertFalse(any("Plugs" in stop.repairs for stop in w.gp.pits.plans[0]))
