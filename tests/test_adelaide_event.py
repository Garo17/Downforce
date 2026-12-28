"""On-track signals are snapshots of the race, including in the mirror."""

import math
import unittest
from types import SimpleNamespace

import numpy as np

from downforce.adelaide_event import (
    _MOTION,
    _POSTS,
    Signals,
    _gantry,
    _warning_posts,
    _wave,
)


def _race():
    timers = [SimpleNamespace(active=False, invalid=False, laps=0, next_gate=0) for _ in range(2)]
    return SimpleNamespace(timers=timers, laps=1, winner=None, elapsed=0.0)


class AdelaideEventTests(unittest.TestCase):
    def test_red_to_green_at_launch_then_dark(self):
        race = _race()
        for ticks in (360, 180, 1):
            signal = Signals.sample(race, ticks)
            self.assertEqual(signal.lights, "red")
            self.assertFalse(signal.chequered)
        self.assertEqual(Signals.sample(race, 0).lights, "green")
        race.elapsed = 10
        self.assertEqual(Signals.sample(race, 0).lights, "off")
        off, red, green = (_gantry(key) for key in ("off", "red", "green"))
        np.testing.assert_array_equal(off[:, :3], red[:, :3])
        np.testing.assert_array_equal(off[:, :3], green[:, :3])
        self.assertLessEqual(off[:, 6:9].max(), 1)
        self.assertGreater(red[:, 6].max(), 1)
        self.assertGreater(green[:, 7].max(), 1)

    def test_flag_on_valid_final_approach_and_for_following_finishers(self):
        race = _race()
        race.laps = 2
        leader = race.timers[1]
        leader.active = True
        self.assertFalse(Signals.sample(race, 0).chequered)
        leader.laps = 1
        leader.next_gate = 31
        self.assertFalse(Signals.sample(race, 0).chequered)
        leader.next_gate = 0
        self.assertTrue(Signals.sample(race, 0).chequered)
        leader.invalid = True
        self.assertFalse(Signals.sample(race, 0).chequered)
        leader.invalid = False
        race.active = (0,)  # a retirement cannot trigger a finish
        self.assertFalse(Signals.sample(race, 0).chequered)
        race.winner = 1
        self.assertTrue(Signals.sample(race, 0).chequered)

    def test_warning_precedes_hazard_including_at_timing_line(self):
        road = np.column_stack((np.arange(3780), np.zeros(3780)))
        sequence = sorted(_POSTS)
        for j, previous in enumerate(sequence):
            hazards = [SimpleNamespace(x=previous + 2, y=1)] * 2
            self.assertEqual(_warning_posts(road, False, hazards), {previous})
            self.assertEqual(
                _warning_posts(road, True, hazards), {sequence[(j + 1) % len(sequence)]}
            )
        line = [SimpleNamespace(x=0, y=2)]
        self.assertEqual(_warning_posts(road, False, line), {sequence[-1]})
        self.assertFalse(_warning_posts(road, False, ()))

    def test_forearm_and_fabric_animate_without_changing_the_draw_stride(self):
        frames = [_wave(math.tau * j / _MOTION, True) for j in range(_MOTION)]
        vertices = np.stack(frames)
        self.assertTrue(np.isfinite(vertices).all())
        self.assertGreater(np.ptp(vertices[:, :, 2], axis=0).max(), 1)
        yellow = _wave(0, False)
        np.testing.assert_array_equal(vertices[0, :, :3], yellow[:, :3])
        self.assertFalse(np.array_equal(vertices[0, :, 6:9], yellow[:, 6:9]))
