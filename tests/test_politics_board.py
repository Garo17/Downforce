"""The politics report and its car-specific controls."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce import politics_board as board
from downforce.draw import H, W, drawing_board, font, text


class PoliticsBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        self.desk = SimpleNamespace(name="Adelaide", phase="entry", tyre_run=None)
        self.drivers = (
            SimpleNamespace(
                name="Tess Turner",
                role="Number one",
                mood="Confident",
                request="Wants priority while fighting for the title",
                promise="Team backing in the title race",
                feedback="The team is behind me.",
                contract="£400,000 salary / 14 points",
                met=True,
                priority=True,
            ),
            SimpleNamespace(
                name="Vera King",
                role="Number two",
                mood="Restless",
                request="Wants a fair chance to race the other car",
                promise="",
                feedback="",
                contract="£250,000 salary / 12 points",
                met=False,
                priority=False,
            ),
        )
        self.service = SimpleNamespace(
            view=Mock(side_effect=lambda _, i: self.drivers[i]),
            available=Mock(return_value=True),
            order=Mock(),
        )
        service_patch = patch.object(board, "politics", self.service)
        service_patch.start()
        self.addCleanup(service_patch.stop)

    def test_report_shows_role_concern_promise_and_reply_for_each_driver(self):
        self.desk.politics_test = True
        with (
            patch.object(board, "text", wraps=text) as printed,
            patch.object(board, "drawing_board", wraps=drawing_board) as header,
        ):
            self.assertEqual(board.report(self.desk).get_size(), (W, H))
        self.assertEqual(header.call_args.args[1:], ("GARAGE    PGDN", "TEAM POLITICS"))
        labels = [call.args[1] for call in printed.call_args_list]
        for driver in self.drivers:
            for label in (
                driver.name.upper(), driver.role, driver.mood, driver.request, driver.contract,
            ):
                self.assertIn(label, labels)
        for label in (
            self.drivers[0].promise, self.drivers[0].feedback, "No promise made", "No response yet",
            "One private meeting per driver each weekend. Upgrade promises are career only.",
            "Politics test  /  Press Esc then R to start the race.",
        ):
            self.assertIn(label, labels)
        self.assertEqual(labels.count("MET"), 1)
        self.assertEqual(labels.count("BACKED ON TRACK"), 1)

    def test_commands_follow_availability_and_target_the_chosen_driver(self):
        def available(w, i, job):
            if job in ("equal", "lead"):
                return w.phase == "entry"
            return i == 0

        self.service.available.side_effect = available
        self.assertEqual({cmd for cmd, *_ in board.buttons(self.desk)}, {
            "politics-equal-0", "politics-lead-1", "relations", "politics-close",
            *(f"politics-{job}-0" for job, _ in board.MEETINGS),
        })
        self.assertFalse(board.action(self.desk, "politics-lead-0"))
        self.assertFalse(board.action(self.desk, "politics-title-1"))
        self.assertFalse(board.action(self.desk, "politics-equal-1"))
        self.service.order.assert_not_called()
        self.assertTrue(board.action(self.desk, "politics-lead-1"))
        self.service.order.assert_called_once_with(self.desk, 1, "lead")

        self.desk.phase = "live"
        self.assertFalse(board.action(self.desk, "politics-equal-0"))
        self.assertTrue(board.action(self.desk, "politics-free-0"))
        self.service.order.assert_called_with(self.desk, 0, "free")

    def test_selected_hierarchy_and_click_targets_fit_the_report(self):
        self.drivers[0].role = self.drivers[1].role = "Equal status"
        surface = board.report(self.desk)
        rects = []
        for cmd, box, _ in board.buttons(self.desk):
            rect = pg.Rect(box)
            self.assertTrue(surface.get_rect().contains(rect))
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            if cmd.startswith("politics-") and cmd != "politics-close":
                point = (rect.x + 3, rect.y + 3)
                before = surface.get_at(point)
                board.control(surface, self.desk, cmd, True)
                self.assertNotEqual(surface.get_at(point), before)

        equal = next(choice for choice in board._hierarchy(self.desk, self.drivers) if choice.selected)
        self.assertEqual(equal.command, "politics-equal-0")
        self.assertEqual(surface.get_at((equal.box[0] + 9, equal.box[1] + 9)), board.GOLD)
