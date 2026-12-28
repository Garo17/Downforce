"""Geometry and studio export checks for the Wren School Motor Club."""

import unittest

import numpy as np

from downforce import crew_rig, schoolgirl_rig
from downforce.car_mesh import wheel_mesh
from downforce.constructors_1989 import GOLD, NAVY
from downforce.crew_mesh import ROLES
from tools.preview_schoolgirl_crew import lineup


class SchoolgirlRigTests(unittest.TestCase):
    def test_variants_share_the_pit_skeleton_and_have_valid_triangles(self):
        for role in ROLES:
            expected = list(crew_rig.rig(role, NAVY, pit=True))
            for variant in (None, "alternate"):
                with self.subTest(role=role, variant=variant):
                    parts = schoolgirl_rig.rig(role, NAVY, variant=variant)
                    self.assertIs(parts, schoolgirl_rig.rig(role, NAVY, variant=variant))
                    self.assertEqual(list(parts), expected)
                    for mesh in parts.values():
                        self.assertFalse(mesh.flags.writeable)
                        self.assertTrue(len(mesh) and len(mesh) % 3 == 0)
                        self.assertEqual(mesh.shape[1], 10)
                        self.assertTrue(np.isfinite(mesh).all())
                        np.testing.assert_allclose(
                            np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5
                        )

    def test_pleats_reach_knees_on_both_thighs_and_overlap_at_rest(self):
        parts = schoolgirl_rig.rig("gun", NAVY)
        knee = crew_rig.THIGH * schoolgirl_rig.SIZE.leg
        for side, sign in (("left", -1), ("right", 1)):
            mesh = parts[side + "_thigh"]
            # The pleats flare out beyond the leg and end with a closed hem.
            skirt = mesh[np.abs(mesh[:, 2]) > 0.11]
            self.assertGreater(skirt[:, 1].max(), knee - 0.045)
            self.assertLess(skirt[:, 1].max(), knee)
            self.assertLess((sign * skirt[:, 0]).min(), -0.10)
            self.assertLess(skirt[:, 1].min(), 0)
        self.assertGreater(len(parts["right_shin"]), len(parts["left_shin"]))

    def test_studio_models_fit_the_shorter_stance(self):
        for role, (_, parts) in lineup().items():
            with self.subTest(role=role):
                self.assertTrue(1.56 < parts["head"][:, 2].max() < 1.70)
                self.assertLess(np.ptp(parts["torso"][:, 0]), 0.35)
                for side in ("left", "right"):
                    self.assertAlmostEqual(parts[side + "_shoe"][:, 2].min(), 0)

    def test_badge_only_changes_the_branded_torso(self):
        plain = schoolgirl_rig.rig("carrier", NAVY, branded=False)
        wren = schoolgirl_rig.rig("carrier", NAVY)
        gold = np.array([(GOLD >> i) & 255 for i in (16, 8, 0)], dtype=np.float32) / 255
        for parts, expected in ((wren, True), (plain, False)):
            self.assertEqual((parts["torso"][:, 6:9] == gold).all(axis=1).any(), expected)
        for name in plain.keys() - {"torso"}:
            np.testing.assert_array_equal(plain[name], wren[name])

    def test_gold_casting_only_changes_the_studio_slick(self):
        regular = wheel_mesh(False, vintage=True)
        before = regular.copy()
        groups = lineup()
        self.assertEqual(len(groups), 4)
        slick = groups["Tyre carrier"][1]["Rear slick"]
        self.assertTrue(all("head" in parts for _, parts in groups.values()))
        self.assertFalse(np.array_equal(slick[:, 6:9], before[:, 6:9]))
        np.testing.assert_array_equal(wheel_mesh(False, vintage=True), before)
