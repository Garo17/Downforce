"""Pressure is per chassis, including through service and saved wet races."""

import json
import unittest
from pathlib import Path

import pygame as pg

from downforce import hydraulic_service
from downforce.contact_data import Strike
from downforce.damage import repair_time, valid_work
from downforce.engine_pool import EnginePool
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.hydraulics import JOBS, STOCK, Hydraulics
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from tests import test_weekend


class HydraulicRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def race(self, powered=False, weather="dry", **options):
        if powered:
            options["era"] = EraGrid(1989, False)
            options["gear_setup"] = GearSetup(paddles=True), GearSetup()
        return GrandPrix(self.practice, 5, 38, engines=EnginePool(), weather=weather, **options)

    def test_wet_restart_retains_two_setups_brakes_and_accumulator(self):
        def start():
            return self.race(True, "rain", hydraulic_setup=((1, 0.74, 0.33, 0.4, 0.72, 0.1, 1, 1, 0, 0), STOCK),
                             electrical_setup=((1, 0, 1, 0, 0, 0, 0),) * 2)

        gp = start()
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS[1:])])
        gp.cars[1].hydraulics.brake_leak = (0.3, 0)
        for _ in range(802):
            gp.step()
        self.assertTrue(gp.cars[0].hydraulics.assisted)
        self.assertFalse(gp.cars[1].hydraulics.assisted)
        self.assertLess(gp.cars[1].hydraulics.brake_fluid[0], 1)
        raw = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertEqual(len(raw["hydraulics"]), 6)
        twin = start()
        restore(twin, raw)
        self.assertEqual(snapshot(twin), raw)
        for _ in range(240):
            twin.step()
            gp.step()
        self.assertEqual(snapshot(twin), snapshot(gp))
        self.assertEqual(twin.pits.plans[0][0].repairs, JOBS[1:])

    def test_legacy_record_initialises_hardware_to_match_the_gearbox(self):
        gp = self.race(True)
        for _ in range(515):
            gp.step()
        old = snapshot(gp)
        del old["hydraulics"]
        twin = self.race(True)
        restore(twin, json.loads(json.dumps(old)))
        self.assertEqual(snapshot(twin), old)
        self.assertEqual(twin.cars[0].hydraulics, Hydraulics.build(1989, GearSetup(paddles=True)))

    def test_malformed_last_circuit_does_not_mutate_first_car(self):
        gp = self.race()
        for _ in range(512):
            gp.step()
        original = snapshot(gp)
        for key, bad in (("brake_leak", [0.1, 2]), ("year", 1997), ("assisted", True),
                         ("pressure", 141), ("mode", 2), ("wear", 0.6), ("reserve", 1)):
            data = json.loads(json.dumps(original))
            data["hydraulics"][0]["fluid"] = 0.1
            data["hydraulics"][5][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                restore(gp, data)
            self.assertEqual(original, snapshot(gp))

    def test_impact_routing_and_rival_line_service(self):
        gp = self.race(True)
        gp.reliability.impact(0, Strike("wall", 9, 0, "front", "left"))
        gp.reliability.impact(1, Strike("wall", 11, 0, "rear", "right"))
        gp.reliability.impact(3, Strike("wall", 9, 0, "side", "left"))
        front, rear, spare, side = [c.hydraulics for c in gp.cars[:4]]
        self.assertGreater(front.brake_leak[0], 0)
        self.assertEqual(front.brake_leak[1], 0)
        self.assertGreater(rear.wear, 0)
        self.assertGreater(rear.accumulator, 0)
        self.assertEqual(spare.config, STOCK)
        self.assertGreater(side.leak, 0)
        for _ in range(500):
            gp.step()
        self.assertEqual(side.mode, 1)
        gp.race.timers[3].laps = 1
        gp.pits.crossing(3)
        self.assertIn(JOBS[1], gp.pits.visits[3].stop.repairs)

    def test_trial_leak_and_timed_line_repair_leave_fuel_pump_damaged(self):
        gp = self.race(reliability="trial")
        car = gp.cars[1]
        h = car.hydraulics
        self.assertEqual(h.fault, "Clutch leak")
        self.assertFalse(gp.cars[0].hydraulics.leak)
        self.assertEqual([repair_time((part,)) for part in JOBS], [4, 9, 12])
        self.assertFalse(valid_work(JOBS[:2]))
        self.assertTrue(valid_work(JOBS[1:]))
        with self.assertRaises(ValueError):
            gp.pits.schedule(1, [Stop(1, None, 0, repairs=JOBS[2:])])
        gp.pits.schedule(1, [Stop(1, None, 0, repairs=(JOBS[1],))])
        gp.race.timers[1].laps = 1
        gp.pits.crossing(1)
        visit = gp.pits.visits[1]
        gp.race.elapsed = ENTRY + visit.service - 0.1
        gp.pits.tick()
        self.assertGreater(h.leak, 0)
        gp.race.elapsed += 0.2
        gp.pits.tick()
        self.assertEqual(h.config, STOCK)
        self.assertGreater(car.delivery.wear, 0.85)
        self.assertEqual(visit.repair_seconds, 9)

    def test_two_failed_brake_circuits_retire_one_car(self):
        gp = self.race()
        gp.cars[1].hydraulics.brake_fluid = (0, 0)
        for _ in range(675):
            gp.step()
        self.assertIn(1, gp.race.retired)
        self.assertEqual(gp.reasons[1], "Brake circuit failure")
        self.assertIn(0, gp.race.active)


class HydraulicWeekend(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_qualifying_preserves_fluid_and_fault_with_chassis(self):
        w = self.d
        hydraulic_service.order(w, 0, "conserve")
        w.weekend.briefing(True)
        w.weekend.start()
        run = w.weekend.run
        a, b = [c.hydraulics for c in run.cars[:2]]
        a.fluid, b.brake_leak = 0.61, (0, 0.24)
        run.active.clear()
        w.weekend._classify()
        self.assertEqual(w.hydraulic_setup, (a.config, b.config))
        w.entry_sheet()
        w.start()
        self.assertEqual([c.hydraulics.config for c in w.gp.cars[:2]], [a.config, b.config])

    def test_no_double_charge_for_included_top_up(self):
        self.click("sky-dry")
        self.click("reliability-trial")
        self.click("lights")
        self.app.key(pg.K_F11)
        self.click("hyd-fluid-1")
        self.click("repair-25")
        self.assertEqual(self.d.editor.selected.repairs, (JOBS[1],))
        self.assertNotIn("repair-24", [item[0] for item in self.d.editor.buttons()])
        self.app.key(pg.K_F11)
        self.assertFalse(self.d.editor.hydraulic_work)
        self.click("hydraulic-work")
        self.assertTrue(self.d.editor.hydraulic_work)
        self.click("commit")
        self.assertTrue(any(JOBS[1] in p.repairs for p in self.d.gp.pits.plans[1]))
