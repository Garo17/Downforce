"""Material qualification, order delivery, fatigue, service and old career books."""

import json
import unittest
from itertools import pairwise
from types import SimpleNamespace

from downforce.career import Career
from downforce.factory import TUB
from downforce.materials import Materials, Sample, quality
from downforce.production import quote
from downforce.research import propose
from tests.test_career import finish, register
from tests.test_championship import race
from tests.test_era_career import winter


def reload(c):
    return Career._decode(json.dumps(c.to_dict()))


class MaterialsTests(unittest.TestCase):
    def setUp(self):
        self.c = Career(331)
        self.lab = self.c.materials

    def test_bend_failure_and_fatigue_across_the_twelve_panels(self):
        for m in range(4):
            samples = [Sample(m, i, 75) for i in range(3)]
            for sample in samples:
                peak = sample.peak_load * 200 / sample.stiffness
                self.assertEqual(sample.bend_load(0), 0)
                self.assertAlmostEqual(sample.bend_load(peak), sample.peak_load)
                self.assertLess(sample.bend_load(peak + 1), sample.peak_load)
                self.assertGreaterEqual(sample.bend_load(20), 0)
            for a, b in pairwise(samples):
                self.assertLess(a.mass, b.mass)
                self.assertLess(a.stiffness, b.stiffness)
                self.assertLess(a.peak_load, b.peak_load)
                self.assertLess(a.life, b.life)
                self.assertGreater(a.transfer, b.transfer)
        self.assertEqual(Sample(3, 0, 75).bend_load(8), 0)
        self.assertGreater(Sample(0, 0, 75).bend_load(8), 0)

    def test_one_batch_per_season_is_shared_and_cannot_be_rerolled(self):
        c, lab = self.c, self.lab
        other = reload(c)
        cash = c.funds
        self.assertRaises(ValueError, lab.build, c, 0, 1, 1)
        lab.test(c, 1, 1)
        other.materials.test(other, 1, 1)
        self.assertEqual(lab, other.materials)
        self.assertRaises(ValueError, lab.test, c, 1, 1)
        sample = lab.samples[4]
        lab.build(c, 0, 1, 1)
        self.assertNotEqual(c.design_for(0), c.design_for(1))
        self.assertRaises(ValueError, lab.build, c, 0, 1, 1)
        lab.build(c, 1, 1, 1)
        self.assertEqual(c.funds, cash - sample.spec.fee - 2 * sample.cost)
        self.assertEqual(c.design_for(0), c.design_for(1))
        self.assertIsNot(lab.fitted[0], lab.fitted[1])
        self.assertEqual(reload(c).materials, lab)
        register(c)
        finish(c)
        c.advance()
        self.assertEqual(c.materials, Materials())
        self.assertTrue(any("Honeycomb" in row for row in c.history[0].journal))

    def test_material_dates_lab_gate_and_signed_results(self):
        for m in (2, 3):
            self.assertRaises(ValueError, self.lab.test, self.c, m, 1)
        c = winter(1974)
        c.materials.test(c, 2, 0)
        self.assertRaises(ValueError, c.materials.test, c, 3, 1)
        c = winter(1981)
        lab = c.materials
        lab.test(c, 2, 0)
        glass = lab.samples[6]
        self.assertRaises(ValueError, lab.test, c, 3, 1)
        before = quality(c)
        c.manage_factory("upgrade", 3)
        self.assertGreater(quality(c), before)
        self.assertEqual(lab.candidate(c, 2, 0), glass)
        lab.test(c, 3, 1)
        lab.build(c, 1, 3, 1)
        self.assertEqual(c.design_for(1).kg, c.designs[0].kg - 20)
        self.assertEqual(reload(c).materials, lab)

    def test_order_occupies_both_teams_and_keeps_old_tub_until_delivery(self):
        c, lab = self.c, self.lab
        c.manage_factory("upgrade", 0)
        lab.test(c, 0, 0)
        lab.build(c, 1, 0, 0)
        lab.test(c, 1, 2)
        register(c)
        lab.build(c, 1, 1, 2)
        self.assertIs(c.factory.active(1), c.factory.active(4))
        self.assertEqual(c.due_round(TUB), 3)
        self.assertRaises(ValueError, c.research.fund, c, propose(c, 1, 0))
        self.assertRaises(ValueError, c.parts.place, c, quote(c, 2, 0))
        c.parts.place(c, quote(c, 0, 0))
        c.record(*race(c.season))
        c = reload(c)
        self.assertEqual(c.materials.fitted[1].recipe, 0)
        self.assertIsNotNone(c.materials.order)
        c.record(*race(c.season))
        self.assertEqual(c.materials.fitted[1].recipe, 5)
        self.assertIsNone(c.materials.order)
        self.assertEqual(c.materials.fitted[1].km, 0)
        self.assertEqual(reload(c).build_pair(), c.build_pair())

    def test_reserves_checkpoints_and_late_orders_leave_the_book_unchanged(self):
        c, lab = self.c, self.lab
        register(c)
        lab.test(c, 1, 2)
        cash = c.funds
        c.funds = c.reserved
        self.assertRaises(ValueError, lab.test, c, 1, 1)
        self.assertRaises(ValueError, lab.build, c, 1, 1, 2)
        c.funds = cash
        c.season.checkpoint = {}
        self.assertRaises(ValueError, lab.test, c, 1, 1)
        self.assertRaises(ValueError, lab.build, c, 1, 1, 2)
        c.season.checkpoint = None
        for _ in range(10):
            c.record(*race(c.season))
        self.assertRaises(ValueError, lab.build, c, 1, 1, 2)
        finish(c)
        self.assertRaises(ValueError, lab.test, c, 1, 1)
        self.assertFalse(c.factory.jobs)
        self.assertIsNone(lab.order)

    def test_service_retains_distance_and_below_limit_restores_standard_car(self):
        c, lab = self.c, self.lab
        lab.test(c, 1, 1)
        for i in range(2):
            lab.build(c, i, 1, 1)
        register(c)
        health = [SimpleNamespace(last_impact=5, damage={"Front": 0, "Rear": 0},
                                  repairs=[(1, ("Front",))]), SimpleNamespace(last_impact=-10)]
        gp = SimpleNamespace(health=health)
        lab.finish(c, gp, (150, 150))
        a, b = lab.fitted
        self.assertLess(a.condition, b.condition)
        self.assertLess(c.design_for(0).grip, c.design_for(1).grip)
        self.assertGreater(lab.effect(0).transfer, lab.effect(1).transfer)
        cash = c.funds
        lab.repair(c, 0)
        self.assertEqual((a.condition, a.km), (1000, 150))
        self.assertEqual(c.funds, cash - lab.samples[4].spec.repair)
        lab.finish(c, gp, (1, 1200))
        self.assertRaises(ValueError, lab.repair, c, 0)
        self.assertIsNone(lab.fitted[1])
        self.assertIs(c.design_for(1), c.designs[0])

    def test_legacy_and_corrupt_records(self):
        c, lab = self.c, self.lab
        register(c)
        old = c.to_dict()
        del old["materials"]
        self.assertEqual(Career._decode(json.dumps(old)).season.race_options(), c.season.race_options())
        lab.test(c, 0, 0)
        lab.build(c, 0, 0, 0)
        c.record(*race(c.season))
        lab.test(c, 1, 2)
        lab.build(c, 1, 1, 2)
        for section, i, field, value in (
            ("samples", 0, "quality", True), ("samples", 5, "quality", 101),
            ("samples", 5, "material", 3), ("fitted", 0, "recipe", 2),
            ("fitted", 0, "condition", 299), ("fitted", 0, "km", -1),
            ("order", None, "seat", True), ("order", None, "recipe", 0),
        ):
            data = c.to_dict()
            row = data["materials"][section]
            (row if i is None else row[i])[field] = value
            with self.subTest(field=field):
                self.assertRaises(ValueError, Career._decode, json.dumps(data))
        del data["materials"]
        self.assertRaises(ValueError, Career._decode, json.dumps(data))
