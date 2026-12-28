"""Trackside probe positions, texture orientation and the live car pass."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from downforce.environment import FACE, Environment, stations
from downforce.terrain import Terrain


def circuit():
    return SimpleNamespace(
        width=40, height=40, route=[(10, 10), (20, 10), (20, 20), (10, 20)],
        length=40, decks=(), layers={},
    )


class EnvironmentTests(unittest.TestCase):
    def test_crossover_uses_route_elevation(self):
        track = circuit()
        track.decks = (object(),)
        track.route_elevations = [1, 3, 5, 7]
        terrain = SimpleNamespace(road_sample=lambda x, y, h: h + .5)
        np.testing.assert_array_equal(stations(track, terrain)[:, 2], [1.5, 3.5, 5.5, 7.5])

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_station_faces_and_car_blends(self):
        from downforce.car_mesh import _Mesh
        from downforce.grid_cache import GridCache
        from downforce.renderer3d import _GPU

        gpu = _GPU(None, bytearray(4))
        self.addCleanup(gpu.close)
        gpu.track = circuit()
        gpu.grid_cache = GridCache(Path(self.enterContext(tempfile.TemporaryDirectory())), "test")
        gpu.terrain = Terrain(gpu.track)
        gpu.noise = gpu._keep(gpu.ctx.texture((1, 1), 1, bytes(1)))
        gpu.main["surrounds"].value = 9
        walls = _Mesh()
        # Station zero has a red east wall, a blue south wall and a gold roof.
        walls.box((14, 10, 1), (.2, 4, 2), 0xFF0000, .1)
        walls.box((10, 14, 1), (4, .2, 2), 0x0000FF, .1)
        walls.box((10, 10, 4), (4, 4, .2), 0xFFBB00, .1)
        gpu.furniture = gpu._mesh(walls.finish())
        env = Environment(gpu)
        self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
        pixels = np.frombuffer(env.texture.read(), "u1").reshape(FACE, -1, 4)
        east, west, south, north, up = pixels[FACE // 2, FACE // 2:5 * FACE:FACE]
        self.assertTrue(east[0] > 100 and east[2] == 0)
        self.assertTrue(south[2] > 100 and south[0] == 0)
        self.assertTrue(up[0] > up[1] > 50 and up[2] == 0)
        self.assertEqual((west[3], north[3]), (0, 0))
        # A car on the other side sees the same wall to its west.
        self.assertGreater(pixels[FACE // 2, 6 * FACE + FACE // 2, 0], 100)
        poses = [SimpleNamespace(x=x, y=y, z=0, number=n)
                 for n, x, y in ((7, 12, 10), (9, 10, 11), (8, 90, 80))]
        pairs = env.pairs(poses)
        np.testing.assert_allclose(pairs[7][:2, 3], [0, 1])
        np.testing.assert_allclose(pairs[7][2, :2], [.2, 1])
        np.testing.assert_allclose(pairs[9][:2, 3], [3, 0])
        np.testing.assert_allclose(pairs[9][2, :2], [.9, 1])
        self.assertEqual(pairs[8][2, 1], 0)
        gpu.main["probes"].write(pairs[7])
        # A hit must not submit static geometry a second time.
        gpu.furniture = None
        self.assertEqual(Environment(gpu).texture.read(), env.texture.read())
        self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
