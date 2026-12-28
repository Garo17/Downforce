"""Technical appointments and the cost, timing and continuity of works orders."""

import json
import unittest
from dataclasses import replace
from random import Random

from downforce import technical
from downforce.career import Career
from downforce.engineering import Design
from tests.test_career import finish, register
from tests.test_championship import race


def reload_career(c):
    return Career._decode(json.dumps(c.to_dict()))


class TechnicalTests(unittest.TestCase):
    def setUp(self):
        self.c = Career(331, "Wren Racing")

    def test_appointments_and_fees_survive_reopening_the_office(self):
        c = self.c
        self.assertEqual(len({o.director.name for o in c.season.technical}), 3)
        for role in ("director", "designer"):
            before, funds = c.technical, c.funds
            offers = c.technical_market(role)
            self.assertEqual(offers, reload_career(c).technical_market(role))
            self.assertEqual(len({o.person.name for o in offers}), 4)
            for i, candidate in enumerate(offers):
                self.assertGreaterEqual(candidate.person.ratings[i], 85)
            offer = offers[0]
            c.hire_technical(role, offer.person.name)
            c = reload_career(c)
            self.assertEqual(c.funds, funds - offer.fee)
            self.assertEqual(c.technical, before.hire(offer.person))
            self.assertNotIn(offer, c.technical_market(role))
            with self.assertRaises(ValueError):
                c.hire_technical(role, offer.person.name)
        self.assertEqual(c.technical.cohesion, 38)

    def test_reserves_and_closed_market_protect_the_team(self):
        c = self.c
        start = c.technical
        offer = c.technical_market("director")[0]
        funds = c.funds
        c.funds -= c.available - offer.fee + 1
        with self.assertRaisesRegex(ValueError, "reserves"):
            c.hire_technical("director", offer.person.name)
        c.funds = funds
        register(c)
        with self.assertRaisesRegex(ValueError, "winter"):
            c.hire_technical("director", offer.person.name)
        self.assertEqual(c.technical, start)
        self.assertEqual(c.funds, funds)

    def test_director_and_designer_have_different_strengths(self):
        initial = self.c.technical
        organised = replace(initial, director=replace(initial.director, ratings=(100, 58, 60, 100)))
        disorganised = replace(initial, director=replace(initial.director, ratings=(0, 58, 60, 0)))
        specialist = replace(organised, designer=replace(initial.designer, ratings=(0, 100, 0, 0)))

        def cost(office, method="fast", part="chassis"):
            return technical.quote(office, Design(), 1967, part, method, False).cost

        self.assertLess(cost(organised), cost(disorganised))
        self.assertGreater(organised.complete().cohesion, disorganised.complete().cohesion)
        self.assertEqual(cost(specialist), cost(organised))
        self.assertLess(cost(specialist, "twin"), cost(organised, "twin"))
        self.assertGreater(cost(specialist, "twin", "engine"), cost(organised, "twin", "engine"))
        self.assertEqual(cost(specialist, "standard"), 44)
        self.assertEqual(specialist.priority(Design(), Random(15)), "chassis")
        self.assertNotEqual(specialist.priority(Design(chassis=8), Random(15)), "chassis")
        self.assertIsNone(specialist.priority(Design(8, 8, 8), Random(1)))

    def test_twin_step_pays_for_the_second_level_brake_conversion_once(self):
        for year, charge in ((1967, 0), (1969, 12), (1970, 12), (1982, 32)):
            q = technical.quote(self.c.technical, Design(), year, "reliability", "twin", True)
            self.assertEqual(q.conversion, charge)
            self.assertEqual(q.cost - q.difference, 36 + 42 + charge)

    def test_winter_fit_and_level_limit(self):
        c = self.c
        with self.assertRaisesRegex(ValueError, "Winter"):
            c.develop("engine", "fast")
        funds, price = c.funds, c.price("engine", "twin")
        c.develop("engine", "twin")
        self.assertEqual(c.funds, funds - price)
        self.assertEqual(c.designs[0].hp, 456)
        self.assertIsNone(c.pending)
        self.assertEqual(c.technical.director.projects, 1)
        c.designs[0] = Design(7)
        with self.assertRaisesRegex(ValueError, "one level"):
            c.develop("engine", "twin")
        c.develop("engine")
        self.assertEqual(c.designs[0].engine, 8)
        with self.assertRaisesRegex(ValueError, "limit"):
            c.develop("engine")

    def test_twin_and_fast_delivery_survive_saves_without_early_benefits(self):
        c = self.c
        register(c)
        office = c.technical
        c.develop("chassis", "twin")
        with self.assertRaisesRegex(ValueError, "occupied"):
            c.develop("engine")
        c.record(*race(c.season))
        c = reload_career(c)
        self.assertEqual(c.technical, office)
        self.assertEqual(c.designs[0].kg, 600)
        self.assertEqual(c.build_quote.method, "twin")
        c.record(*race(c.season))
        self.assertEqual(c.designs[0].kg, 592)
        self.assertEqual(c.technical, office.complete())
        c.develop("engine", "fast")
        c = reload_career(c)
        self.assertEqual(c.pending, ("engine", 3))
        c.record(*race(c.season))
        self.assertEqual(c.designs[0].hp, 448)
        self.assertEqual(c.technical, office.complete().complete())
        self.assertIsNone(c.build_quote)
        self.assertIsNone(c.pending)

    def test_legacy_work_in_progress_is_a_standard_order(self):
        c = self.c
        register(c)
        c.develop("engine")
        c.record(*race(c.season))
        data = c.to_dict()
        del data["season"]["technical"], data["build_quote"]
        loaded = Career._decode(json.dumps(data))
        self.assertEqual(loaded.technical, c.technical)
        self.assertEqual(loaded.build_quote, c.build_quote)
        loaded.record(*race(loaded.season))
        self.assertEqual(loaded.designs[0].engine, 1)
        self.assertIsNone(loaded.pending)

    def test_winter_and_rival_progress_do_not_rewrite_the_archive(self):
        c = self.c
        register(c)
        for _ in range(10):
            c.record(*race(c.season))
        self.assertTrue(c.blockers("engine", "twin"))
        self.assertFalse(c.blockers("engine", "fast"))
        c.develop("engine", "fast")
        c.record(*race(c.season))
        self.assertTrue(c.blockers("engine", "fast"))
        finish(c)
        crew = c.season.technical.copy()
        self.assertEqual([x.designer.projects for x in crew], [1, 2, 2])
        c.advance()
        self.assertEqual(c.technical, crew[0])
        self.assertEqual(c.season.technical[1], crew[1].complete())
        c.hire_technical("designer", c.technical_market("designer")[1].person.name)
        c = reload_career(c)
        self.assertEqual(c.history[0].season.technical, crew)
        self.assertNotEqual(c.technical.designer, crew[0].designer)

    def test_tampered_orders_and_invalid_staff_are_rejected(self):
        c = self.c
        register(c)
        c.develop("engine", "fast")
        for key, value in (("method", "free"), ("levels", True), ("cost", 0), ("rounds", 2)):
            raw = c.to_dict()
            raw["build_quote"][key] = value
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
        for key, value in (("experience", 101), ("ratings", [60] * 3), ("role", "designer")):
            raw = c.to_dict()
            raw["season"]["technical"][0]["director"][key] = value
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
