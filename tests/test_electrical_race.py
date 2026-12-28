"""Electrical equipment on the grid, in a running GP and through service."""

import json
import unittest
from pathlib import Path

from downforce import electrical_service
from downforce.contact_data import Strike
from downforce.damage import repair_time, valid_work
from downforce.electrical import JOBS, STOCK, Electrical
from downforce.engine_pool import EnginePool
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from tests import test_weekend


class ElectricalRace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def race(self, **kwargs):
        return GrandPrix(self.practice, 5, 37, weather="dry", engines=EnginePool(), **kwargs)

    def test_replay_preserves_circuit_and_plan_on_all_six_cars(self):
        settings = ((2, 0, 0.85, 0.3, 0.72, 0.0, 0.0), STOCK)
        gp = self.race(electrical_setup=settings)
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
        gp.cars[1].electrical.select(2)
        for _ in range(768):
            gp.step()
        self.assertEqual(len(snapshot(gp)["electrical"]), 6)
        self.assertTrue(all(c.electrical.tick for c in gp.cars))
        self.assertLess(gp.cars[1].electrical.charge, 1)
        other = self.race(electrical_setup=settings)
        restore(other, json.loads(json.dumps(snapshot(gp))))
        self.assertEqual(snapshot(gp), snapshot(other))
        for _ in range(240):
            gp.step()
            other.step()
        self.assertEqual(snapshot(gp), snapshot(other))
        self.assertEqual(other.pits.plans[0][0].repairs, JOBS)

    def test_reject_corrupt_circuit_without_applying_partial_restore(self):
        gp = self.race()
        for _ in range(500):
            gp.step()
        before = snapshot(gp)
        for name, bad in (("size", 0), ("mode", False), ("charge", 2), ("voltage", float("nan")),
                          ("belt", -1), ("output", 65), ("tick", -2), ("health", "full")):
            data = json.loads(json.dumps(before))
            data["electrical"][0]["charge"] = 0.5
            data["electrical"][5][name] = bad
            with self.subTest(name=name), self.assertRaises(ValueError):
                restore(gp, data)
            self.assertEqual(snapshot(gp), before)

    def test_legacy_race_resumes_on_standard_packs(self):
        gp = self.race()
        for _ in range(510):
            gp.step()
        old = snapshot(gp)
        del old["electrical"]
        other = self.race()
        restore(other, json.loads(json.dumps(old)))
        self.assertEqual(snapshot(other), old)
        self.assertTrue(all(c.electrical == Electrical() for c in other.cars))

    def test_service_is_independent_from_ignition_and_rebuild(self):
        gp = self.race(reliability="trial")
        car = gp.cars[0]
        b = car.electrical
        self.assertEqual((b.belt, b.charge), (1, 0.2))
        self.assertEqual(gp.cars[1].electrical.charge, 1)
        self.assertTrue(valid_work(("Engine", *JOBS)))
        self.assertFalse(valid_work(("Battery", "Battery")))
        self.assertEqual(repair_time(JOBS), 15)
        gp.health[0].service(car, ("Engine",), False, 0)
        self.assertEqual((b.belt, b.charge), (1, 0.2))
        gp.health[0].service(car, ("Battery",), False, 0)
        self.assertEqual((b.belt, b.charge), (1, 1))
        b.select(1)
        b.charge = 0.3
        car.ignition.coil = 0.7
        gp.health[0].service(car, ("Alternator",), False, 0)
        self.assertEqual((b.belt, b.charge, b.mode), (0, 0.3, 1))
        self.assertEqual(car.ignition.coil, 0.7)

    def test_combined_order_only_takes_effect_after_stationary_work(self):
        gp = self.race(reliability="trial")
        b = gp.cars[0].electrical
        fuel = gp.stints[0].fuel
        gp.pits.schedule(0, [Stop(1, None, 0, repairs=JOBS)])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        self.assertEqual(visit.repair_seconds, 15)
        gp.race.elapsed = ENTRY + visit.service - 0.1
        gp.pits.tick()
        self.assertEqual((b.belt, b.charge), (1, 0.2))
        gp.race.elapsed += 0.2
        gp.pits.tick()
        self.assertEqual((b.belt, b.charge), (0, 1))
        self.assertEqual(gp.stints[0].fuel, fuel)

    def test_damage_to_drive_belt_and_loom_is_local(self):
        gp = self.race()
        gp.reliability.impact(0, Strike("wall", 16, 0, "rear", "left"))
        gp.reliability.impact(1, Strike("wall", 15, 0, "side", "right"))
        a, b = [c.electrical for c in gp.cars[:2]]
        self.assertEqual((a.belt, a.wiring), (1, 0))
        self.assertGreater(b.wiring, 0.65)
        self.assertEqual(b.belt, 0)

    def test_failed_charging_and_empty_battery_retire_only_the_affected_car(self):
        gp = self.race()
        b = gp.cars[1].electrical
        b.charge, b.belt = 0, 1
        for _ in range(700):
            gp.step()
        self.assertIn(1, gp.race.retired)
        self.assertEqual(gp.reasons[1], "Electrical failure")
        self.assertIn(0, gp.race.active)

    def test_rivals_isolate_overvoltage_save_for_a_belt_and_book_repairs(self):
        gp = self.race()
        gp.cars[3].electrical.regulator = 1
        gp.cars[4].electrical.belt = 1
        for _ in range(840):
            gp.step()
        self.assertTrue(gp.cars[3].electrical.isolated)
        self.assertEqual(gp.cars[4].electrical.mode, 1)
        for i in (3, 4):
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
            self.assertIn("Alternator", gp.pits.visits[i].stop.repairs)


class ElectricalWeekend(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp

    def test_grid_locks_size_garage_tops_up_and_hardware_stays_with_chassis(self):
        w = self.d
        electrical_service.order(w, 0, "endurance")
        w.weekend.briefing(True)
        w.weekend.start()
        run = w.weekend.run
        a, b = [c.electrical for c in run.cars[:2]]
        a.charge, a.health, b.wear = 0.6, 0.92, 0.21
        run.active.clear()
        w.weekend._classify()
        self.assertEqual(w.electrical_setup, (a.config, b.config))
        w.entry_sheet()
        self.assertFalse(electrical_service.available(w, 0, "light"))
        electrical_service.order(w, 1, "save")
        w.start()
        a, b = [c.electrical for c in w.gp.cars[:2]]
        self.assertEqual((a.size, a.health, a.charge), (2, 0.92, 1))
        self.assertEqual((b.wear, b.mode, b.charge), (0.21, 1, 1))
