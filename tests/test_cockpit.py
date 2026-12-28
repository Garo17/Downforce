"""Geometry and cockpit overlays can be tested without an OpenGL driver."""

import unittest
from dataclasses import replace
from math import pi
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.cockpit import Cockpit, instruments
from downforce.draw import H, W, font
from downforce.scene3d import Pose, transforms
from downforce.vehicle import Car


class CockpitTests(unittest.TestCase):
    def setUp(self):
        self.cam = SimpleNamespace(angle=0.0)
        self.car = Car(100, 200, 0.0)

    def test_eye_sees_nose_and_wheels_but_clips_driver(self):
        pose = Pose.sample(0, self.car)
        view = Cockpit(self.cam, [pose], 0, (W, H))
        self.assertEqual(self.cam.angle, view.angle)
        self.assertAlmostEqual(view.screen((101.5, 200), 0.51).x, W / 2)
        left = view.screen((101.42, 199.28), 0.31)
        right = view.screen((101.42, 200.72), 0.31)
        self.assertTrue(0 < left.x < W / 2 < right.x < W)
        self.assertTrue(H * 0.4 < left.y < H * 0.8)
        # In clip space, z < -w lies on the driver's side of the near plane.
        for local, clipped in [
            ((0.16, 0, 0.73), True),
            ((0.39, 0.43, 0.62), True),
            ((1.6, 0, 0.5), False),
        ]:
            _, _, z, w = view.matrix @ [100 + local[0], 200 + local[1], local[2], 1]
            self.assertEqual(z < -w, clipped)

    def test_chassis_pose_changes_view_of_world_but_not_nose(self):
        def sample():
            p = Pose.sample(0, self.car)
            v = Cockpit(self.cam, [p], 0, (W, H))
            clip = v.matrix @ next(transforms(p)) @ [1.1, 0.1, 0.52, 1]
            return clip / clip[3], v

        flat, first = sample()
        self.car.pitch, self.car.roll, self.car.heading = 0.13, 0.08, pi / 3
        hill, second = sample()
        np.testing.assert_allclose(flat, hill, atol=1e-5)
        self.assertGreater(second.sky_heading[1], first.sky_heading[1])
        self.assertNotEqual(first.eye, second.eye)

    def test_rear_camera_faces_back_without_rotating_main_view(self):
        poses = [Pose.sample(0, self.car)]
        front = Cockpit(self.cam, poses, 0, (W, H))
        rear = Cockpit(self.cam, poses, 0, (768, 160), rear=True)
        self.assertEqual(self.cam.angle, front.angle)
        self.assertLess(front.screen((92, 201)).x, 0)
        self.assertLess(rear.screen((108, 201)).x, 0)
        self.assertTrue(0 < rear.screen((92, 201)).x < 384)

    def test_head_sways_out_but_looks_into_the_corner_and_nods_under_braking(self):
        self.car.vx = 40
        for sign in (-1, 1):
            self.car._lat_g = sign * 1.5
            self.car._long_g = -sign
            pose = Pose.sample(0, self.car)
            view = Cockpit(self.cam, [pose], 0, (W, H))
            rays = view.matrix[[0, 1, 3]]
            x, y, _ = np.linalg.solve(rays[:, :3], -rays[:, 3])
            self.assertTrue(0 < sign * (x - 100.1) < 0.02)
            self.assertTrue(0 < sign * (200 - y) < 0.02)
            # Looking right and down shifts a distant reference left and up.
            shift = view.middle - view.screen((160, 200), 0.84)
            self.assertTrue(0 < sign * shift.x < 14)
            self.assertTrue(0 < sign * shift.y < 6)

    def test_head_motion_fades_at_low_speed_and_leaves_mirrors_fixed(self):
        rest = Pose.sample(0, self.car)
        loaded = replace(rest, lat_g=10, long_g=10)

        def view(pose, rear=False):
            return Cockpit(self.cam, [pose], 0, (W, H), rear=rear)

        np.testing.assert_array_equal(view(rest).matrix, view(loaded).matrix)
        slow = view(replace(loaded, speed=1))
        fast = replace(loaded, speed=70)
        forward = view(fast)
        self.assertTrue(0 < abs(slow.eye[1]) < abs(forward.eye[1]))
        np.testing.assert_array_equal(view(rest, True).matrix, view(fast, True).matrix)
        # Even a severe load must leave the DF-89 windscreen behind the near plane.
        _, _, z, w = forward.matrix @ [100.519, 200, 0.58, 1]
        self.assertLess(z, -w)

    def test_glass_is_reflected_and_controls_are_live(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
            self.addCleanup(font.cache_clear)
        mirror = pg.Surface((768, 160))
        mirror.fill((250, 0, 0), (0, 0, 384, 160))
        mirror.fill((0, 0, 250), (384, 0, 384, 160))
        out = pg.Surface((W, H))
        instruments(out, self.car, mirror, 0)
        self.assertGreater(out.get_at((130, 447)).b, 180)
        self.assertGreater(out.get_at((1150, 447)).r, 180)
        desk = pg.Surface((914, 434))
        instruments(desk, self.car, mirror, 5)
        self.assertGreater(desk.get_at((93, 205)).b, 180)
        self.assertGreater(desk.get_at((821, 205)).r, 180)
        before = pg.surfarray.array3d(out)
        self.car.rpm = 9800
        self.car.gear = 3
        self.car.vx = 44
        self.car.steering = 0.12
        out.fill((0, 0, 0))
        instruments(out, self.car, mirror, 0)
        diff = np.any(pg.surfarray.array3d(out) != before, axis=2)
        # Leave clearance for interpolation at the top edge of the rotated rim.
        self.assertFalse(diff[:, :470].any())
        self.assertGreater(diff[570:710, 560:680].sum(), 250)
        self.assertGreater(diff[300:980, 480:].sum(), 2000)
