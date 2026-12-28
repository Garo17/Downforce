"""Headless player/rival rendering checks for the DF-01."""

import unittest

import pygame as pg

from downforce.car_art import draw_car


def _paint(ppm, **options):
    image = pg.Surface((640, 340), pg.SRCALPHA)
    draw_car(image, (280, 170), ppm, 0, **options)
    return image


class LiveryTests(unittest.TestCase):
    def test_rival_changes_paint_but_preserves_footprint_and_player_cache(self):
        for ppm in (23, 130):
            with self.subTest(ppm=ppm):
                player = _paint(ppm)
                rival = _paint(ppm, rival=True)
                sample = 280 + round(1.35 * ppm), 170 + round(0.12 * ppm)
                red, green, *_ = player.get_at(sample)
                self.assertGreater(green, red)
                red, green, *_ = rival.get_at(sample)
                self.assertGreater(red, green)
                self.assertEqual(player.get_bounding_rect(), rival.get_bounding_rect())
                self.assertTrue(
                    pg.image.tobytes(player, "RGBA")
                    == pg.image.tobytes(_paint(ppm, rival=False), "RGBA")
                )

    def test_number_and_helmet_are_distinct(self):
        player = _paint(130)
        rival = _paint(130, rival=True)
        for name, area in (("helmet", (275, 160, 16, 20)), ("number", (396, 156, 36, 28))):
            with self.subTest(name=name):
                self.assertTrue(
                    pg.image.tobytes(player.subsurface(area), "RGB")
                    != pg.image.tobytes(rival.subsurface(area), "RGB")
                )
