"""Career identities follow the chosen year, even with artwork already cached."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce import draw, gp_sheets, honours
from downforce.car_art import draw_car
from downforce.championship import Season
from downforce.grand_prix import FIELD, TEAMS
from downforce.identity import PAINTS, current, identity
from downforce.pit_art import draw_pit
from downforce.track import Track

CREWS = ("Northgate Cars", "Lion Corse", "Vantage GP")
ENTRIES = tuple(replace(driver, name=f"Test Pilot{i}") for i, driver in enumerate(FIELD))


class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(draw.font.cache_clear)
        pg.display.set_mode((1280, 768))

    def test_active_grid_archived_table_then_exhibition(self):
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        season = Season(43)
        with identity(1992, CREWS, ENTRIES, 1) as now:
            with patch.object(gp_sheets, "text", wraps=draw.text) as caption:
                page = gp_sheets.programme(track, season.seed, season=season)
                labels = {str(call.args[1]) for call in caption.call_args_list}
                self.assertTrue(all(name.upper() in labels for name in CREWS))
                self.assertTrue(all(d.name.upper() in labels for d in ENTRIES))
                self.assertIn("CHAMPIONSHIP  /  1992", labels)
                self.assertEqual(page.get_at((56, 234))[:3], PAINTS[1][1])
            with self.assertRaises(RuntimeError), identity(1991, CREWS, ENTRIES[::-1], 1):
                self.assertEqual(current().field[0], ENTRIES[-1])
                self.assertEqual(current().year, 1991)
                raise RuntimeError("Leave archive")
            self.assertIs(current(), now)
        self.assertEqual(current().field, FIELD)
        self.assertEqual(current().teams, TEAMS)
        self.assertEqual(current().year, 1967)
        with patch.object(gp_sheets, "text", wraps=draw.text) as caption:
            gp_sheets.programme(track, season.seed)
            labels = {str(call.args[1]) for call in caption.call_args_list}
            self.assertTrue(all(d.name.upper() in labels for d in FIELD))
            self.assertFalse(any(d.name.upper() in labels for d in ENTRIES))

    def test_lacquer_on_both_player_cars_only(self):
        def image(number, ppm):
            surface = pg.Surface((350, 160), pg.SRCALPHA)
            draw_car(surface, (150, 80), ppm, 0, number=number)
            return pg.image.tobytes(surface, "RGBA")

        for ppm in (19, 78):
            for number in (7, 8, 9, 11):
                original = image(number, ppm)
                variants = set()
                for paint in range(len(PAINTS)):
                    with identity(paint=paint):
                        variants.add(image(number, ppm))
                self.assertIn(original, variants)
                self.assertEqual(len(variants), len(PAINTS) if number in (7, 8) else 1)
                self.assertEqual(image(number, ppm), original)

    def test_year_plate_and_pit_sign_cache_keys(self):
        def cup():
            surface = pg.Surface((400, 300), pg.SRCALPHA)
            honours.trophy(surface, (200, 150), 288)
            return pg.image.tobytes(surface, "RGBA")

        def pit():
            surface = pg.Surface((914, 434))
            draw_pit(surface, 7, "in", 0.5, 4.0, 0, 1, 2, 12)
            return pg.image.tobytes(surface.subsurface((304, 4, 300, 32)), "RGB")

        old_cup, old_pit = cup(), pit()
        with identity(1981, CREWS, ENTRIES):
            self.assertNotEqual(cup(), old_cup)
            green = pit()
            self.assertNotEqual(green, old_pit)
        with identity(1981, CREWS, ENTRIES, 3):
            self.assertNotEqual(pit(), green)
        self.assertEqual(cup(), old_cup)
        self.assertEqual(pit(), old_pit)
