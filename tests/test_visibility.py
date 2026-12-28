"""Clip the main view without losing wind-blown panels or mirrored draws."""

import unittest
from unittest.mock import Mock

import numpy as np

from downforce.visibility import render_visible, static_vao, tiled_indices


class VisibilityTests(unittest.TestCase):
    def test_grid_tiles_preserve_holes_corner_order_and_masts(self):
        n = 101
        starts = np.arange(n * 5, dtype="u4").reshape(5, n)[:-1, :-1].ravel()
        quads = starts[7:, None] + np.array([0, 1, n, n, 1, n + 1], "u4")
        mast = np.array([[505, 506, 507, 507, 506, 508]], "u4")
        old = np.vstack([quads, mast])
        new = tiled_indices(old.ravel()).reshape(-1, 6)
        self.assertFalse(np.array_equal(new, old))
        np.testing.assert_array_equal(new[new[:, 0].argsort()], old)
        np.testing.assert_array_equal(new[-1], mast[0])

    def test_nonindexed_wind_padding_and_tail(self):
        # The first batch can sway into view. The last triangle crosses the
        # viewport even though none of its individual vertices are inside.
        v = np.zeros((6144 + 3, 10), "f4")
        v[:, 0] = -40
        v[:3, 0] = 1.25
        v[-3:, :2] = ((-3, -2), (3, -2), (0, 4))
        vao = Mock()
        static = static_vao(vao, v)
        render_visible(static, np.eye(4))
        early, late = [c.kwargs for c in vao.render.call_args_list]
        self.assertEqual(early["first"], 0)
        self.assertLessEqual(3, early["vertices"])
        self.assertGreater(late["first"], len(v) // 2)
        self.assertEqual(late["first"] + late["vertices"], len(v))
        self.assertLessEqual(late["first"], len(v) - 3)
        vao.render.reset_mock()
        static.render()
        vao.render.assert_called_once_with()

    def test_terrain_indices_and_hill_depth(self):
        v = np.zeros((8, 6), "f4")
        v[:4, 0] = 55
        v[4:, 2] = 40
        quad = np.array([0, 1, 2, 2, 1, 3], "u4")
        indices = np.tile(quad, 2048)
        indices[5760:8064] += 4
        vao = Mock()
        floor = static_vao(vao, v, indices)
        render_visible(floor, np.eye(4))
        vao.render.assert_not_called()
        hills = static_vao(vao, v, indices, hills=True)
        ((first, count),) = hills.ranges(np.eye(4))
        self.assertGreater(first, 0)
        self.assertLessEqual(first, 5760)
        self.assertGreaterEqual(first + count, 8064)
        self.assertLess(first + count, len(indices))

    def test_pennant_can_bend_into_view_from_outside_a_static_batch(self):
        v = np.zeros((6144, 10), "f4")
        v[:, 0] = 55
        v[:3, 0] = v[288:291, 0] = 7
        v[:3, 5] = -0.8
        v[:3, 9] = 4 / 1024
        batch = static_vao(Mock(), v)
        self.assertEqual(batch.ranges(np.eye(4)), [[0, 288]])

    def test_perspective_keeps_infinite_far_and_rejects_behind(self):
        v = np.zeros((12000, 10), "f4")
        v[:, 2] = 10
        v[3000:5100, 2] = -10000
        v[8100:9600, 2] = -5
        p = np.eye(4)
        p[3] = (0, 0, -1, 0)
        p[2] = (0, 0, -1, -0.5)
        batch = static_vao(Mock(), v)
        included = np.zeros(len(v), bool)
        for first, count in batch.ranges(p):
            self.assertEqual((first % 3, count % 3), (0, 0))
            self.assertFalse(included[first : first + count].any())
            included[first : first + count] = True
        self.assertTrue(included[v[:, 2] < 0].all())
        self.assertLess(included.sum(), len(v) / 2)

    def test_small_mesh_falls_back_to_regular_draw(self):
        vao = Mock()
        render_visible(static_vao(vao, np.zeros((6, 10))), np.eye(4))
        vao.render.assert_called_once_with()
