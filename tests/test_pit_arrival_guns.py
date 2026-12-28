"""Wheel-gun reactions to the car braking into the box."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, _at, _gun


def pose(index, seconds):
    parts = _gun(index, (NAVY, True), _at(0, 0), WheelChange(seconds / 7), True, False)
    return {part.name.partition("/")[2]: part.model for part in parts}


class GunArrivalTests(unittest.TestCase):
    def test_load_the_planted_leg_before_the_first_step(self):
        for index in range(4):
            waiting, braced = pose(index, -2.8), pose(index, -1.5)
            for shoe in ("left_shoe", "right_shoe"):
                np.testing.assert_allclose(waiting[shoe], braced[shoe], atol=1e-6)
            shift = braced["torso"][:3, 3] - waiting["torso"][:3, 3]
            self.assertLess(shift[0], -0.02)
            self.assertGreater(shift[1], 0.02)
            self.assertLess(shift[2], -0.05)
            self.assertLess(braced["Socket"][2, 3], waiting["Socket"][2, 3] - 0.02)

    def test_follow_the_wheel_then_face_the_hub_without_snapping(self):
        for index in range(4):
            frames = [pose(index, tick / 60) for tick in range(-120, 2)]
            gaze = np.stack([frame["head"][:3, 1] for frame in frames])
            # World -X points up the lane. The opposite pair work in a
            # frame rotated half a turn about the vertical.
            toward_car = gaze[:, 0] * (-1 if index % 2 == 0 else 1)
            self.assertGreater(toward_car[60], 0.74)
            self.assertGreater(toward_car[90], 0.42)
            self.assertLess(abs(toward_car[120]), 0.03)
            self.assertLess(gaze[120, 2], -0.3)
            self.assertLess(np.linalg.norm(np.diff(gaze, axis=0), axis=1).max(), 0.05)
            for name in ("head", "Socket", "left_hand", "right_hand"):
                path = np.stack([frame[name][:3, 3] for frame in frames])
                self.assertLess(np.linalg.norm(np.diff(path, axis=0), axis=1).max(), 0.05)
