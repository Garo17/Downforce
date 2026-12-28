"""The engine inspection page edits the same per-car pit draft as tyres and fuel."""

import unittest
from unittest.mock import patch

import pygame as pg

from downforce import workshop
from downforce.damage import ENGINE_JOBS, REPAIR_TIME, repair_time
from downforce.draw import text
from downforce.strategy import Stop
from tests import test_weekend


class EngineWorkshop(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    click = test_weekend.WeekendTests.click

    def setUp(self):
        test_weekend.WeekendTests.setUp(self)
        self.click("sky-dry")
        self.d.classic = True
        self.click("lights")
        self.gp = self.d.gp

    def commands(self):
        return {command: pg.Rect(r) for command, r, *_ in self.app.buttons()}

    def test_parts_readings_and_both_cars(self):
        car = self.gp.cars[0]
        car.internals.damage("Pistons", 0.63, "Overheating")
        car.lube.bearing_wear = 0.51
        self.click("health-0")
        self.assertEqual(self.commands()["repair-11"], pg.Rect(1071, 454, 151, 26))
        self.click("engine-work")
        controls = self.commands()
        for k in range(12, 19):
            self.assertIn(f"repair-{k}", controls)
        boxes = list(controls.values())
        for i, rect in enumerate(boxes):
            self.assertEqual(rect.collidelist(boxes[:i]), -1)
        with patch.object(workshop, "text", wraps=text) as spy:
            self.app.draw()
        labels = [call.args[1] for call in spy.call_args_list]
        for reading in (*ENGINE_JOBS, "37%", "49%", "63% WORN  /  OVERHEATING"):
            self.assertIn(reading, labels)
        self.click("repair-18")
        self.click("repair-12")
        self.click("engine-work")
        self.click("repair-10")
        self.click("car-1")
        self.click("engine-work")
        self.click("repair-17")
        self.assertFalse(self.gp.pits.plans[0])
        self.click("commit")
        self.assertEqual(self.gp.pits.plans[0], [Stop(1, None, 0, repairs=("Oil", "Pistons", "Bearings"))])
        self.assertEqual(self.gp.pits.plans[1], [Stop(1, None, 0, repairs=("Head gasket",))])
        self.assertEqual(car.internals.wear["Pistons"], 0.63)

    def test_rebuild_includes_every_internal_but_leaves_pump_and_tyre_orders(self):
        stop = Stop(2, 1, 12, repairs=("Pump", "Rings", "Valves"))
        self.gp.pits.schedule(0, [stop])
        self.click("health-0")
        self.app.key(pg.K_e)
        self.assertTrue(self.d.editor.engine_work)
        self.click("repair-0")
        row = self.d.editor.selected
        self.assertEqual(row.repairs, ("Engine", "Pump"))
        self.assertEqual(repair_time(row.repairs), REPAIR_TIME["Engine"] + REPAIR_TIME["Pump"])
        self.assertNotIn("repair-13", self.commands())
        self.click("repair-0")
        self.assertEqual(row.repairs, ("Pump",))
        self.click("repair-13")
        self.app.key(pg.K_e)
        self.assertFalse(self.d.editor.engine_work)
        self.click("discard")
        self.assertEqual(self.gp.pits.plans[0], [stop])

    def test_move_work_to_current_lap_merges_rebuild_and_keeps_later_stint(self):
        self.gp.pits.schedule(0, [
            Stop(1, None, 0, repairs=("Oil", "Bearings")),
            Stop(2, 1, 12, repairs=("Engine",)),
        ])
        self.app.key(pg.K_F8)
        self.click("engine-work-0")
        self.assertTrue(self.d.editor.engine_work)
        self.click("pick-2")
        self.click("fix-now")
        self.click("commit")
        self.assertEqual(self.gp.pits.plans[0], [
            Stop(1, None, 0, repairs=("Engine", "Oil")),
            Stop(2, 1, 12),
        ])

    def test_final_lap_inspection_with_no_place_to_stop(self):
        self.gp.race.timers[0].laps = self.d.laps - 1
        self.click("health-0")
        self.click("engine-work")
        self.assertFalse(any(cmd.startswith("repair-") for cmd in self.commands()))
        self.click("repairs")
        self.click("repairs")
        self.assertFalse(self.d.editor.engine_work)
