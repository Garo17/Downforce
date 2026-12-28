import unittest

import numpy as np

from downforce import pedestrian_mesh as people
from downforce.scene3d import rotation


def _sole(mesh, transform):
    return (mesh[:, :3] @ transform[2, :3]).min() + transform[2, 3]


class PedestrianMeshTests(unittest.TestCase):
    def test_packed_rigs_match_their_pose(self):
        for variant in range(8):
            for role in ("fan", "vendor", "customer"):
                with self.subTest(variant=variant, role=role):
                    rig = people.rig(variant, role)
                    self.assertIs(rig, people.rig(variant, role))
                    for vertices in rig.values():
                        self.assertEqual(vertices.shape[1], 10)
                        self.assertEqual(vertices.dtype, np.float32)
                        self.assertGreater(len(vertices), 0)
                        self.assertFalse(vertices.flags.writeable)
                        self.assertTrue(np.isfinite(vertices).all())
                    for distance in (0.0, 0.4, 0.8, 10005.2):
                        pose = people.pose(variant, role, distance, 1.0, 1.0)
                        self.assertEqual(tuple(rig), tuple(pose))
                        for matrix in pose.values():
                            np.testing.assert_allclose(matrix[3], (0, 0, 0, 1))
                            axes = matrix[:3, :3]
                            np.testing.assert_allclose(
                                axes.T @ axes, np.eye(3), atol=2e-6
                            )
                            self.assertAlmostEqual(np.linalg.det(axes), 1.0, places=5)

    def test_idle_plants_both_feet_and_can_turn_the_head(self):
        rig = people.rig(2, "fan")
        a = people.pose(2, "fan", 1.0, 0.0, 0.0)
        b = people.pose(2, "fan", 1.4, 0.0, 1.0, yaw=0.42, pitch=-0.12)
        self.assertNotIn("drink", rig)
        for name in ("left_shoe", "right_shoe"):
            np.testing.assert_array_equal(a[name], b[name])
            self.assertAlmostEqual(_sole(rig[name], a[name]), 0.0, places=6)
        np.testing.assert_allclose(b["head"][:3, :3], rotation(0.42, x=-0.12)[:3, :3])
        self.assertNotEqual(a["torso"][2, 3], b["torso"][2, 3])

    def test_a_flat_stance_foot_holds_its_world_position(self):
        a = people.pose(0, "fan", 0.21, 1.0, 0.0)["left_shoe"]
        b = people.pose(0, "fan", 0.31, 1.0, 0.0)["left_shoe"]
        np.testing.assert_allclose(a[:3, :3], b[:3, :3])
        np.testing.assert_allclose(a[:3, 3], b[:3, 3] + (0, 0.10, 0), atol=2e-7)

    def test_stride_keeps_ground_contact_and_alternates_arm_swing(self):
        rig = people.rig(0, "fan")
        lifted = [0.0, 0.0]
        for motion in (0.20, 0.65, 1.0):
            for distance in np.linspace(0.0, people.stride(0, "fan"), 65):
                p = people.pose(0, "fan", distance, motion, 0.0)
                soles = [_sole(rig[s], p[s]) for s in ("left_shoe", "right_shoe")]
                self.assertGreaterEqual(min(soles), -1e-7)
                self.assertAlmostEqual(min(soles), 0.0, places=6)
                lifted = [
                    max(previous, height) for previous, height in zip(lifted, soles)
                ]
        self.assertGreater(min(lifted), 0.09)
        a = people.pose(0, "fan", 0.07, 1.0, 0.0)
        b = people.pose(0, "fan", 0.68, 1.0, 0.0)
        self.assertGreater(a["left_shoe"][1, 3], b["left_shoe"][1, 3])
        self.assertLess(a["left_hand"][1, 3], b["left_hand"][1, 3])
        self.assertGreater(a["right_hand"][1, 3], b["right_hand"][1, 3])
        next_cycle = people.pose(0, "fan", 0.07 + people.stride(0, "fan"), 1.0, 0.0)
        for name, transform in a.items():
            np.testing.assert_allclose(next_cycle[name], transform, atol=2e-7)

    def test_tray_remains_level_and_stays_in_both_hands(self):
        rig = people.rig(4, "vendor")
        original = people.pose(4, "vendor", 0.0, 0.0, 0.0)
        center, grip = original["tray"][:3, 3], original["left_hand"][:3, 3]
        self.assertLess(grip[0], center[0] - 0.20)
        self.assertLess(grip[2], center[2])
        self.assertGreater(
            rig["left_hand"][:, 2].max() + grip[2], rig["tray"][:, 2].min() + center[2]
        )
        for distance in np.linspace(0.0, 1.4, 29):
            p = people.pose(4, "vendor", distance, 1.0, 2.0, yaw=0.65, pitch=0.21)
            np.testing.assert_array_equal(p["tray"][:3, :3], np.eye(3))
            for name in ("left_hand", "right_hand"):
                np.testing.assert_array_equal(p[name][:3, :3], np.eye(3))
                offset = p[name][:3, 3] - p["tray"][:3, 3]
                expected = original[name][:3, 3] - original["tray"][:3, 3]
                np.testing.assert_allclose(offset, expected, atol=1e-7)

    def test_customer_sips_with_a_continuous_grip(self):
        for variant in range(8):
            carry = people.pose(variant, "customer", 0.2, 0.0, 1.0)
            np.testing.assert_array_equal(carry["drink"][:3, :3], np.eye(3))
            for weight in (0.0, 0.25, 0.5, 0.75, 1.0):
                p = people.pose(
                    variant, "customer", 0.2, 0.0, 1.0, yaw=0.12, sip=weight
                )
                cup, hand = p["drink"], p["right_hand"]
                np.testing.assert_array_equal(cup[:3, :3], hand[:3, :3])
                np.testing.assert_allclose(
                    cup[:3, 3] - hand[:3, 3], cup[:3, :3] @ people._CUP_HAND, atol=8e-8
                )
                if weight == 1.0:
                    # Keep the bent arm outside the shirt and under the cup.
                    elbow = p["right_forearm"][:3, 3]
                    self.assertGreater(elbow[0], 0.19)
                    self.assertGreater(elbow[1], 0.10)
                    self.assertLess(elbow[2], hand[2, 3] - 0.18)
                    head = p["head"]
                    np.testing.assert_allclose(
                        cup[:3, 3] + cup[:3, :3] @ people._STRAW_TIP,
                        head[:3, 3] + head[:3, :3] @ people._MOUTH,
                        atol=1e-7,
                    )
                    self.assertGreater(cup[2, 3], carry["drink"][2, 3] + 0.2)

    def test_turn_pivots_on_the_supporting_foot(self):
        for angle in (-1.6, 1.4, 3.05):
            for u in (0.07, 0.36, 0.69, 0.92):

                def feet(t, angle=angle):
                    parts = people.pose(5, "fan", 0, 0, 0, pivot=(angle, t))
                    base = rotation(angle * people._smooth(t))
                    return np.array(
                        [base @ parts[foot] for foot in ("left_shoe", "right_shoe")]
                    )

                a, b = feet(u), feet(u + 0.01)
                planted = a[:, 2, 3].argmin()
                np.testing.assert_allclose(a[planted], b[planted], atol=2e-7)
                self.assertGreater(a[1 - planted, 2, 3], 0)


if __name__ == "__main__":
    unittest.main()
