"""Tunnel geometry, renderer snapshots and inspection controls without a GL device."""

import pickle
import unittest
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pygame as pg

from downforce.aerodynamics import Wing
from downforce.car_mesh import body_mesh
from downforce.damage3d import parts
from downforce.ground_effect import Floor, FloorGrid, fit_floors
from downforce.inspection import Bench, Inspection, Showroom
from downforce.scene3d import Pose, transforms
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car


class TunnelArtTests(unittest.TestCase):
    def test_inspection_shows_proposed_engine_and_speed(self):
        for turbo in (False, True):
            era = EraGrid(1980, turbo)
            page = Inspection(ground=FloorGrid(1980, True), era=era, speed=180)
            self.assertEqual(page.engine, era.engines[0])
            self.assertEqual(page.peak, era.peak(0))
            self.assertEqual(page.wear, era.fatigue if turbo else 1)
            self.assertEqual(page.speed, 180)

    def test_skirt_generations_and_geometry(self):
        wing = Wing(3, 2, 2)
        widths = []
        for number, year in zip(range(7, 13), range(1977, 1983)):
            skirt = Floor(year, True).skirt
            original = body_mesh(number, 0, wing)
            mesh = body_mesh(number, 0, wing, skirt)
            self.assertIs(mesh, body_mesh(number, 0, wing, skirt))
            self.assertFalse(mesh.flags.writeable)
            np.testing.assert_array_equal(original, mesh[: len(original)])
            added = mesh[len(original) :]
            self.assertTrue(np.isfinite(added).all())
            np.testing.assert_allclose(np.linalg.norm(added[:, 3:6], axis=1), 1, atol=2e-6)
            self.assertAlmostEqual(added[:, 2].min(), 0.032)
            edge = added[:, 1].max()
            self.assertAlmostEqual(edge, -added[:, 1].min())
            widths.append(edge)
            # Full width between the tyres, tapering inboard behind the rear axle.
            self.assertGreater(edge, Car.HALF_TRACK)
            self.assertLess(np.abs(added[added[:, 0] < -Car.REAR, 1]).max(), 0.56)
        self.assertLess(widths[0], widths[1])
        self.assertLess(widths[3], widths[4])

    def test_field_adoption_and_flat_bottom_restore_the_original_mesh(self):
        cars = [Car(0, 0, 0) for _ in range(6)]
        for year, expected in (
            (1977, [None, None, "Flexible", "Flexible", None, None]),
            (1980, [None, None] + ["Sliding"] * 4),
            (1983, [None] * 6),
        ):
            fit_floors(cars, FloorGrid(year, False))
            poses = [Pose.sample(i, car) for i, car in enumerate(cars)]
            self.assertEqual([p.skirt for p in poses], expected)
        for i, car in enumerate(cars):
            self.assertEqual(Pose.sample(i, car), Pose.sample(i, Car(0, 0, 0)))

    def test_compression_does_not_allocate_another_body_or_move_contact_points(self):
        car = Car(0, 0, 0)
        car.fit_floor(Floor(1981, True))
        parked = Pose.sample(0, car)
        car.vx = 52
        car.floor_reading = car.floor.sample(car.speed)
        loaded = Pose.sample(0, car)
        a, *wheels = transforms(parked)
        b, *rolling = transforms(loaded)
        self.assertAlmostEqual(a[2, 3] + 0.032, 0.068)
        self.assertLess(b[2, 3], a[2, 3])
        np.testing.assert_array_equal(wheels, rolling)
        self.assertGreater(loaded.deflection[0], parked.deflection[0])
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: ("body", "shadow", Mock())
        for pose in (parked, loaded, replace(loaded, rear=-1), loaded):
            self.assertEqual(len(list(parts(gpu, pose, 0))), 7)
        self.assertEqual(gpu._mesh.call_count, 3)  # Body, helmet and articulated suspension.

    def test_inspection_toggle_and_comparison_survive_worker_round_trip(self):
        page = Inspection(ground=FloorGrid(1982, True, (0, 2)))
        page.key(pg.K_3)
        page.key(pg.K_u)
        view = pickle.loads(pickle.dumps(Bench(page)))
        self.assertTrue(view.under)
        self.assertLess(view.poses[0].heave, view.poses[1].heave)
        gpu = Mock(bodies={}, wheels=(object(), object()))
        gpu._mesh.side_effect = lambda data, dynamic=False: ("body", "shadow", Mock())
        room = Showroom(gpu)
        inverted = list(room.parts(view, 0))
        self.assertEqual(len(inverted), 15)
        self.assertLess(inverted[1][1][2, 2], 0)
        page.key(pg.K_r)
        self.assertFalse(Bench(page).under)
        page = Inspection(ground=FloorGrid(1983, False))
        page.key(pg.K_u)
        self.assertFalse(Bench(page).under)
