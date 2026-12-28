"""The 1989 tear-off glove follows the visor without crossing the steering rim."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.cockpit import Cockpit, panel_1989
from downforce.cockpit_arms import (
    _TEAROFF_CONTACT,
    _WRIST,
    PaddleGrip,
    TearoffGrip,
    arm_pose,
    glove_mesh,
)
from downforce.cockpit_wheel import GRIP_RADIUS, RIM_RADIUS
from downforce.draw import H, W
from downforce.scene3d import Pose
from downforce.visor import PINCH, RELEASE


class VisorArmTests(unittest.TestCase):
    def test_left_hand_reaches_tab_and_returns_at_both_aspect_ratios(self):
        for number in (7, 9):
            car = Car1989(0, 0, 0, number=number)
            focus = number - 7
            panel = panel_1989(car, 0, number=number)
            cam = SimpleNamespace(panel_1989=panel)
            pose = Pose.sample(focus, car)
            paddles = pose.paddles
            rest = glove_mesh(paddles=paddles)
            if paddles:
                rest = np.vstack((rest, PaddleGrip().wrapped.reshape(-1, 10)))
            grip = TearoffGrip(rest, paddles)
            phases = sorted(set(np.linspace(0, 1, 26)) | {PINCH, RELEASE})
            shapes = {phase: grip.vertices(phase) for phase in phases}
            np.testing.assert_array_equal(shapes[0], rest)
            np.testing.assert_array_equal(shapes[1], rest)
            for mesh in shapes.values():
                triangles = mesh.reshape(-1, 3, 10)
                a, b, c = triangles[:, :, :3].transpose(1, 0, 2)
                normals = triangles[:, :, 3:6].mean(axis=1)
                self.assertTrue((np.sum(np.cross(b - a, c - a) * normals, axis=1) > 0).all())
            for size in ((W, H), (914, 434)):
                for direction in (-1, 1):
                    loaded = replace(pose, speed=52, lat_g=3 * direction, long_g=-3)
                    view = Cockpit(cam, [loaded], focus, size)
                    angle = 1.9 * direction
                    with self.subTest(number=number, size=size, direction=direction):
                        neutral, _ = arm_pose(
                            view.column, angle, -1, paddles=paddles, chassis=panel[0].chassis,
                        )
                        for phase, mesh in shapes.items():
                            hand, sleeve = arm_pose(
                                view.column, angle, -1, paddles=paddles, chassis=panel[0].chassis,
                                tearoff=phase, cabin=view.cabin,
                            )
                            np.testing.assert_allclose(hand @ _WRIST, sleeve[:, 3], atol=1e-6)
                            shoulder = (0.044, -0.125, 0.584)
                            self.assertLess(np.linalg.norm(sleeve[:3, 3] - shoulder), 0.39)
                            wheel = np.linalg.solve(view.column, hand)
                            x, y, z = (mesh[:, :3] @ wheel[:3, :3].T + wheel[:3, 3]).T
                            rim = np.hypot(x, np.hypot(y, z) - RIM_RADIUS)
                            self.assertGreater(rim.min(), GRIP_RADIUS - 0.001)
                            camera = view.cabin @ hand
                            depth = mesh[:, :3] @ camera[3, :3] + camera[3, 3]
                            self.assertGreater(depth.min(), 0.12)
                            if phase in (0, 1):
                                np.testing.assert_array_equal(hand, neutral)
                            if phase in (PINCH, RELEASE):
                                contact = camera @ (*_TEAROFF_CONTACT, 1)
                                uv = (1 + contact[:2] / contact[3]) * 0.5
                                target = (0.15, 0.24) if phase == PINCH else (0.015, 0.27)
                                np.testing.assert_allclose(uv, target, atol=1e-6)
