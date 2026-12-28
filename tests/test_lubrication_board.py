"""Per-driver dry-sump setup, oil-pressure instruments and F7 race orders."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import lubrication_board as board
from downforce.draw import H, W, text
from downforce.grand_prix import GrandPrix
from downforce.lubrication import Lubrication, OilSetup
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from downforce.workshop import JOBS
from tests import test_weekend


class LubricationBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def readings(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def test_mass_and_power_follow_both_drivers_settings(self):
        w = self.d
        self.assertEqual(self.readings().count("0.00 kg"), 2)
        self.assertIsNone(w.oil_setup)
        self.assertTrue(board.action(w, "oil-capacity-0-down"))
        self.assertTrue(board.action(w, "oil-grade-0-0"))
        w.weekend.briefing(True)
        self.assertTrue(board.action(w, "oil-pump-1-2"))
        self.assertTrue(board.action(w, "oil-scavenge-1-2"))
        self.assertTrue(board.action(w, "oil-capacity-1-up"))
        expected = OilSetup(grade=0, capacity=9), OilSetup(capacity=11, pump=2, scavenge=2)
        self.assertEqual(w.oil_setup, expected)
        labels = self.readings()
        self.assertIn("QUALIFYING", labels)
        for setup in expected:
            oil = Lubrication(setup)
            self.assertIn(f"{oil.extra_mass:+.2f} kg", labels)
            self.assertIn(f"{-oil.parasitic:+.1%}", labels)
        self.assertIsNone(w.weekend.run)

    def test_controls_respect_capacity_and_grid_lock(self):
        w = self.d
        pair = w.oil_setup = OilSetup(capacity=8), OilSetup(capacity=12)
        controls = board.buttons(w)
        self.assertEqual(len(controls), 20)
        boxes = [pg.Rect(box) for _, box, _ in controls]
        page = board.report(w)
        for j, (cmd, *_info) in enumerate(controls):
            self.assertLess(boxes[j].bottom, 695)
            self.assertEqual(boxes[j].collidelist(boxes[:j]), -1)
            board.control(page, w, cmd, True)
        for cmd in ("oil-capacity-0-down", "oil-capacity-1-up", "oil-scavenge-0-3", "oil-save-0-1"):
            self.assertFalse(board.action(w, cmd))
        w.weekend.grid = TimedRun(self.practice, 1967, qualifying=True)
        self.assertIn("SETUP LOCKED", self.readings())
        self.assertFalse(board.buttons(w))
        for cmd, *_ in controls:
            self.assertFalse(board.action(w, cmd))
        self.assertIs(w.oil_setup, pair)

    def test_timing_and_review_show_actual_volume_and_pressure(self):
        w = self.d
        for qualifying in (False, True):
            pair = OilSetup(grade=2), OilSetup(capacity=11, scavenge=2)
            run = w.weekend.run = TimedRun(self.practice, 1967, qualifying, oil_setup=pair)
            oil = run.cars[1].lube
            oil.pressure, oil.required, oil.litres = 2.12, 3.75, 8.83
            run.cars[1].thermal.oil = 118.3
            before = oil.to_dict()
            for w.phase in ("timed", "times"):
                labels = self.readings()
                for value in ("2.12", "3.75 bar", "8.83 L", "118.3°C", "LOW PRESSURE", "HIGH FLOW RETURN"):
                    self.assertIn(value, labels)
                self.assertFalse(board.buttons(w))
                self.assertFalse(board.action(w, "oil-save-1-1"))
                self.assertFalse(board.action(w, "oil-grade-0-0"))
                self.assertEqual(oil.to_dict(), before)

    def test_driver_order_during_automatic_protection_and_after_retirement(self):
        w = self.d
        gp = w.gp = GrandPrix(self.practice, 3, 1967)
        w.phase = "live"
        gp.race.order.reverse()
        oil = gp.cars[0].lube
        oil.warning = oil.protected = True
        oil.starvation = 0.54
        self.assertIn("54%", self.readings())
        self.assertTrue(board.action(w, "oil-save-0-1"))
        self.assertTrue(oil.save)
        self.assertFalse(gp.cars[1].lube.save)
        self.assertIn("REV LIMIT   75%", self.readings())
        self.assertFalse(board.action(w, "oil-pump-1-0"))
        self.assertTrue(board.action(w, "oil-save-0-0"))
        self.assertFalse(oil.save)
        self.assertTrue(oil.protected)
        self.assertEqual(gp.steps, 0)
        gp.race.retire(0)
        self.assertFalse(board.action(w, "oil-save-0-1"))
        self.assertEqual(len(board.buttons(w)), 2)
        w.phase = "result"
        self.assertFalse(board.buttons(w))
        self.assertIn("RETIRED", self.readings())

    def test_repair_advice_tracks_part_and_remaining_stops(self):
        w = self.d
        gp = w.gp = GrandPrix(self.practice, 3, 1967)
        w.phase = "live"
        oil = gp.cars[0].lube
        for part, field in (("Oil", "leak"), ("Pump", "pump_wear"), ("Bearings", "bearing_wear")):
            setattr(oil, field, 0.8)
            self.assertTrue(any(f"book {part} service" in str(v) for v in self.readings()))
            gp.pits.schedule(0, [Stop(1, None, 0, repairs=(part,))])
            self.assertTrue(any(f"{part} service on lap 1" in str(v) for v in self.readings()))
            gp.pits.schedule(0, [])
            setattr(oil, field, 0)
        oil.leak = 0.2
        gp.race.timers[0].laps = gp.laps - 1
        self.assertTrue(any("No stop left" in str(v) for v in self.readings()))
        oil.failure = "Engine seizure"
        self.assertIn("ENGINE SEIZURE", self.readings())

    def test_f7_pauses_for_rev_order_and_oil_service(self):
        app, w = self.app, self.d
        self.click("sky-dry")
        app.key(pg.K_F7)
        self.assertEqual(w.menu, "lubrication")
        self.click("oil-grade-0-2")
        self.click("oil-capacity-1-up")
        self.click("oil-pump-1-2")
        app.key(pg.K_F7)
        w.classic = True
        self.click("lights")
        gp = w.gp
        self.assertEqual(gp.cars[0].lube.setup, OilSetup(grade=2))
        self.assertEqual(gp.cars[1].lube.setup, OilSetup(capacity=11, pump=2))
        self.click("lubrication")
        self.click("oil-save-0-1")
        app.update(4, {})
        self.assertEqual(gp.countdown, 360)
        self.assertTrue(gp.cars[0].lube.save)
        self.click("lubrication-close")
        app.update(4, {})
        self.assertEqual(gp.countdown, 0)
        gp.cars[0].lube.leak = 0.2
        gp.cars[0].lube.pump_wear = 0.7
        app.key(pg.K_F7)
        self.assertTrue(any("Oil + Pump service (+17 s)" in str(v) for v in self.readings()))
        self.click("health-0")
        self.click(f"repair-{JOBS.index('Oil')}")
        self.click("commit")
        self.assertEqual(gp.pits.plans[0][0].repairs, ("Oil",))
        app.key(pg.K_F7)
        self.assertTrue(any("Pump service (+12 s)" in str(v) for v in self.readings()))
        self.click("health-0")
        self.click(f"repair-{JOBS.index('Pump')}")
        self.click("commit")
        self.assertEqual(gp.pits.plans[0][0].repairs, ("Oil", "Pump"))
        app.key(pg.K_F7)
        self.assertTrue(any("All oil system repairs booked" in str(v) for v in self.readings()))
        app.key(pg.K_F6)
        self.assertEqual(w.menu, "thermal")
        self.click("lubrication")
        self.assertEqual(w.menu, "lubrication")
        app.key(pg.K_ESCAPE)
        self.assertFalse(w.menu)
