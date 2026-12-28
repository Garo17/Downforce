"""The same portraits are drawn thousands of times across a full grandstand."""

import unittest

import numpy as np

from downforce.spectator_heads import HAIR, SKIN, VARIANTS, head


class SpectatorHeadTests(unittest.TestCase):
    def test_lit_triangles_and_vertex_budget(self):
        counts = []
        for variant in range(VARIANTS):
            with self.subTest(variant=variant):
                vertices = head(variant)
                self.assertEqual(vertices.dtype, np.float32)
                self.assertFalse(vertices.flags.writeable)
                self.assertTrue(np.isfinite(vertices).all())
                a, b, c = vertices.reshape(-1, 3, 10).transpose(1, 0, 2)
                winding = np.cross(b[:, :3] - a[:, :3], c[:, :3] - a[:, :3])
                self.assertTrue((np.sum(winding * a[:, 3:6], axis=1) > 0).all())
                np.testing.assert_allclose(
                    np.linalg.norm(vertices[:, 3:6], axis=1), 1, atol=1e-6
                )
                counts.append(len(a))
        self.assertLessEqual(max(counts), 200)
        self.assertLessEqual(np.mean(counts), 140)

    def test_chin_origin_and_palette(self):
        for variant in range(VARIANTS):
            with self.subTest(variant=variant):
                vertices = head(variant)
                rgb = np.rint(vertices[:, 6:9] * 255).astype(int) @ [65536, 256, 1]
                self.assertIn(HAIR, rgb)
                face = vertices[rgb == SKIN, :3]
                self.assertAlmostEqual(face[:, 2].min(), 0)
                self.assertGreater(face[:, 1].max(), 0.11)
                self.assertAlmostEqual(np.ptp(face[:, 0]), 0.19, delta=0.015)
                self.assertAlmostEqual(vertices[:, 2].max(), 0.23, delta=0.015)
