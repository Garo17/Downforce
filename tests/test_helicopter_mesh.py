"""Physical clearances, glazing and moving parts of the TV helicopter."""

import unittest

import numpy as np

from downforce import helicopter_mesh as mesh


class HelicopterMeshTests(unittest.TestCase):
    def test_colour_and_depth_geometry(self):
        for build in (mesh.fuselage, mesh.main_rotor, mesh.tail_rotor, mesh.camera, mesh.yoke, mesh.glazing):
            with self.subTest(part=build.__name__):
                data = build()
                self.assertIs(data, build())
                self.assertFalse(data.flags.writeable)
                self.assertEqual(data.dtype, np.float32)
                self.assertTrue(np.isfinite(data).all())
                self.assertEqual(data.shape[1], 10)
                np.testing.assert_allclose(np.linalg.norm(data[:, 3:6], axis=1), 1, atol=1e-6)
                triangles = data.reshape(-1, 3, 10)
                a, b, c = triangles[:, :, :3].transpose(1, 0, 2)
                faces = np.cross(b - a, c - a)
                normals = triangles[:, :, 3:6].mean(axis=1)
                self.assertTrue((np.einsum("ij,ij->i", faces, normals) > 0).all())

    def test_canopy_wraps_the_crew_and_has_an_outward_facing_sun_strip(self):
        glass = mesh.glazing()
        self.assertLess(glass[:, 0].min(), -0.9)
        self.assertGreater(glass[:, 0].max(), 0.9)
        self.assertGreater(glass[:, 1].max(), 2.5)
        self.assertTrue((np.einsum("ij,ij->i", glass[:, :2], glass[:, 3:5]) > 0).all())
        # Keep the main pane transparent enough to see the operator.
        self.assertLess(glass[glass[:, 2] < 0.4, 9].max(), 0.4)
        self.assertGreater(glass[glass[:, 2] > 0.55, 9].min(), 0.5)

    def test_rotor_sweeps_clear_the_fin_and_each_other(self):
        main = mesh.main_rotor()[:, :3]
        tail = mesh.tail_rotor()[:, :3]
        radius = np.linalg.norm(main[:, :2], axis=1).max()
        rear = np.linalg.norm(tail[:, 1:], axis=1).max()
        self.assertGreater(radius, 5)
        self.assertGreater(rear, 0.8)
        self.assertLess(radius + rear, abs(mesh.TAIL_HUB[1]))
        x, y, z = mesh.fuselage()[:, :3].T
        above = z > mesh.MAIN_HUB[2] + main[:, 2].min()
        self.assertGreater(np.hypot(x, y)[above & (y < -1)].min(), radius)
        tx, ty, tz = mesh.TAIL_HUB
        r = np.hypot(y - ty, z - tz)
        self.assertLess(x[(r > 0.15) & (r <= rear)].max(), tx + tail[:, 0].min())

    def test_gimbal_has_forward_glass_and_stays_clear_of_the_ground_at_any_tilt(self):
        camera = mesh.camera()[:, :3]
        self.assertGreater(camera[:, 1].max(), 0.30)
        radius = np.linalg.norm(camera, axis=1).max()
        self.assertGreater(mesh.CAMERA_PIVOT[2] - radius, mesh.fuselage()[:, 2].min())


if __name__ == "__main__":
    unittest.main()
