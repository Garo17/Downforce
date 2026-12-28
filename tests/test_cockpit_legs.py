"""Pedal contact, seating geometry and clearance in both DF-89 layouts."""

import unittest

import numpy as np

from downforce.cockpit_legs import (
    ANKLE,
    SHIN,
    THIGH,
    boot_mesh,
    foot_poses,
    leg_mesh,
    leg_pose,
)
from downforce.pedal_box import PIVOT, footwell_mesh, pedal_mesh, pushrod_pose
from downforce.pedal_camera import projection


class FootwellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boot = boot_mesh()

    def test_sewn_and_machined_surfaces_have_valid_normals(self):
        for mesh in (
            self.boot, leg_mesh(False), leg_mesh(True), pedal_mesh(0), pedal_mesh(1),
            pedal_mesh(1, wide=True), pedal_mesh(2), footwell_mesh(False), footwell_mesh(True),
        ):
            self.assertTrue(np.isfinite(mesh).all())
            np.testing.assert_allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5)

    def test_manual_crosses_clear_then_plants_the_right_boot(self):
        start, feet = foot_poses(False, (0, 0, 1), 0)
        middle, raised = foot_poses(False, (0, 1, 0), 0.5)
        end, braking = foot_poses(False, (1, 1, 0), 1)
        np.testing.assert_array_equal(feet[1], start[2])
        np.testing.assert_array_equal(braking[0], end[0])
        ball = (0, 0, 0.165, 1)
        self.assertGreater((feet[1] @ ball)[1], (raised[1] @ ball)[1])
        self.assertGreater((raised[1] @ ball)[1], (braking[1] @ ball)[1])
        self.assertLess((raised[1] @ ball)[0], (middle[1] @ ball)[0] - 0.02)
        self.assertGreater((end[1] @ ball)[0], (middle[1] @ ball)[0] + 0.02)
        self.assertGreater((end[0] @ ball)[0], (start[0] @ ball)[0] + 0.04)
        self.assertGreater((start[2] @ ball)[0], (end[2] @ ball)[0] + 0.04)
        for pressure in (0, 0.3, 0.5, 0.8, 1):
            pedals, boots = foot_poses(False, (0, 1, pressure), 1)
            shoe = self.boot[:, :3] @ boots[1][:3, :3].T + boots[1][:3, 3]
            for i, width in ((1, 0.039), (2, 0.033)):
                if i == 2 and not pressure:
                    continue
                plate = pedals[i]
                x, y, z = ((shoe - plate[:3, 3]) @ plate[:3, :3]).T
                tread = x[(abs(y) < width) & (z > 0.121) & (z < 0.257)]
                self.assertAlmostEqual(tread.max(), 0, delta=0.003)

    def test_paddle_car_uses_independent_feet_and_no_clutch(self):
        _, idle = foot_poses(True, (0, 0, 0), 0)
        for brake, gas in ((0, 1), (1, 0), (0.7, 0.4)):
            pedals, boots = foot_poses(True, (1, brake, gas), 1)
            self.assertIsNone(pedals[0])
            for i, demand in enumerate((brake, gas)):
                np.testing.assert_array_equal(boots[i], pedals[i + 1])
                self.assertEqual(np.array_equal(boots[i], idle[i]), not demand)

    def test_legs_and_linkages_stay_connected_and_toes_remain_visible(self):
        toes = self.boot[self.boot[:, 2] > 0.22, :3]
        for paddles in (False, True):
            for reach in (0, 0.25, 0.5, 0.75, 1):
                for inputs in ((0, 0, 0), (0, 0, 1), (1, 1, 0), (1, 1, 1)):
                    pedals, boots = foot_poses(paddles, inputs, reach)
                    for pedal in pedals:
                        if pedal is None:
                            continue
                        pin = pedal @ (0.015, 0, 0, 1)
                        np.testing.assert_allclose(pin[[0, 2]], (PIVOT[0] + 0.015, PIVOT[1]), atol=1e-6)
                        rod = pushrod_pose(pedal)
                        np.testing.assert_allclose(rod[:, 3], pedal @ (0.021, 0, 0.153, 1), atol=1e-6)
                        np.testing.assert_allclose(rod @ (1, 0, 0, 1), (1.130, pin[1], 0.251, 1), atol=1e-6)
                    for side, boot in zip((-1, 1), boots, strict=True):
                        thigh, shin = leg_pose(side, boot)
                        np.testing.assert_allclose(thigh @ (THIGH, 0, 0, 1), shin[:, 3], atol=1e-6)
                        np.testing.assert_allclose(shin @ (SHIN, 0, 0, 1), boot @ ANKLE, atol=1e-6)
                        for size in ((1280, 768), (914, 434)):
                            matrix = projection(*size)[0] @ boot
                            clip = toes @ matrix[:, :3].T + matrix[:, 3]
                            self.assertTrue((np.abs(clip[:, :2]) < clip[:, 3:4]).all())
