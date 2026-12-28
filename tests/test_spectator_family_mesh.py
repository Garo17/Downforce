"""The family models share the crowd's vertex and joint layout."""

import unittest

import numpy as np

from downforce.spectator_family_mesh import KNEE, adult, child
from downforce.spectator_mesh import CHIN, LEGS, model
from downforce.spectators import CARER, FAMILY_POSES


class SpectatorFamilyMeshTests(unittest.TestCase):
    def assert_mesh(self, vertices, joints):
        self.assertEqual(vertices.dtype, np.float32)
        self.assertEqual(vertices.shape[1], 10)
        self.assertTrue(vertices.flags.c_contiguous)
        self.assertFalse(vertices.flags.writeable)
        self.assertTrue(np.isfinite(vertices).all())
        self.assertEqual(set(vertices[:, 9]), joints)
        self.assertLess(len(vertices) // 3, 1100)
        a, b, c = vertices.reshape(-1, 3, 10).transpose(1, 0, 2)
        normals = (a[:, 3:6] + b[:, 3:6] + c[:, 3:6]) / 3
        winding = np.cross(b[:, :3] - a[:, :3], c[:, :3] - a[:, :3])
        self.assertTrue((np.sum(winding * normals, axis=1) > 0).all())
        np.testing.assert_allclose(
            np.linalg.norm(vertices[:, 3:6], axis=1), 1, atol=1e-6
        )

    def test_seated_children_have_independent_dangling_legs(self):
        for variant in (0, 2, 5, 13):
            for lap in (False, True) if variant != 13 else (False,):
                with self.subTest(variant=variant, lap=lap):
                    mesh = child(variant, lap)
                    self.assertIs(mesh, child(variant, lap))
                    self.assert_mesh(mesh, {0, 1, 2, 3, 6, 7, LEGS, 9, 10, 11, 12})
                    portrait = mesh[mesh[:, 9] == 1, :3]
                    self.assertLess(portrait[:, 2].min(), CHIN[2])
                    self.assertGreater(np.ptp(portrait[:, 2]), 0.34 if lap else 0.29)
                    for side, joint in ((1, 9), (-1, 10)):
                        lower = mesh[mesh[:, 9] == joint, :3]
                        self.assertTrue((side * lower[:, 0] > 0).all())
                        self.assertAlmostEqual(lower[:, 2].max(), KNEE[2], delta=0.015)
                        self.assertAlmostEqual(
                            lower[:, 2].min(), -0.32 if lap else -0.38, places=2
                        )

    def test_caregivers_hold_position_at_the_childs_hips(self):
        for variant in FAMILY_POSES[CARER]:
            with self.subTest(variant=variant):
                mesh = adult(variant)
                self.assertIs(mesh, adult(variant))
                self.assert_mesh(mesh, {0, 1, LEGS})
                original = model(variant)
                np.testing.assert_array_equal(
                    mesh[mesh[:, 9] == 1], original[original[:, 9] == 1]
                )
                palms = mesh[
                    (np.abs(mesh[:, 0]) < 0.16)
                    & (mesh[:, 1] > 0.37)
                    & (mesh[:, 2] > 0.12)
                ]
                self.assertLess(palms[:, 0].min(), -0.08)
                self.assertGreater(palms[:, 0].max(), 0.08)
                self.assertTrue((palms[:, 9] == LEGS).all())
