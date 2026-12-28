"""The DF-89 launch follows the same clock when seeking or playing through."""

import unittest
from math import tau

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.pit_approach import SPIN_TIME, distance, lane_pose, rolling_wheel
from downforce.pit_effects import effects
from downforce.scene3d import Pose, transforms


class LaunchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.car = Pose.sample(0, Car1989(0, 0, 0))

    def test_brakes_hold_load_and_leave_time_for_the_rear_jack(self):
        # Only the last second shares the car's path with the rear jack.
        for t in np.linspace(-1, 0, 121):
            self.assertGreaterEqual(distance(t), -4.5 * t**2 - 1e-10)
        self.assertGreater(lane_pose(self.car, distance(-1), -1).speed, 8.6)
        self.assertLess(lane_pose(self.car, 0, 0).pitch, -0.018)
        self.assertLess(lane_pose(self.car, 0, 0).heave, 0)

    def test_rear_spin_builds_and_finds_grip_without_a_phase_jump(self):
        times = np.linspace(0, 2 * SPIN_TIME, 241)
        x = np.array([distance(t) for t in times])
        for corner, radius in ((0, 0.306), (2, 0.344)):
            phase = []
            for t, d in zip(times, x, strict=True):
                m = np.eye(4)
                rolling_wheel(m, lane_pose(self.car, d, t), corner)
                phase.append(np.arctan2(m[0, 2], m[2, 2]))
            extra = np.unwrap(phase) - x / radius
            if corner == 0:
                np.testing.assert_allclose(extra, 0, atol=1e-6)
            else:
                slip = np.gradient(extra, times)
                self.assertAlmostEqual(times[slip.argmax()], SPIN_TIME / 3, delta=0.005)
                self.assertLess(abs(slip[120]), 0.01)
                np.testing.assert_allclose(extra[times >= SPIN_TIME], 1.5 * tau, atol=1e-6)

    def test_heat_tracks_the_pipes_and_smoke_stays_at_the_box(self):
        def at(t):
            car = lane_pose(self.car, distance(t), t)
            return list(effects(car, t))

        self.assertFalse(at(-1) or at(0) or at(4))
        a, b = at(0.25), at(0.8)
        self.assertEqual([p.key for p in a], [("heat",)] * 2 + [("smoke",)] * 2)
        self.assertEqual([p.key for p in at(2)], [("heat",)] * 2)
        self.assertTrue(all(p.vertices is a[0].vertices for p in a + b))
        body = next(transforms(lane_pose(self.car, distance(0.8), 0.8)))
        for i, side in enumerate((-1, 1)):
            pipe = body[:3] @ (-1.60, side * 0.256, 0.251, 1)
            np.testing.assert_allclose(b[i].model[:3, 3], pipe)
            np.testing.assert_array_equal(a[i + 2].model[:3], b[i + 2].model[:3])
