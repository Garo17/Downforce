"""F8 with real timed sessions, race control, workshop plans and retirement."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import internals_board as board
from downforce.damage import ENGINE_JOBS, REPAIR_TIME, Fault
from downforce.draw import H, W, text
from downforce.grand_prix import GrandPrix
from downforce.internals import FAILURES
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from tests import test_weekend


class InternalsBoard(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def readings(self):
        with patch.object(board, "text", wraps=text) as spy:
            page = board.report(self.d)
        self.assertEqual(page.get_size(), (W, H))
        return [call.args[1] for call in spy.call_args_list]

    def race(self):
        self.d.phase = "live"
        self.d.gp = GrandPrix(self.practice, 3, 1967)
        return self.d.gp

    def test_rows_follow_driver_and_inspect_real_bearings(self):
        w = self.d
        gp = self.race()
        gp.race.order.reverse()
        core, oil = gp.cars[0].internals, gp.cars[1].lube
        core.damage("Rods", 0.76, "Over-rev")
        oil.bearing_wear = 0.68
        oil.pressure = 1.54
        oil.required = 4.65
        labels = self.readings()
        for reading in ("CON RODS", "Over-rev", "24.0%", f"CORE POWER  {core.power:.1%}",
                        "MAIN BEARINGS", "32.0%", "Low oil pressure", "OIL  1.54 bar"):
            self.assertIn(reading, labels)
        self.assertTrue(board.action(w, "internal-part-0-4"))
        self.assertIn("VALVES", self.readings())
        self.assertIn("This part is sound. Check the rods (76.0% wear).", self.readings())
        self.assertIn("MAIN BEARINGS", self.readings())
        self.assertEqual(core.wear["Rods"], 0.76)
        self.assertEqual(oil.bearing_wear, 0.68)
        self.assertEqual(gp.steps, 0)

    def test_all_parts_selectable_without_orders_in_timed_runs(self):
        w = self.d
        self.assertFalse(board.buttons(w))
        for qualifying in (False, True):
            run = w.weekend.run = TimedRun(self.practice, 1967, qualifying)
            run.cars[0].internals.damage("Pistons", 0.52)
            before = run.cars[0].internals.to_dict()
            for w.phase in ("timed", "times"):
                self.assertEqual(len(board.buttons(w)), 14)
                self.assertFalse(board.action(w, "internal-save-0-1"))
                self.assertIn("QUALIFYING" if qualifying else "FREE PRACTICE", self.readings())
                for j, risk in enumerate((*FAILURES.values(), "Engine seizure")):
                    self.assertTrue(board.action(w, f"internal-part-0-{j}"))
                    self.assertIn(f"RISK   {risk.upper()}", self.readings())
                self.assertEqual(run.cars[0].internals.to_dict(), before)

    def test_shared_defect_surfaces_before_wear_on_sister_car(self):
        gp = self.race()
        core = gp.cars[1].internals
        core.damage("Rings", 0.12, "Running wear")
        fault = gp.health[1].fault = Fault("Engine", "Batch", 1)
        self.assertNotIn("Shared batch fault", self.readings())
        fault.diagnosed = True
        labels = self.readings()
        self.assertIn("VALVES", labels)
        self.assertIn("Shared batch fault", labels)
        self.assertIn("Reduce revs. Replace the valves in Workshop (+6 s).", labels)
        self.assertEqual(core.wear["Valves"], 0)
        gp.pits.schedule(1, [Stop(1, None, 0, repairs=("Valves",))])
        self.assertIn("Valves service booked on lap 1.", self.readings())
        core.damage("Rods", 0.78)
        self.assertIn("CON RODS", self.readings())
        self.assertIn("Valves !", self.readings())

    def test_rev_orders_are_locked_on_retirement_or_review(self):
        w = self.d
        gp = self.race()
        oil = gp.cars[1].lube
        oil.protected = True
        self.assertTrue(board.action(w, "internal-save-1-1"))
        self.assertIn("AUTO LIMIT   75%", self.readings())
        self.assertTrue(oil.save)
        self.assertFalse(gp.cars[0].lube.save)
        gp.cars[1].internals.damage("Valves", 1.0)
        gp.race.retire(1)
        self.assertFalse(board.action(w, "internal-save-1-0"))
        self.assertTrue(board.action(w, "internal-part-1-2"))
        self.assertIn("DROPPED VALVE", self.readings())
        self.assertIn("RETIRED", self.readings())
        self.assertTrue(board.action(w, "internal-save-0-1"))
        w.phase = "result"
        self.assertFalse(board.action(w, "internal-save-0-0"))
        self.assertEqual(len(board.buttons(w)), 14)

    def test_targeted_work_full_rebuild_and_booked_repairs(self):
        gp = self.race()
        core = gp.cars[0].internals
        for part in ENGINE_JOBS:
            if part == "Bearings":
                gp.cars[0].lube.bearing_wear = 0.74
            else:
                core.damage(part, 0.74)
            offer = f"Replace the {part.lower()} in Workshop (+{REPAIR_TIME[part]} s)"
            self.assertTrue(any(offer in str(v) for v in self.readings()))
            gp.pits.schedule(0, [Stop(1, None, 0, repairs=(part,))])
            self.assertIn(f"{part} service booked on lap 1.", self.readings())
            gp.pits.schedule(0, [])
            core.service(("Engine",))
        core.damage("Rods", 0.73)
        self.assertTrue(any("full engine rebuild (+14 s)" in str(v) for v in self.readings()))
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=("Engine",))])
        self.assertIn("Engine rebuild booked on lap 1.", self.readings())
        gp.pits.schedule(0, [])
        gp.race.timers[0].laps = gp.laps - 1
        self.assertTrue(any("No stop left" in str(v) for v in self.readings()))

    def test_f8_pauses_and_routes_the_correct_controls(self):
        app, w = self.app, self.d
        self.click("sky-dry")
        w.classic = True
        self.click("lights")
        gp = w.gp
        app.key(pg.K_F8)
        self.assertEqual(w.menu, "internals")
        boxes = [pg.Rect(b) for _, b, _ in board.buttons(w)]
        self.assertEqual(len(boxes), 26)
        for j, box in enumerate(boxes):
            self.assertLess(box.bottom, 695)
            self.assertEqual(box.collidelist(boxes[:j]), -1)
        self.click("internal-part-0-1")
        self.assertIn("PISTON RINGS", self.readings())
        self.click("internal-save-0-1")
        app.update(4, {})
        self.assertEqual(gp.countdown, 360)
        self.assertTrue(gp.cars[0].lube.save)
        self.click("internals-close")
        app.update(4, {})
        self.assertEqual(gp.countdown, 0)
        self.click("internals")
        self.click("internal-save-0-0")
        self.assertFalse(gp.cars[0].lube.save)
        app.key(pg.K_F7)
        self.assertEqual(w.menu, "lubrication")
