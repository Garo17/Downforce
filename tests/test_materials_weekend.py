"""Registered tubs carry through timed runs, race impacts and checkpoint restore."""

import json
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.research import propose
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.vehicle import Impact
from tests.test_career import register

SEED = 331
HONEYCOMB = 1
LIGHT, BALANCED, REINFORCED = range(3)
PISTONS = 2


class MaterialsWeekendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))

    def setUp(self):
        self.c, self.tub_only = self.registered_career(LIGHT)

    def registered_career(self, first_layup):
        c = Career(SEED)
        for seat, layup in enumerate((first_layup, REINFORCED)):
            c.materials.test(c, HONEYCOMB, layup)
            c.materials.build(c, seat, HONEYCOMB, layup)
        tub_only = c.design_for(0)
        c.research.fund(c, propose(c, PISTONS, 0))
        c.research.fit(c, 0, PISTONS)
        register(c)
        return c, tub_only

    def race(self, career):
        return GrandPrix(
            self.practice, 3, SEED, order=[4, 3, 1, 2, 0, 5], **career.season.race_options()
        )

    def test_practice_qualifying_and_race_fit_the_tub_and_prototype_by_seat(self):
        c = self.c
        options = c.season.race_options()
        designs = tuple(c.design_for(seat) for seat in range(2))
        piston = c.research.pair(c)[0]
        self.assertGreater(piston.hp, 0)
        self.assertEqual(designs[0].hp, self.tub_only.hp + piston.hp)
        self.assertEqual(designs[0].kg, self.tub_only.kg)
        self.assertEqual(designs[0].grip, self.tub_only.grip)
        self.assertLess(designs[0].kg, designs[1].kg)
        for run in (
            TimedRun(self.practice, SEED, **options),
            TimedRun(self.practice, SEED, qualifying=True, **options),
            self.race(c),
        ):
            with self.subTest(session=type(run).__name__, qualifying=getattr(run, "qualifying", None)):
                run.step()
                for car, design in zip(run.cars[:2], designs, strict=True):
                    self.assertEqual(car.dry_mass, design.kg)
                    self.assertAlmostEqual(car.chassis_grip, design.grip)
                    self.assertAlmostEqual(car.rated_power, design.hp * 745.7 * c.era.power_factor(0))
                light, reinforced = run.cars[:2]
                self.assertGreater(light.impact_transfer, reinforced.impact_transfer)
                for rival in run.cars[2:]:
                    self.assertEqual(rival.impact_transfer, 1.0)

    def test_light_tub_takes_more_front_and_rear_damage_at_equal_speed(self):
        for end, part, system in (("front", "Front", "Radiator"), ("rear", "Rear", "Oil")):
            with self.subTest(end=end):
                gp = self.race(self.c)
                for seat in range(2):
                    gp.reliability.impact(seat, Impact(11, end, "right"))
                light, reinforced = gp.health[:2]
                self.assertGreater(light.damage[part], reinforced.damage[part])
                self.assertGreater(reinforced.damage[part], 0)
                self.assertGreater(reinforced.damage[system], 0)
                self.assertEqual(light.damage[system], reinforced.damage[system])

    def test_interrupted_race_restores_exactly_and_rejects_a_different_layup(self):
        gp = self.race(self.c)
        gp.countdown = 0
        for _ in range(120):
            gp.step()
        gp.reliability.impact(0, Impact(11, "rear", "right"))
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))

        resumed = self.race(self.c)
        restore(resumed, saved)
        self.assertEqual(snapshot(resumed), saved)
        for _ in range(120):
            gp.step()
            resumed.step()
        self.assertEqual(snapshot(resumed), snapshot(gp))

        different, _ = self.registered_career(BALANCED)
        incompatible = self.race(different)
        before = snapshot(incompatible)
        with self.assertRaises(ValueError):
            restore(incompatible, saved)
        self.assertEqual(snapshot(incompatible), before)
