"""Headless DF-01 liveries for the six-car GP grid."""

import math
import unittest

import pygame as pg

from downforce.car_art import draw_car


def _portrait(ppm=100, **options):
    surface = pg.Surface((210, 460), pg.SRCALPHA)
    draw_car(surface, (105, 260), ppm, -math.pi / 2, **options)
    return surface


def _pixels(surface):
    return pg.image.tobytes(surface, "RGBA")


class GridArtTests(unittest.TestCase):
    def test_solo_and_duel_preserved(self):
        self.assertTrue(_pixels(_portrait()) == _pixels(_portrait(number=7)))
        self.assertTrue(_pixels(_portrait(rival=True)) == _pixels(_portrait(number=9)))
        self.assertTrue(_pixels(_portrait(number=11, rival=True)) == _pixels(_portrait(number=11)))

    def test_each_driver_has_distinct_helmet_and_number(self):
        cars = [_portrait(number=n) for n in range(7, 13)]
        for name, area in (("roundel", (91, 142, 28, 29)), ("helmet", (97, 249, 16, 16))):
            with self.subTest(area=name):
                self.assertEqual(len({_pixels(car.subsurface(area)) for car in cars}), 6)

    def test_team_colours_and_footprints_at_both_scales(self):
        for ppm in (22, 100):
            bounds = _portrait(ppm).get_bounding_rect()
            for number, channel in enumerate((1, 1, 0, 0, 2, 2), start=7):
                with self.subTest(number=number, ppm=ppm):
                    image = _portrait(ppm, number=number)
                    self.assertEqual(image.get_bounding_rect(), bounds)
                    rgb = image.get_at((105 + round(ppm * 0.16), 260 - round(ppm * 1.36)))[:3]
                    self.assertEqual(rgb.index(max(rgb)), channel)

    def test_unknown_car_requires_explicit_livery(self):
        with self.assertRaises(ValueError):
            _portrait(number=13)
