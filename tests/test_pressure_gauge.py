"""The direct gauge's contact geometry and animated dial."""

import unittest

import numpy as np

from downforce import pressure_gauge


class PressureGaugeTest(unittest.TestCase):
    def test_meshes_are_cached_read_only_triangles(self):
        for builder in (pressure_gauge.gauge, pressure_gauge.needle):
            with self.subTest(mesh=builder.__name__):
                mesh = builder()
                self.assertIs(mesh, builder())
                self.assertFalse(mesh.flags.writeable)
                self.assertEqual(mesh.dtype, np.float32)
                self.assertEqual(mesh.shape[1], 10)
                self.assertGreater(len(mesh), 0)
                self.assertEqual(len(mesh) % 3, 0)
                self.assertTrue(np.isfinite(mesh).all())
                np.testing.assert_allclose(
                    np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-6
                )

    def test_chuck_mouth_and_handle_follow_the_tool_axis(self):
        points = pressure_gauge.gauge()[:, :3]
        self.assertEqual(points[:, 2].min(), 0)
        mouth = points[points[:, 2] == 0, :2]
        self.assertGreater(np.linalg.norm(mouth, axis=1).min(), 0.005)
        handle = points[(0.06 < points[:, 2]) & (points[:, 2] < 0.145)]
        centre = (handle.max(axis=0) + handle.min(axis=0)) / 2
        np.testing.assert_allclose(centre, (0, 0, 0.103), atol=1e-7)
        self.assertAlmostEqual(float(np.ptp(points[:, 0])), 0.11, places=6)

    def test_needle_sweeps_clockwise_in_front_of_the_scale(self):
        readings = np.linspace(0, 1, 9)
        poses = np.array([pressure_gauge.needle_pose(value) for value in readings])
        self.assertEqual(poses.dtype, np.float32)
        self.assertEqual(poses.shape, (9, 4, 4))
        np.testing.assert_allclose(poses[:, :3, 3] - poses[0, :3, 3], 0)
        np.testing.assert_allclose(poses[:, 3] - (0, 0, 0, 1), 0)
        normal = np.array((0, -1, 1)) / np.sqrt(2)
        np.testing.assert_allclose(poses[:, :3, 2] - normal, 0, atol=1e-7)
        np.testing.assert_allclose(np.linalg.det(poses[:, :3, :3]), 1, atol=1e-6)

        tip = pressure_gauge.needle()[:, :3].max(axis=0)[0] * poses[:, :3, 0]
        dial_up = np.array((0, 1, 1)) / np.sqrt(2)
        screen_right = np.cross(normal, (0, 0, 1))
        screen_right /= np.linalg.norm(screen_right)
        angles = np.rad2deg(np.unwrap(np.arctan2(tip @ dial_up, tip @ screen_right)))
        np.testing.assert_allclose(angles, -140 - 260 * readings, atol=1e-5)
        np.testing.assert_array_equal(pressure_gauge.needle_pose(-1), poses[0])
        np.testing.assert_array_equal(pressure_gauge.needle_pose(2), poses[-1])

        dial_space = (pressure_gauge.gauge()[:, :3] - poses[0, :3, 3]) @ poses[
            0, :3, :3
        ]
        swept = dial_space[np.linalg.norm(dial_space[:, :2], axis=1) < 0.042]
        self.assertLess(swept[:, 2].max(), pressure_gauge.needle()[:, 2].min())
