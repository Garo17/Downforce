"""The exterior, live feed and rear-view mirror share one aircraft and clock."""

import math
import pickle
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import helicopter_mesh as mesh
from downforce.drive import CAMERAS
from downforce.helicopter import Flight, HelicopterView
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera, change_view
from downforce.vehicle import Car

SIZE = (1280, 768)


class HelicopterTests(unittest.TestCase):
    def setUp(self):
        self.car = Pose.sample(0, Car(400, 120, 0))
        self.flight = Flight()
        self.terrain = SimpleNamespace(flat=True, sample=lambda x, y: 0.0)
        with patch("downforce.scenery.landscape", return_value=(None, 1)):
            self.cam = Camera(SimpleNamespace(adelaide=False), SIZE)

    def test_rotors_turn_at_fixed_hubs_and_pause_and_rewind_with_race(self):
        frame = self.flight.frame(self.car, self.terrain, -2)
        body, main, tail, lens = frame.transforms()
        for point, part in ((mesh.MAIN_HUB, main), (mesh.TAIL_HUB, tail), (mesh.CAMERA_PIVOT, lens)):
            np.testing.assert_allclose(part[:, 3], body @ (*point, 1), atol=0.0001)
        moving = self.flight.frame(self.car, self.terrain, -2 + 1 / 60)
        _, main2, tail2, _ = moving.transforms()
        self.assertGreater(np.linalg.norm(main2[:3, 0] - main[:3, 0]), 0.4)
        self.assertGreater(np.linalg.norm(tail2[:3, 1] - tail[:3, 1]), 1.5)
        paused = self.flight.frame(self.car, self.terrain, moving.elapsed)
        np.testing.assert_array_equal(paused.transforms(), moving.transforms())
        restart = self.flight.frame(self.car, self.terrain, -2)
        np.testing.assert_array_equal(restart.transforms(), frame.transforms())

    def test_stabilised_camera_tracks_new_subject_without_moving_the_aircraft(self):
        first = self.flight.frame(self.car, self.terrain)
        car = replace(self.car, x=391, number=12, heading=math.pi, speed=65)
        aircraft = self.flight.frame(car, self.terrain)
        np.testing.assert_array_equal(first.body, aircraft.body)
        lens = aircraft.lens
        ray = (car.x, car.y, car.z + 0.54) - lens[:3, 3]
        np.testing.assert_allclose(lens[:3, 1], ray / np.linalg.norm(ray), atol=1e-6)
        self.assertEqual(lens[2, 0], 0)
        poses = (self.car, car)
        for size in ((914, 434), SIZE):
            view = HelicopterView(self.cam, poses, 5, size, self.terrain, aircraft)
            self.assertEqual(view.angle, self.cam.angle)
            self.assertEqual(view.origin, (car.x, car.y))
            rays = view.matrix[[0, 1, 3]]
            np.testing.assert_allclose(np.linalg.solve(rays[:, :3], -rays[:, 3]), lens[:3, 3])
            screen = view.screen(view.origin, 0.54)
            self.assertTrue(all(0.37 < s / n < 0.63 for s, n in zip(screen, size, strict=True)))
            worker = pickle.loads(pickle.dumps(view))
            self.assertIsNone(worker._terrain)
            self.assertEqual(screen, worker.screen(view.origin, 0.54))
            self.cam.zoom *= 1.2
            closer = HelicopterView(self.cam, poses, 5, size, self.terrain, aircraft)
            self.assertAlmostEqual(closer.ppm, 1.2 * view.ppm)

    def test_camera_fork_follows_pan_but_pitch_rotates_about_the_bearings(self):
        for t in (0, 9, 19, 30):
            aircraft = self.flight.frame(self.car, self.terrain, t)
            fork, lens = aircraft.yoke(), aircraft.lens
            self.assertLess(lens[2, 1], -0.1)
            np.testing.assert_array_equal(fork[:3, 2], (0, 0, 1))
            np.testing.assert_allclose(fork[:3, :3].T @ fork[:3, :3], np.eye(3), atol=1e-6)
            for side in (-1, 1):
                axle = (0.28 * side, 0, 0, 1)
                np.testing.assert_allclose(fork @ axle, lens @ axle)

    def test_steep_crest_clears_the_physical_pod_sight_line(self):
        def ridge(x, y):
            return np.maximum(0, 48 - abs(x - 460))

        terrain = SimpleNamespace(flat=False, sample=ridge)
        lens = self.flight.frame(self.car, terrain).lens
        start = (self.car.x, self.car.y, self.car.z + 0.54)
        x, y, z = np.linspace(start, lens[:3, 3], 200).T
        self.assertTrue(np.all(z > ridge(x, y)))

    def test_car_spin_does_not_swing_the_aircraft_and_distant_cut_reacquires(self):
        first = self.flight.frame(self.car, self.terrain)
        car = replace(self.car, heading=math.pi, elapsed=1 / 60)
        second = self.flight.frame(car, self.terrain)
        self.assertLess(np.linalg.norm(first.body[:3, 3] - second.body[:3, 3]), 1)
        other = replace(car, number=16, x=3000, y=1900)
        shot = self.flight.frame(other, self.terrain)
        self.assertLess(math.dist(shot.body[:2, 3], (other.x, other.y)), 140)

    def test_camera_cycle_and_cockpit_passes_share_the_flight(self):
        renderer = CircuitRenderer.__new__(CircuitRenderer)
        renderer.terrain, renderer.flight = self.terrain, self.flight
        renderer.trails = renderer.mirror = None
        renderer._submit = Mock()
        surface = pg.Surface(SIZE)

        def draw(mode):
            return renderer.draw(surface, self.cam, (self.car,), 0, mode, 0, 0)

        cockpit = draw(3)
        mirror = renderer._submit.call_args_list[0].args[1]
        self.assertIs(mirror.aircraft, cockpit.aircraft)
        exterior = draw(change_view(self.cam, CAMERAS, 3, helicopter=True))
        np.testing.assert_array_equal(exterior.aircraft.body, cockpit.aircraft.body)
        self.assertTrue(surface.get_rect().collidepoint(exterior.screen(exterior.origin, exterior.altitude)))
        mode = change_view(self.cam, CAMERAS, 5, helicopter=True)
        self.assertEqual(mode, 5)
        self.assertFalse(hasattr(draw(mode), "aircraft"))
        self.assertEqual(change_view(self.cam, CAMERAS, mode), 1)
        self.assertEqual(change_view(self.cam, CAMERAS, 2), 5)
        self.assertFalse(self.cam.alongside)
