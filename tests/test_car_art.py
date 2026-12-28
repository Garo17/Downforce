"""DF-01 projection checks. They use software surfaces without a window."""

import math
import unittest

import pygame as pg

from downforce.car_art import draw_car


def _pose(ppm=62, angle=0, **pose):
    surface = pg.Surface((400, 400), pg.SRCALPHA)
    draw_car(surface, (200, 200), ppm, angle, **pose)
    return surface


class CarArtTests(unittest.TestCase):
    def test_orthographic_footprint_and_centre_of_mass(self):
        # Ignore the soft shadow on the ground.
        for ppm in (22, 62):
            with self.subTest(ppm=ppm):
                bounds = _pose(ppm).get_bounding_rect(min_alpha=200)
                self.assertAlmostEqual(bounds.right, 200 + 2.4 * ppm, delta=2)
                self.assertAlmostEqual(bounds.left, 200 - 1.7 * ppm, delta=2)
                self.assertAlmostEqual(bounds.height, 1.76 * ppm, delta=3)
                up = _pose(ppm, -math.pi / 2).get_bounding_rect(min_alpha=200)
                self.assertAlmostEqual(up.top, 200 - 2.4 * ppm, delta=2)
                self.assertAlmostEqual(up.height, bounds.width, delta=2)

    def test_pose_moves_body_steering_and_treads(self):
        def pixels(**pose):
            return pg.image.tobytes(_pose(**pose), "RGBA")

        neutral = pixels()
        for change in ({"steering": 0.4}, {"roll": 0.04}, {"pitch": 0.04}, {"wheel_phase": 0.16}):
            with self.subTest(change=change):
                self.assertTrue(neutral != pixels(**change))
        self.assertTrue(neutral == pixels())

    def test_clipped_at_edge_of_viewport(self):
        screen = pg.Surface((80, 80))
        dirty = draw_car(screen, (3, 3), 19, 0.5, 0.25)
        self.assertTrue(screen.get_rect().contains(dirty))
        self.assertNotEqual(screen.get_at((3, 3))[:3], (0, 0, 0))
