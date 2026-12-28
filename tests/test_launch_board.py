"""Start orders and the evidence available to a manager around lights out."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import launch_board
from downforce.draw import H, W, text
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.launch import LaunchPlan
from tests import test_weekend


class LaunchBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def readings(self):
        with patch.object(launch_board, "text", wraps=text) as spy:
            page = launch_board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_orders_follow_driver_and_fitted_bite_on_a_wet_grid(self):
        w = self.d
        w._forecast("rain")
        w.formation = False
        w.launch_plans = None
        w.gear_setup = GearSetup(bite=55), GearSetup(bite=45)
        labels = self.readings()
        self.assertIn("WET START", labels)
        self.assertEqual(labels.count("4,000"), 2)
        self.assertIn("55%", labels)
        self.assertIn("45%", labels)
        self.assertIsNone(w.launch_plans)
        for command in ("grid-formation", "grid-rpm-0-up", "grid-style-0-2", "grid-bite-1-down"):
            self.assertTrue(launch_board.action(w, command))
        self.assertTrue(w.formation)
        self.assertEqual(w.launch_plans, (LaunchPlan(2, 4250, 55), LaunchPlan(1, 4000, 40)))
        self.assertEqual(w.gear_setup[1].bite, 45)

    def test_limits_and_controls_share_one_hit_map(self):
        w = self.d
        w.formation = True
        w.launch_plans = LaunchPlan(0, 3000, 70), LaunchPlan(1, 8500, 30)
        items = launch_board.buttons(w)
        self.assertEqual(len(items), 11)
        boxes = [pg.Rect(rect) for _, rect, _ in items]
        for i, rect in enumerate(boxes):
            self.assertEqual(rect.collidelist(boxes[:i]), -1)
            self.assertLess(rect.bottom, 696)
        before = w.launch_plans
        for cmd in ("grid-rpm-0-down", "grid-bite-0-up", "grid-style-2-1", "grid-rpm-1-up"):
            self.assertFalse(launch_board.action(w, cmd))
        self.assertIs(w.launch_plans, before)
        labels = self.readings()
        self.assertIn("STALL RISK", labels)
        self.assertIn("WHEELSPIN", labels)

    def test_grid_edits_do_not_reveal_the_signal_or_advance_the_clock(self):
        w = self.d
        gp = w.gp = GrandPrix(self.practice, 3, 1967)
        before = gp.launch.to_dict()
        gp.launch.rows[0].reaction = -0.125
        gp.launch.rows[1].reaction = 0.343
        labels = self.readings()
        self.assertNotIn("-0.125 s", labels)
        self.assertNotIn("+0.343 s", labels)
        self.assertFalse(launch_board.action(w, "grid-formation"))
        self.assertTrue(launch_board.action(w, "grid-bite-1-up"))
        self.assertEqual(gp.launch.rows[1].plan.bite, 55)
        self.assertEqual(gp.cars[1].clutch.bite, 55)
        self.assertEqual(gp.launch.to_dict()["rows"][2:], before["rows"][2:])
        self.assertEqual(gp.countdown, 360)
        gp.countdown = 30
        self.assertIn("ORDERS LOCKED", self.readings())
        self.assertFalse(launch_board.buttons(w))
        self.assertFalse(launch_board.action(w, "grid-rpm-1-up"))

    def test_report_tracks_the_original_six_even_after_an_overtake(self):
        gp = self.d.gp = GrandPrix(self.practice, 3, 1967)
        gp.countdown = 0
        gp.race.elapsed = 0
        gp.launch.rows[0].reaction = 0.217
        self.assertNotIn("+0.217 s", self.readings())
        gp.race.elapsed = 5
        gp.race.order[:] = gp.start[::-1]
        a, b = gp.launch.rows[:2]
        a.stalled = True
        b.reaction, b.jump, b.spin, b.time100 = -0.1, True, 0.78, 3.456
        before = gp.launch.to_dict()
        labels = self.readings()
        for name in ("+0.217 s", "-0.100 s", "STALLED", "JUMP  +10 s", "78%", "3.456 s"):
            self.assertIn(name, labels)
        drivers = [e.name.upper() for e in gp.field]
        self.assertEqual([v for v in labels if v in drivers], [drivers[i] for i in gp.start])
        self.assertEqual(gp.launch.to_dict(), before)
        self.assertFalse(launch_board.buttons(self.d))
        gp.launch.legacy = True
        self.assertIn("This race predates launch telemetry.", self.readings())

    def test_f5_and_mouse_apply_orders_without_running_the_start(self):
        wall, app = self.d, self.app
        self.click("sky-dry")
        app.key(pg.K_F5)
        self.assertEqual(wall.menu, "starts")
        self.click("grid-style-0-2")
        self.click("grid-rpm-0-up")
        self.click("grid-bite-1-down")
        self.click("grid-formation")
        self.assertTrue(wall.formation)
        self.click("grid-formation")
        self.click("start-close")
        self.assertFalse(wall.menu)
        self.click("starts")
        app.key(pg.K_RETURN)
        self.assertEqual(wall.launch_plans, (LaunchPlan(2, 5250, 50), LaunchPlan(1, 5000, 45)))
        wall.classic = True
        self.click("lights")
        gp = wall.gp
        self.assertEqual(tuple(r.plan for r in gp.launch.rows[:2]), wall.launch_plans)
        self.click("starts")
        self.click("grid-bite-1-down")
        app.update(5, {})
        self.assertEqual(gp.countdown, 360)
        self.assertEqual(gp.cars[1].clutch.bite, 40)
        app.key(pg.K_ESCAPE)
        app.update(5, {})
        self.assertEqual(gp.countdown, 0)
        app.key(pg.K_F5)
        self.assertEqual(wall.menu, "starts")
        self.assertEqual([cmd for cmd, *_ in wall.buttons()], ["start-close"])
        before = gp.steps
        app.update(3, {})
        self.assertEqual(gp.steps, before)
        app.key(pg.K_F5)
        self.assertFalse(wall.menu)
