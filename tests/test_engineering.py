"""The same constructor design follows its two seats throughout the weekend."""

import json
import unittest
from pathlib import Path

from downforce.engineering import Design
from downforce.grand_prix import FIELD, TEAMS, Entry, GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import KG_PER_UNIT, Stint
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.vehicle import Car, Impact
from tests.test_vehicle import FlatTrack


class EngineeringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()
        cls.options = {
            "teams": ("Oak Motor", "Green Racing", "Amber"),
            "field": tuple(Entry(f"Driver {i}", 0.94 + 0.01 * i, 0.0, 0.7) for i in range(6)),
            "designs": (Design(8, 8, 8), Design(), Design(3, 1, 4)),
        }

    def test_design_bounds_and_incomplete_field(self):
        for ranks in ((0, -1), (0, 0, 9), (True,), (1.2, 1, 1)):
            with self.assertRaises(ValueError):
                Design(*ranks)
        for options in ({"field": FIELD[:5]}, {"teams": TEAMS[:2]}, {"designs": [Design()]}):
            with self.assertRaises(ValueError):
                TimedRun(self.practice, 1, **options)

    def test_physical_acceleration_and_mass_with_equal_fuel(self):
        road = FlatTrack()
        cars = [Car(20, 50, 0) for _ in range(3)]
        for tune, car in zip((Design(), Design(engine=8), Design(chassis=8)), cars):
            tune.fit(car)
            car.vx, car.gear = 53, 4
            Stint(1, 10).apply(car)
            for _ in range(120):
                car.step(DT, 0.7, 0, 0, road)
        stock, engine, light = cars
        self.assertGreater(engine.speed, stock.speed)
        self.assertGreater(light.speed, stock.speed)
        self.assertGreater(light.TYRE_GRIP, stock.TYRE_GRIP)
        self.assertLess(light.YAW_INERTIA, stock.YAW_INERTIA)
        self.assertEqual(light.MASS, 568 + 10 * KG_PER_UNIT)
        self.assertEqual(engine.POWER, 504 * 745.7)
        self.assertEqual(stock.POWER, Car.POWER)

    def test_grid_order_and_pit_changes_keep_correct_design_and_driver(self):
        p = TimedRun(self.practice, 1967, human=1, **self.options)
        q = TimedRun(self.practice, 1967, qualifying=True, **self.options)
        gp = GrandPrix(self.practice, 3, 1967, order=[4, 2, 0, 3, 1, 5], **self.options)
        for session in (p, q, gp):
            self.assertEqual(session.teams, self.options["teams"])
            self.assertEqual(session.field, self.options["field"])
            for i, car in enumerate(session.cars):
                spec = self.options["designs"][i // 2]
                self.assertEqual(session.pack.drivers[i].pace, session.field[i].skill)
                self.assertEqual(car.POWER, spec.hp * 745.7)
                self.assertAlmostEqual(car.MASS, spec.kg + KG_PER_UNIT * session.stints[i].fuel)
        self.assertIn("Oak Motor", gp.board[0][1])
        gp.pits.mix(0, 2)
        self.assertEqual(gp.cars[0].POWER, 504 * 745.7 * 1.038)
        gp.stints[0].service(3, 18, 0)
        gp.stints[0].apply(gp.cars[0])
        self.assertAlmostEqual(gp.cars[0].MASS, 568 + 18 * KG_PER_UNIT)
        self.assertEqual(gp.cars[1].POWER, 504 * 745.7)
        stock = GrandPrix(self.practice, 3, 1967)
        self.assertEqual(stock.cars[1].POWER, Car.POWER)
        self.assertEqual((stock.field, stock.teams), (FIELD, TEAMS))

    def test_reliability_slows_wear_and_faults_but_not_collision_damage(self):
        races = [
            GrandPrix(self.practice, 10, 1971, reliability="trial", designs=[d] * 3)
            for d in (Design(), Design(reliability=8))
        ]
        for gp in races:
            gp.cars[0].vx = 40
            gp.reliability._wear(0)
        base, upgraded = (gp.health[0] for gp in races)
        self.assertAlmostEqual(upgraded.damage["Engine"], 0.44 * base.damage["Engine"])
        self.assertAlmostEqual(upgraded.fault.stress, 0.44 * base.fault.stress)
        losses = []
        for gp in races:
            d = gp.health[0].damage
            initial = d["Front"]
            gp.reliability.impact(0, Impact(8, "front", "left"))
            losses.append(d["Front"] - initial)
        self.assertAlmostEqual(*losses)

    def test_driver_change_affects_lap_targets_and_attack_decisions(self):
        slow = Entry("Calm Tester", 0.91, 0.0, 0.1)
        quick = Entry("Keen Tester", 0.99, 0.0, 0.9)
        targets = []
        for entry, pace in ((slow, 1), (quick, 2)):
            field = [entry, *FIELD[1:]]
            field[2] = FIELD[0]
            q = TimedRun(self.practice, 1967, qualifying=True, field=field)
            q._crossing(0, True)
            q._orders()
            self.assertEqual(q._offset[0], 0.0)
            field[0], field[2] = field[2], field[0]
            gp = GrandPrix(self.practice, 3, 1967, field=field, order=range(6))
            gp.race.elapsed = 6
            gp.race.distance[:] = [200, 160, 120, 80, 40, 0]
            gp._orders()
            self.assertEqual(gp.pace[2], pace)
            targets.append(q._effective[0])
        self.assertGreater(targets[1], targets[0])

    def test_developed_race_survives_json_restore(self):
        gp, twin = [GrandPrix(self.practice, 3, 1968, weather="rain", **self.options) for _ in range(2)]
        gp.countdown = 0
        for _ in range(420):
            gp.step()
        restore(twin, json.loads(json.dumps(snapshot(gp), allow_nan=False)))
        for _ in range(240):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))

    def test_highest_spec_finishes_grand_prix(self):
        gp = GrandPrix(self.practice, 1, 1999, designs=[Design(8, 8, 8)] * 3)
        gp.set_pace(0, 2)
        gp.set_pace(1, 2)
        for _ in range(120 * 80):
            gp.step()
            if gp.race.done:
                break
        self.assertTrue(gp.race.done)
        self.assertTrue(all(v is not None for v in gp.race.finish))
