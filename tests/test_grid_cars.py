"""Geometry, visibility and upload reuse for the stationary Adelaide field."""

import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce.grid_cars import _distant_wheel, parked_parts
from downforce.scene3d import tyre_half_width
from downforce.wheel_1989_mesh import rim_for


class ParkedGridTests(unittest.TestCase):
    def test_hubs_and_tread_have_the_original_contact_radius(self):
        for front, r in ((True, 0.306), (False, 0.344)):
            tyre = _distant_wheel(front, rim_for(13))
            self.assertLess(len(tyre) // 3, 400)
            self.assertTrue(np.isfinite(tyre).all())
            np.testing.assert_allclose(
                np.linalg.norm(tyre[:, 3:6], axis=1), 1, atol=1e-6
            )
            self.assertAlmostEqual(tyre[:, 2].min(), -r)
            self.assertAlmostEqual(tyre[:, 2].max(), r)
            self.assertAlmostEqual(
                tyre[:, 1].max(), tyre_half_width(front, True), delta=0.01
            )

    def test_reuse_until_pose_or_paint_changes(self):
        view = SimpleNamespace(matrix=np.eye(4), origin=(0, 0))
        gpu = SimpleNamespace(bodies={}, _mesh=Mock(return_value="distant tyre"))
        poses = tuple(
            SimpleNamespace(
                number=i, x=x, y=0, z=0, wet=False, puncture=None, brakes=False
            )
            for i, x in enumerate((0, 16, -22, -72, 72), 7)
        )

        def build(_gpu, pose, _paint):
            return [((pose.number, part), np.eye(4)) for part in range(6)]

        def meshes():
            return [mesh for mesh, _ in parked_parts(gpu, view, deepcopy(poses), 0)]

        with patch("downforce.damage3d.parts", side_effect=build) as prepare:
            # The first camera sees just 07. Two other cars remain in the
            # shadow map, including one with simpler tyres.
            original = meshes()
            self.assertEqual(original[:12], [(n, i) for n in (7, 8) for i in range(6)])
            self.assertEqual(original[12:], [(9, 0), *(["distant tyre"] * 4), (9, 5)])
            # Cut to a distant car with the same field. Bindings are reused
            # even though the worker gets new pose objects every frame.
            view.matrix[0, 3] = 72
            cut = meshes()
            self.assertIn((10, 0), cut)
            self.assertNotIn((11, 0), cut)
            self.assertEqual(prepare.call_count, len(poses))
            poses[3].wet = True
            self.assertIn((10, 1), meshes())
            self.assertEqual(prepare.call_count, 2 * len(poses))
            parked_parts(gpu, view, poses, 1)
            self.assertEqual(prepare.call_count, 3 * len(poses))
