"""The old horse course and the GP road overlap only outside the running rails."""

import random
import unittest

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_ground import add_grass, paint_ground
from downforce.adelaide_park import (
    _FRONT,
    STANDS,
    _course,
    _precinct,
    paint_park,
    victoria_park,
)
from downforce.goldstone import _cell, _Grounds, _Mesh
from downforce.scenery import TURF
from downforce.track import BARRIER, ROAD, Track


class VictoriaParkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_heritage_members_and_derby_have_level_seating_and_clear_aisles(self):
        mesh = _Mesh(grandstands=[], spectators=[])
        _precinct(_Grounds(self.track, mesh), random.Random(1882))
        self.assertEqual(tuple(mesh.grandstands), STANDS)
        self.assertEqual(len(set(STANDS)), 3)
        vertices = mesh.vertices()
        self.assertEqual(len(vertices), len(mesh.faces) * 3)
        self.assertTrue(np.isfinite(vertices).all())
        seats = np.asarray(mesh.seats)
        foundations = {(x, y): (a, b) for a, b, x, y in mesh.foundations}
        for centre, front, aisles in zip(
            STANDS, (_FRONT, _FRONT, (-1, 0)), ((9, 27), (13.45,), (13.45,)), strict=True
        ):
            first, last = foundations[centre]
            fans = seats[(seats[:, 0] >= first) & (seats[:, 0] < last)]
            self.assertGreater(len(fans), 100)
            self.assertGreaterEqual(len(np.unique(fans[:, 3])), 4)
            x = (fans[:, 1:3] - centre) @ (front[1], -front[0])
            for aisle in aisles:
                self.assertGreater(np.min(np.abs(np.abs(x) - aisle)), 0.65)
        # The bend now straightens to the west of the Derby staircases.
        first, last = foundations[STANDS[-1]]
        steps = vertices[3 * first : 3 * last, 0].min()
        outer = [_course(x, 0)[0] for x in range(50, 225)]
        self.assertGreater(steps - max(outer), 4)

    def test_horse_track_and_park_trees_clear_the_course(self):
        road, normal, _ = cross_sections(self.track)
        mesh = _Mesh()
        trees = victoria_park(_Grounds(self.track, mesh), road, normal)
        self.assertTrue(trees)
        add_grass(_Grounds(self.track, mesh), trees)
        triangles = mesh.vertices()[:, :3].reshape(-1, 3, 3)
        for points in (triangles.reshape(-1, 3), triangles.mean(axis=1)):
            cells = _cell(self.track, points[:, :2])
            self.assertFalse(np.isin(cells, [ROAD, BARRIER]).any())
        # The stand sits beyond the map border, facing southwest towards
        # the kinks. The finial projects forward from the roof ridge.
        xyz = triangles.reshape(-1, 3)
        finial = np.hypot(xyz[:, 0] - 1132.5, xyz[:, 1] - 821.3) < 1
        self.assertGreater(xyz[finial, 2].max(), 15)

    def test_ground_detail_follows_the_planted_trees_and_spares_paving(self):
        image = pg.Surface((128, 128))
        image.fill((132, 141, 76))
        image.fill((135, 125, 132), (65, 0, 16, 128))
        before = pg.surfarray.array3d(image)
        other = image.copy()
        for surface in image, other:
            paint_ground(surface, 4, self.track, [(16, 16, 6), (0, 0, 5)])
            self.assertFalse(surface.get_locked())
        after = pg.surfarray.array3d(image)
        np.testing.assert_array_equal(after, pg.surfarray.array3d(other))
        self.assertLess(after[64, 64, 1], before[64, 64, 1] // 2)
        self.assertLess(after[0, 0, 1], before[0, 0, 1] // 2)
        np.testing.assert_array_equal(after[65:81], before[65:81])

    def test_lawn_and_mown_stripes_preserve_the_tarmac(self):
        image = pg.Surface(self.track.cells.shape[::-1])
        image.fill(TURF)
        road = self.track.cells.T == ROAD
        pixels = pg.surfarray.pixels3d(image)
        pixels[road] = (99, 98, 91)
        del pixels
        paint_park(image, 2)
        self.assertFalse(image.get_locked())
        pixels = pg.surfarray.array3d(image)
        self.assertTrue((pixels[road] == [99, 98, 91]).all())
        self.assertGreater(pixels[1500, 1800, 0], TURF[0])
        self.assertLess(pixels[2180, 1714, 0], 120)
