"""The entry number determines which fitted hardware travels with each car."""

import math
import os
import unittest
from unittest.mock import patch

import pygame as pg

from downforce.aerodynamics import Wing
from downforce.car_art import draw_car
from downforce.draw import font
from downforce.identity import current, identity
from downforce.pit_art import draw_pit


def model(wing=None, *, number=7, ppm=92, angle=0, **pose):
    surface = pg.Surface((510, 510), pg.SRCALPHA)
    draw_car(surface, (255, 255), ppm, angle, number=number, wing=wing, **pose)
    return surface


def pixels(surface):
    return pg.image.tobytes(surface, "RGBA")


class WingArtTests(unittest.TestCase):
    def test_identical_bare_body_when_wings_removed(self):
        for ppm in (18, 92):
            bare = pixels(model(ppm=ppm))
            for stage in (1, 2, 3):
                self.assertEqual(pixels(model(Wing(stage), ppm=ppm)), bare)

    def test_front_and_rear_can_be_fitted_separately(self):
        # Nose, gearbox and cockpit in car coordinates. Compare all four
        # combinations to catch a missing axle and any crossed cache keys.
        poses = [model(Wing(2, f, r)) for f, r in ((0, 0), (0, 2), (2, 0), (2, 2))]

        def samples(rect):
            return [pixels(p.subsurface(rect)) for p in poses]

        bare, rear, front, both = samples((424, 160, 65, 190))
        self.assertEqual(bare, rear)
        self.assertNotEqual(bare, front)
        self.assertEqual(front, both)
        bare, rear, front, both = samples((65, 135, 85, 253))
        self.assertEqual(bare, front)
        self.assertNotEqual(bare, rear)
        self.assertEqual(rear, both)
        self.assertEqual(len(set(samples((229, 218, 72, 74)))), 1)

    def test_angle_and_mount_changes_follow_the_chassis(self):
        for ppm in (23, 92):
            for w in (Wing(1, 0, 2), Wing(2, 2, 2), Wing(3, 2, 2)):
                image = model(w, ppm=ppm)
                bounds = image.get_bounding_rect(min_alpha=200)
                vertical = model(w, ppm=ppm, angle=-math.pi / 2).get_bounding_rect(min_alpha=200)
                self.assertAlmostEqual(bounds.width, vertical.height, delta=2)
                self.assertAlmostEqual(bounds.height, vertical.width, delta=2)
                self.assertNotEqual(pixels(image), pixels(model(w, ppm=ppm, pitch=0.05, roll=0.04)))
            # Same angle but different hardware on each generation.
            self.assertEqual(len({pixels(model(Wing(s, 0, 2), ppm=ppm)) for s in (1, 2, 3)}), 3)
            self.assertEqual(
                len({pixels(model(Wing(2, f, r), ppm=ppm)) for f in (1, 2, 3) for r in (1, 2, 3)}), 9
            )

    def test_damaged_foils_bend_then_disappear_independently(self):
        wing = Wing(3, 2, 2)
        fitted = pixels(model(wing))
        for index, partial, removed in ((0, (0.8, 0), Wing(3, 0, 2)), (1, (0, 0.8), Wing(3, 2, 0))):
            bent = pixels(model(wing, wing_damage=partial))
            absent = pixels(model(wing, wing_damage=(1, 0) if index == 0 else (0, 1)))
            self.assertTrue(bent != fitted and bent != absent)
            self.assertTrue(absent == pixels(model(removed)))

    def test_nested_programmes_and_preview_overrides_never_leak(self):
        original = current()
        bare = [pixels(model(number=n)) for n in range(7, 13)]
        grid = [Wing(), Wing(1, 0, 1), Wing(2, 3, 1), Wing(2, 2, 2), Wing(3, 1, 3), Wing(3, 3, 0)]
        with identity(1969, wings=grid):
            for i, w in enumerate(grid):
                self.assertEqual(pixels(model(number=i + 7)), pixels(model(w, number=i + 7)))
                self.assertEqual(pixels(model(Wing(), number=i + 7)), bare[i])
            with identity(1967):
                self.assertEqual([pixels(model(number=n)) for n in range(7, 13)], bare)
            self.assertEqual(current().wings, tuple(grid))
            with self.assertRaises(ValueError), identity(wings=grid[:-1]):
                pass
        self.assertIs(current(), original)
        self.assertEqual([pixels(model(number=n)) for n in range(7, 13)], bare)

    def test_pit_camera_uses_each_car_setup(self):
        with patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}):
            pg.init()
            self.addCleanup(pg.quit)
            self.addCleanup(font.cache_clear)
            pg.display.set_mode((914, 434))

            def pit(number):
                s = pg.Surface((914, 434))
                draw_pit(s, number, "service", 0.5, 4, 0, 1, 2, 12)
                return pixels(s)

            base = pit(7), pit(8)
            with identity(1968, wings=(Wing(2, 2, 2),) + (Wing(),) * 5):
                self.assertNotEqual(pit(7), base[0])
                self.assertEqual(pit(8), base[1])
            self.assertEqual(pit(7), base[0])
