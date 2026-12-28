"""Off-line deposits follow traffic and survive camera and worker changes."""

import math
import os
import pickle
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.adelaide_1989 import Car1989
from downforce.marbles_1989 import Marbles
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.stint import Stint
from downforce.track import ROAD, Track
from downforce.trails import Trails
from downforce.tyre_1989 import Scrub
from downforce.vehicle import Car
from downforce.wheel_data import Wheel


class Straight:
    width, height = 103, 46
    cells = np.ones((92, 206), "u1")

    def surface_at(self, x, y, z=None):
        return ROAD if 0 < x < self.width and 8 <= y < 34 else 0


def driver(side=0.4):
    car = Car1989(4, 20.5, 0)
    car.vx = 48
    car.wheels = [Wheel(48, 1650, side, 0.3)] * 4
    return car


def run(layer, car, frequency=120):
    for i in range(2 * frequency + 1):
        car.x = 4 + car.vx * (i / frequency)
        layer.capture(0, car)


def rebuild(snapshot, target=None):
    if snapshot.clear:
        target = np.zeros(snapshot.size[::-1], dtype="u1")
    for (x, y, w, h), data in snapshot.patches:
        target[y : y + h, x : x + w] = np.frombuffer(data, "u1").reshape(h, w)
    return target


class MarblesTests(unittest.TestCase):
    def test_passes_build_two_shoulders_and_traffic_clears_a_new_line(self):
        layer = Marbles(Straight())
        car = driver()
        run(layer, car)
        first = layer.density.copy()
        self.assertGreater(first[:19].sum(), 0)
        self.assertGreater(first[22:].sum(), 0)
        self.assertFalse(first[19:22].any())
        for _ in range(3):
            run(layer, car)
        self.assertGreater(layer.density.sum(), 2 * first.sum())
        self.assertFalse(layer.density[19:22].any())
        before = layer.density[23:26].sum()
        car.y += 4
        run(layer, car)
        self.assertLess(layer.density[23:26].sum(), before * 0.65)
        self.assertEqual(car.pickup, (0.0,) * 4)

    def test_sampling_does_not_depend_on_film_rate_or_connect_teleports(self):
        layer, other = Marbles(Straight()), Marbles(Straight())
        car = driver()
        run(layer, car, 120)
        run(other, car, 60)
        np.testing.assert_array_equal(other.density, layer.density)
        before = layer.density.copy()
        car.x = 2
        layer.capture(0, car)
        car.vx = 0
        layer.capture(0, car)
        np.testing.assert_array_equal(layer.density, before)

    def test_load_wear_road_edges_and_unavailable_contacts(self):
        light, hard = Marbles(Straight()), Marbles(Straight())
        run(light, driver(0))
        car = driver(1.3)
        car.tyre_scrub = Scrub()
        car.tyre_scrub.wear[:] = [0.88] * 12
        run(hard, car)
        self.assertGreater(hard.density.sum(), 2 * light.density.sum())
        layer = Marbles(Straight())
        car.y = 9.5
        run(layer, car)
        self.assertFalse(layer.density[:9].any())
        self.assertTrue(layer.density[11:].any())
        car.wheels = [Wheel(48, flat=True), Wheel(48, grass=True), Wheel(48, 0), Wheel(48, 0)]
        empty = Marbles(Straight())
        run(empty, car)
        self.assertFalse(empty.density.any())

    def test_tiles_round_trip_incremental_updates_and_reset(self):
        trails = Trails(Straight())
        car = driver()
        for tick in range(241):
            car.x = 4 + tick * 0.4
            trails.capture(0, car, tick / 120, False)
        layer = trails.marbles
        first = pickle.loads(pickle.dumps(layer.snapshot(True)))
        image = rebuild(first)
        np.testing.assert_array_equal(image, layer.density)
        self.assertFalse(layer.snapshot().patches)
        for tick in range(241, 246):
            car.x = 4 + tick * 0.4
            trails.capture(0, car, tick / 120, False)
        delta = layer.snapshot()
        self.assertFalse(delta.clear)
        self.assertTrue(delta.patches)
        self.assertLess(len(delta.patches), len(first.patches))
        self.assertTrue(np.any(image != layer.density))
        np.testing.assert_array_equal(rebuild(delta, image), rebuild(layer.snapshot(True)))
        self.assertTrue(trails.flight.snapshot(245 / 120))
        trails.restart()
        self.assertIsNone(trails.flight)
        self.assertIsNone(trails.marbles)
        trails.capture(0, Car(4, 20.5, 0), 0, False)
        self.assertIsNone(trails.flight)
        self.assertIsNone(trails.marbles)

    def test_fleet_uses_the_existing_gp_surface(self):
        trails = Trails(Straight())
        car = driver(1.2)
        surface = SimpleNamespace(grid=np.zeros((46, 103, 3), "f4"), scale=1)
        run_gp = SimpleNamespace(cars=[car], stints=[Stint(1, 20)], surface=surface)
        for i in range(110):
            car.x += 0.8
            trails.fleet(run_gp, (0,), i / 60)
        self.assertIsNone(trails.marbles)
        self.assertIs(trails.gp_surface, surface)
        self.assertTrue(trails.flight.snapshot(109 / 60))
        self.assertFalse(surface.grid.any())

    def test_classic_camera_follows_the_same_road_and_restart(self):
        track = Straight()
        trails = Trails(track)
        car = driver()
        for i in range(241):
            car.x = 4 + i * 0.4
            trails.capture(0, car, i / 120, False)
        target = pg.Surface((540, 320))
        camera = SimpleNamespace(
            origin=pg.Vector2(50, 20),
            middle=pg.Vector2(270, 160),
            ppm=15,
            angle=0.0,
        )
        camera.screen = lambda p: Camera.screen(camera, p)

        def frame():
            target.fill((116, 115, 114))
            trails.draw(target, camera)
            return pg.surfarray.array3d(target)[:, :, 0]

        first = frame()
        self.assertGreater((first < 50).sum(), 50)
        self.assertFalse((first[:, 145:175] < 50).any())
        camera.angle = 0.6
        self.assertFalse(np.array_equal(frame(), first))
        camera.angle = 0
        np.testing.assert_array_equal(first, frame())
        trails.restart()
        self.assertTrue((frame() == 116).all())

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_camera_and_mirror_share_world_positions_and_clear_on_restart(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        renderer = CircuitRenderer(track)
        self.addCleanup(renderer.close)
        camera = Camera(track, (914, 434))
        camera.zoom = 48
        trails = camera.trails = Trails(track)
        surface = pg.Surface(camera.size)
        car = Car1989(*track.spawn)
        pose = Pose.sample(0, car, renderer.terrain, elapsed=60)

        def frame(mode):
            renderer.draw(surface, camera, (pose,), 0, mode, 0, 0)
            return pg.surfarray.array3d(surface).astype("i2")

        clean = frame(1)
        frame(3)
        mirror = pg.surfarray.array3d(renderer.mirror).astype("i2")
        x, y, angle = track.spawn
        c, s = math.cos(angle), math.sin(angle)
        car.vx, car.vy = 45 * c, 45 * s
        car.wheels = [Wheel(45, 2050, 1.1, 0.5)] * 4
        for i in range(4):
            for j in range(120):
                car.x, car.y = x + c * (j - 60) * 0.4, y + s * (j - 60) * 0.4
                trails.capture(0, car, i + j / 120, False)
        # The first updated frame draws the mirror before the driver's view.
        cockpit = frame(3)
        self.assertGreater(
            np.count_nonzero(abs(mirror - pg.surfarray.array3d(renderer.mirror)) > 6), 100
        )
        loaded = frame(1)
        self.assertGreater(np.count_nonzero((clean - loaded) > 8), 500)
        np.testing.assert_allclose(frame(3), cockpit, atol=1)
        np.testing.assert_allclose(frame(1), loaded, atol=1)
        trails.restart()
        np.testing.assert_allclose(frame(1), clean, atol=1)
        trails.capture(0, car, 0, False)
        np.testing.assert_allclose(frame(1), clean, atol=1)
