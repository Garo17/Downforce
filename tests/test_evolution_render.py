"""The same driven surface reaches the GPU in dry and wet sessions."""

import math
import os
import pickle
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.grand_prix import GrandPrix
from downforce.identity import current
from downforce.practice import Practice
from downforce.renderer3d import CircuitRenderer
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.storm import Conditions
from downforce.timed_runs import TimedRun
from downforce.track import Track


class SurfaceRendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        cls.practice = Practice(cls.track)

    def test_session_images_are_immutable_and_independent_of_water(self):
        for run in (
            TimedRun(self.practice, 34),
            TimedRun(self.practice, 34, qualifying=True, weather="rain"),
            GrandPrix(self.practice, 3, 34),
        ):
            clean = Conditions.sample(run, 0)
            self.assertFalse(clean.deposits)
            canvas = np.zeros((2, 5, 3), dtype="u1")
            canvas[1, 4] = (80, 52, 183)
            run.surface = SimpleNamespace(nx=5, ny=2, scale=0.25, pixels=canvas.tobytes)
            used = Conditions.sample(run, 0)
            canvas.fill(0)
            self.assertEqual(used, pickle.loads(pickle.dumps(used)))
            self.assertEqual(used.deposits, ((5, 2), 0.25, bytes(27) + bytes((80, 52, 183))))
            self.assertEqual(used.film, clean.film)
            self.assertEqual(used.wakes, clean.wakes)

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_three_local_layers_are_visible_and_clear_on_a_fresh_track(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        renderer = CircuitRenderer(self.track)
        self.addCleanup(renderer.close)
        cam = Camera(self.track, (914, 434))
        cam.up = True
        dst = pg.Surface(cam.size)
        gp = GrandPrix(self.practice, 3, 34)
        poses = tuple(Pose.sample(i, car, renderer.terrain) for i, car in enumerate(gp.cars))

        def frame(data):
            renderer.draw(dst, cam, poses, 0, 1, 0.0, current().paint, data)
            return pg.surfarray.array3d(dst).astype(np.int16)

        fresh = Conditions.sample(gp, 0)
        baseline = frame(fresh)
        # An odd width checks unpack alignment. A local patch also catches
        # swapped rows, inverted Y and accidental use of the water scale.
        scale = 0.8
        nx = math.ceil(self.track.width * scale) | 1
        ny = math.ceil(self.track.height * scale)
        canvas = np.zeros((ny, nx, 3), dtype="u1")
        x, y = int(poses[0].x * scale), int(poses[0].y * scale)
        gp.surface = SimpleNamespace(nx=nx, ny=ny, scale=scale, pixels=canvas.tobytes)
        for channel in range(3):
            canvas.fill(0)
            canvas[max(y - 16, 0) : y + 16, max(x - 16, 0) : x + 16, channel] = 255
            state = Conditions.sample(gp, 0)
            painted = frame(state)
            self.assertGreater((baseline - painted).mean(), 0.12)
            self.assertLess(np.abs(baseline - frame(fresh)).mean(), 0.005)
            self.assertLess(np.abs(painted - frame(state)).mean(), 0.005)
