"""Factory staffing, scheduling and tunnel support for wing projects."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce import wing_pages
from downforce.aero_desk import AeroDesk
from downforce.draw import H, W, font
from downforce.technology import MAX_QUALITY
from tests.test_technology import race_round, winter_1968


class FactoryAeroTests(unittest.TestCase):
    def research_labels(self, desk):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
            self.addCleanup(font.cache_clear)
        with patch.object(wing_pages, "text", wraps=wing_pages.text) as label:
            wing_pages.draw(desk, pg.Surface((W, H)), (0, 0))
        return [call.args[1] for call in label.call_args_list]

    def test_wing_job_keeps_its_due_round_alongside_a_faster_engine_job(self):
        c = winter_1968()
        c.manage_factory("upgrade", 0)
        c.register()
        c.develop("engine", "fast")
        self.assertEqual(c.due_round("engine"), 2)
        self.assertIsNone(c.due_round("aero"))

        aero_knowledge = c.factory.teams[0].knowledge
        engine_knowledge = c.factory.teams[2].knowledge
        desk = AeroDesk(None, SimpleNamespace(career=c, save=Mock()))
        self.assertIn("Round 03", self.research_labels(desk))
        desk.action("rig")
        desk.action("fund")
        self.assertEqual(c.due_round("engine"), 2)
        self.assertEqual(c.due_round("aero"), 3)
        self.assertEqual(desk.page, "research")
        self.assertEqual(desk.message, "Build underway. Ready for round 3.")
        self.assertIn("Wing order due R03", self.research_labels(desk))

        race_round(c)
        self.assertIsNone(c.due_round("engine"))
        self.assertEqual(c.aero.stage, 0)
        self.assertEqual(c.factory.teams[0].knowledge, aero_knowledge)
        self.assertEqual(c.factory.teams[2].knowledge, engine_knowledge + 5)
        cash = c.funds
        with self.assertRaises(ValueError):
            c.aero.commission(c, "aero")
        self.assertEqual(c.funds, cash)
        race_round(c)
        self.assertIsNone(c.due_round("aero"))
        self.assertEqual(c.aero.stage, 1)
        self.assertEqual(c.aero.rounds[1][0].stage, 0)
        self.assertEqual(c.factory.teams[0].knowledge, aero_knowledge + 5)

    def test_senior_aero_engineer_allows_a_build_for_the_final_round(self):
        standard = winter_1968()
        senior = winter_1968()
        senior.manage_factory("hire", 0, 2)
        for c in (standard, senior):
            c.register()
            for _ in range(10):
                race_round(c)
        with self.assertRaises(ValueError):
            standard.aero.commission(standard, "aero")
        desk = AeroDesk(None, SimpleNamespace(career=senior, save=Mock()))
        self.assertIn("Round 12", self.research_labels(desk))
        desk.action("fund")
        self.assertEqual(senior.due_round("aero"), 12)
        race_round(senior)
        self.assertIsNone(senior.due_round("aero"))
        self.assertEqual(senior.aero.stage, 1)

    def test_winter_wind_tunnel_adds_quality_and_earns_knowledge_on_delivery(self):
        standard = winter_1968()
        upgraded = winter_1968()
        upgraded.manage_factory("upgrade", 4)
        bonus = upgraded.factory.wing_bonus
        self.assertGreater(bonus, 0)
        desk = AeroDesk(None, SimpleNamespace(career=upgraded))
        labels = self.research_labels(desk)
        self.assertIn("Wind tunnel contribution", labels)
        self.assertIn(f"Up to +{bonus} quality", labels)
        self.assertIn("This winter", labels)

        knowledge = upgraded.factory.teams[0].knowledge
        with patch.object(type(upgraded.technical), "aero_bonus", 6):
            for c in (standard, upgraded):
                c.aero.commission(c, "aero")
        self.assertEqual(upgraded.factory.teams[0].knowledge, knowledge + 5)
        self.assertIsNone(upgraded.due_round("aero"))
        self.assertIn("Staff +6 quality", upgraded.journal[-1])
        self.assertIn(f"Wind tunnel +{bonus} quality", upgraded.journal[-1])
        for before, after in zip(standard.aero.wings[:2], upgraded.aero.wings[:2]):
            self.assertEqual(after, replace(before, quality=before.quality + bonus))
        self.assertEqual(upgraded.aero.wings[2:], standard.aero.wings[2:])

        upgraded.aero.commission(upgraded, "aero")
        wings = upgraded.aero.wings
        upgraded.aero.wings = (
            tuple(replace(wing, quality=MAX_QUALITY - 1) for wing in wings[:2]) + wings[2:]
        )
        upgraded.aero.commission(upgraded, "aero-rig")
        self.assertEqual(upgraded.aero.wings[0].quality, MAX_QUALITY)
        self.assertNotIn("Wind tunnel", upgraded.journal[-1])
