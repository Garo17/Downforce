"""Launch, merge and first upshift in the 1989 pit lane."""

import unittest

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.pit_approach import (
    FAST_LANE,
    SHIFT_END,
    SHIFT_START,
    distance,
    lane_pose,
)
from downforce.pit_audio import _launch_89
from downforce.pit_traffic import traffic
from downforce.scene3d import Pose
from downforce.strategy import EXIT


class PitExitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.car = Pose.sample(0, Car1989(0, 0, 0))
        cls.times = np.linspace(0, EXIT, 481)
        cls.poses = [lane_pose(cls.car, distance(t), t, 7) for t in cls.times]
        cls.xy = np.array([(p.x, p.y) for p in cls.poses])
        cls.velocity = np.gradient(cls.xy, cls.times, axis=0)
        cls.speed = np.linalg.norm(cls.velocity, axis=1)

    def test_accelerates_into_a_clear_fast_lane(self):
        at_43 = np.interp(43, self.xy[:, 0], self.speed) * 3.6
        self.assertLess(abs(at_43 - 95), 5)
        self.assertGreater(self.speed[-1] * 3.6, 110)
        self.assertGreater(self.poses[-1].x, 60)
        self.assertEqual(self.poses[-1].y, FAST_LANE)
        self.assertEqual(self.poses[-1].heading, 0)
        for t, car in zip(self.times, self.poses, strict=True):
            others = [
                p.model[:2, 3] for p in traffic(7 + t, export=True) if p.name.endswith("/Car")
            ]
            self.assertEqual(len(others), 2)
            for x, y in others:
                if abs(car.y - y) < 2.5:
                    self.assertGreater(abs(car.x - x), 10, t)

    def test_merge_stays_within_combined_grip(self):
        # Account for acceleration and steering at the same time.
        wing = Car1989.wing
        acceleration = np.gradient(self.velocity, self.times, axis=0)
        drag = np.array([wing.drag(v) for v in self.speed])
        aero = np.array([wing.front_force(v) + wing.rear_force(v) for v in self.speed])
        grip = (9.81 + aero / Car1989.MASS) * Car1989.TYRE_GRIP
        tyres = acceleration + self.velocity * (drag / self.speed / Car1989.MASS)[:, None]
        self.assertLess(np.max(np.linalg.norm(tyres, axis=1) / grip), 1)

    def test_squat_and_engine_follow_clutch_and_upshift(self):
        launch = lane_pose(self.car, distance(0.19), 0.19, 7)
        self.assertGreater(launch.pitch, 0.024)
        self.assertLess(launch.heave, -0.007)
        self.assertLess(lane_pose(self.car, distance(3.5), 3.5, 7).pitch, 0.005)
        before, during, after = [
            _launch_89(t / EXIT, 2020)
            for t in (SHIFT_START, (SHIFT_START + SHIFT_END) / 2, SHIFT_END)
        ]
        self.assertEqual((before[2], after[2]), (1, 2))
        self.assertGreater(before[3], after[3] + 1000)
        self.assertLess(during[4], min(before[4], after[4]) - 0.3)
        self.assertGreater(after[0], before[0])
