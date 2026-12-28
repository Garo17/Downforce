"""The authored figure eight keeps its two crossing levels in gameplay."""

import unittest
from math import atan2
from pathlib import Path

import numpy as np

from downforce.app import list_circuits
from downforce.duel import resolve
from downforce.pack import grid
from downforce.scene3d import Pose
from downforce.terrain import Terrain, profile
from downforce.track import ROAD, RUNOFF, LapTimer, Track
from downforce.vehicle import Car


class DesignedTrackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = (
            Path(__file__).resolve().parents[1] / "circuits" / "Sussy_Circuit_II.json"
        )
        cls.track = Track(path)
        (cls.deck,) = cls.track.decks

    def test_available_with_six_car_grid_and_timed_figure_eight(self):
        track = self.track
        self.assertIn(track.path, list_circuits())
        self.assertAlmostEqual(track.length, 6541.82, places=2)
        self.assertEqual(len(grid(track)), 6)
        self.assertAlmostEqual(max(track.route_elevations), self.deck.bridge.height)
        self.assertGreater(max(profile(track)), self.deck.bridge.height * 0.95)
        timer = LapTimer(track)
        old = track.spawn[:2]
        for point, z in zip(
            track.route + track.route[:1], np.r_[track.route_elevations, 0], strict=True
        ):
            timer.step(old, point, 0.03, z)
            old = point
        self.assertEqual(timer.laps, 1)
        self.assertFalse(timer.invalid)

    def test_two_cars_at_crossing_stay_on_their_levels(self):
        track, deck = self.track, self.deck
        x, y = deck.point(0, 0)
        above = Car(x, y, atan2(deck.dy, deck.dx))
        above.road_height = deck.bridge.height
        below = Car(x, y, above.heading + 1.4)
        terrain = Terrain(track)
        self.assertEqual(track.surface_at(x, y, below.road_height), ROAD)
        self.assertEqual(track.surface_at(x, y, above.road_height), ROAD)
        self.assertEqual(Pose.sample(0, below, terrain).z, 0)
        self.assertEqual(Pose.sample(1, above, terrain).z, deck.bridge.height)
        self.assertFalse(resolve(track, above, below))
        off = deck.point(-deck.bridge.half_deck - 20, 0)
        self.assertEqual(track.surface_at(*off, below.road_height), RUNOFF)
        self.assertEqual(
            track.surface_at(*off, deck.elevation(-deck.bridge.half_deck - 20)), ROAD
        )

    def test_ramps_change_elevation_in_both_directions(self):
        track, deck = self.track, self.deck
        start, finish = -deck.bridge.extent - 2, deck.bridge.extent + 2
        for a, b in ((start, finish), (finish, start)):
            car = Car(*deck.point(a, 0), atan2(deck.dy, deck.dx))
            heights = []
            for s in np.linspace(a, b, 500):
                car.x, car.y = deck.point(s, 0)
                car.step(1 / 120, 0, 0, 0, track)
                heights.append(car.road_height)
            self.assertEqual(heights[0], 0.0)
            self.assertEqual(heights[-1], 0.0)
            self.assertAlmostEqual(max(heights), deck.bridge.height)

    def test_bridge_gate_ignores_the_other_level(self):
        track = self.track
        i = max(range(len(track.gates)), key=lambda j: track.gates[j].elevation)
        gate = track.gates[i]
        self.assertGreater(gate.elevation, 1)
        x, y = gate.center
        dx, dy = gate.forward
        old, new = (x - dx, y - dy), (x + dx, y + dy)
        timer = LapTimer(track)
        timer.active, timer.next_gate = True, i
        timer.step(old, new, 0.1, 0)
        self.assertEqual(timer.next_gate, i)
        timer.step(old, new, 0.1, gate.elevation)
        self.assertEqual(timer.next_gate, (i + 1) % len(track.gates))
