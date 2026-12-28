"""The intervention platforms and paths through the catch fence at Adelaide."""

import unittest

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections, wall_distances
from downforce.adelaide_scenery import WIRE, _barriers
from downforce.goldstone import _Grounds, _Mesh, _Site
from downforce.rescue_posts import SETBACK, SITES, build_posts, floor
from downforce.terrain import Terrain
from downforce.track import Track


class RescuePostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)
        cls.wall = wall_distances(cls.track)

    def test_crew_feet_match_the_level_platform_at_every_bay(self):
        mesh = _Mesh()
        grounds = _Grounds(self.track, mesh)

        def site(i, lateral):
            n = self.normal[i]
            return _Site(mesh, self.road[i] + n * lateral, -n if lateral > 0 else n)

        build_posts(grounds, site, lambda i, side: self.wall[int(side > 0)][i])
        self.assertEqual(len(mesh.foundations), len(SITES))
        self.assertEqual(len(grounds.reserved), len(SITES))
        vertices = mesh.vertices(self.terrain)
        self.assertTrue(np.isfinite(vertices).all())
        self.assertEqual(len(vertices), len(mesh.faces) * 3)
        for (i, side), (start, end, x, y) in zip(
            SITES.items(), mesh.foundations, strict=True
        ):
            with self.subTest(station=i):
                n = self.normal[i] * side
                centre = self.road[i] + n * (self.wall[int(side > 0)][i] + SETBACK)
                np.testing.assert_allclose(centre, (x, y))
                platform = vertices[3 * start : 3 * end, :3]
                height = floor(self.terrain, centre, -n)
                # The first quad is the broad horizontal walking surface.
                np.testing.assert_allclose(platform[:6, 2], height, atol=0.0001)
                self.assertGreater(
                    ((platform[:, :2] - centre) @ n).min() + SETBACK, 0.68
                )

    def test_clear_wire_opening_above_intact_concrete_on_both_sides(self):
        for side, distance in zip((-1, 1), self.wall, strict=True):
            mesh = _Mesh()
            _barriers(mesh, self.road, self.normal, side, distance)
            faces = np.asarray(mesh.faces)
            wire = faces[np.asarray(mesh.colours) == WIRE]
            top = faces[(faces[:, :, 2] == 1).all(axis=1)]
            stations = [i for i, direction in SITES.items() if direction == side]
            self.assertEqual(len(stations), 12)
            for i in stations:
                with self.subTest(station=i):
                    n = self.normal[i] * side
                    wall = self.road[i] + n * distance[i]
                    self.assertEqual(i % 4, 2)
                    self.assertLess(
                        np.linalg.norm(top[:, :, :2] - wall, axis=2).min(), 0.01
                    )
                    gap = np.linalg.norm(wire[:, :, :2] - wall - 0.38 * n, axis=2)
                    edge = wire[gap < 0.01]
                    self.assertTrue(len(edge))
                    self.assertGreaterEqual(edge[:, 2].min(), 3.08)
