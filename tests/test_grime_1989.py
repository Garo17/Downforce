"""Cosmetic deposits across physics ticks, pit service and a saved Grand Prix."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from downforce.adelaide_1989 import Car1989
from downforce.damage import Health
from downforce.grand_prix import GrandPrix
from downforce.grime import Grime
from downforce.neural import DT
from downforce.pit3d import Work
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.scene3d import Pose
from downforce.stint import WET
from downforce.strategy import ENTRY, Stop
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class DepositTests(unittest.TestCase):
    def test_moving_cars_collect_dirt_on_the_side_that_leaves_the_road(self):
        edge = SimpleNamespace(surface_at=lambda x, y: int(y < 0))
        classic = Car(0, 0, 0)
        classic.vx = 38
        classic.step(DT, 0, 0, 0, edge)
        self.assertEqual(classic.grime, Grime())
        car = Car1989(0, 0, 0, number=9)
        car.step(DT, 0, 0, 0, edge)
        self.assertEqual(car.grime, Grime())
        car.vx = 38
        car.step(DT, 0, 0, 0, edge)
        first = Pose.sample(2, car)
        self.assertGreater(first.grime.right, first.grime.left)
        for _ in range(25):
            car.step(DT, 0, 0, 0, edge)
        self.assertTrue(all(0 < a < b < 1 for a, b in zip(first.grime, car.grime)))
        Health().service(car, (), False, 1)
        self.assertGreater(car.grime.wheels, first.grime.wheels)

    def test_distance_and_conditions(self):
        road = [(0,) * 7] * 4
        clean = (0.0,) * 4
        dry = Grime().advance(10000, road, clean, 0, 0)
        steps = Grime()
        for _ in range(100):
            steps = steps.advance(100, road, clean, 0, 0)
        for whole, split in zip(dry, steps):
            self.assertAlmostEqual(whole, split)
        rain = Grime().advance(10000, road, clean, 0, 1)
        self.assertGreater(rain.left, dry.left)
        self.assertLess(rain.rubber, dry.rubber)
        self.assertGreater(Grime().advance(10000, road, clean, 1, 0).rubber, dry.rubber)
        self.assertGreater(Grime().advance(10000, road, (0, 0, 0, 0.3), 0, 0).rubber, dry.rubber)
        late = dry.advance(300000, road, clean, 1, 1)
        self.assertTrue(all(a < b < 1 for a, b in zip(dry, late)))


class GrandPrixDepositTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )

    def race(self):
        return GrandPrix(self.practice, 3, 89, weather="rain", era=EraGrid(1989, False))

    def test_crew_fits_clean_wheels_and_keeps_the_body_marks(self):
        gp = self.race()
        car = gp.cars[0]
        dirty = car.grime = Grime(0.3, 0.4, 0.6, 0.8)
        fitted = dirty._replace(wheels=0.0)
        gp.pits.schedule(0, [Stop(1, WET, 20)])
        gp.race.timers[0].laps = 1
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        for age, expected in (
            (0.1, dirty),
            (visit.service - 0.1, fitted),
            (visit.service + DT, fitted),
        ):
            gp.race.elapsed = ENTRY + age
            gp.pits.tick()
            self.assertEqual(Work.sample(gp, 0).car.grime, expected)
        self.assertEqual(car.grime, fitted)

    def test_restore_keeps_each_entrant_and_accepts_older_clean_saves(self):
        gp = self.race()
        gp.countdown = 0
        for _ in range(120):
            gp.step()
        self.assertTrue(all(car.grime.rubber > 0 for car in gp.cars))
        gp.cars[2].grime = Grime(0.5, 0.4, 0.3, 0.2)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        twin = self.race()
        restore(twin, saved)
        self.assertEqual(snapshot(twin), saved)
        for _ in range(20):
            gp.step()
            twin.step()
        self.assertEqual([c.grime for c in gp.cars], [c.grime for c in twin.cars])
        before = snapshot(twin)
        saved["grime"][0][2] = 1.2
        with self.assertRaises(ValueError):
            restore(twin, saved)
        self.assertEqual(snapshot(twin), before)
        del saved["grime"]
        restore(twin, saved)
        self.assertEqual([car.grime for car in twin.cars], [Grime()] * 6)
        self.assertNotIn("grime", snapshot(twin))
