"""The custom set must leave the imported racing surface unobstructed."""

import unittest
from copy import copy
from pathlib import Path

import numpy as np

from downforce.goldstone import _cell, scenery_mesh
from downforce.raceway_map import GP, ITEM_ROWS, SIGN, SOLO, layout
from downforce.raceway_props import RacewayProps, _billboard, _visibility
from downforce.raceway_scenery import PLANTS
from downforce.scenery import landscape
from downforce.terrain import Terrain
from downforce.track import BARRIER, PX_PER_M, ROAD, Track

FILE = Path(__file__).resolve().parents[1] / "circuits" / "Mario_Raceway.png"


@unittest.skipUnless(FILE.is_file(), "Optional Mario Raceway circuit")
class RacewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(FILE)
        cls.terrain = Terrain(cls.track)
        cls.mesh = scenery_mesh(cls.track, cls.terrain)

    def test_layout_follows_collision_plan(self):
        t = copy(self.track)
        t.path = Path("renamed.png")
        self.assertIs(layout(t), GP)
        t.path = FILE
        t.cells = t.cells.copy()
        t.cells[0, 0] = ROAD
        self.assertIsNone(layout(t))

    def test_tunnel_has_a_roof_but_no_obstacle_on_the_road(self):
        xyz = self.mesh[:, :3]
        self.assertTrue(np.isfinite(self.mesh).all())
        self.assertLess(len(xyz) // 3, 250000)
        np.testing.assert_allclose(np.linalg.norm(self.mesh[:, 3:6], axis=1), 1, atol=1e-5)
        points = xyz.reshape(-1, 3, 3)
        samples = np.vstack(
            (xyz, points.mean(axis=1), ((points + np.roll(points, 1, axis=1)) / 2).reshape(-1, 3))
        )
        road = samples[_cell(self.track, samples[:, :2]) == ROAD]
        x, y, z = road.T
        self.assertGreater((z - self.terrain.sample(x, y)).min(), 4)
        for u in (683, 849, 1014):
            centre = GP.world(u, 1454)
            self.assertEqual(self.track.surface_at(*centre), ROAD)
            self.assertTrue((np.linalg.norm(road[:, :2] - centre, axis=1) < 3).any())
        self.assertEqual(self.track.surface_at(*GP.world(2002, 672)), BARRIER)

    def test_software_map_shows_sand_and_an_open_bore(self):
        world, ppm = landscape(self.track)

        def rgb(x, y):
            return world.get_at(tuple(round(u * ppm) for u in GP.world(x, y)))[:3]

        r, g, b = rgb(1519, 1969)
        self.assertGreater(r, g)
        self.assertGreater(g, b)
        self.assertLess(max(rgb(851, 1454)) - min(rgb(851, 1454)), 20)
        r, g, b = rgb(837, 1395)
        self.assertGreater(g, r + 50)
        self.assertAlmostEqual(self.track.length, 1134, delta=1)

    def test_verges_and_item_rows(self):
        self.assertEqual(len(set(PLANTS)), 8)
        for point in PLANTS:
            self.assertNotEqual(self.track.surface_at(*GP.world(*point)), ROAD)
        self.assertEqual(list(map(len, ITEM_ROWS)), [5, 5, 5])
        for row in ITEM_ROWS:
            for point in row:
                self.assertEqual(self.track.surface_at(*GP.world(*point)), ROAD)
        # Check the per-box fade with cars on two different parts of the lap.
        centres = np.array([GP.world(*row[0]) for row in ITEM_ROWS])
        np.testing.assert_equal(_visibility(centres, centres[[0, 2]]), [0, 1, 0])
        np.testing.assert_equal(_visibility(centres, centres[:0]), [1, 1, 1])
        for d in (5, 7, 9):
            self.assertTrue(0 < _visibility(centres, centres[:1] + [d, 0])[0] < 1)

    def test_sign_clearance_and_replay_timing(self):
        props = RacewayProps.__new__(RacewayProps)
        unit = GP.scale / PX_PER_M
        x, y = GP.world(*SIGN)
        props.pivot = (x, y, self.terrain.sample(x, y) + 65 * unit)
        verts = _billboard(unit)[:, :3]
        np.testing.assert_allclose(props.rotation(0), props.rotation(6), atol=1e-6)
        self.assertFalse(np.allclose(props.rotation(0), props.rotation(1)))
        for t in np.arange(0, 6, 0.25):
            m = props.rotation(t)
            world = verts @ m[:3, :3].T + m[:3, 3]
            road = world[_cell(self.track, world[:, :2]) == ROAD]
            self.assertTrue(np.all(road[:, 2] - self.terrain.sample(*road[:, :2].T) > 4))

    def test_scaled_layout(self):
        path = FILE.parents[1] / "output" / "Mario Raceway" / "Solo" / "Mario_Raceway_567m.png"
        if not path.is_file():
            self.skipTest("Optional solo course")
        t = Track(path)
        self.assertIs(layout(t), SOLO)
        self.assertEqual(t.surface_at(*SOLO.world(849, 1454)), ROAD)
        self.assertEqual(t.surface_at(*SOLO.world(849, 1392)), BARRIER)
        for row in ITEM_ROWS:
            for point in row:
                self.assertEqual(t.surface_at(*SOLO.world(*point)), ROAD)
        self.assertEqual(scenery_mesh(t).shape, self.mesh.shape)
