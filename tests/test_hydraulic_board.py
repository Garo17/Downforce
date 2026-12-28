"""Hydraulic inspection and per-car controls through the race weekend."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import hydraulic_board as board
from downforce import hydraulic_service
from downforce.draw import H, W, text
from downforce.gear_setup import GearSetup
from downforce.hydraulics import Hydraulics
from downforce.turbo_era import EraGrid
from tests import test_weekend


class HydraulicBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def labels(self):
        with patch.object(board, "text", wraps=text) as printed:
            self.assertEqual(board.report(self.d).get_size(), (W, H))
        return [call.args[1] for call in printed.call_args_list]

    def test_f11_opens_manual_hydraulics_with_only_garage_modes(self):
        d = self.d
        self.app.key(pg.K_F11)
        self.assertEqual(d.menu, "hydraulic")
        self.assertEqual([cmd for cmd, *_ in board.buttons(d)], ["hyd-conserve-0", "hyd-conserve-1"])
        self.click("hyd-conserve-1")
        self.assertEqual([hydraulic_service.state(d, i).mode for i in range(2)], [0, 1])
        self.assertFalse(board.action(d, "hyd-isolate-0"))
        self.assertFalse(board.action(d, "hyd-lines-0"))
        self.assertFalse(board.action(d, "hyd-conserve-2"))
        self.assertFalse(board.action(d, "hyd-conserve-1"))
        labels = self.labels()
        for label in ("1967  /  MANUAL HYDRAULICS", "FRONT BRAKE", "REAR BRAKE", "CLUTCH", "38 BAR PEAK"):
            self.assertIn(label, labels)
        self.assertNotIn("PRESSURE PUMP", labels)
        self.assertNotIn("ACCUMULATOR", labels)
        self.click("hydraulic-close")
        self.assertFalse(d.menu)
        d.weekend.briefing(False)
        self.app.key(pg.K_F11)
        self.assertIn("FREE PRACTICE", self.labels())
        self.click("hyd-normal-1")
        self.assertEqual(hydraulic_service.state(d, 1).mode, 0)

    def test_timed_and_times_are_read_only_with_distinct_circuit_readings(self):
        d = self.d
        d.weekend.briefing(False)
        d.weekend.start()
        front_leak = Hydraulics.build(1989, GearSetup(paddles=True))
        front_leak.brake_leak = (0.32, 0)
        front_leak.brake_fluid = (0.8, 1.0)
        front_leak.brake_rate = (2, 0)
        front_leak.brake_pressure = (22.5, 35.0)
        front_leak.refresh()
        supply_leak = Hydraulics.build(1986)
        supply_leak.fluid, supply_leak.leak, supply_leak.rate = 0.37, 0.56, 3.70
        supply_leak.reserve, supply_leak.flow = 0.60, 4.2
        supply_leak.refresh()
        rows = (front_leak, supply_leak)
        for phase in ("timed", "times"):
            with self.subTest(phase=phase):
                self.assertEqual(d.phase, phase)
                self.app.key(pg.K_F11)
                self.assertEqual(d.menu, "hydraulic")
                with patch.object(hydraulic_service, "state", side_effect=lambda _, i: rows[i]):
                    before = tuple(hyd.to_dict() for hyd in rows)
                    self.assertFalse(board.buttons(d))
                    self.assertFalse(board.action(d, "hyd-conserve-0"))
                    self.assertFalse(board.action(d, "hyd-lines-1"))
                    labels = self.labels()
                    self.assertEqual(tuple(hyd.to_dict() for hyd in rows), before)
                for label in (
                    "1989  /  SHIFT ASSIST", "1986  /  PUMP ASSIST", "140 BAR RATED", "84.0 BAR", "60%",
                    "FRONT BRAKE LEAK", "SUPPLY LINE LEAK", "22.5 BAR", "35.0 BAR", "FLUID 80%", "4.2 L/min",
                    "2.00 mL/s", "3.70 mL/s", "2:00", "SERVICE LOCKED",
                ):
                    self.assertIn(label, labels)
                self.click("hydraulic-close")
                if phase == "timed":
                    d.weekend.run.finish()
                    d.weekend._classify()

    def test_live_orders_target_per_car_and_pit_plan_can_be_cancelled(self):
        d = self.d
        d.era = EraGrid(1989, False)
        d.classic = True
        d.formation = False
        d.start()
        d.gp.race.order.reverse()
        self.app.key(pg.K_F11)
        self.assertEqual(d.menu, "hydraulic")
        page = board.report(d)
        rects = []
        for cmd, box, _ in board.buttons(d):
            rect = pg.Rect(box)
            self.assertLess(rect.bottom, 701)
            self.assertEqual(rect.collidelist(rects), -1)
            rects.append(rect)
            board.control(page, d, cmd, True)
        self.assertEqual(len(rects), 10)
        self.click("hyd-conserve-0")
        self.click("hyd-isolate-1")
        self.assertEqual([hydraulic_service.state(d, i).mode for i in range(2)], [1, 2])
        self.click("hyd-pump-1")
        self.assertEqual((d.menu, d.editor.i), ("strategy", 1))
        self.assertIn("Hydraulic pump", d.editor.selected.repairs)
        self.click("discard")
        self.assertFalse(any("Hydraulic pump" in stop.repairs for stop in d.gp.pits.plans[1]))
        self.app.key(pg.K_F11)
        self.click("hyd-lines-0")
        self.assertEqual((d.menu, d.editor.i), ("strategy", 0))
        self.assertIn("Hydraulic lines", d.editor.selected.repairs)
        self.click("commit")
        self.assertTrue(any("Hydraulic lines" in stop.repairs for stop in d.gp.pits.plans[0]))
        self.assertFalse(any("Hydraulic lines" in stop.repairs for stop in d.gp.pits.plans[1]))
        d.gp.race.retire(0)
        for job in ("normal", "fluid", "lines", "pump"):
            self.assertFalse(board.action(d, f"hyd-{job}-0"))
        self.assertIn("RETIRED", self.labels())
        d.phase = "result"
        self.assertFalse(board.buttons(d))
        self.assertFalse(board.action(d, "hyd-normal-1"))
