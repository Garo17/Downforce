"""The pit camera must be reproducible directly from the service clock."""

import os
import unittest
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce import graphics, pit_art
from downforce.career import FIRST, LAST
from downforce.damage import repair_time
from downforce.draw import font
from downforce.identity import identity
from downforce.pit_art import draw_pit


class PitCameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((1, 1))

    def frame(self, phase="service", p=0.5, number=7, tyre=1, fuel=4, target=4, other=None, **kwargs):
        surface = pg.Surface((914, 434))
        surface.fill("grey")
        draw_pit(surface, number, phase, p, 3.0, 0, tyre, fuel, target, other, **kwargs)
        return surface

    def crew_image(self, crew, crop=None, **kwargs):
        with patch.object(graphics, "pit_crew", crew):
            frame = self.frame(**kwargs)
        return pg.image.tobytes(frame.subsurface(crop) if crop else frame, "RGB")

    def test_camera_switch_and_pause_are_stateless(self):
        def image(**kw):
            return pg.image.tobytes(self.frame(**kw), "RGB")

        service = image()
        self.assertNotEqual(service, image(other=8))
        for number in range(7, 13):
            for phase in ("in", "queue", "service", "out", "merge"):
                self.frame(phase, 0.8, number, target=21)
        self.assertEqual(service, image())

    def test_refuel_only_keeps_wheels_fitted(self):
        tyre = (553, 139)
        new = self.frame(p=0.5)
        gas = self.frame(tyre=None, target=20)
        self.assertGreater(new.get_at(tyre).r, 125)
        self.assertLess(gas.get_at(tyre).r, 100)
        self.assertLess(self.frame(p=0.93).get_at(tyre).r, 100)

    def test_distinct_crews_for_both_player_cars_in_classic_and_custom_careers(self):
        teams = ("Northgate Cars", "Lion Corse", "Vantage GP")
        for year in (1967, 1986, 1989, 1995):
            with identity(year, teams=teams, paint=2):
                for number in (7, 8):
                    with self.subTest(year=year, number=number):
                        # Crop excludes the marshal so the tyre crew must change.
                        crop = (210, 295, 450, 86)
                        images = {
                            self.crew_image(crew, crop, number=number) for crew in graphics.PIT_CREWS
                        }
                        self.assertEqual(len(images), len(graphics.PIT_CREWS))

    def test_alternate_uniforms_match_team_paint_in_every_season(self):
        teams = ("Northgate Cars", "Lion Corse", "Vantage GP")
        crop = (210, 295, 450, 86)
        for year in range(FIRST, LAST + 1):
            for paint, (_, base, _) in enumerate(pit_art._FACTORY):
                with identity(year, teams=teams, paint=paint):
                    # Keep the car, apron and equipment in the reference frame.
                    with patch.object(pit_art, "_mechanic"):
                        reference = pg.surfarray.array3d(self.frame().subsurface(crop))
                    for crew in ("catgirls", "schoolgirls", "maids"):
                        with self.subTest(year=year, paint=paint, crew=crew):
                            with patch.object(graphics, "pit_crew", crew):
                                pixels = pg.surfarray.array3d(self.frame().subsurface(crop))
                            clothing = np.any(pixels != reference, axis=2)
                            team_colour = np.all(pixels == base, axis=2)
                            self.assertGreater(np.count_nonzero(clothing & team_colour), 100)

    def test_alternate_uniforms_reach_fuel_and_repair_mechanics(self):
        jobs = ("Engine",)
        for scene in (
            {"crop": (345, 70, 90, 120), "tyre": None, "target": 21},
            {
                "crop": (295, 76, 250, 86),
                "p": 0.35,
                "tyre": None,
                "repairs": jobs,
                "repair_seconds": repair_time(jobs),
            },
        ):
            with self.subTest(scene=scene):
                images = {self.crew_image(crew, **scene) for crew in graphics.PIT_CREWS}
                self.assertEqual(len(images), len(graphics.PIT_CREWS))

    def test_invalid_choice_rivals_and_3d_overlay_use_standard(self):
        with patch.dict(os.environ, DOWNFORCE_PIT_CREW="unknown"):
            self.assertEqual(self.crew_image(None), self.crew_image("standard"))
        for view in ({"number": 9}, {"number": 11}, {"rendered": True}):
            with self.subTest(view=view):
                standard = self.crew_image("standard", **view)
                for crew in ("catgirls", "schoolgirls", "maids"):
                    self.assertEqual(standard, self.crew_image(crew, **view))
