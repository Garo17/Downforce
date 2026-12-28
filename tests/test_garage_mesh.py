"""Attachment, contact and clearance for the animated pit support crew."""

import unittest

import numpy as np

from downforce import garage_mesh as garage
from downforce import pedestrian_mesh as people
from downforce.scene3d import rotation


def _transformed(mesh, matrix):
    return mesh[:, :3] @ matrix[:3, :3].T + matrix[:3, 3]


class GarageMeshTest(unittest.TestCase):
    def test_cached_rigs_match_the_ordered_pose(self):
        for job in ("tyres", "engineer"):
            for variant in range(8):
                with self.subTest(job=job, variant=variant):
                    rig = garage.rig(variant, 0x216BA7, job)
                    self.assertIs(rig, garage.rig(variant, 0x216BA7, job))
                    for mesh in rig.values():
                        self.assertFalse(mesh.flags.writeable)
                        self.assertEqual(mesh.dtype, np.float32)
                        self.assertEqual(mesh.shape[1], 10)
                        self.assertTrue(np.isfinite(mesh).all())
                    for motion, work in ((0.0, 0.0), (0.0, 1.0), (1.0, 0.0)):
                        pose = garage.pose(variant, job, 0.38, motion, 1.2, work=work)
                        self.assertEqual(list(pose), list(rig))
                        for matrix in pose.values():
                            self.assertEqual(matrix.dtype, np.float32)
                            np.testing.assert_array_equal(matrix[3], (0, 0, 0, 1))
                            axes = matrix[:3, :3]
                            np.testing.assert_allclose(
                                axes.T @ axes, np.eye(3), atol=2e-6
                            )

    def test_mechanic_keeps_clearance_and_both_hands_on_the_bar(self):
        for variant in range(8):
            rig = garage.rig(variant, 0x216BA7, "tyres")
            stride = garage.stride(variant, "tyres")
            self.assertEqual(stride, people.stride(variant, "vendor"))
            idle = garage.pose(variant, "tyres", 0.0, 0.0, 0.0)
            for distance in np.linspace(0.0, stride, 11):
                walk = garage.pose(variant, "tyres", distance, 1.0, 1.0, yaw=0.4)
                for name, mesh in rig.items():
                    points = _transformed(mesh, walk[name])
                    self.assertLessEqual(abs(points[:, 0]).max(), 0.48)
                    self.assertLessEqual(points[:, 1].max(), 1.68)
                    self.assertGreaterEqual(points[:, 2].min(), -1e-7)
                for side in ("left", "right"):
                    name = side + "_hand"
                    np.testing.assert_array_equal(walk[name], idle[name])
                    points = _transformed(rig[name], walk[name])
                    self.assertLess(points[:, 1].min(), garage._BAR_Y)
                    self.assertGreater(points[:, 1].max(), garage._BAR_Y)
                    self.assertLess(points[:, 2].min(), garage._BAR_Z)
                    self.assertGreater(points[:, 2].max(), garage._BAR_Z)
                np.testing.assert_array_equal(walk["trolley"], np.eye(4))

    def test_cart_wheels_turn_with_distance_and_hold_when_parked(self):
        job = "tyres"
        parked = garage.pose(0, job, 0.0, 0.0, 0.0)
        distance = np.pi * garage._WHEEL_R / 2
        rolled = garage.pose(0, job, distance, 1.0, 0.5)
        stopped = garage.pose(0, job, distance, 0.0, 3.0)
        for name in (key for key in parked if key.endswith("_wheel")):
            np.testing.assert_array_equal(rolled[name], stopped[name])
            np.testing.assert_array_equal(rolled[name][:3, 3], parked[name][:3, 3])
            np.testing.assert_allclose(
                rolled[name][:3, :3], rotation(x=-np.pi / 2)[:3, :3], atol=1e-7
            )
            wheel = garage.rig(0, 0x216BA7, job)[name]
            self.assertAlmostEqual(_transformed(wheel, rolled[name])[:, 2].min(), 0.0)

    def test_engineer_writes_with_the_pen_tip_on_the_carried_board(self):
        job = "engineer"
        carry = garage.pose(6, job, 2.0, 0.0, 0.0, yaw=0.2)
        a = garage.pose(6, job, 2.0, 0.0, 0.0, yaw=0.2, work=1.0)
        b = garage.pose(6, job, 2.0, 0.0, 0.36, yaw=0.2, work=1.0)
        self.assertGreater(a["clipboard"][2, 3], carry["clipboard"][2, 3] + 0.1)
        self.assertLess(a["head"][2, 1], -0.5)
        self.assertGreater(np.linalg.norm(a["right_hand"] - b["right_hand"]), 0.02)
        for pose in (carry, a, b):
            board = pose["clipboard"]
            axes, centre = board[:3, :3], board[:3, 3]
            np.testing.assert_allclose(
                pose["left_hand"][:3, 3], centre + axes @ garage._BOARD_HAND, atol=1e-7
            )
            np.testing.assert_array_equal(pose["right_hand"], pose["pen"])
            for side in ("left", "right"):
                np.testing.assert_array_equal(
                    pose[side + "_shoe"], carry[side + "_shoe"]
                )
        for pose in (a, b):
            board, pen = pose["clipboard"], pose["pen"]
            tip = pen[:3, 3] + pen[:3, :3] @ garage._PEN_TIP
            x, y, z = board[:3, :3].T @ (tip - board[:3, 3])
            self.assertAlmostEqual(z, garage._PAPER_Z, places=6)
            self.assertLess(abs(x), 0.119)
            self.assertLess(abs(y), 0.160)

    def test_engineer_uses_the_pedestrian_gait_and_pivot(self):
        variant = 4
        self.assertEqual(
            garage.stride(variant, "engineer"), people.stride(variant, "fan")
        )
        for motion, pivot in ((1.0, None), (0.0, (-1.9, 0.24))):
            engineer = garage.pose(variant, "engineer", 0.7, motion, 0.4, pivot=pivot)
            fan = people.pose(variant, "fan", 0.7, motion, 0.4, pivot=pivot)
            for side in ("left", "right"):
                for part in ("shoe", "shin", "thigh"):
                    name = side + "_" + part
                    np.testing.assert_array_equal(engineer[name], fan[name])


if __name__ == "__main__":
    unittest.main()
