"""The incident mic stays at the scene as the selected racer drives away."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.acoustics import Listener, listen
from downforce.circuit_audio import distance
from downforce.circuit_data import circuit_inputs
from downforce.incident_camera import IncidentCamera
from downforce.track import Track
from downforce.vehicle import Car


class IncidentSoundTests(unittest.TestCase):
    def setUp(self):
        pose = SimpleNamespace(number=8, heading=0, x=65, y=69, z=48)
        job = SimpleNamespace(driver=1, arrival=15, side=1)
        scene = SimpleNamespace(elapsed=0, medical=(job,), responses=(), recoveries=())
        self.mic = IncidentCamera(pose, (1280, 720), scene, ()).mic
        self.focus = Car(8, 60, 0)
        self.passing = Car(84, 60, 0)

    def test_local_pan_and_absolute_time_of_flight(self):
        mic = self.mic
        np.testing.assert_allclose(mic.station, (60, 60, 3.2))
        self.assertAlmostEqual(mic.world_z, 51.2)
        local = Listener("trackside", mic.station, mic.bearing)
        self.passing.road_height = 48
        expected = math.hypot(24, 51.2 - (48 + 0.54))
        for height in (0, 48, 72):
            self.focus.road_height = height
            self.assertEqual(
                listen(self.focus, self.passing, listener=mic),
                listen(self.focus, self.passing, listener=local),
            )
            self.assertAlmostEqual(distance(self.focus, self.passing, mic), expected)

    def test_only_a_real_ridge_muffles_a_passing_car(self):
        track = Track.__new__(Track)
        track.cells = track.ground_cells = np.zeros((256, 256), np.uint8)
        track.width = track.height = 128
        track.wall_gap = None
        track.adelaide = False
        track.gates = track.decks = ()
        heights = np.full(track.cells.shape, 48.0)
        track.layers = {"height": heights}
        cam = SimpleNamespace(angle=0, overview=False)
        view = SimpleNamespace(classic=True, track=track, cam=cam)

        def sample():
            return circuit_inputs(view, self.mic, self.focus, [self.passing])

        # The selected car is down in a dip, away from the passing car.
        heights[:, :40] = 20
        data = sample()
        self.assertFalse(data["obstruction"])
        self.assertFalse(data["space"].hill.level)
        self.assertAlmostEqual(
            distance(self.focus, self.passing, self.mic, data["elevations"]),
            math.hypot(24, 2.66),
        )
        heights[:, 140:148] += 9
        self.assertEqual(sample()["obstruction"], {self.passing: 1})
