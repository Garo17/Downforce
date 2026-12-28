"""The race strategy sheet presents the advice it can actually send."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import strategy_board as board
from downforce.draw import H, W
from downforce.intelligence import Advice
from downforce.strategists import Strategist

UNDERCUT = Advice(
    call="UNDERCUT", reason="Box before the rival to gain time on fresh tyres.",
    lap=3, planned=5, window=(3, 5), fuel=7.2, life=2.7, compound=1,
    loss=18.4, queue=2.3, rejoin=4, gap=1.8, gain=3.1, confidence=86,
    actionable=True, button="BOX LAP 03",
)


def fixture():
    race = SimpleNamespace(
        retired=set(), finish=[None] * 6, order=[2, 3, 4, 0, 1, 5],
    )
    gp = SimpleNamespace(lap=3, laps=12, race=race, pits=SimpleNamespace(visits=[None] * 6))
    wall = SimpleNamespace(
        name="Goldstone Grand Prix", phase="live", gp=gp, laps=12, strategy_test=False,
    )
    strategist = Strategist("Rita Grant", 90, 74, 81, 65, 63, 59, 86)
    advice = [
        UNDERCUT,
        Advice(
            call="STAY OUT", reason="Clean air ahead. The tyres and fuel can reach the flag.",
            lap=12, planned=12, window=(12, 12), fuel=10.3, life=11.8, loss=15.0, compound=None,
            queue=0.0, rejoin=1, gap=0.0, gain=0.0, confidence=74, actionable=False, button="",
        ),
    ]
    return wall, strategist, advice


class StrategyBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()

    def setUp(self):
        self.wall, self.strategist, self.advice = fixture()
        mocks = patch.multiple(
            board.intelligence, read=lambda w, i: self.advice[i],
            analyst=lambda w: self.strategist, era=lambda w: "Live timing",
        )
        mocks.start()
        self.addCleanup(mocks.stop)

    def labels(self):
        with patch.object(board, "text", wraps=board.text) as capture:
            self.assertEqual(board.report(self.wall).get_size(), (W, H))
        return [call.args[1] for call in capture.call_args_list]

    def test_report_shows_both_calls_and_their_forecasts(self):
        labels = self.labels()
        for value in (
            "RITA GRANT", "TACTICS", 90, "LIVE TIMING    /    LAP 03 / 12", "07", "08",
            "UNDERCUT", "STAY OUT", "86%", "LAP 05", "LAP 03", "03 TO 05", "SOFT",
            "7.2 laps", "2.7 laps", "18.4s", "2.3s", "P4", "1.8s", "+3.1s",
            "FINISH", "PIT FORECAST   /   IF PITTING", "CLEAR", "MONITORING",
        ):
            self.assertIn(value, labels)

    def test_actionable_buttons_fit_and_target_the_correct_car(self):
        self.advice[1] = replace(UNDERCUT, call="BOX NOW")
        buttons = board.buttons(self.wall)
        self.assertEqual({cmd for cmd, *_ in buttons}, {"strategy-live-0", "strategy-live-1", "strategy-live-close"})
        rects = [pg.Rect(box) for _, box, _ in buttons]
        for j, rect in enumerate(rects):
            self.assertTrue(pg.Rect(0, 0, W, H).contains(rect))
            self.assertEqual(rect.collidelist(rects[j + 1:]), -1)
        with patch.object(board.intelligence, "accept", side_effect=(True, False)) as accept:
            self.assertTrue(board.action(self.wall, "strategy-live-1"))
            self.assertFalse(board.action(self.wall, "strategy-live-0"))
            self.assertFalse(board.action(self.wall, "strategy-live-close"))
        self.assertEqual([call.args for call in accept.call_args_list], [(self.wall, 1), (self.wall, 0)])

    def test_in_pit_and_retired_cars_have_no_visible_actions(self):
        self.advice[:] = [None, None]
        self.wall.gp.race.retired.add(0)
        self.wall.gp.pits.visits[1] = object()
        labels = self.labels()
        self.assertIn("RETIRED", labels)
        self.assertIn("IN THE PITS", labels)
        self.assertEqual(board.buttons(self.wall), [board.BACK])

    def test_inspection_only_phases_hide_orders(self):
        self.wall.gp.race.finish[0] = 123.0
        self.wall.gp.race.retired.add(1)
        for phase, status in (("result", "FINISHED"), ("timed", "RACE CALLS PAUSED"), ("times", "RACE CALLS PAUSED")):
            with self.subTest(phase=phase), patch.object(board.intelligence, "accept") as accept:
                self.wall.phase = phase
                self.assertIn(status, self.labels())
                self.assertEqual(board.buttons(self.wall), [board.BACK])
                self.assertFalse(board.action(self.wall, "strategy-live-0"))
                accept.assert_not_called()

    def test_grid_forecast_can_omit_the_rejoin_and_gap(self):
        self.wall.phase, self.wall.gp, self.wall.strategy_test = "entry", None, True
        self.advice[:] = [replace(UNDERCUT, rejoin=0, gap=0.0)] * 2
        labels = self.labels()
        self.assertEqual(labels.count("—"), 4)
        self.assertNotIn("CLEAR", labels)
        self.assertIn("Esc then R starts the race. Open this report again with 7.", labels)

    def test_hover_is_read_only_and_only_repaints_an_active_control(self):
        page = board.report(self.wall)
        before = tuple(self.advice)
        cmds = {cmd: rect for cmd, rect, _ in board.buttons(self.wall)}
        self.assertNotIn("strategy-live-1", cmds)
        x, y, *_ = cmds["strategy-live-0"]
        shade = page.get_at((x + 5, y + 5))
        with patch.object(board.intelligence, "accept") as accept:
            board.control(page, self.wall, "strategy-live-0", True)
            board.control(page, self.wall, "strategy-live-close", True)
            accept.assert_not_called()
        self.assertNotEqual(page.get_at((x + 5, y + 5)), shade)
        self.assertEqual(tuple(self.advice), before)
