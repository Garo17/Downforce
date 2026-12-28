"""Team castings share the same DF-89 tyres and damage behaviour."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_mesh import suspension_mesh, wheel_mesh
from downforce.damage3d import parts
from downforce.scene3d import Pose, transforms


class RimTests(unittest.TestCase):
    def test_pull_rods_change_only_the_selected_axle(self):
        pose = replace(Pose.sample(0, Car1989(0, 0, 0)), steering=0.35, roll=0.03)
        body, *wheels = transforms(pose)

        def gear(n):
            links = suspension_mesh(body, wheels, pose.wheel_spin, vintage=True, number=n)
            self.assertTrue(np.isfinite(links).all())
            return links.reshape(2, -1, 10)

        williams, ferrari, lotus, arrows = (gear(n) for n in (7, 9, 13, 19))
        np.testing.assert_array_equal(williams[0], ferrari[0])
        np.testing.assert_array_equal(williams[1], arrows[1])
        np.testing.assert_array_equal(lotus[0], arrows[0])
        np.testing.assert_array_equal(lotus[1], ferrari[1])
        for axle in (0, 1):
            self.assertFalse(np.array_equal(ferrari[axle], arrows[axle]))

    def test_team_castings_do_not_change_the_contact_patch(self):
        def tyre(mesh):
            return mesh[np.hypot(mesh[:, 0], mesh[:, 2]) > 0.175]

        for front in (True, False):
            reference = wheel_mesh(front, vintage=True)
            for number in range(7, 33, 2):
                with self.subTest(number=number, front=front):
                    wheel = wheel_mesh(front, vintage=True, number=number)
                    self.assertIs(wheel, wheel_mesh(front, vintage=True, number=number + 1))
                    np.testing.assert_array_equal(tyre(wheel), tyre(reference))

    def test_renderer_shares_castings_and_isolates_damaged_wheels(self):
        gpu = Mock(bodies={})
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (data, None, Mock()) if dynamic else (data, None)
        )
        pose = Pose.sample(0, Car1989(0, 0, 0))

        def wheels(number, **changes):
            p = replace(pose, number=number, wet=True, brakes=True, **changes)
            return [mesh for mesh, _ in list(parts(gpu, p, 0))[1:5]]

        lotus = wheels(13)
        for a, b in zip(lotus, wheels(29), strict=True):
            self.assertIs(a, b)
        ferrari = wheels(9)
        self.assertIsNot(ferrari[0], lotus[0])
        self.assertFalse(np.array_equal(ferrari[0][0][:, :3], lotus[0][0][:, :3]))
        flat = wheels(14, puncture="FR")
        for i in (0, 2, 3):
            self.assertIs(flat[i], lotus[i])
        self.assertIs(flat[1][0], wheel_mesh(True, True, True, True, vintage=True, number=13))
