"""Electrical inspection and per-car orders through the pit-wall board."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import electrical_board as board
from downforce import electrical_service
from downforce.draw import H, W, text
from tests import test_weekend


class ElectricalBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def labels(self):
        with patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.d).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def test_garage_controls_fit_and_apply_to_the_selected_car(self):
        d = self.d
        self.app.key(pg.K_F10)
        self.assertEqual(d.menu, "electrical")
        rects = []
        page = board.report(d)
        for cmd, box, _ in board.buttons(d):
            rect = pg.Rect(box)
            self.assertLess(rect.bottom, 701)
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            board.control(page, d, cmd, True)
        self.assertEqual(len(rects), 8)
        self.click("power-light-0")
        self.assertFalse(board.action(d, "power-light-0"))
        self.assertFalse(board.action(d, "power-endurance-2"))
        self.assertFalse(board.action(d, "power-battery-0"))
        self.click("power-endurance-1")
        self.click("power-save-1")
        self.assertEqual([(p.size, p.mode) for p in (electrical_service.state(d, i) for i in range(2))],
                         [(0, 0), (2, 1)])
        labels = self.labels()
        for label in ("STATIC TEST", "8 Ah / −2 KG", "20 Ah / +3 KG", "BATTERY FITMENT"):
            self.assertIn(label, labels)
        self.click("delivery")
        self.assertEqual(d.menu, "delivery")
        self.app.key(pg.K_F10)
        self.click("ignition")
        self.assertEqual(d.menu, "ignition")
        self.app.key(pg.K_F10)
        self.click("electrical-close")
        self.assertFalse(d.menu)

    def test_fault_report_shows_discharge_and_charging_side_by_side(self):
        d = self.d
        d.weekend.briefing(False)
        d.weekend.start()
        common = {
            "size": 1, "mode": 0, "load": 16, "rpm": 8000, "capacity": 14, "temperature": 38,
            "wear": 0.15, "health": 0.95, "regulator": 0.35, "wiring": 0.15, "cranking": False, "isolated": False,
        }
        rows = (
            SimpleNamespace(**common, voltage=12.1, output=0, charge=0.41, belt=1, slip=1,
                            minutes=9.5, fault="Broken belt"),
            SimpleNamespace(**common, voltage=14.3, output=26, charge=0.89, belt=0.1, slip=0,
                            minutes=None, fault=""),
        )
        for phase in ("timed", "times"):
            self.assertEqual(d.phase, phase)
            with patch.object(electrical_service, "state", side_effect=lambda _, i: rows[i]):
                before = [vars(power).copy() for power in rows]
                self.assertFalse(board.buttons(d))
                self.assertFalse(board.action(d, "power-save-0"))
                self.assertFalse(board.action(d, "power-alternator-1"))
                labels = self.labels()
                self.assertEqual([vars(power) for power in rows], before)
            for label in (
                "FREE PRACTICE", "12.1 V", "14.3 V", "-16.0 A", "+10.0 A",
                "9:30", "ON BATTERY", "CHARGING", "BROKEN BELT", "41%", "89%", "SERVICE LOCKED",
            ):
                self.assertIn(label, labels)
            if phase == "timed":
                d.weekend.run.finish()
                d.weekend._classify()
        rows[0].fault, rows[0].voltage = "Low voltage", 10.4
        with patch.object(electrical_service, "state", side_effect=lambda _, i: rows[i]):
            labels = self.labels()
        self.assertIn("LOW VOLTAGE", labels)
        self.assertIn("BROKEN BELT", labels)

    def test_live_modes_target_car_identity_and_retirement_locks_orders(self):
        d = self.d
        d.classic = True
        d.formation = False
        d.start()
        d.gp.race.order.reverse()
        self.assertFalse(board.action(d, "power-endurance-0"))
        self.assertTrue(board.action(d, "power-save-0"))
        self.assertTrue(board.action(d, "power-isolate-1"))
        self.assertEqual([electrical_service.state(d, i).mode for i in range(2)], [1, 2])
        d.gp.race.retire(0)
        self.assertFalse(board.action(d, "power-isolate-0"))
        self.assertFalse(board.action(d, "power-battery-0"))
        self.assertFalse(board.action(d, "power-alternator-0"))
        self.assertIn("RETIRED", self.labels())
        d.phase = "result"
        self.assertFalse(board.buttons(d))

    def test_pit_service_opens_a_cancellable_draft_for_the_selected_car(self):
        d = self.d
        d.classic = True
        d.formation = False
        d.start()
        self.app.key(pg.K_F10)
        self.click("power-battery-1")
        self.assertEqual(d.menu, "strategy")
        self.assertEqual(d.editor.i, 1)
        self.assertIn("Battery", d.editor.selected.repairs)
        self.click("discard")
        self.assertFalse(any("Battery" in stop.repairs for stop in d.gp.pits.plans[1]))
        self.app.key(pg.K_F10)
        self.click("power-alternator-0")
        self.assertEqual(d.editor.i, 0)
        self.assertIn("Alternator", d.editor.selected.repairs)
        self.click("commit")
        self.assertTrue(any("Alternator" in stop.repairs for stop in d.gp.pits.plans[0]))
        self.assertFalse(any("Alternator" in stop.repairs for stop in d.gp.pits.plans[1]))
