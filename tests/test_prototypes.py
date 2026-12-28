"""Experimental designs follow permanent car numbers throughout the weekend."""

import json
import unittest
from dataclasses import asdict
from math import sqrt
from pathlib import Path

from downforce.engineering import Design, Modification, modified, with_prototypes
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class PrototypeDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        )
        cls.era = EraGrid(1988, True, ("kessler-w", "durand", "hartwell"))
        cls.base = Design(3, 2, 4)
        cls.first = Modification(hp=12, kg=3, grip=7, wear=6)
        cls.second = Modification(hp=-3, kg=-2, grip=2, wear=-4)

    def assert_build(self, car, design, power_factor=1):
        self.assertAlmostEqual(car.rated_power, design.hp * 745.7 * power_factor)
        self.assertEqual(car.dry_mass, design.kg)
        self.assertAlmostEqual(car.dry_inertia, Car.YAW_INERTIA * design.kg / Car.MASS)
        self.assertAlmostEqual(car.chassis_grip, design.grip)
        self.assertAlmostEqual(car.corner_factor, sqrt(design.grip))
        self.assertAlmostEqual(car.wear_factor, design.wear)

    def options(self):
        return {
            "era": self.era,
            "designs": (
                with_prototypes(self.base, (self.first, self.second)),
                Design(),
                with_prototypes(self.base, (None, self.first)),
            ),
        }

    def test_modification_adjusts_build_without_changing_production_design(self):
        self.assertIs(modified(self.base, None), self.base)
        self.assertIs(with_prototypes(self.base, (None, None)), self.base)
        combined = modified(self.base, self.first)
        self.assertEqual(asdict(self.base), {"engine": 3, "chassis": 2, "reliability": 4})
        self.assertEqual((combined.engine, combined.chassis, combined.reliability), (3, 2, 4))
        self.assertEqual(combined.hp, 476)
        self.assertEqual(combined.kg, 595)
        self.assertAlmostEqual(combined.grip, 1.019)
        self.assertAlmostEqual(combined.wear, 0.78)
        car = Car(20, 50, 0)
        combined.fit(car)
        self.assert_build(car, combined)

    def test_practice_qualifying_and_race_follow_each_seat(self):
        options = self.options()
        for session in (
            TimedRun(self.practice, 1967, human=1, **options),
            TimedRun(self.practice, 1967, qualifying=True, **options),
            GrandPrix(self.practice, 3, 1967, order=[4, 2, 0, 3, 1, 5], **options),
        ):
            self.assertEqual(session.designs, options["designs"])
            expected = (
                modified(self.base, self.first),
                modified(self.base, self.second),
                Design(),
                Design(),
                self.base,
                modified(self.base, self.first),
            )
            for i, (car, design) in enumerate(zip(session.cars, expected, strict=True)):
                team = i // 2
                self.assert_build(car, design, self.era.power_factor(team))
                self.assertEqual(car.engine_spec, self.era.engines[team])
                self.assertEqual(car.base_supplier_wear, self.era.wear_factor(team))

    def test_prototype_build_is_recreated_for_checkpoint_restore(self):
        first, resumed = (
            GrandPrix(self.practice, 3, 1967, **self.options()) for _ in range(2)
        )
        first.countdown = 0
        for _ in range(120):
            first.step()
        restore(resumed, json.loads(json.dumps(snapshot(first), allow_nan=False)))
        self.assert_build(
            resumed.cars[1], modified(self.base, self.second), self.era.power_factor(0)
        )
        for _ in range(120):
            first.step()
            resumed.step()
        self.assertEqual(snapshot(resumed), snapshot(first))
