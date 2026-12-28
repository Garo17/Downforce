"""Real car sessions, lasting structural damage and atomic race resume."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from downforce.career import Career
from downforce.geometry import Geometry
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.structure import bench
from downforce.structure_board import feedback
from downforce.suspension import factory
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.vehicle import Impact
from tests.test_career import register
from tests.test_championship import race


class FlexWeekendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def setUp(self):
        c = self.c = Career(331)
        for i in range(2):
            c.materials.test(c, i, 2*i)
            c.materials.build(c, i, i, 2*i)
        c.set_suspension((replace(factory(), geometry=Geometry(-80, -70)), None))
        register(c)

    def race(self, reliability="normal"):
        gp = GrandPrix(self.practice, 3, 331, reliability=reliability, **self.c.season.race_options())
        gp.countdown = 0
        return gp

    def test_timed_and_race_cars_use_registered_shells_without_sharing_motion(self):
        sessions = [self.race(), *(TimedRun(self.practice, 331, qualifying=q, **self.c.season.race_options())
                                   for q in (False, True))]
        for run in sessions:
            run.step()
            for i in range(2):
                shell = run.cars[i].flex
                self.assertEqual(shell.stiffness, bench(self.c, i, 0, 1000).stiffness)
                self.assertEqual(shell.shell.material, i)
                self.assertIsNot(shell, sessions[(sessions.index(run) + 1) % 3].cars[i].flex)
            self.assertFalse(any(car.flex for car in run.cars[2:]))
        self.assertEqual([t.condition for t in self.c.materials.fitted], [1000, 1000])

    def test_custom_and_factory_suspensions_restore_loaded_without_a_second_impulse(self):
        gp = self.race()
        for _ in range(300):
            gp.step()
        for car in gp.cars[:2]:
            rig = car.suspension or car.flex.stock
            rig.step(1/120, 600, -0.7, 1.1, 40, (0.035, 0, 0, 0), flex=car.flex)
        gp.reliability.impact(0, Impact(11, "front", "right"))
        data = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertIsNone(data["flex"][0]["platform"])
        self.assertIsNotNone(data["flex"][1]["platform"])
        other = self.race()
        restore(other, data)
        self.assertEqual(other.cars[0].alignment, gp.cars[0].alignment)
        self.assertEqual(snapshot(other), data)
        for _ in range(240):
            gp.step()
            other.step()
        self.assertEqual(snapshot(other), snapshot(gp))
        self.assertGreater(gp.cars[0].flex.state.shock, 0)

    def test_corruption_never_partially_restores_and_older_saves_start_unloaded(self):
        gp = self.race()
        gp.reliability.impact(0, Impact(10, "rear", "left"))
        data = snapshot(gp)
        target = self.race()
        before = snapshot(target)
        for key, value in (("peak", -1), ("fatigue", -3), ("front", True), ("warning", 3),
                           ("angle", 0.01), ("velocity", float("inf"))):
            bad = deepcopy(data)
            bad["flex"][1]["state"][key] = value
            with self.subTest(field=key):
                self.assertRaises(ValueError, restore, target, bad)
                self.assertEqual(snapshot(target), before)
        bad = deepcopy(data)
        bad["flex"][1]["platform"]["motion"][2] = 42
        self.assertRaises(ValueError, restore, target, bad)
        self.assertEqual(snapshot(target), before)
        del data["flex"]
        restore(target, data)
        self.assertEqual(target.cars[0].flex.twist, 0)
        self.assertEqual(target.health[0].damage, gp.health[0].damage)

    def test_strikes_reduce_stiffness_and_warn_before_structural_retirement(self):
        gp = self.race()
        flex = gp.cars[0].flex
        initial = flex.stiffness
        gp.reliability.impact(0, Impact(14, "side", "left"))
        self.assertLess(flex.stiffness, initial)
        self.assertGreater(flex.state.centre, flex.state.front)
        flex.state.shock = 660
        gp.reliability.check(0)
        self.assertEqual(flex.state.warning, 2)
        self.assertIn("Cockpit", feedback(flex))
        flex.state.shock = 810
        self.assertEqual(gp.reliability.check(0), "Chassis failure")
        disabled = self.race("off")
        disabled.cars[0].flex.state.shock = 810
        self.assertNotEqual(disabled.reliability.check(0), "Chassis failure")

    def test_classification_settles_actual_loss_once_and_repair_restores_stiffness(self):
        c = self.c
        gp = self.race()
        gp.reliability.impact(0, Impact(14, "side", "left"))
        gp.cars[0].flex.state.peak = 0.543
        gp.cars[0].flex.state.fatigue = 7.75
        run, grid = race(c.season)
        run.cars, run.race.distance = gp.cars, [0, 0]
        run.suspension = grid.suspension = gp.suspension
        c.record(run, grid)
        loss = gp.cars[0].flex.loss
        tub = c.materials.fitted[0]
        self.assertEqual(tub.condition, 1000 - int(loss))
        self.assertAlmostEqual(tub.residual, loss - int(loss))
        self.assertEqual((tub.zone, tub.peak), (1, 0.543))
        self.assertRaises(ValueError, c.record, run, grid)
        self.assertEqual(tub.condition, 1000 - int(loss))
        c = Career._decode(json.dumps(c.to_dict()))
        report = bench(c, 0, 3200, 1000)
        self.assertLess(report.stiffness, report.new)
        self.assertIn("Cockpit", report.finding)
        c.materials.repair(c, 0)
        self.assertEqual(bench(c, 0, 3200, 1000).stiffness, report.new)
        self.assertEqual(c.materials.fitted[0].residual, 0)
