"""Technical staff contributions to the wing drawing office."""

import unittest
from dataclasses import replace
from random import Random
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce import wing_pages
from downforce.aero_desk import AeroDesk
from downforce.draw import H, W, font
from downforce.technology import standard
from tests.test_career import finish
from tests.test_technology import race_round, winter_1968


class TechnicalAeroTests(unittest.TestCase):
    def test_both_proposals_show_the_staff_contribution_before_approval(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
            self.addCleanup(font.cache_clear)
        c = winter_1968()
        office = c.technical
        cash = c.funds
        desk = AeroDesk(None, SimpleNamespace(career=c))
        dst = pg.Surface((W, H))
        for toggle in ("basic", "rig"):
            with self.subTest(toggle=toggle):
                desk.action(toggle)
                with patch.object(wing_pages, "text", wraps=wing_pages.text) as label:
                    wing_pages.draw(desk, dst, (0, 0))
                labels = [call.args[1] for call in label.call_args_list]
                self.assertIn(f"Up to +{office.aero_bonus} quality", labels)
                self.assertIn(
                    f"Designer {office.designer.name}   /   Director {office.director.name}",
                    labels,
                )
        self.assertEqual(c.funds, cash)
        self.assertIs(c.technical, office)

    def test_workshop_and_rig_add_quality_to_both_cars_on_delivery(self):
        for project, bounds in (("aero", (78, 107)), ("aero-rig", (101, 116))):
            with self.subTest(project=project):
                c = winter_1968()
                office = c.technical
                base = Random(c.season.seed ^ (1 << 16) ^ (100 << 8)).randint(*bounds)
                with patch.object(type(office), "aero_bonus", 6):
                    c.aero.commission(c, project)
                self.assertEqual(c.aero.wings[:2], (standard(1, base + 6),) * 2)
                self.assertEqual(c.technical, office.complete())
                self.assertIn("Staff +6 quality", c.journal[-1])

    def test_queued_project_uses_the_delivery_bonus(self):
        c = winter_1968()
        c.register()
        office = c.technical
        c.aero.commission(c, "aero")
        race_round(c)
        self.assertIs(c.technical, office)
        base = Random(c.season.seed ^ (1 << 16) ^ (100 << 8) ^ 2).randint(78, 107)
        with patch.object(type(office), "aero_bonus", 4):
            race_round(c)
        self.assertEqual(c.aero.wings[:2], (standard(1, base + 4),) * 2)
        self.assertEqual(c.technical, office.complete())
        self.assertIn("Staff +4 quality", c.journal[-1])

    def test_refinement_respects_quality_cap_and_manual_settings(self):
        c = winter_1968()
        c.aero.wings = (standard(2, 118),) * 2 + c.aero.wings[2:]
        wing = c.aero.wings[0]
        office = c.technical
        pair = (replace(wing, front=1), replace(wing, rear=3))
        c.aero.apply(c, pair)
        self.assertIs(c.technical, office)
        with patch.object(type(office), "aero_bonus", 6):
            c.aero.commission(c, "aero")
        self.assertEqual(c.aero.wings[:2], tuple(replace(w, quality=125) for w in pair))
        self.assertEqual(c.technical, office.complete())
        self.assertIn("Staff +1 quality", c.journal[-1])

    def test_rivals_use_their_own_bonus_and_free_conversions_do_not_train_staff(self):
        c = winter_1968()
        c.aero.commission(c, "aero")
        c.register()
        initial = tuple(c.season.technical)
        by_name = {office.director.name: bonus for office, bonus in zip(initial, (0, 2, 6))}
        with patch.object(
            type(c.technical), "aero_bonus", property(lambda office: by_name[office.director.name])
        ):
            for _ in range(3):
                race_round(c)
        for team, bonus in ((1, 2), (2, 6)):
            rng = Random(c.seed ^ (team * 9173))
            rng.randrange(2)
            expected = standard(1, rng.randint(84, 107) + bonus)
            self.assertEqual(c.aero.wings[team * 2], expected)
            self.assertEqual(c.aero.wings[team * 2 + 1], replace(expected, rear=1))
            self.assertEqual(c.season.technical[team], initial[team].complete())
            self.assertTrue(
                any(
                    f"{c.teams[team]} introduced high rear wing   Staff +{bonus} quality" in line
                    for line in c.journal
                )
            )
        self.assertIs(c.technical, initial[0])
        finish(c)
        c.advance()
        c.register()
        offices, wings = tuple(c.season.technical), c.aero.wings
        race_round(c)
        race_round(c)
        self.assertEqual(tuple(c.season.technical), offices)
        self.assertEqual(c.aero.wings, tuple(replace(w, stage=3) for w in wings))
