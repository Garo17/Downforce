"""Driver fitness through the classic race weekend screens and controls."""

import unittest
from dataclasses import asdict
from unittest.mock import patch

import pygame as pg

from downforce import fitness_board as board
from downforce import fitness_service
from downforce.draw import H, W, text
from tests import test_weekend


class FitnessBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def commands(self):
        return {cmd for cmd, *_ in board.buttons(self.d)}

    def labels(self):
        with patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.d).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def test_garage_sets_each_bottle_and_auto_drink_independently(self):
        self.app.key(pg.K_END)
        self.assertEqual(self.d.menu, "fitness")
        self.assertIsNone(self.d.tyre_run)
        self.assertNotIn("fitness-drink-0", self.commands())
        self.assertIn("fitness-close", self.commands())
        self.click("fitness-large-0")
        self.click("fitness-small-1")
        before = [fitness_service.state(self.d, i).auto for i in range(2)]
        self.click("fitness-auto-1")
        drivers = [fitness_service.state(self.d, i) for i in range(2)]
        self.assertEqual([driver.capacity for driver in drivers], [1.2, 0.4])
        self.assertEqual(
            [driver.auto for driver in drivers], [before[0], not before[1]]
        )
        self.assertNotIn("fitness-large-0", self.commands())
        self.assertFalse(board.action(self.d, "fitness-large-2"))
        labels = self.labels()
        for label in (
            "DRIVER CONDITION",
            "BOTTLE SETUP",
            "1.20 / 1.20 L",
            "0.40 / 0.40 L",
            "DRIVER PROFILE",
        ):
            self.assertIn(label, labels)
        self.click("fitness-close")
        self.assertFalse(self.d.menu)

    def test_live_orders_follow_physical_car_and_retirement_locks_controls(self):
        d = self.d
        d.formation = False
        d.start()
        d.gp.race.order.reverse()
        self.app.key(pg.K_END)
        self.assertEqual(d.menu, "fitness")
        self.assertNotIn("fitness-large-0", self.commands())
        page, rects = board.report(d), []
        for cmd, box, _ in board.buttons(d):
            rect = pg.Rect(box)
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            if cmd != "fitness-close":
                board.control(page, d, cmd, True)
        self.click("fitness-push-0")
        self.click("fitness-save-1")
        self.assertEqual([fitness_service.state(d, i).pace for i in range(2)], [2, 0])
        # Cooling protection may reset the order after the driver's last sample.
        d.gp.pace[0] = 1
        self.assertIn("fitness-push-0", self.commands())
        self.assertNotIn("fitness-normal-0", self.commands())
        d.gp.countdown = 0
        row = fitness_service.state(d, 0)
        row.deficit = 0.288
        before = row.bottle
        self.click("fitness-drink-0")
        self.assertLess(fitness_service.state(d, 0).bottle, before)
        self.assertEqual(
            fitness_service.state(d, 1).bottle, fitness_service.state(d, 1).capacity
        )
        d.gp.race.retire(0)
        self.assertFalse(board.action(d, "fitness-save-0"))
        self.assertFalse(board.action(d, "fitness-auto-0"))
        self.assertIn("RETIRED", self.labels())
        self.click("fitness-close")
        d.phase = "result"
        self.app.key(pg.K_END)
        self.assertEqual(d.menu, "fitness")
        self.assertEqual(self.commands(), {"fitness-close"})
        self.assertIn("FINAL READINGS", self.labels())

    def test_practice_and_classification_show_stored_readings_without_orders(self):
        d = self.d
        d.weekend.briefing(False)
        self.app.key(pg.K_END)
        self.assertIn("FREE PRACTICE", self.labels())
        self.assertIn("fitness-large-0", self.commands())
        self.click("fitness-close")
        d.weekend.start()
        for phase, message in (
            ("timed", "INSPECTION ONLY"),
            ("times", "FINAL READINGS"),
        ):
            with self.subTest(phase=phase):
                self.assertEqual(d.phase, phase)
                self.app.key(pg.K_END)
                self.assertEqual(d.menu, "fitness")
                before = [asdict(fitness_service.state(d, i)) for i in range(2)]
                labels = self.labels()
                for label in (
                    message,
                    "CORE TEMP",
                    "HEART RATE",
                    "MUSCLE FATIGUE",
                    "FOCUS LOSS",
                    "SWEAT LOSS",
                ):
                    self.assertIn(label, labels)
                self.assertEqual(self.commands(), {"fitness-close"})
                self.assertFalse(board.action(d, "fitness-auto-1"))
                self.assertEqual(
                    [asdict(fitness_service.state(d, i)) for i in range(2)], before
                )
                self.click("fitness-close")
                if phase == "timed":
                    d.weekend.run.finish()
                    d.weekend._classify()
