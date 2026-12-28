"""Fuel delivery panel readings and the scope of the per-car controls."""

import unittest
from itertools import pairwise
from unittest.mock import patch

import pygame as pg

from downforce import fuel_board as board
from downforce import fuel_service
from downforce.draw import H, W, text
from downforce.garage import button
from tests import test_weekend


class FuelBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def labels(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_setup_controls_fit_and_apply_only_to_the_selected_car(self):
        w = self.d
        boxes = []
        page = board.report(w)
        controls = board.buttons(w)
        self.assertEqual(len(controls), 8)
        for cmd, box, _ in controls:
            rect = pg.Rect(box)
            self.assertLess(rect.bottom, 695)
            self.assertEqual(rect.collidelist(boxes), -1)
            boxes.append(rect)
            board.control(page, w, cmd, True)
        self.assertTrue(board.action(w, "delivery-baffled-0"))
        self.assertFalse(board.action(w, "delivery-baffled-0"))
        self.assertFalse(board.action(w, "delivery-collector-2"))
        w.weekend.briefing(True)
        self.assertTrue(board.action(w, "delivery-collector-1"))
        self.assertTrue(board.action(w, "delivery-reserve-1"))
        self.assertFalse(board.action(w, "delivery-pump-1"))
        self.assertEqual([fuel_service.state(w, i).config[:2] for i in range(2)], [(1, 0), (2, 2)])
        labels = self.labels()
        for label in ("QUALIFYING", "PUMPS OFF", "+2 KG", "+4 KG", "CELL OPTIONS"):
            self.assertIn(label, labels)

    def test_timed_readings_and_results_show_the_fitted_systems_without_orders(self):
        w = self.d
        w.weekend.briefing(False)
        w.weekend.start()
        first, second = (fuel_service.state(w, i) for i in range(2))
        first.pressure, first.target = 1.76, 3.82
        first.side, first.fore = -0.65, 0.42
        first.pickup, first.collector = 0.61, 0.34
        first.starvation, first.peak, first.cut_mask = 0.46, 0.58, 0b00110101
        second.tank = 2
        second.select(2)
        second.wear, second.reserve_wear, second.temperature = 0.91, 0.12, 43.3
        before = [d.to_dict() for d in (first, second)]
        for phase in ("timed", "times"):
            self.assertEqual(w.phase, phase)
            self.assertFalse(board.buttons(w))
            self.assertFalse(board.action(w, "delivery-auto-0"))
            self.assertFalse(board.action(w, "delivery-pump-1"))
            labels = self.labels()
            for label in (
                "FREE PRACTICE", "1.76 bar", "3.82 bar", "PICKUP UNCOVERING", "61%", "34%",
                "SHIFT  65% L   /   42% FWD", "46%", "58%", "4", "51.5%", "43°C",
                "91%", "12%", "STANDBY PUMP FEEDING", "SERVICE LOCKED", "FEED CUP", "COLLECTOR",
            ):
                self.assertIn(label, labels)
            self.assertEqual([d.to_dict() for d in (first, second)], before)
            if phase == "timed":
                w.weekend.run.finish()
                w.weekend._classify()

    def test_live_pump_selection_uses_car_identity_and_locks_after_retirement(self):
        w = self.d
        w.classic = True
        w.formation = False
        w.start()
        w.gp.race.order.reverse()
        self.assertFalse(board.action(w, "delivery-baffled-0"))
        self.assertTrue(board.action(w, "delivery-auto-0"))
        self.assertTrue(board.action(w, "delivery-reserve-1"))
        self.assertEqual([fuel_service.state(w, i).mode for i in range(2)], [1, 2])
        auto = fuel_service.state(w, 0)
        auto.backup, auto.reserve_wear = True, 0.88
        reserve = fuel_service.state(w, 1)
        reserve.collector = 0.18
        labels = self.labels()
        self.assertIn("STANDBY PUMP WORN", labels)
        self.assertIn("Select MAIN and book pump service at a stop.", labels)
        self.assertIn("FEED CUP LOW", labels)
        self.assertNotIn("COLLECTOR LOW", labels)
        self.assertNotIn("MAIN PUMP WORN", labels)
        w.gp.race.retire(0)
        self.assertFalse(board.action(w, "delivery-reserve-0"))
        self.assertIn("RETIRED", self.labels())
        w.phase = "result"
        self.assertEqual(board.buttons(w), [])
        self.assertFalse(board.action(w, "delivery-main-1"))

    def test_f1_navigation_draws_and_opens_neighboring_engine_boards(self):
        self.app.key(pg.K_F1)
        self.assertEqual(self.d.menu, "delivery")
        with patch("downforce.pit_wall.button", wraps=button) as draw_button:
            self.app.draw()
        self.assertTrue(any("BACK   ESC" == call.args[2] for call in draw_button.call_args_list))
        self.click("combustion")
        self.assertEqual(self.d.menu, "combustion")
        self.app.key(pg.K_F1)
        self.click("ignition")
        self.assertEqual(self.d.menu, "ignition")
        self.app.key(pg.K_F1)
        self.click("delivery-close")
        self.assertFalse(self.d.menu)

    def test_slosh_surface_reverses_and_tracks_fuel_volume_at_the_edges(self):
        box = pg.Rect(0, 0, 200, 100)
        for level in (0.05, 0.50, 0.95):
            for tilt in (-1.0, 0.0, 1.0):
                surface = board._fuel_surface(box, level, tilt)
                self.assertEqual(surface[0][0], box.left)
                self.assertEqual(surface[-1][0], box.right)
                self.assertTrue(all(box.top <= y <= box.bottom for _, y in surface))
                dy = surface[0][1] - surface[-1][1]
                self.assertEqual(dy > 0, tilt > 0)
                self.assertEqual(dy < 0, tilt < 0)
                area = sum(
                    (x1 - x0) * (box.bottom - (y0 + y1) / 2)
                    for (x0, y0), (x1, y1) in pairwise(surface)
                )
                self.assertAlmostEqual(area / (box.w * box.h), level, delta=0.005)
