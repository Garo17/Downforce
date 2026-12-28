"""Height-map reconstruction, shadow alignment and circuit identity."""

import unittest
from types import SimpleNamespace

import numpy as np

from downforce.renderer3d import _road_mask, _sun
from downforce.terrain import Terrain, profile


class TerrainTests(unittest.TestCase):
    def setUp(self):
        y, x = np.mgrid[:61, :99]
        self.layer = (64 + (x + 0.5) * 0.035 + (y + 0.5) * 0.055).astype("f4")
        self.track = SimpleNamespace(width=49.5, height=30.5, layers={"height": self.layer})

    def test_slope_and_mesh_share_height_and_interpolated_normals(self):
        ground = Terrain(self.track)
        v, indices = ground.mesh()
        x, y, z = v[:, :3].T
        self.assertTrue(np.isfinite(v).all())
        np.testing.assert_allclose(ground.sample(x, y), z, atol=0.00003)
        np.testing.assert_allclose(np.linalg.norm(v[:, 3:6], axis=1), 1, atol=0.00001)
        np.testing.assert_allclose(ground.sample(20, 18), 64 + 20 * 0.07 + 18 * 0.11, atol=0.00003)
        pts = v[indices.reshape(-1, 3)][:, :, :3]
        centres = pts.mean(axis=1)
        np.testing.assert_allclose(ground.sample(*centres[:, :2].T), centres[:, 2], atol=0.00003)
        for cx, cy, cz in centres[::71]:
            self.assertAlmostEqual(ground.sample(cx, cy), cz, places=4)

    def test_high_plateau_has_same_contact_height_as_its_shadow(self):
        self.layer.fill(91.25)
        ground = Terrain(self.track)
        v, _ = ground.mesh()
        self.assertTrue((v[:, 2] == 91.25).all())
        np.testing.assert_allclose(
            _sun(24, 16, 48, 32, 91.25) @ [24, 16, 91.25, 1], [0, 0, 0, 1], atol=2e-6
        )
        self.assertEqual(ground.sample(20, 18), 91.25)

    def test_ordinary_painting_keeps_flat_fast_path(self):
        self.track.layers.clear()
        ground = Terrain(self.track)
        self.assertTrue(ground.flat)
        self.assertEqual(len(ground.mesh()[1]), 6)
        self.assertEqual(ground.sample(20, 18), 0)
        self.assertIsNone(profile(self.track))

    def test_track_edges_do_not_wrap(self):
        self.track.cells = np.zeros_like(self.layer, dtype="u1")
        self.track.cells[:, :7] = 1
        mask = _road_mask(self.track)
        self.assertTrue((mask[:, 0] == 255).all())
        self.assertTrue((mask[:, -1] == 0).all())

    def test_profile_reflects_reverse_and_matches_finish(self):
        self.track.route = [(i, 10) for i in range(10, 40)]
        levels = profile(self.track, 31)
        self.assertEqual(levels[-1], levels[0])
        self.track.route[1:] = self.track.route[:0:-1]
        np.testing.assert_array_equal(profile(self.track, 31), levels[::-1])
