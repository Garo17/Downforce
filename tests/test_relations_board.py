"""The team relations report and its live order controls."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce import relations_board as board
from downforce.draw import H, W, drawing_board, font, text


class RelationsBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        names = ("Tess Turner", "Vera King", "Eddie Moss", "Sami Rai", "Ruth Fry", "Lee West")
        self.drivers = [
            SimpleNamespace(
                name=names[i],
                trust="Strained" if i == 0 else "Confident",
                response="Hold refused" if i == 0 else "",
                note="Watch for a refusal." if i == 0 else "The driver trusts the pit wall.",
                trust_score=0.18842,
                rows=tuple(
                    SimpleNamespace(
                        number=j + 7,
                        name=name,
                        bond="Fierce rivals" if j < 2 else "Respect",
                        history="3 close duels" if j < 2 else "No recent duel",
                        rivalry_score=0.81173,
                    )
                    for j, name in enumerate(names)
                    if i != j
                ),
                tactic="race",
                loan=False,
                talked=False,
            )
            for i in range(2)
        ]
        self.service = SimpleNamespace(
            view=Mock(side_effect=lambda _, i: self.drivers[i]),
            available=Mock(return_value=True),
            order=Mock(),
        )
        service_patch = patch.object(board, "relationships", self.service)
        service_patch.start()
        self.addCleanup(service_patch.stop)
        self.desk = SimpleNamespace(phase="entry", name="Goldstone", tyre_run=None)

    def labels(self):
        with patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.desk).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def commands(self):
        return {cmd for cmd, *_ in board.buttons(self.desk)}

    def test_report_shows_both_drivers_and_all_relationships_as_words(self):
        self.desk.rivalry_test = True
        with patch.object(board, "drawing_board", wraps=drawing_board) as header:
            labels = self.labels()
        self.assertEqual(header.call_args.args[1:], ("GARAGE    PGUP", "TEAM RELATIONS"))
        for label in (
            "TRUST IN TEAM", "Strained", "Hold refused", "Watch for a refusal.",
            "Confident", "No reply yet", "Fierce rivals", "3 close duels",
            "1989 rivalry test. 07 distrusts the team. Press Esc then R to race.",
        ):
            self.assertIn(label, labels)
        self.assertEqual(labels.count("TEAMMATE"), 2)
        for driver in self.drivers:
            for row in driver.rows:
                self.assertEqual(labels.count(row.name), 1 if row.number < 9 else 2)
        self.assertFalse(any("0.18842" in label or "0.81173" in label for label in labels))

    def test_orders_are_live_only_and_target_the_selected_car(self):
        for phase in ("entry", "briefing", "timed", "times", "result"):
            with self.subTest(phase=phase):
                self.desk.phase = phase
                self.assertEqual(self.commands(), {"mind", "relations-close"})
                self.assertFalse(board.action(self.desk, "relations-hold-0"))
        self.service.available.assert_not_called()
        self.service.order.assert_not_called()

        self.desk.phase = "live"
        self.drivers[0].loan = True
        self.drivers[0].tactic = "yield"
        self.drivers[1].talked = True
        self.service.available.side_effect = lambda _, i, job: (i, job) != (1, "talk")
        self.assertEqual(self.commands(), {
            "mind", "relations-close", "relations-race-0", "relations-race-1",
            "relations-hold-0", "relations-hold-1", "relations-yield-0", "relations-yield-1",
            "relations-return-0", "relations-loan-1", "relations-talk-0",
        })
        self.assertFalse(board.action(self.desk, "relations-loan-0"))
        self.assertFalse(board.action(self.desk, "relations-talk-1"))
        self.assertTrue(board.action(self.desk, "relations-return-0"))
        self.service.order.assert_called_once_with(self.desk, 0, "return")
        labels = self.labels()
        for label in ("PLACE OWED TO TEAMMATE", "Letting teammate by", "TALK USED"):
            self.assertIn(label, labels)

    def test_controls_fit_onscreen_and_have_individual_hover_targets(self):
        self.desk.phase = "live"
        surface = board.report(self.desk)
        rects = []
        for cmd, box, _ in board.buttons(self.desk):
            rect = pg.Rect(box)
            self.assertTrue(surface.get_rect().contains(rect))
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            if cmd.startswith("relations-") and cmd != "relations-close":
                before = surface.get_at(rect.topleft + pg.Vector2(3, 3))
                board.control(surface, self.desk, cmd, True)
                self.assertNotEqual(surface.get_at(rect.topleft + pg.Vector2(3, 3)), before)
