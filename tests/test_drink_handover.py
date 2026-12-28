import unittest
from math import pi

import numpy as np

from downforce import crew_rig
from downforce import drink_handover as sale
from downforce import pedestrian_mesh as people
from downforce.scene3d import rotation


def _buyer_frame(dz):
    frame = rotation(pi)
    frame[:3, 3] = (0, sale.DISTANCE, dz)
    return frame


class DrinkHandoverTests(unittest.TestCase):
    def test_exact_idle_poses_when_starting_and_finishing(self):
        for variant in range(8):
            now, dz = 1.37, 0.054
            for beat, role in ((0.0, "fan"), (6.0, "customer")):
                vendor, buyer, cup, note = sale.pose(variant, variant, beat, now, dz)
                for result, expected_role in ((vendor, "vendor"), (buyer, role)):
                    expected = people.pose(variant, expected_role, 1.84, 0.0, now)
                    self.assertEqual(tuple(result), tuple(expected))
                    for bone in result:
                        np.testing.assert_array_equal(result[bone], expected[bone])
                if beat == 6.0:
                    np.testing.assert_array_equal(
                        cup, _buyer_frame(dz) @ buyer["drink"]
                    )
                self.assertIsNone(note)

    def test_bill_is_a_two_sided_immutable_mesh(self):
        mesh = sale.banknote()
        self.assertIs(mesh, sale.banknote())
        self.assertEqual(mesh.dtype, np.float32)
        self.assertEqual(mesh.shape[1], 10)
        self.assertEqual(len(mesh) % 3, 0)
        self.assertFalse(mesh.flags.writeable)
        self.assertTrue(np.isfinite(mesh).all())
        np.testing.assert_allclose(np.ptp(mesh[:, 1:3], axis=0), (0.126, 0.062))
        self.assertTrue(np.any(mesh[:, 3] == 1))
        self.assertTrue(np.any(mesh[:, 3] == -1))
        self.assertGreater(len(np.unique(mesh[:, 6:9], axis=0)), 3)

    def test_the_two_cash_grips_meet_at_opposite_edges(self):
        dz = -0.055
        vendor, buyer, _, note = sale.pose(2, 6, 2.0, 1.37, dz)
        seller = vendor["right_hand"]
        shopper = _buyer_frame(dz) @ buyer["left_hand"]
        normal = note[:3, 0]
        direction, center = note[:3, 1], note[:3, 3]
        for hand, sign in ((seller, -1), (shopper, 1)):
            delta = hand[:3, 3] - center
            self.assertAlmostEqual(float(delta @ direction), sign * 0.113, places=6)
            self.assertAlmostEqual(float(delta @ normal), 0.0, places=6)
            self.assertAlmostEqual(float(hand[:3, 1] @ direction), -sign, places=6)

        for beat, visible in (
            (0.47, False),
            (0.55, True),
            (1, True),
            (2.83, True),
            (3, False),
        ):
            _, _, _, money = sale.pose(2, 6, beat, 1.37, dz)
            self.assertEqual(money is not None, visible)
        self.assertGreater(center[0], vendor["tray"][0, 3] + 0.262)

    def test_stock_is_supported_until_handed_to_the_customer(self):
        dz = 0.045
        arm_offset = np.array((0.069, -0.054, 0.072))
        for beat in np.linspace(0, 6, 49):
            vendor, buyer, cup, _ = sale.pose(5, 7, beat, 1.75, dz)
            tray, left = vendor["tray"], vendor["left_hand"]
            np.testing.assert_array_equal(tray[:3, :3], np.eye(3))
            self.assertLess(abs(tray[0, 3] - left[0, 3]), 0.25)
            self.assertAlmostEqual(tray[2, 3] - left[2, 3], 0.044, places=6)
            np.testing.assert_array_equal(cup[:3, 2], (0, 0, 1))
            if beat <= 4:
                np.testing.assert_allclose(
                    cup[:3, 3], tray[:3, 3] + people.SALE_SLOT, atol=8e-8
                )
            if 4 <= beat <= 5:
                np.testing.assert_allclose(
                    vendor["right_hand"][:3, 3], cup[:3, 3] + arm_offset, atol=8e-8
                )
            if beat >= 5:
                carry = _buyer_frame(dz) @ buyer["right_hand"]
                np.testing.assert_allclose(carry[:3, :3], cup[:3, :3], atol=1e-7)
                np.testing.assert_allclose(
                    carry[:3, 3] + carry[:3, :3] @ people._CUP_HAND,
                    cup[:3, 3],
                    atol=1.4e-7,
                )

    def test_limb_chains_keep_their_lengths_and_feet_stay_planted(self):
        for bv in range(8):
            sv = 7 - bv
            for dz in (-0.06, 0.06):
                for beat in np.linspace(0, 6, 25):
                    vendor, buyer, _, _ = sale.pose(sv, bv, beat, 2.13, dz)
                    for actor, variant in ((vendor, sv), (buyer, bv)):
                        size = people._LOOKS[variant].size
                        for side in ("left", "right"):
                            sleeve = actor[f"{side}_upper_arm"]
                            elbow = actor[f"{side}_forearm"]
                            hand = actor[f"{side}_hand"]
                            for a, b, length in (
                                (sleeve, elbow, crew_rig.UPPER_ARM * size.arm),
                                (elbow, hand, crew_rig.FOREARM * size.arm),
                            ):
                                delta = b[:3, 3] - a[:3, 3]
                                self.assertAlmostEqual(
                                    float(np.linalg.norm(delta)), length, places=6
                                )
                                np.testing.assert_allclose(
                                    delta, a[:3, 1] * length, atol=1.5e-7
                                )
                            axes = hand[:3, :3]
                            np.testing.assert_allclose(
                                axes.T @ axes, np.eye(3), atol=2e-6
                            )
                            self.assertEqual(actor[f"{side}_shoe"][2, 3], 0.0)

    def test_poses_remain_continuous_at_the_choreography_boundaries(self):
        for beat in (0, 0.47, 0.87, 1, 2, 2.42, 3, 3.58, 4, 4.42, 5, 5.29, 5.63, 6):
            with self.subTest(beat=beat):
                a = sale.pose(7, 1, beat - 0.0001, 0.75, 0.045)
                b = sale.pose(7, 1, beat + 0.0001, 0.75, 0.045)
                for first, second in zip(a[:2], b[:2], strict=True):
                    for part in first.keys() & second.keys():
                        np.testing.assert_allclose(
                            first[part], second[part], atol=0.001
                        )
                np.testing.assert_allclose(a[2], b[2], atol=0.001)
                if a[3] is not None and b[3] is not None:
                    np.testing.assert_allclose(a[3], b[3], atol=0.001)


if __name__ == "__main__":
    unittest.main()
