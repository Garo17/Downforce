"""Constructor-specific DF-89 steering wheels and their moving contact patches."""

import unittest
from math import radians

import numpy as np
import pygame as pg

from downforce.cockpit_1989 import _wheel
from downforce.cockpit_arms import arm_pose
from downforce.cockpit_wheel import GRIP_RADIUS, RIM_RADIUS, wheel_mesh
from downforce.constructors_1989 import TEAMS
from downforce.draw import font
from downforce.scene3d import rotation
from downforce.steering_1989 import WHEELS


class SteeringWheelTests(unittest.TestCase):
    def test_every_team_has_distinct_geometry_inside_the_cockpit(self):
        self.assertEqual(set(WHEELS), {team.code for team in TEAMS})
        positions = set()
        for code in WHEELS:
            with self.subTest(chassis=code):
                mesh = wheel_mesh(code)
                self.assertTrue(np.isfinite(mesh).all())
                np.testing.assert_allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5)
                positions.add(mesh[:, :3].tobytes())
                self.assertAlmostEqual(mesh[:, 2].max(), RIM_RADIUS + GRIP_RADIUS)
        self.assertEqual(len(positions), len(TEAMS))

    def test_grips_follow_the_actual_mesh_as_the_flat_bottom_passes_the_gloves(self):
        column = np.eye(4, dtype="f4")
        for code, design in WHEELS.items():
            if design.depth == 125:
                continue
            mesh = wheel_mesh(code)
            # Points at the inner and outer edges of the stitched grip lie
            # on the wheel mid-plane. Allow half a tessellation interval.
            edge = mesh[np.abs(mesh[:, 0]) < 1e-6, :3]
            for degrees in (-130, -95, -68, -40, 0, 40, 68, 95, 130):
                angle = radians(degrees)
                for side in (-1, 1):
                    with self.subTest(chassis=code, lock=degrees, side=side):
                        hand, _ = arm_pose(column, angle, side, chassis=code)
                        local = rotation(x=angle) @ hand
                        for sign in (-1, 1):
                            target = local[:3, 3] + sign * GRIP_RADIUS * local[:3, 1]
                            self.assertLess(np.linalg.norm(edge - target, axis=1).min(), 0.0035)

    def test_team_grips_preserve_paddle_and_shift_contact(self):
        column = np.eye(4, dtype="f4")
        for angle in (-1.9, 0, 1.9):
            for side in (-1, 1):
                paddle = arm_pose(column, angle, side, paddles=True)[0]
                ferrari = arm_pose(column, angle, side, chassis="640", paddles=True)[0]
                np.testing.assert_array_equal(ferrari, paddle)
            lever = arm_pose(column, angle, 1, 1, 0.5)[0]
            for code in ("A11", "M189", "BMS189"):
                hand = arm_pose(column, angle, 1, 1, 0.5, chassis=code)[0]
                np.testing.assert_allclose(hand, lever, atol=1e-7)

    def test_software_wheel_uses_the_same_silhouette_and_cache_key(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
            self.addCleanup(font.cache_clear)
        flat = _wheel("BMS189")
        circle = _wheel("640")
        self.assertIs(_wheel("BMS189"), flat)
        self.assertIsNot(circle, _wheel())
        self.assertGreater(circle.get_bounding_rect().bottom, flat.get_bounding_rect().bottom + 90)
        self.assertEqual(circle.get_bounding_rect().top, flat.get_bounding_rect().top)
