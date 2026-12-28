"""The circuit cameras retain their near clips without cutting off the skyline."""

import math
import unittest
from unittest.mock import patch

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.cockpit import Cockpit
from downforce.scene3d import Pose, Projection
from downforce.scenery import Camera
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.trackside import Trackside
from downforce.vehicle import Car


class CameraDistanceTests(unittest.TestCase):
    def test_perspective_depth_from_the_car_to_the_horizon(self):
        track = Track(CIRCUIT)
        terrain = Terrain(track)
        with patch("downforce.scenery.landscape", return_value=(None, 1)):
            cam = Camera(track, (1280, 768))
        dx, dy = track._direction(950)
        car = Car(*track.route[950], math.atan2(dy, dx))
        poses = (Pose.sample(0, car, terrain),)
        for name, near, view in (
            ("chase", 0.25, Projection(cam, poses, 0, 1, 0, cam.size, terrain)),
            ("cockpit", 0.46, Cockpit(cam, poses, 0, cam.size, terrain)),
            ("mirror", 0.10, Cockpit(cam, poses, 0, (768, 160), terrain, rear=True)),
            ("trackside", 0.28, Trackside(cam, poses, 0, cam.size, terrain)),
        ):
            with self.subTest(camera=name):
                # The eye projects to x = y = w = 0. Probe the optical axis
                # on both sides of the former 620 m cutoff and out to the hills.
                rays = view.matrix[[0, 1, 3]]
                eye = np.linalg.solve(rays[:, :3], -rays[:, 3])
                depths = []
                for distance in (near * 0.9, near * 1.1, 619, 621, 2500, 20000):
                    point = eye - distance * np.asarray(view.eye)
                    x, y, z, w = view.matrix @ (*point, 1)
                    self.assertLess(max(abs(x), abs(y)), w)
                    depths.append(z / w)
                self.assertLess(depths[0], -1)
                self.assertGreater(depths[1], -1)
                self.assertTrue(np.all(np.diff(depths) > 0))
                self.assertLess(depths[-1], 1)
