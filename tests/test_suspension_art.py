"""The 3D chassis follows sprung motion while wheels stay on the rendered road."""

import pickle
import unittest
from dataclasses import replace
from math import atan
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.ground_effect import FloorGrid
from downforce.inspection import Bench, Inspection
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.suspension import Suspension, factory
from downforce.terrain import Terrain
from downforce.vehicle import Car
from tests.test_vehicle import FlatTrack


def ride(front, rear):
    base = factory()
    return Suspension(
        replace(base.front, height=front), replace(base.rear, height=rear)
    )


class SuspensionArtTests(unittest.TestCase):
    def test_ride_and_rake_survive_inspection_worker_transfer(self):
        pair = ride(20, 58), ride(84, 72)
        page = Inspection(ground=FloorGrid(1982, True), suspension=pair)
        page.key(pg.K_t)
        page.key(pg.K_3)
        view = pickle.loads(pickle.dumps(Bench(page)))
        first, second = view.poses
        self.assertLess(first.pitch, 0)
        self.assertGreater(second.pitch, 0)
        for pose, setup in zip(view.poses, pair):
            body, *wheels = transforms(pose)
            for axle, x in ((setup.front, Car.FRONT), (setup.rear, -Car.REAR)):
                point = body @ (x, 0, 0.032, 1)
                self.assertAlmostEqual(point[2], axle.height / 1000, delta=0.0002)
            self.assertAlmostEqual(wheels[0][2, 3], 0.306)
            self.assertAlmostEqual(wheels[2][2, 3], 0.344)

    def test_stock_entry_in_the_second_bay_stays_unchanged(self):
        ground = FloorGrid(1980, True, (0, 2))
        changed = Inspection(ground=ground, suspension=(ride(44, 58), None))
        stock = Inspection(ground=ground)
        changed.key(pg.K_3)
        stock.key(pg.K_3)
        a, b = Bench(changed).poses, Bench(stock).poses
        self.assertNotEqual(a[0].heave, b[0].heave)
        self.assertEqual(a[1], b[1])
        self.assertEqual(changed.floors, stock.floors)

    def test_dynamic_platform_and_tyre_loads_follow_real_braking(self):
        track = FlatTrack()
        car = Car(40, 40, 0)
        car.fit_floor(FloorGrid(1982, True).floors[0])
        car.fit_suspension(ride(42, 52))
        rest = Pose.sample(0, car)
        car.vx = 50
        for _ in range(30):
            car.step(1 / 120, 0, 0.8, 0.3, track)
        p = Pose.sample(0, car)
        self.assertLess(p.heave, rest.heave)
        self.assertLess(p.pitch, rest.pitch)
        self.assertGreater(abs(p.roll), 0.0001)
        for i, patch in enumerate(car.wheels):
            self.assertAlmostEqual(
                p.deflection[i], min(0.038, patch.load / (82000 if i < 2 else 102000))
            )
        body, *wheels = transforms(p)
        loaded_wheels(p, wheels)
        self.assertTrue(np.isfinite(body).all())
        for i, tyre in enumerate(wheels):
            radius = 0.306 if i < 2 else 0.344
            self.assertAlmostEqual(tyre[2, 3] + p.deflection[i], radius)

    def test_rake_is_added_to_stationary_terrain_attitude(self):
        y, x = np.mgrid[:128, :128] * 0.5 + 0.25
        terrain = Terrain(
            SimpleNamespace(
                width=64, height=64, layers={"height": 4 + 0.08 * x + 0.03 * y}
            )
        )
        car = Car(31, 32, 0)
        parked = Pose.sample(0, car, terrain)
        car.fit_suspension(ride(34, 70))
        p = Pose.sample(0, car, terrain)
        self.assertAlmostEqual(parked.pitch, atan(0.08), places=5)
        self.assertAlmostEqual(p.pitch, parked.pitch + car.suspension.pitch)
        self.assertAlmostEqual(p.roll, parked.roll)
        np.testing.assert_array_equal(
            list(transforms(p))[1:], list(transforms(parked))[1:]
        )
