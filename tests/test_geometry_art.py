"""Vehicle alignment reaches the race renderer and the garage camera together."""

import pickle
import unittest
from dataclasses import replace
from math import atan2, pi, radians
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.car_mesh import wheel_mesh
from downforce.geometry import Geometry
from downforce.inspection import FRONT, Bench, Inspection
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.suspension import factory
from downforce.terrain import Terrain
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


class GeometryArtTests(unittest.TestCase):
    def setUp(self):
        self.spec = Geometry(-350, -200, 700, -35, 20)
        self.setup = replace(factory(), geometry=self.spec)
        self.car = Car(35, 40, 0)
        self.car.fit_suspension(self.setup)

    def test_mirrored_wheel_lean_and_heading(self):
        pose = Pose.sample(0, self.car)
        _, *wheels = transforms(pose)
        for wheel, camber, steer in zip(
            wheels, (-3.5, 3.5, -2, 2), (-0.35, 0.35, 0.2, -0.2), strict=True
        ):
            self.assertAlmostEqual(atan2(wheel[1, 0], wheel[0, 0]), radians(steer))
            self.assertAlmostEqual(atan2(wheel[2, 1], wheel[2, 2]), radians(camber))
        # A negative setting leans the tops of both wheels inwards.
        self.assertGreater(wheels[0][1, 2], 0)
        self.assertLess(wheels[1][1, 2], 0)

    def test_loaded_turn_updates_the_spindles_but_wheel_spin_does_not(self):
        self.car.vx = 48
        track = FlatTrack()
        for _ in range(30):
            self.car.step(1 / 120, 0, 0.4, 0.4, track)
        pose = Pose.sample(0, self.car)
        self.assertEqual(pose.alignment, self.car.alignment)
        self.assertNotEqual(pose.alignment, self.spec.sample(pose.steering))
        _, *wheels = transforms(replace(pose, heading=0, wheel_spin=0))
        _, *spinning = transforms(replace(pose, heading=0))
        for i, wheel in enumerate(wheels):
            angle = pose.alignment[i]
            self.assertAlmostEqual(atan2(wheel[1, 0], wheel[0, 0]), angle.steer)
            self.assertAlmostEqual(
                atan2(wheel[2, 1], wheel[2, 2]), (-1) ** i * angle.camber
            )
            np.testing.assert_allclose(wheel[:, 1], spinning[i][:, 1])

    def test_tilted_patches_follow_banking_even_when_spinning(self):
        y, x = np.mgrid[:128, :128] * 0.5 + 0.25
        road = Terrain(
            SimpleNamespace(
                width=64, height=64, layers={"height": 8 + 0.13 * x - 0.06 * y}
            )
        )
        self.car.heading, self.car.steering = pi / 7, radians(22)
        for wet in (False, True):
            pose = Pose.sample(0, self.car, road, wet=wet)
            for spin in (0, 1.3, pi, 5.55):
                frame = replace(pose, wheel_spin=spin)
                _, *wheels = transforms(frame)
                loaded_wheels(frame, wheels)
                for i, wheel in enumerate(wheels):
                    # Recover the road normal and deform the shoulder as in placeVertex().
                    qx, qz, signed, drop = wheel[3]
                    self.assertLess(signed, 0)
                    r2 = qx * qx + qz * qz
                    up = np.array([2 * qx, 1 - r2, 2 * qz]) / (1 + r2)
                    xyz = wheel_mesh(i < 2, wet=wet)[:, :3].copy()
                    height = xyz @ up - signed
                    t = np.clip((height + 0.15 * signed) / (-0.24 * signed), 0, 1)
                    xyz[:, 1] *= 1 - 1.65 * drop / signed * (1 - t * t * (3 - 2 * t))
                    xyz += np.outer(np.maximum(drop + signed - xyz @ up, 0), up)
                    x, y, z = (xyz @ wheel[:3, :3].T + wheel[:3, 3]).T
                    clearance = z - road.sample(x, y)
                    self.assertGreater(clearance.min(), -0.0001)
                    self.assertGreater((clearance < 0.0001).sum(), 15)

    def test_damaged_corners_keep_their_own_support(self):
        pose = replace(Pose.sample(0, self.car), puncture="FL", rear=2)
        _, *loaded = transforms(pose)
        loaded_wheels(pose, loaded)
        _, *free = transforms(pose)
        for i in (0, 3):
            np.testing.assert_array_equal(loaded[i], free[i])
        for i in (1, 2):
            self.assertLess(loaded[i][3, 2], 0)

    def test_preview_steer_and_caster_reach_both_inspection_bays(self):
        page = Inspection(suspension=(self.setup, None), steer=10)
        page.key(pg.K_3)
        page.key(pg.K_l)
        self.assertEqual((page.angle, page.tilt), FRONT)
        page.key(pg.K_d)
        preview, stock = pickle.loads(pickle.dumps(Bench(page))).poses
        self.assertAlmostEqual(stock.steering, radians(15))
        self.assertFalse(stock.alignment)
        self.assertEqual(preview.alignment, self.spec.sample(radians(15)))
        self.assertLess(preview.alignment[0].camber, radians(-3.5))
        self.assertGreater(preview.alignment[1].camber, radians(-3.5))
        for key, limit in ((pg.K_d, 25), (pg.K_a, -25), (pg.K_z, 0)):
            for _ in range(12):
                page.key(key)
            self.assertEqual(page.steer, limit)
        self.assertEqual(self.setup.geometry, self.spec)
