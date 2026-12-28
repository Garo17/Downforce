"""Verify the moving Adelaide intervention crew's shared, rigid mesh parts."""

import unittest

import numpy as np

from downforce import rescue_mesh as mesh
from tests.test_marshal_mesh import _check_mesh


class RescueMeshTests(unittest.TestCase):
    def test_equipment_and_helmet_pivots(self):
        for index in range(6):
            face = mesh.head(index)
            _check_mesh(self, face)
            self.assertIs(face, mesh.head(index + 6))
            self.assertLess(mesh.CHIN[2] + face[:, 2].max(), 1.85)
        for backup in (True, False):
            for working in (True, False):
                coat = mesh.torso(backup, working)
                _check_mesh(self, coat)
                self.assertGreater(coat[:, 2].min(), 0.25)
                if not backup:
                    distance = np.linalg.norm(coat[:, :3] - mesh.GRIP, axis=1)
                    self.assertLess(distance.min(), 0.02)
        nozzle = mesh.nozzle()
        _check_mesh(self, nozzle)
        rim = nozzle[nozzle[:, 1] == nozzle[:, 1].max(), :3]
        np.testing.assert_allclose(
            (rim.min(axis=0) + rim.max(axis=0)) / 2, mesh.MUZZLE, atol=1e-6
        )

    def test_boot_plants_alternate_and_do_not_slide(self):
        standing = mesh.lower()
        _check_mesh(self, standing)
        feet = standing[standing[:, 2] == 0, 0]
        self.assertLess(feet.min(), -0.15)
        self.assertGreater(feet.max(), 0.15)
        planted = []
        for i in range(mesh.STEPS):
            legs = mesh.lower(i)
            _check_mesh(self, legs)
            self.assertAlmostEqual(legs[:, 2].min(), 0.0)
            if i == mesh.STEPS // 4:
                self.assertGreater(legs[legs[:, 0] > 0, 2].min(), 0.1)
            if i == 3 * mesh.STEPS // 4:
                self.assertGreater(legs[legs[:, 0] < 0, 2].min(), 0.1)
            if mesh.STEPS // 8 <= i <= 3 * mesh.STEPS // 8:
                sole = legs[legs[:, 2] == 0, 1]
                planted.append(sole.min() + mesh.STRIDE * i / mesh.STEPS)
        self.assertLess(np.ptp(planted), 1e-6)
