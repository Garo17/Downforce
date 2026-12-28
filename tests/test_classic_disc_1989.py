"""Per-wheel disc heat in Classic race views."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.adelaide_gp import AdelaideGP
from downforce.brakes import Brakes
from downforce.car_art import _render, classic_disc_glow, draw_car
from downforce.draw import font
from downforce.engine_specs import DF89
from downforce.vehicle import Car


class ClassicDiscTests(unittest.TestCase):
    def test_brake_source_and_era(self):
        car = Car1989(0, 0, 0)
        car.disc_heat.temperature[0] = 1000
        self.assertEqual(classic_disc_glow(car), (1, 0, 0, 0))
        car.brakes = Brakes()
        car.brakes.temperature[1] = 1000
        self.assertEqual(classic_disc_glow(car), (0, 1, 0, 0))

        older = Car(0, 0, 0)
        older.brakes = car.brakes
        self.assertIsNone(classic_disc_glow(older))
        older.fit_engine(DF89)
        self.assertEqual(classic_disc_glow(older), (0, 1, 0, 0))

    def test_each_disc_is_local_and_keeps_the_cached_sprite_cold(self):
        _render.cache_clear()
        self.addCleanup(_render.cache_clear)
        car = Car1989(0, 0, 0.7)
        center = pg.Vector2(100, 100)
        ppm = 24

        def frame():
            dst = pg.Surface((200, 200))
            draw_car(dst, center, ppm, car.heading, 0.31, brake_glow=classic_disc_glow(car))
            return pg.surfarray.array3d(dst)

        baseline = frame()
        for index in range(4):
            with self.subTest(wheel=index):
                car.disc_heat.temperature[index] = 1000
                hot = frame()
                car.disc_heat.temperature[index] = 20
                changed = np.argwhere(np.any(hot != baseline, axis=2))
                self.assertGreaterEqual(len(changed), 4)
                points = [
                    (pg.Vector2(x, y) - center).rotate_rad(-car.heading) / ppm for x, y in changed
                ]
                wheel_x = 1.42 if index < 2 else -1.03
                wheel_y = -0.72 if index % 2 == 0 else 0.72
                self.assertTrue(all(abs(p.x - wheel_x) < 0.23 and abs(p.y - wheel_y) < 0.26 for p in points))
        np.testing.assert_array_equal(frame(), baseline)
        self.assertEqual(_render.cache_info().misses, 1)

    def test_software_grid_draws_hot_disc_at_the_rotated_inboard_edge(self):
        pg.font.init()
        self.addCleanup(pg.font.quit)
        self.addCleanup(font.cache_clear)
        center = pg.Vector2(81, 81)
        car = Car1989(0, 0, -0.7)
        cam = SimpleNamespace(overview=False, ppm=19, angle=0.4, draw=Mock(), screen=lambda _: center)
        grid = SimpleNamespace(cam=cam, hazards=(), elapsed=0, car=car, field=lambda: [(0, car)])

        def frame():
            dst = pg.Surface((162, 162))
            AdelaideGP._software(grid, dst, 0)
            return pg.surfarray.array3d(dst)

        baseline = frame()
        car.disc_heat.temperature[3] = 1000
        hot = frame()
        car.disc_heat.temperature[3] = 20
        changed = np.argwhere(np.any(hot != baseline, axis=2))
        self.assertGreaterEqual(len(changed), 3)
        expected = center + pg.Vector2(-1.025, 0.515).rotate_rad(car.heading + cam.angle) * cam.ppm
        self.assertLess(pg.Vector2(*changed.mean(axis=0)).distance_to(expected), 1.5)
        np.testing.assert_array_equal(frame(), baseline)
