"""The pit portrait meshes stay in the rig's head coordinates."""

import unittest
from dataclasses import replace

import numpy as np

from downforce import crew_heads, human_heads
from downforce.car_1989_mesh import GOLD, NAVY


class CrewPortraitTests(unittest.TestCase):
    def test_each_worker_has_unit_normals_and_consistent_winding(self):
        presets = [(role, None) for role in crew_heads._FACES] + list(crew_heads._OTHER_FACES)
        for role, variant in presets:
            portrait = crew_heads.profile(role, NAVY, GOLD, variant, pit=True)
            for cap in (portrait.cap, 1):
                with self.subTest(role=role, variant=variant, cap=cap):
                    head = replace(portrait, cap=cap)
                    mesh = human_heads.head_mesh(head)
                    self.assertIs(mesh, human_heads.head_mesh(head))
                    self.assertFalse(mesh.flags.writeable)
                    self.assertTrue(np.isfinite(mesh).all())
                    self.assertEqual(mesh[:, 2].min(), 0)
                    self.assertLess(mesh[:, 2].max(), 0.27)
                    normals = mesh[:, 3:6]
                    np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-6)
                    a, b, c = mesh[:, :3].reshape(-1, 3, 3).transpose(1, 0, 2)
                    facing = np.cross(b - a, c - a)
                    self.assertTrue((np.einsum("ij,ij->i", facing,
                                               normals.reshape(-1, 3, 3).mean(axis=1)) > 0).all())

    def test_visors_face_in_the_direction_specified_by_the_role(self):
        carrier = crew_heads.profile("carrier", NAVY, GOLD, pit=True)
        rear = human_heads.head_mesh(carrier)
        front = human_heads.head_mesh(replace(carrier, cap=1))
        self.assertLess(rear[:, 1].min(), -0.17)
        self.assertGreater(front[:, 1].max(), 0.17)
        self.assertLess(rear[:, 1].max(), 0.15)
        self.assertGreater(front[:, 1].min(), -0.15)
