"""Camera-facing geometry of the DF-89 driver and controls."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.adelaide_grid import ENTRIES
from downforce.car_1989_mesh import chassis, shift_arm
from downforce.car_mesh import _Mesh
from downforce.cockpit_1989 import _hands
from downforce.cockpit_wheel import wheel_mesh
from downforce.constructors_1989 import team_for
from downforce.damage3d import parts
from downforce.draw import H, W
from downforce.driver_1989_mesh import (
    SIGMA_NUMBER,
    driver,
    fit_gp_wheel,
    gp_paddle_arms,
    helmet_colours,
    paddle_fingers,
    steering_mesh,
    steering_paddles,
)
from downforce.driver_1989_suit import (
    _PADDLE_FINGERS,
    _finger_rings,
    _wheel_finger_points,
    arm,
    suit,
)
from downforce.driver_gestures import PROTEST_TIME, gesture
from downforce.engine_specs import DF89
from downforce.gear_setup import GearSetup
from downforce.scene3d import Pose
from downforce.vehicle import Car


class DriverMeshTests(unittest.TestCase):
    def test_onboard_hands_follow_the_rim_and_clear_the_lcd(self):
        layer = pg.Surface((W, H), pg.SRCALPHA)
        lcd = layer.subsurface((492, 577, 296, 112))
        for angle in (0, -110, -30, -12, 12, 30, 110):
            layer.fill((0, 0, 0, 0))
            _hands(layer, angle, (47, 44, 58), (72, 194, 207))
            self.assertFalse(lcd.get_bounding_rect())
            left, right = (
                layer.subsurface((x, 0, W // 2, H)).get_bounding_rect() for x in (0, W // 2)
            )
            if angle == 0:
                self.assertTrue(left and right)
                centre = left.top
            elif angle > 0:
                self.assertTrue(left)
                self.assertLess(left.top, centre)
            else:
                self.assertTrue(right)
                self.assertLess(right.top, centre)

    def test_the_grid_leaves_room_for_the_textured_driver(self):
        crowns = set()
        for number in ENTRIES:
            with self.subTest(number=number):
                team = team_for(number)
                mesh = _Mesh()
                driver(mesh, number, team.base, team.trim)
                vertices = mesh.finish()
                # The imported SIGMA model gets its own draw call. Never
                # bury it inside a second driver or a procedural helmet.
                crown = vertices[vertices[:, 2] > 0.8]
                if number == SIGMA_NUMBER:
                    self.assertEqual(len(crown), 0)
                    continue
                self.assertGreater(len(crown), 0)
                self.assertLess(crown[:, 2].max(), team.cover.roof)
                self.assertLess(np.abs(crown[:, 1]).max(), 0.145)
                colours = np.rint(crown[:, 6:9] * 255).astype("u1")
                paint, _, stripe = helmet_colours(number)
                for colour in (paint, stripe) if number != 31 else (paint,):
                    rgb = [(colour >> shift) & 255 for shift in (16, 8, 0)]
                    self.assertTrue((colours == rgb).all(axis=1).any())
                crowns.add(colours.tobytes())
        self.assertEqual(len(crowns), len(ENTRIES) - 1)

    def test_exterior_wheels_share_the_team_design_and_fit_the_shaft(self):
        axis = np.array((0.112, 0, 0.050)) / np.hypot(0.112, 0.050)
        right = (0, 1, 0)
        basis = np.array((axis, right, np.cross(axis, right)))
        hub = (0.370, 0, 0.577)
        designs = set()
        self.assertIs(steering_mesh(), steering_mesh(SIGMA_NUMBER))
        for first in sorted(ENTRIES)[::2]:
            team = team_for(first)
            with self.subTest(chassis=team.code):
                wheel = steering_mesh(first)
                self.assertIs(wheel, steering_mesh(first + 1))
                self.assertFalse(wheel.flags.writeable)
                designs.add(wheel.tobytes())
                local = wheel_mesh(team.code, exterior=True)
                np.testing.assert_allclose((wheel[:, :3] - hub) @ basis.T, local[:, :3], atol=1e-7)
                np.testing.assert_allclose(wheel[:, 3:6] @ basis.T, local[:, 3:6], atol=1e-7)
                np.testing.assert_array_equal(wheel[:, 6:], local[:, 6:])

                for vacant in (True, False):
                    mesh = _Mesh()
                    driver(mesh, first, team.base, team.trim, vacant=vacant)
                    vertices = mesh.finish()
                    starts = np.flatnonzero((vertices == wheel[0]).all(axis=1))
                    installed = any(np.array_equal(vertices[i : i + len(wheel)], wheel) for i in starts)
                    self.assertEqual(installed, vacant or first != SIGMA_NUMBER)
        self.assertEqual(len(designs), len(ENTRIES) // 2)

    def test_sleeves_clear_the_tub_and_gloves_wrap_the_rim(self):
        mesh = _Mesh()
        suit(mesh, 0xC3151C, 0xFFFFF0)
        x, y, z = mesh.finish()[:, :3].T
        # Opening in the shared tub narrows towards the instrument panel.
        width = np.interp(
            x,
            [-0.147, -0.045, 0.124, 0.252, 0.363, 0.445, 0.490],
            [0.163, 0.187, 0.198, 0.199, 0.182, 0.161, 0.113],
        )
        self.assertTrue((np.abs(y) < width).all())
        # In wheel coordinates the backs of the hands and the fingertips
        # must reach opposite faces of the grip on both sides of the car.
        axis = np.array((112, 50)) / np.hypot(112, 50)
        depth = (x - 0.37) * axis[0] + (z - 0.577) * axis[1]
        up = (z - 0.577) * axis[0] - (x - 0.37) * axis[1]
        for side in (-1, 1):
            grip = (np.abs(up) < 0.05) & (np.abs(side * y - 0.125) < 0.033)
            self.assertTrue((grip & (depth > 0.018)).any())
            self.assertTrue((grip & (depth < -0.018) & (depth > -0.045)).any())

    def test_occupied_chassis_tail_is_the_stock_right_arm(self):
        number = 27
        rest = shift_arm(number).rest
        np.testing.assert_array_equal(chassis(number)[-len(rest) :], rest)
        self.assertFalse(np.array_equal(chassis(number, vacant=True)[-len(rest) :], rest))
        self.assertFalse(np.array_equal(chassis(SIGMA_NUMBER)[-len(rest) :], rest))

    def test_right_glove_reaches_the_lever_and_follows_its_throw(self):
        arm = shift_arm(27)
        rest = arm.rest
        self.assertIs(arm.vertices(0, 1), rest)
        shoulder = rest[:, 0] <= 0.023
        hand = rest[:, 0] > 0.35
        neutral = arm.vertices(1, 0)
        np.testing.assert_allclose(
            neutral[hand, :3].mean(axis=0), (0.32, 0.15, 0.51), atol=0.016
        )
        halfway = arm.vertices(0.5, 0)
        np.testing.assert_allclose(halfway[:, :3], (rest[:, :3] + neutral[:, :3]) * 0.5)
        for throw in (-1, 0, 1):
            posed = arm.vertices(1, throw)
            np.testing.assert_array_equal(posed[shoulder, :3], rest[shoulder, :3])
            np.testing.assert_array_equal(posed[:, 6:], rest[:, 6:])
            np.testing.assert_allclose(posed[hand, 0] - neutral[hand, 0], 0.024 * throw, atol=1e-7)
            np.testing.assert_allclose(np.linalg.norm(posed[:, 3:6], axis=1), 1, atol=1e-6)

    def test_paddle_blades_hinge_towards_the_driver_and_keep_the_brackets_in_place(self):
        axis = np.array((112, 0, 50)) / np.hypot(112, 50)
        for side, blade in zip((-1, 1), steering_paddles(), strict=True):
            rest = blade.rest
            outer = side * rest[:, 1] > 0.090
            hinge = side * rest[:, 1] < 0.019
            for pull in (0.4, 1.0):
                squeezed = blade.vertices(pull)
                np.testing.assert_array_equal(squeezed[hinge], rest[hinge])
                self.assertTrue(((squeezed[outer, :3] - rest[outer, :3]) @ axis < -0.004).all())
                self.assertTrue(((squeezed[outer, :3] - (0.370, 0, 0.577)) @ axis > 0).all())
                np.testing.assert_allclose(np.linalg.norm(squeezed[:, 3:6], axis=1), 1, atol=1e-6)

    def test_paddle_fingers_open_around_the_outer_blade_edge_from_the_stock_grip(self):
        number = 27
        team = team_for(number)
        axis = np.array((112, 0, 50)) / np.hypot(112, 50)
        hub = (0.370, 0, 0.577)
        for side, blade, fingers in zip((-1, 1), steering_paddles(), paddle_fingers(number), strict=True):
            static = _Mesh()
            arm(static, side, team.base, team.trim)
            stock = static.finish()[-len(fingers.rest) :]
            np.testing.assert_array_equal(fingers.vertices(0, 0), stock)

            tips = (side * stock[:, 1] < 0.105) & ((stock[:, :3] - hub) @ axis < 0.011)
            opened = fingers.vertices(0.5, 0)
            self.assertTrue(tips.any())
            self.assertTrue((side * opened[tips, 1] > (side * blade.rest[:, 1]).max()).all())
            self.assertTrue(((opened[tips, :3] - hub) @ axis > 0.025).all())
            np.testing.assert_allclose(np.linalg.norm(opened[:, 3:6], axis=1), 1, atol=1e-6)

    def test_paddle_finger_pads_stay_sewn_and_follow_the_blade(self):
        axis = np.array((112, 0, 50)) / np.hypot(112, 50)
        up = np.array((-axis[2], 0, axis[0]))
        hub = (0.370, 0, 0.577)
        for side, blade, fingers in zip((-1, 1), steering_paddles(), paddle_fingers(27), strict=True):
            _, first, duplicates = np.unique(
                fingers.rest[:, :3], axis=0, return_index=True, return_inverse=True
            )
            for pull in np.linspace(0, 1, 9):
                with self.subTest(side=side, pull=pull):
                    posed = fingers.vertices(1, pull)[:, :3]
                    np.testing.assert_array_equal(posed, posed[first[duplicates]])
                    # Use the plane of the actual blade's forward face.
                    vertices = blade.vertices(pull)
                    far = vertices[(side * vertices[:, 1] > 0.06) & (vertices[:, 3:6] @ axis > 0.9)]
                    for finger in np.split(posed, 2):
                        height = (finger - hub) @ up
                        distance = (finger - far[0, :3]) @ far[0, 3:6]
                        self.assertTrue(
                            (
                                (side * finger[:, 1] > 0.085)
                                & (side * finger[:, 1] < 0.105)
                                & (height > 0.008)
                                & (height < 0.047)
                                & (np.abs(distance) < 0.001)
                            ).any()
                        )

    def test_paddle_fingers_preserve_their_sections_and_clear_the_blade(self):
        local_rings = np.array([_finger_rings(*finger) for finger in _PADDLE_FINGERS])
        wheel_rings = _wheel_finger_points(local_rings)
        samples = np.linspace(0, 1, 17)
        poses = [(reach, 0) for reach in samples] + [(1, pull) for pull in samples[1:]]
        weights = np.array([(a, b, 4 - a - b) for a in range(5) for b in range(5 - a)]) / 4
        for number in (27, None):
            for side, blade, fingers in zip(
                (-1, 1), steering_paddles(), paddle_fingers(number), strict=True
            ):
                points = (wheel_rings * (0.001, side * 0.001, 0.001)).astype("f4")
                indices = {tuple(p): i for i, p in enumerate(fingers.rest[:, :3])}
                rings = np.array([indices[tuple(p)] for p in points.reshape(-1, 3)])
                alloy = np.isin(blade.rest[:, -1], np.array((0.48, 0.29, 0.26), dtype="f4"))
                grip = fingers.rest if number is not None else fit_gp_wheel(fingers.rest)
                stock = grip[rings, :3].reshape(points.shape)
                stock_lengths = np.linalg.norm(np.diff(stock.mean(axis=-2), axis=1), axis=-1)
                stock_widths = np.linalg.norm(stock - np.roll(stock, 1, axis=-2), axis=-1)
                for reach, pull in poses:
                    with self.subTest(number=number, side=side, reach=reach, pull=pull):
                        posed = fingers.vertices(reach, pull)
                        lever = blade.vertices(pull)[alloy]
                        if number is None:
                            posed = fit_gp_wheel(posed)
                            lever = fit_gp_wheel(lever)
                        sections = posed[rings, :3].reshape(points.shape)
                        lengths = np.linalg.norm(np.diff(sections.mean(axis=-2), axis=1), axis=-1)
                        widths = np.linalg.norm(sections - np.roll(sections, 1, axis=-2), axis=-1)
                        np.testing.assert_allclose(lengths, stock_lengths, atol=1e-6)
                        np.testing.assert_allclose(widths, stock_widths, atol=1e-6)

                        # The actual moving blade is a convex solid. At least
                        # one outward face must exclude each patch sample.
                        planes = np.column_stack(
                            (lever[:, 3:6], np.sum(lever[:, :3] * lever[:, 3:6], axis=1))
                        )
                        planes = np.unique(planes.round(6), axis=0)
                        patches = (weights @ posed[:, :3].reshape(-1, 3, 3)).reshape(-1, 3)
                        distances = patches @ planes[:, :3].T - planes[:, 3]
                        self.assertGreaterEqual(distances.max(axis=1).min(), -1e-6)

    def test_field_blades_and_fingers_stay_in_sync_across_damage_and_repair(self):
        class Buffer:
            def __init__(self, vertices):
                self.vertices = vertices.copy()
                self.size = vertices.nbytes
                self.writes = 0

            def write(self, vertices, *, offset=0):
                first = offset // self.vertices.strides[0]
                self.vertices[first : first + len(vertices)] = vertices
                self.writes += 1

        def mesh(vertices, dynamic=False):
            if dynamic:
                buf = Buffer(vertices)
                return (buf, None, buf)
            return (None, None)

        def body(gpu, pose):
            return next(parts(gpu, pose, 0))[0][0]

        gp = Car(0, 0, 0)
        gp.fit_engine(DF89)
        gp.fit_gears(GearSetup(paddles=True))
        for pose in (Pose.sample(2, Car1989(0, 0, 0, number=9)), Pose.sample(0, gp)):
            with self.subTest(vintage=pose.vintage):
                gpu = SimpleNamespace(bodies={}, _mesh=mesh, grid_cache=None)
                self.assertTrue(pose.paddles)
                buf = body(gpu, pose)
                rest = buf.vertices.copy()
                body(gpu, pose)
                self.assertEqual(buf.writes, 0)

                fingers = paddle_fingers(pose.number if pose.vintage else None)[1]
                arm_rest = (
                    shift_arm(pose.number).rest if pose.vintage else gp_paddle_arms()[1]
                )
                blade_count = sum(len(blade.rest) for blade in steering_paddles())
                right_fingers = slice(-blade_count - len(fingers.rest), -blade_count)
                np.testing.assert_array_equal(rest[right_fingers], arm_rest[-len(fingers.rest) :])
                reaching = replace(pose, paddle_reach=(0.0, 0.5))
                self.assertIs(body(gpu, reaching), buf)
                expected = rest.copy()
                opened = fingers.vertices(0.5, 0)
                expected[right_fingers] = opened if pose.vintage else fit_gp_wheel(opened)
                np.testing.assert_array_equal(buf.vertices, expected)
                body(gpu, reaching)
                self.assertEqual(buf.writes, 1)

                right = replace(pose, paddle_pull=(0.0, 1.0))
                self.assertIs(body(gpu, right), buf)
                changed = (buf.vertices[:, :3] != rest[:, :3]).any(axis=1)
                self.assertGreater(changed.sum(), 0)
                self.assertTrue((rest[changed, 1] > 0).all())
                self.assertEqual(buf.writes, 3)
                body(gpu, right)
                self.assertEqual(buf.writes, 3)

                both = replace(right, paddle_pull=(0.8, 1.0))
                body(gpu, both)
                self.assertEqual(buf.writes, 5)
                pulled = buf.vertices.copy()
                body(gpu, replace(both, front=2))
                np.testing.assert_array_equal(buf.vertices[rest[:, 0] < 0.6], pulled[rest[:, 0] < 0.6])
                body(gpu, both)
                np.testing.assert_array_equal(buf.vertices, pulled)
                body(gpu, reaching)
                np.testing.assert_array_equal(buf.vertices, expected)
                body(gpu, pose)
                np.testing.assert_array_equal(buf.vertices, rest)
                uploads = buf.writes
                body(gpu, pose)
                self.assertEqual(buf.writes, uploads)
                action = gesture("protest", 0.6, PROTEST_TIME)
                body(gpu, replace(pose, gesture=action))
                moved = (buf.vertices[:, :3] != rest[:, :3]).any(axis=1)
                self.assertTrue(moved.any())
                self.assertTrue((rest[moved, 1] < 0).all())
                body(gpu, pose)
                np.testing.assert_array_equal(buf.vertices, rest)
                self.assertIsNot(body(gpu, replace(pose, paddles=False)), buf)
