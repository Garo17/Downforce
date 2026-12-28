"""Camera changes and feedback from the fixed-step driving sessions."""

import math
import os
import pickle
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.draw import H, W, font
from downforce.drive import TestSession as Solo
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.trackside import Trackside
from downforce.trails import Trails, airborne
from downforce.vehicle import Car


class DrivingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits/High_Tor.png")
        cls.terrain = Terrain(cls.track)
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        self.car = Car(*self.track.spawn)
        self.car.vx = 30 * math.cos(self.car.heading)
        self.car.vy = 30 * math.sin(self.car.heading)
        self.traces = Trails(self.track)

    def test_skid_patches_are_under_the_loaded_axle_and_survive_restart(self):
        t, c = self.traces, self.car
        c.slip = 0.8
        for _ in range(5):
            c.x += c.vx / 120
            c.y += c.vy / 120
            t.capture(0, c, 1, True)
        patches = t.patches()
        self.assertLess(sum(len(data) for _, data in patches), 1024)
        pose = Pose.sample(0, c, self.terrain)
        self.assertGreater(pose.z, 0)
        wheels = t.axles[0]
        t.restart()
        self.assertFalse(t.patches())
        self.assertFalse(t.axles)
        # The wheels may straddle two atlas tiles. Check both the incremental
        # update and the full replay sent to a replacement graphics worker.
        atlas = t.atlas
        for update in (patches, t.patches(restore=True)):
            for a, b in wheels:
                col, u = divmod(a, atlas.metres)
                row, v = divmod(b, atlas.metres)
                x, y = atlas.origin(int(col), int(row))
                i, j = x + 1 + int(u * atlas.ppm), y + 1 + int(v * atlas.ppm)
                # The centre can fall in a lighter streak. Check that the
                # strongest part of each contact patch is still close by.
                for (left, top, w, h), data in update:
                    if left <= i < left + w and top <= j < top + h:
                        pixels = np.frombuffer(data, np.uint8).reshape(h, w)
                        x, y = i - left, j - top
                        self.assertGreater(pixels[y, x], 80)
                        self.assertGreater(pixels[max(0, y - 2) : y + 3, x].max(), 180)
                        break
                else:
                    self.fail("No rubber under wheel")

    def test_diagonal_tyre_marks_are_feathered_and_seamless_at_tile_corners(self):
        t = self.traces
        atlas = t.atlas
        a, b = pg.Vector2(219.43, 47.77), pg.Vector2(220.57, 48.23)
        t._mark(a, b, 0.29, 220)
        self.assertEqual(len(t.tiles), 4)
        x, y = 220 // atlas.metres, 48 // atlas.metres
        for i in (-1, 0):
            left = t.tiles[x - 1, y + i]
            right = t.tiles[x, y + i]
            np.testing.assert_array_equal(left[:, -2:], right[:, :2])
            top = t.tiles[x + i, y - 1]
            bottom = t.tiles[x + i, y]
            np.testing.assert_array_equal(top[-2:], bottom[:2])
        self.assertGreater(len(np.unique(left)), 10)
        old = t.patches(restore=True)
        t._mark(a, b, 0.29, 150)
        self.assertEqual(old, t.patches(restore=True))
        # A pass in the other direction may fill a pale streak but can
        # never lighten any of the existing rubber.
        t._mark(b, a, 0.29, 150)
        for (_, before), (_, after) in zip(old, t.patches(restore=True), strict=True):
            self.assertTrue(np.all(np.frombuffer(after, "u1") >= np.frombuffer(before, "u1")))

    def test_streaks_follow_distance_and_survive_subdivision(self):
        start, end = pg.Vector2(220.5, 47), pg.Vector2(223.5, 47)
        self.traces._mark(start, end, 0.29, 220, phase=127.25)
        split = Trails(self.track)
        for i in range(12):
            a = start + (i / 4, 0)
            split._mark(a, a + (0.25, 0), 0.29, 220, phase=127.25 + i / 4)
        (tile,) = self.traces.tiles.values()
        (other,) = split.tiles.values()
        np.testing.assert_array_equal(tile, other)
        # Run through the strip seam. Darkness changes both along the
        # wheel path and between neighbouring bands inside the tyre.
        pixels = self.traces.atlas.ppm
        mid = 1 + int(3 * pixels)
        band = tile[mid - 3 : mid + 3, int(pixels) : int(3 * pixels)].astype(float)
        self.assertGreater(np.ptp(band.mean(axis=0)), 35)
        self.assertGreater(np.ptp(band.mean(axis=1)), 35)
        self.assertGreater(abs(np.diff(band, axis=0)).mean(), abs(np.diff(band, axis=1)).mean())

    def test_rotating_software_view_uses_the_same_mark_without_consuming_updates(self):
        track_map = pg.Surface((525, 340))
        track_map.fill((100, 100, 100))
        with patch("downforce.scenery.landscape", return_value=(track_map, 1)):
            cam = Camera(self.track, (240, 240))
        cam.trails = self.traces
        cam.zoom = 32
        c = self.car
        c.x, c.y, c.heading = 220, 48, 0.4
        c.vx = c.vy = 0
        start, end = pg.Vector2(219.5, 47.8), pg.Vector2(220.5, 48.2)
        self.traces._mark(start, end, 0.29, 220)
        frame = pg.Surface(cam.size)
        cam.draw(frame, c)
        values = []
        for t in np.linspace(0, 1, 20):
            point = cam.screen(start.lerp(end, t))
            values.append(frame.get_at((round(point.x), round(point.y))).r)
        self.assertLess(max(values), 90)
        self.assertLess(np.mean(values), 75)
        self.assertEqual(track_map.get_at((220, 48)).r, 100)
        self.assertTrue(self.traces.patches())

    def test_shift_emission_is_timed_and_runoff_depends_on_the_wheel(self):
        t, c = self.traces, self.car
        t.capture(0, c, 1, False)
        c.rpm = 8700
        c.shift(1)
        t.capture(0, c, 1.02, False)
        self.assertEqual(t.emissions[7][1], 1)
        t.capture(0, c, 1.3, False)
        self.assertEqual(t.emissions[7][1], 0)
        self.assertGreater(t.emissions[7][2], 0)
        c.heading = 0
        c.vx = 23
        with patch.object(self.track, "surface_at", side_effect=lambda x, y: int(y >= c.y)):
            t.capture(0, c, 2.0, False)
        self.assertEqual(t.emissions[7], (1, 0, 0, 0))
        view = self.camera()
        pose = Pose.sample(0, c, self.terrain, elapsed=2)
        vertices = []
        airborne(vertices, view, pose, self.terrain, t.emissions[7])
        self.assertTrue(vertices)
        self.assertTrue(np.isfinite(vertices).all())

    def camera(self):
        with patch("downforce.scenery.landscape", return_value=(None, 1)):
            camera = Camera(self.track, (W, H))
        return Trackside(camera, [Pose.sample(0, self.car, self.terrain)], 0, (W, H), self.terrain)

    def test_broadcast_camera_keeps_car_and_climbing_road_in_view(self):
        for i in range(0, len(self.track.route), 25):
            self.car.x, self.car.y = self.track.route[i]
            view = self.camera()
            self.assertLess(len(pickle.dumps(view)), 2200)
            x, y = view.screen(view.origin, 0.54)
            self.assertTrue(0.3 * W < x < 0.7 * W)
            self.assertTrue(0.4 * H < y < 0.65 * H)
            self.assertTrue(np.isfinite(view.matrix).all())

    @patch.dict(os.environ, DOWNFORCE_SOFTWARE="0")
    def test_device_loss_does_not_reset_clock_or_restart_camera_worker_every_frame(self):
        with patch("downforce.scenery.landscape", return_value=(pg.Surface((40, 40)), 1)):
            run = Solo(self.track, None, lambda time: None)
        run.tick(0.25, 1, 0, 0)
        before = run.car.x, run.timer.elapsed, run.elapsed, run.car.gear
        screen = pg.Surface((W, H))
        with patch("downforce.renderer3d.CircuitRenderer") as factory:
            factory.return_value.terrain = self.terrain
            factory.return_value.draw.side_effect = OSError("Device lost")
            run.draw(screen, True)
            run.draw(screen, True)
            factory.assert_called_once_with(self.track, grid_size=1)
            self.assertIn("Device lost", run.view_error)
            factory.return_value.close.assert_called_once()
            run.key(pg.K_x)
            run.draw(screen, True)
            self.assertEqual(factory.call_count, 2)
        self.assertEqual(before, (run.car.x, run.timer.elapsed, run.elapsed, run.car.gear))
