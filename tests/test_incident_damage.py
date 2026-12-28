"""Correlated failures and physical consequences in a GP1 field."""

import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np

from downforce import incidents
from downforce.damage import Fault
from downforce.damage3d import _dented
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.scene3d import Pose
from downforce.track import Track


class IncidentDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(path))
        cls.practice.run()

    def race(self, **options):
        gp = GrandPrix(self.practice, 5, 1970, **options)
        gp.countdown = 0
        return gp

    def strike(self, gp, driver, closing, *, forward=1.6, slide=0):
        car = gp.cars[driver]
        car.heading = 0.0
        car.record_impact(closing, forward, 0.6, "wall", slide)
        gp.reliability.advance([driver])

    def test_real_contact_angle_changes_the_tyre_outcome(self):
        gp = self.race()
        self.strike(gp, 0, 6, forward=0)
        self.strike(gp, 1, 6, forward=0, slide=32)
        a, b = gp.health[:2]
        self.assertAlmostEqual(a.damage["Front"], b.damage["Front"])
        self.assertIsNone(a.puncture)
        self.assertIn("FR", a.slow_punctures)
        self.assertEqual(b.puncture, "FR")

    def test_hidden_sidewall_damage_survives_suspension_service(self):
        gp = self.race()
        director, car, health = gp.reliability, gp.cars[0], gp.health[0]
        health.fault = None
        self.strike(gp, 0, 7.4)
        self.assertIn("Front", health.latent)
        self.assertLess(health.damage["Front"], 0.30)
        self.assertIsNone(health.puncture)
        self.assertIn("FR", health.slow_punctures)
        car.vx = 40
        before = health.damage["Front"]
        director._wear(0)
        self.assertGreater(health.damage["Front"], before)
        health.service(car, ("Front",), False, 1)
        self.assertEqual(health.latent, {})
        self.assertIn("FR", health.slow_punctures)
        for _ in range(round(gp.track.length)):
            director._wear(0)
            if health.puncture:
                break
        self.assertEqual(health.puncture, "FR")
        health.service(car, (), True, 2)
        self.assertEqual(health.slow_punctures, {})
        self.assertIsNone(car.puncture)

    def test_detached_panel_coolant_and_repair_reach_the_live_field(self):
        gp = self.race()
        director, car, health = gp.reliability, gp.cars[0], gp.health[0]
        self.strike(gp, 0, 16, slide=12)
        self.assertEqual(health.detached, {"Front"})
        self.assertLess(car.front_grip, 0.8)
        pose = Pose.sample(0, car, health=health)
        self.assertEqual(pose.detached, ("Front",))
        base = np.zeros((3, 10), np.float32)
        base[:, 0] = 0.0, 1.0, 2.0
        damaged = _dented(base, pose.front, pose.rear, pose.detached)
        np.testing.assert_array_equal(base[:2], damaged[:2])
        self.assertLess(damaged[-1, 0], 1.7)
        panel, coolant = director.hazards
        self.assertEqual((panel.detail, coolant.detail), ("nose panel", "coolant"))
        self.assertEqual((panel.kind, coolant.kind), ("debris", "oil"))
        (crash,) = director.incidents.crashes
        self.assertEqual((crash.driver, crash.kind, crash.normal_speed, crash.slide_speed), (0, "wall", 16, 12))
        self.assertEqual((crash.end, crash.side), ("front", "right"))

        following = gp.cars[1]
        following.x, following.y = panel.x, panel.y
        following.heading, following.vx = 0, 15
        director.road([1])
        self.assertEqual(following.surface_factor, 0.83)
        self.assertIn("FR", gp.health[1].slow_punctures)
        self.assertNotIn(panel, director.hazards)
        health.service(car, ("Front", "Radiator"), False, 1)
        self.assertEqual(Pose.sample(0, car, health=health).detached, ())
        self.assertEqual(car.front_grip, 1)
        gp.race.elapsed = 5
        director.check(0)
        self.assertEqual(director.hazards, [coolant])

    def test_batch_stresses_both_cars_and_a_mismatch_does_not_warn(self):
        setup = {
            "batch_id": 4763, "batch_risk": 100, "safety": 1,
            "mass": 0, "grip": 0, "support": [False] * 6,
        }
        gp = self.race(world_setup=setup)
        director = gp.reliability
        a, b = director.cars[:2]
        self.assertEqual((a.fault.part, a.fault.origin), (b.fault.part, "Batch"))
        self.assertEqual(a.fault, self.race(world_setup=setup).health[0].fault)
        self.assertNotEqual(a.fault.threshold, b.fault.threshold)
        a.fault.stress = a.fault.threshold
        director.advance([0])
        self.assertEqual(b.suspect, a.fault.part)
        self.assertEqual(b.damage[b.fault.part], 0)
        self.assertTrue(any(i == 1 and msg.endswith("shared batch") for _, i, msg in director.log))
        b.fault.stress = b.fault.threshold - 0.00001
        gp.cars[1].vx = 42
        director.advance([1])
        self.assertGreaterEqual(b.damage[b.suspect], 0.34)
        b.service(gp.cars[1], (b.suspect,), False, 2)
        self.assertIsNone(b.fault)

        a.fault = Fault("Rear", "Design", 1, 1)
        b.fault = Fault("Rear", "Batch", 2)
        director.advance([0])
        self.assertFalse(b.fault.diagnosed)
        a.service(gp.cars[0], ("Rear",), False, 3)
        self.assertEqual((a.fault.origin, a.fault.stress), ("Design", 0))

    def test_incident_extension_validates_before_installing(self):
        gp = self.race()
        self.strike(gp, 0, 16)
        self.strike(gp, 2, 6.8)
        data = incidents.record(gp.reliability)
        saved = snapshot(gp)
        replacement = self.race()
        restore(replacement, saved)
        self.assertEqual(snapshot(replacement), saved)
        self.assertEqual(incidents.record(replacement.reliability), data)
        broken = deepcopy(saved)
        broken["incident_state"]["hazard_details"][0] = "coolant"
        with self.assertRaises(ValueError):
            restore(replacement, broken)
        self.assertEqual(snapshot(replacement), saved)
        saved.pop("incident_state")
        replacement = self.race()
        restore(replacement, saved)
        self.assertFalse(replacement.reliability.incidents.crashes)
        self.assertFalse(replacement.health[2].slow_punctures)
        self.assertTrue(all(not h.detail for h in replacement.hazards))
