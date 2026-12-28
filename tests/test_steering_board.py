"""Two-car rack inspection and per-car commands through the race weekend."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import steering_board as board
from downforce import steering_service
from downforce.draw import H, W, text
from downforce.turbo_era import EraGrid
from tests import test_weekend


class SteeringBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def commands(self):
        return {cmd for cmd, *_ in board.buttons(self.d)}

    def labels(self):
        with patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.d).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def test_garage_shortcut_opens_an_independent_powered_comparison(self):
        app = self.app
        app.action("garage")
        self.assertIn("steering-weekend", [cmd for cmd, *_ in app.buttons()])
        app.key(pg.K_HOME)
        self.assertEqual((app.state, app.desk.menu, app.desk.era.year), ("gp", "steering", 1994))
        self.assertIsNone(app.desk.season)
        self.d = app.desk
        self.assertIn("rack-manual-0", self.commands())
        self.assertIn("rack-full-1", self.commands())
        app.key(pg.K_ESCAPE)
        app.key(pg.K_r)
        self.assertTrue(app.practice.done.wait(60))
        app.update(0, {})
        self.assertEqual([c.rack.mode for c in app.desk.gp.cars], [2, 0, 1, 1, 1, 1])
        app.action("garage")
        app.key(pg.K_RETURN)
        self.assertFalse(steering_service.state(app.desk, 0).powered)

    def test_home_opens_manual_steering_and_setup_targets_each_car(self):
        d = self.d
        self.app.key(pg.K_HOME)
        self.assertEqual(d.menu, "steering")
        self.assertEqual(self.commands(), {"rack-quick-0", "rack-quick-1", "rack-slow-0", "rack-slow-1"})
        self.click("rack-quick-0")
        self.click("rack-slow-1")
        self.assertEqual([steering_service.state(d, i).ratio for i in range(2)], [10, 18])
        for cmd in ("rack-quick-0", "rack-quick-2", "rack-full-0", "rack-rack-1", "rack-servo-1"):
            self.assertFalse(board.action(d, cmd))
        labels = self.labels()
        for label in ("1967  /  MANUAL RACK", "10:1", "18:1", "DIRECT MECHANICAL DRIVE"):
            self.assertIn(label, labels)
        self.assertNotIn("ASSIST MODE", labels)
        self.assertNotIn("SERVO WEAR", labels)
        self.click("steering-close")
        self.assertFalse(d.menu)
        d.weekend.briefing(False)
        self.app.key(pg.K_HOME)
        self.assertIn("FREE PRACTICE", self.labels())
        self.click("rack-standard-1")
        self.assertEqual(steering_service.state(d, 1).ratio, 14)

    def test_qualifying_locks_ratios_and_preserves_assist_setup(self):
        d = self.d
        d.era = EraGrid(1991, False)
        d.classic = True
        d.weekend.briefing(True)
        self.app.key(pg.K_HOME)
        self.assertEqual(d.menu, "steering")
        self.click("rack-quick-1")
        self.click("rack-full-1")
        self.assertEqual(steering_service.state(d, 1).mode, 2)
        self.click("steering-close")
        d.weekend.start()
        self.assertEqual((d.weekend.run.cars[1].rack.ratio, d.weekend.run.cars[1].rack.mode), (10, 2))
        d.weekend.run.finish()
        d.weekend._classify()
        self.app.key(pg.K_RETURN)
        self.assertEqual(d.phase, "entry")
        self.app.key(pg.K_HOME)
        self.assertEqual(d.menu, "steering")
        self.assertIn("RATIO LOCKED", self.labels())
        self.assertFalse(board.action(d, "rack-slow-1"))
        self.click("rack-light-1")
        self.assertEqual((steering_service.state(d, 1).ratio, steering_service.state(d, 1).mode), (10, 1))

    def test_timed_panels_use_independent_road_angles_without_mutating_telemetry(self):
        d = self.d
        d.weekend.briefing(False)
        d.weekend.start()
        common = {
            "year": 1994,
            "powered": True,
            "ratio": 14,
            "mode": 1,
            "effort": 10.2,
            "assist": 0.35,
            "pressure": 82,
            "flow": 2.4,
            "servo": 0.20,
            "play": 1.2,
            "fatigue": 0.17,
            "failure": "",
        }
        rows = (
            SimpleNamespace(
                **common,
                wheel=297,
                angle=21,
                left=18.3,
                right=23.7,
                travel=41.6,
                wear=0.78,
                bent=0.24,
                fault="Bent linkage",
            ),
            SimpleNamespace(
                **common, wheel=-128, angle=-9.4, left=-10.2, right=-8.6, travel=-18.2, wear=0.14, bent=-0.03, fault=""
            ),
        )
        for phase in ("timed", "times"):
            with self.subTest(phase=phase):
                self.assertEqual(d.phase, phase)
                self.app.key(pg.K_HOME)
                self.assertEqual(d.menu, "steering")
                with (
                    patch.object(steering_service, "state", side_effect=lambda _, i: rows[i]),
                    patch.object(board, "_tyre", wraps=board._tyre) as tyres,
                ):
                    before = [vars(row).copy() for row in rows]
                    self.assertFalse(board.buttons(d))
                    self.assertFalse(board.action(d, "rack-full-0"))
                    labels = self.labels()
                    self.assertEqual([call.args[3] for call in tyres.call_args_list], [18.3, 23.7, -10.2, -8.6])
                    self.assertEqual([vars(row) for row in rows], before)
                for label in (
                    "1994  /  POWER-ASSISTED RACK",
                    "FREE PRACTICE",
                    "+297.0°",
                    "+18.3°",
                    "+23.7°",
                    "-10.2°",
                    "-8.6°",
                    "+41.6 mm",
                    "-18.2 mm",
                    "10.2 Nm",
                    "35%",
                    "82.0 bar",
                    "2.4 L/min",
                    "78%",
                    "+24%",
                    "BENT LINKAGE",
                    "SERVICE LOCKED",
                ):
                    self.assertIn(label, labels)
                self.click("steering-close")
                if phase == "timed":
                    d.weekend.run.finish()
                    d.weekend._classify()

    def test_live_repairs_are_per_car_drafts_and_retirement_locks_controls(self):
        d = self.d
        d.era = EraGrid(1994, False)
        d.classic = True
        d.formation = False
        d.start()
        d.gp.race.order.reverse()
        self.app.key(pg.K_HOME)
        self.assertEqual(d.menu, "steering")
        self.assertEqual(
            self.commands(), {f"rack-{job}-{i}" for i in range(2) for job in ("manual", "full", "rack", "servo")}
        )
        page, rects = board.report(d), []
        for cmd, box, _ in board.buttons(d):
            rect = pg.Rect(box)
            self.assertLess(rect.bottom, 701)
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            board.control(page, d, cmd, True)
        self.click("rack-manual-0")
        self.click("rack-full-1")
        self.assertEqual([steering_service.state(d, i).mode for i in range(2)], [0, 2])
        self.click("rack-servo-1")
        self.assertEqual((d.menu, d.editor.i), ("strategy", 1))
        self.assertIn("Steering servo", d.editor.selected.repairs)
        self.click("discard")
        self.assertFalse(any("Steering servo" in stop.repairs for stop in d.gp.pits.plans[1]))
        self.app.key(pg.K_HOME)
        self.click("rack-rack-0")
        self.assertEqual((d.menu, d.editor.i), ("strategy", 0))
        self.assertIn("Steering rack", d.editor.selected.repairs)
        self.click("commit")
        self.assertTrue(any("Steering rack" in stop.repairs for stop in d.gp.pits.plans[0]))
        self.assertFalse(any("Steering rack" in stop.repairs for stop in d.gp.pits.plans[1]))
        d.gp.race.retire(0)
        self.assertFalse(board.action(d, "rack-full-0"))
        self.assertFalse(board.action(d, "rack-rack-0"))
        self.assertIn("RETIRED", self.labels())
        d.phase = "result"
        self.app.key(pg.K_HOME)
        self.assertEqual(d.menu, "steering")
        self.assertFalse(self.commands())
        self.assertIn("SERVICE LOCKED", self.labels())
