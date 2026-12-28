"""Reliability, incident propagation, tyre rescue and repair costs in a full field."""

import unittest
from pathlib import Path

from downforce.damage import FAILURE, PARTS, REPAIR_TIME, Fault
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.strategy import Stop
from downforce.track import Track
from downforce.vehicle import Impact


class DamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, mode="normal", seed=1970):
        gp = GrandPrix(self.practice, 5, seed, reliability=mode)
        gp.countdown = 0
        return gp

    def test_vehicle_impact_propagates_to_service_and_debris(self):
        gp = self.race()
        director = gp.reliability
        hit = Impact(13, "front", "left")
        gp.cars[0].impact = hit
        director.advance([0])
        h = gp.health[0]
        self.assertGreater(h.damage["Front"], h.damage["Brakes"])
        self.assertGreater(h.damage["Brakes"], 0)
        self.assertEqual(h.damage["Rear"], 0)
        self.assertEqual(h.puncture, "FL")
        self.assertEqual(gp.cars[0].puncture, "FL")
        self.assertIn("Front", h.latent)
        self.assertLess(gp.cars[0].front_grip, 1)
        self.assertEqual(gp.hazards[0].kind, "debris")
        director.road([0])
        self.assertEqual(len(gp.hazards), 1)
        other = gp.cars[1]
        other.x, other.y = gp.cars[0].x, gp.cars[0].y
        other.vx = other.vy = 18
        other.heading = 0
        director.road([1])
        self.assertTrue(gp.health[1].puncture)
        self.assertFalse(gp.hazards)
        h.service(gp.cars[0], ("Front",), False, 1)
        self.assertEqual(h.puncture, "FL")
        self.assertEqual(gp.cars[0].front_grip, 1)
        self.assertFalse(h.latent)
        h.service(gp.cars[0], (), True, 2)
        self.assertIsNone(h.puncture)
        self.assertIsNone(gp.cars[0].puncture)
        self.assertGreater(h.damage["Brakes"], 0)

    def test_rear_hit_and_mild_scrape_have_different_consequences(self):
        gp = self.race()
        for i, speed in enumerate((1.5, 7.5, 14)):
            gp.reliability.impact(i, Impact(speed, "rear", "right"))
        self.assertFalse(any(gp.health[0].damage.values()))
        self.assertGreater(gp.health[2].damage["Engine"], gp.health[1].damage["Engine"])
        self.assertLess(gp.cars[2].drive_factor, gp.cars[1].drive_factor)
        self.assertEqual(gp.health[2].puncture, "RR")
        self.assertEqual(gp.cars[2].front_grip, 1)
        self.assertLess(gp.cars[2].rear_grip, 1)

    def test_oil_patch_is_local_and_expires(self):
        gp = self.race()
        gp.health[0].damage["Engine"] = 0.70
        gp.reliability.check(0)
        self.assertEqual(gp.hazards[0].kind, "oil")
        gp.cars[1].x, gp.cars[1].y = gp.cars[0].x, gp.cars[0].y
        gp.reliability.road([0, 1, 2])
        self.assertLess(gp.cars[1].surface_factor, 1)
        self.assertEqual(gp.cars[2].surface_factor, 1)
        gp.race.elapsed = 36
        gp.reliability.road([1])
        self.assertEqual(gp.cars[1].surface_factor, 1)
        self.assertFalse(gp.hazards)
        gp.health[0].service(gp.cars[0], ("Engine",), False, 1)
        gp.reliability.check(0)
        self.assertFalse(gp.hazards)
        gp.health[0].damage["Engine"] = 0.71
        gp.reliability.check(0)
        self.assertEqual(sum(msg == "Oil leak on track" for _, _, msg in gp.reliability.log), 2)

    def test_heat_revs_and_driver_orders_matter(self):
        gp = self.race()
        for i in range(2):
            c = gp.cars[i]
            c.vx, c.vy = 33, 0
            c.rpm = (10500, 6500)[i]
            gp.temperature[i] = (109, 83)[i]
            gp.pace[i] = (2, 0)[i]
            gp.pack.drivers[i].brake = (0.6, 0.1)[i]
            for _ in range(120):
                gp.reliability._wear(i)
        self.assertGreater(gp.health[0].damage["Engine"], 5 * gp.health[1].damage["Engine"])
        self.assertGreater(gp.health[0].damage["Brakes"], gp.health[1].damage["Brakes"])

    def test_shared_production_warning_and_preventive_repair(self):
        gp = self.race("trial")
        a, b = gp.health[:2]
        self.assertFalse(a.suspect or b.suspect)
        gp.auto_pause = True
        a.fault.stress = 1
        gp.reliability.advance([0])
        self.assertTrue(gp.alert)
        self.assertEqual(b.suspect, "Engine")
        self.assertEqual(b.damage["Engine"], 0)
        b.service(gp.cars[1], ("Engine",), False, 1)
        self.assertIsNone(b.fault)
        self.assertGreater(a.damage["Engine"], 0.30)
        b.fault = Fault("Clutch", "Design", 1, 1, True)
        b.service(gp.cars[1], ("Clutch",), False, 2)
        self.assertEqual(b.fault.stress, 0)
        self.assertEqual(b.fault.origin, "Design")

    def test_repeatable_off_preserves_contact_physics_without_failures(self):
        one, two = self.race(seed=1979), self.race(seed=1979)
        self.assertEqual([s.fault for s in one.health], [s.fault for s in two.health])
        self.assertEqual(one.health[0].fault.origin, "Batch")
        gp = self.race("off", 1979)
        self.assertEqual(gp.start, one.start)
        for _ in range(240):
            gp.step()
        self.assertTrue(all(not any(h.damage.values()) and h.fault is None for h in gp.health))
        self.assertFalse(gp.hazards)

    def test_catastrophic_failures_retire_with_no_points(self):
        gp = self.race()
        for i, part in enumerate(PARTS):
            gp.health[i].damage[part] = 1
        gp.health[5].puncture = "RL"
        gp.health[5].flat_distance = 1.4
        gp.reliability.advance(range(6))
        self.assertTrue(gp.race.done)
        self.assertEqual(gp.reasons, [FAILURE[p] for p in PARTS] + ["Tyre failure"])
        self.assertEqual(sum(gp.points(i) for i in range(6)), 0)

    def test_repairs_consume_shared_crew_time_and_leave_tyre_age_intact(self):
        gp = self.race()
        pits = gp.pits
        for bad in (("Engine", "Engine"), ("Turbo",)):
            with self.assertRaises(ValueError):
                pits.schedule(0, [Stop(1, None, 0, repairs=bad)])
        for i in (0, 1):
            gp.health[i].damage["Clutch"] = 0.7
            gp.stints[i].age = 1
            pits._arrive(i, Stop(1, None, 0, repairs=("Clutch", "Engine")))
        first, second = pits.visits[:2]
        cost = REPAIR_TIME["Clutch"] + REPAIR_TIME["Engine"]
        self.assertEqual(first.repair_seconds, cost)
        self.assertAlmostEqual(second.wait, 1.5 + cost)
        gp.race.elapsed = 6
        pits.tick()
        self.assertGreater(gp.health[0].damage["Clutch"], 0)
        gp.race.elapsed = 6 + cost
        pits.tick()
        self.assertEqual(gp.health[0].damage["Clutch"], 0)
        self.assertEqual(gp.stints[0].age, 1)
        self.assertGreater(gp.health[1].damage["Clutch"], 0)
        self.assertEqual(second.phase, "service")

    def test_rivals_react_to_punctures_and_engine_alarms(self):
        gp = self.race()
        gp.reliability.flat(2, "FL")
        gp.health[3].damage["Engine"] = 0.7
        for i in (2, 3):
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        self.assertIsNotNone(gp.pits.visits[2].stop.compound)
        self.assertEqual(gp.pits.visits[3].stop.repairs, ("Engine",))
