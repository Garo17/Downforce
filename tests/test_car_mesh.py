"""Geometry checks for the racing meshes. No OpenGL context is required."""

import unittest
from dataclasses import replace
from itertools import product
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.adelaide_grid import ENTRIES
from downforce.aerodynamics import Wing
from downforce.car_1989_mesh import livery
from downforce.car_mesh import body_mesh, wheel_mesh
from downforce.constructors_1989 import team_for
from downforce.damage3d import parts
from downforce.scene3d import Pose, transforms
from downforce.vehicle import Car


class CarMeshTests(unittest.TestCase):
    def check_mesh(self, data):
        self.assertEqual(data.dtype, np.float32)
        self.assertTrue(data.flags.c_contiguous)
        self.assertFalse(data.flags.writeable)
        self.assertTrue(np.isfinite(data).all())
        self.assertEqual(data.shape[1], 10)
        self.assertGreaterEqual(data[:, 6:].min(), 0)
        self.assertLessEqual(data[:, 6:].max(), 1)
        np.testing.assert_allclose(np.linalg.norm(data[:, 3:6], axis=1), 1, atol=2e-6)
        faces = data.reshape(-1, 3, 10)
        a, b, c = faces[:, :, :3].transpose(1, 0, 2)
        normals = np.cross(b - a, c - a)
        dot = (normals * faces[:, :, 3:6].mean(axis=1)).sum(axis=1)
        self.assertTrue((dot > 0).all(), "Zero-area face or inverted normal")

    def test_geometry_for_all_six_entries(self):
        for number in range(7, 13):
            with self.subTest(number=number):
                data = body_mesh(number, 0, Wing(2, 2, 2))
                self.check_mesh(data)
                self.assertIs(data, body_mesh(number, 0, Wing(2, 2, 2)))

    def test_df89_grid_keeps_team_colours_and_wheel_clearances(self):
        roofs = {}
        for number in ENTRIES:
            with self.subTest(number=number):
                body = body_mesh(number, 0, Car1989.wing)
                self.check_mesh(body)
                self.assertIs(body, body_mesh(number, 0, Car1989.wing))
                for rgb in livery(number):
                    self.assertTrue(np.isclose(body[:, 6:9] * 255, rgb).all(axis=1).any())
                x, y, z = body[:, :3].T
                roofs[number] = z.max()
                for axle, radius, width in ((Car.FRONT, 0.306, 0.15), (-Car.REAR, 0.344, 0.2)):
                    beside = np.abs(np.abs(y) - Car.HALF_TRACK) < width
                    radial = np.hypot(x[beside] - axle, z[beside] - radius)
                    self.assertGreater(radial.min(), radius)
        self.assertGreater(len(set(roofs.values())), 1)
        for n in range(7, 33, 2):
            self.assertEqual(roofs[n], roofs[n + 1])

    def test_df89_constructor_profiles_and_front_wheel_sweep(self):
        # Compare actual body surfaces independently of the numbers and paint.
        profiles = set()
        for number in range(7, 33, 2):
            team = team_for(number)
            self.assertIs(team, team_for(number + 1))
            pair = []
            for n in (number, number + 1):
                x, y, z = body_mesh(n, 0, Car1989.wing)[:, :3].T
                # Outside the turning vanes, between the floor and the mirrors.
                pod = (abs(y) > 0.47) & (abs(x) < 1.05) & (z > 0.08) & (z < 0.55)
                nose = (x > 1.75) & (abs(y) > 0.02) & (abs(y) < 0.18)
                self.assertAlmostEqual(x[nose].max(), team.nose.length)
                self.assertAlmostEqual(x[pod].max(), team.pods.inlet + 0.012)
                pair.append((x[nose].max(), x[pod].max(), z[pod].max(), z.max()))
                self.assertLessEqual(abs(y[x > 1.75]).max(), 0.75)
                self.assertLessEqual(abs(y[x < -1.1]).max(), 0.50)
                for angle in (-0.45, 0.45):
                    dx, dy = x - Car.FRONT, abs(y) - Car.HALF_TRACK
                    across = dx * np.sin(angle) + dy * np.cos(angle)
                    along = dx * np.cos(angle) - dy * np.sin(angle)
                    radial = np.hypot(along, z - 0.306)
                    self.assertFalse(((abs(across) < 0.15) & (radial < 0.306)).any(), n)
            self.assertEqual(*pair)
            profiles.add(pair[0])
        self.assertEqual(len(profiles), len(ENTRIES) // 2)

    def test_df89_tyre_variants_and_bent_axle_contact(self):
        pose = Pose.sample(0, Car1989(0, 0, 0))
        for front, wet, flat, hot in product((True, False), repeat=4):
            with self.subTest(front=front, wet=wet, flat=flat, hot=hot):
                tyre = wheel_mesh(front, wet, flat, hot, vintage=True)
                self.check_mesh(tyre)
                if not flat:
                    self.assertAlmostEqual(tyre[:, 1].max(), 0.15 if front else 0.20)
                struck = "FR" if front else "RR"
                p = replace(pose, front=2, rear=2, wet=wet, puncture=struck if flat else None)
                wheel = list(transforms(p))[2 if front else 4]
                height = tyre[:, :3] @ wheel[2, :3] + wheel[2, 3]
                self.assertAlmostEqual(height.min(), 0.0, delta=0.005)

    def test_df89_low_floor_clears_road_under_braking_and_roll(self):
        car = Car1989(0, 0, 0)
        body = body_mesh(7, 0, car.wing)
        car.vx = 57
        for car.pitch, car.roll in ((-0.055, 0.06), (-0.03, -0.086), (0.038, 0.04)):
            transform = next(transforms(Pose.sample(0, car)))
            height = body[:, :3] @ transform[2, :3] + transform[2, 3]
            self.assertGreater(height.min(), 0)

    def test_switching_eras_keeps_wheels_and_suspension_separate(self):
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: (
            (data, None, Mock()) if dynamic else (data, None)
        )
        old = Pose.sample(0, Car(0, 0, 0))
        new = Pose.sample(0, Car1989(0, 0, 0))
        classic = list(parts(gpu, old, 0))
        modern = list(parts(gpu, new, 0))
        self.assertIs(classic[1][0], gpu.wheels[0])
        for i in range(4):
            self.assertIs(modern[i + 1][0][0], wheel_mesh(i < 2, False, False, False, vintage=True))
        self.assertIsNot(classic[-1][0][0], modern[-1][0][0])
        self.assertIs(list(parts(gpu, old, 0))[-1][0][0], classic[-1][0][0])

    def test_ground_clearance_and_bare_body_extents(self):
        bare = body_mesh(7, 0, Wing())
        self.assertGreater(bare[:, 2].min(), 0)
        self.assertAlmostEqual(bare[:, 0].min(), -1.70, places=2)
        self.assertAlmostEqual(bare[:, 0].max(), 2.40, delta=0.01)
        self.assertLess(np.abs(bare[:, 1]).max(), Car.HALF_TRACK)
        self.assertIs(bare, body_mesh(7, 0, Wing(2, 0, 0)))

    def test_wheels_rotate_about_axle_without_changing_radius(self):
        for front, r, w in ((True, 0.306, 0.112), (False, 0.344, 0.160)):
            wheel = wheel_mesh(front)
            self.check_mesh(wheel)
            radius = np.hypot(wheel[:, 0], wheel[:, 2])
            self.assertAlmostEqual(radius.max(), r, places=6)
            self.assertAlmostEqual(wheel[:, 1].min(), -w, places=6)
            self.assertAlmostEqual(wheel[:, 1].max(), w, places=6)
            self.assertIs(wheel, wheel_mesh(front))

    def test_independent_axles_mounts_and_incidence(self):
        front = body_mesh(7, 0, Wing(2, 2, 0))
        rear = body_mesh(7, 0, Wing(2, 0, 2))
        low = body_mesh(7, 0, Wing(3, 2, 2))
        self.assertGreater(front[front[:, 0] > 2, 1].max(), 0.8)
        self.assertLess(rear[rear[:, 0] > 2, 1].max(), 0.3)
        self.assertGreater(rear[:, 2].max(), 1.33)
        tips = rear.reshape(-1, 3, 10)
        for side in (-1, 1):
            cap = tips[np.isclose(tips[:, :, 1], side * 0.975).all(axis=1)]
            self.assertTrue(len(cap) and (side * cap[:, :, 4] > 0.99).all())
        self.assertLess(low[:, 2].max(), 1.0)
        self.assertLess(low[:, 0].min(), rear[:, 0].min())
        self.assertGreater(body_mesh(7, 0, Wing(2, 0, 3))[:, 2].max(), rear[:, 2].max())
        np.testing.assert_array_equal(front, body_mesh(7, 0, Wing(2, 2, 0, 115)))

    def test_team_paint_and_unpainted_prototype(self):
        ordinary = body_mesh(7, 0, Wing(2, 0, 2))
        alloy = body_mesh(7, 0, Wing(1, 0, 2))
        alternate = body_mesh(7, 1, Wing(2, 0, 2))
        self.assertFalse(np.array_equal(ordinary[:, 6:], alloy[:, 6:]))
        self.assertFalse(np.array_equal(ordinary[:, 6:], alternate[:, 6:]))
        np.testing.assert_array_equal(ordinary[:, :6], alternate[:, :6])
        self.assertIs(body_mesh(9, 0, Wing()), body_mesh(9, 3, Wing()))
