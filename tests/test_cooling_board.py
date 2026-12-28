"""The F6 desk edits hardware in the garage and pace only in a live GP."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import cooling_board as board
from downforce.cooling import COOLANT_LIMIT, OIL_WARN, Cooling, CoolingSetup
from downforce.draw import H, W, text
from downforce.grand_prix import GrandPrix
from downforce.timed_runs import TimedRun
from tests import test_weekend


class CoolingBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def readings(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_setup_shows_drag_from_the_selected_parts_and_leaves_session_alone(self):
        w = self.d
        labels = self.readings()
        self.assertEqual(labels.count("0 N"), 2)
        self.assertIsNone(w.cooling_setup)
        self.assertTrue(board.action(w, "cool-radiator-0-0"))
        self.assertTrue(board.action(w, "cool-opening-0-down"))
        w.weekend.briefing(True)
        self.assertTrue(board.action(w, "cool-oil-1-2"))
        self.assertTrue(board.action(w, "cool-opening-1-up"))
        expected = CoolingSetup(0, 70, 1), CoolingSetup(1, 80, 2)
        self.assertEqual(w.cooling_setup, expected)
        labels = self.readings()
        self.assertIn("QUALIFYING", labels)
        for setup in expected:
            drag = round(Cooling(setup).drag * (200 / 3.6) ** 2)
            self.assertIn(f"{drag:+d} N", labels)
        self.assertIsNone(w.weekend.run)

    def test_limits_and_qualifying_lock_apply_to_all_hit_targets(self):
        w = self.d
        pair = w.cooling_setup = (CoolingSetup(opening=40), CoolingSetup(opening=100))
        items = board.buttons(w)
        self.assertEqual(len(items), 14)
        page = board.report(w)
        rects = [pg.Rect(rect) for _, rect, _ in items]
        for i, (cmd, _, _) in enumerate(items):
            self.assertLess(rects[i].bottom, 695)
            self.assertEqual(rects[i].collidelist(rects[:i]), -1)
            board.control(page, w, cmd, True)
        for cmd in ("cool-opening-0-down", "cool-opening-1-up", "cool-oil-0-3", "cool-pace-1-0"):
            self.assertFalse(board.action(w, cmd))
        w.weekend.grid = TimedRun(self.practice, 1967, qualifying=True)
        self.assertIn("SETUP LOCKED", self.readings())
        self.assertFalse(board.buttons(w))
        for cmd, *_ in items:
            self.assertFalse(board.action(w, cmd))
        self.assertIs(w.cooling_setup, pair)

    def test_timed_session_and_classification_show_fitted_hardware_read_only(self):
        w = self.d
        pair = CoolingSetup(0, 55, 2), CoolingSetup()
        for qualifying in (False, True):
            run = w.weekend.run = TimedRun(self.practice, 1967, qualifying, cooling_setup=pair)
            run.cars[1].thermal.oil = 112.7
            for w.phase in ("timed", "times"):
                labels = self.readings()
                self.assertIn("QUALIFYING" if qualifying else "FREE PRACTICE", labels)
                self.assertIn("SMALL RADIATOR", labels)
                self.assertIn("LARGE OIL COOLER", labels)
                self.assertIn("112.7°C", labels)
                self.assertFalse(board.buttons(w))
                self.assertFalse(board.action(w, "cool-pace-0-1"))
                self.assertFalse(board.action(w, "cool-opening-0-up"))

    def test_order_reaches_the_right_car_without_running_the_race(self):
        w = self.d
        gp = w.gp = GrandPrix(self.practice, 3, 1967)
        w.phase = "live"
        gp.race.order.reverse()
        heat = gp.cars[0].thermal
        heat.coolant, heat.protected = COOLANT_LIMIT + 1.2, True
        heat.wake = 0.184
        before = heat.to_dict()
        labels = self.readings()
        self.assertIn(f"{heat.coolant:.1f}°C", labels)
        self.assertIn(f"{heat.power:.0%}", labels)
        self.assertIn("18%", labels)
        self.assertIn("NEXT PACE", labels)
        self.assertFalse(board.action(w, "cool-opening-0-down"))
        self.assertTrue(board.action(w, "cool-pace-0-0"))
        self.assertTrue(board.action(w, "cool-pace-1-2"))
        self.assertEqual(gp.pace[:2], [0, 2])
        self.assertEqual(heat.to_dict(), before)
        self.assertEqual(gp.steps, 0)
        gp.race.retire(0)
        self.assertFalse(board.action(w, "cool-pace-0-2"))
        self.assertEqual(len(board.buttons(w)), 3)
        w.phase = "result"
        self.assertIn("RETIRED", self.readings())
        self.assertFalse(board.buttons(w))

    def test_recommendations_prioritise_failure_and_damage_over_heat(self):
        w = self.d
        gp = w.gp = GrandPrix(self.practice, 3, 1967)
        w.phase = "live"
        heat = gp.cars[1].thermal
        heat.warning, heat.oil = True, OIL_WARN + 2
        self.assertTrue(any("Oil hot" in str(v) for v in self.readings()))
        heat.blockage = 0.3
        self.assertTrue(any("Radiator repair" in str(v) for v in self.readings()))
        gp.race.timers[1].laps = gp.laps - 1
        self.assertTrue(any("No stop left" in str(v) for v in self.readings()))
        heat.failure = "Oil failure"
        gp.race.retire(1)
        self.assertIn("OIL FAILURE", self.readings())

    def test_f6_fits_parts_then_pauses_for_orders_and_workshop(self):
        app, w = self.app, self.d
        self.click("sky-dry")
        app.key(pg.K_F6)
        self.assertEqual(w.menu, "thermal")
        self.click("cool-radiator-0-0")
        self.click("cool-opening-0-down")
        self.click("cool-oil-1-2")
        app.key(pg.K_F6)
        self.assertFalse(w.menu)
        w.classic = True
        self.click("lights")
        gp = w.gp
        self.assertEqual(gp.cars[0].thermal.setup, CoolingSetup(0, 70, 1))
        self.assertEqual(gp.cars[1].thermal.setup, CoolingSetup(oil=2))
        app.key(pg.K_F6)
        self.click("cool-pace-0-0")
        app.update(5, {})
        self.assertEqual(gp.countdown, 360)
        self.assertEqual(gp.pace[:2], [0, 1])
        self.click("thermal-close")
        app.update(4, {})
        self.assertEqual(gp.countdown, 0)
        gp.cars[0].thermal.blockage = 0.33
        self.click("thermal")
        self.click("health-0")
        self.click("repair-9")
        self.click("commit")
        app.key(pg.K_F6)
        self.assertIn("Radiator", gp.pits.plans[0][0].repairs)
        self.assertTrue(any("Radiator repair on lap" in str(v) for v in self.readings()))
        app.key(pg.K_ESCAPE)
        self.assertFalse(w.menu)
