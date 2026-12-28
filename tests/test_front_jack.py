"""Foot plants, support and leverage through the DF-89 service."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import PAD
from downforce.crew_motion import WheelChange
from downforce.front_jack import front_jack
from downforce.rear_jack import rear_jack


def _pose(operator, phase):
    return {p.name.split("/")[1]: p.model for p in operator((NAVY, True), WheelChange(phase))}


class JackOperatorTests(unittest.TestCase):
    def test_supported_steps_without_sliding_a_planted_shoe(self):
        # Cover the approach and the independent exit at video frame rate.
        for operator in (front_jack, rear_jack):
            previous = {}
            for frame in (*range(-60, 55), *range(365, 505)):
                pose = _pose(operator, frame / 420)
                planted = {
                    key: foot
                    for key, foot in pose.items()
                    if key.endswith("_shoe") and foot[2, 3] < 1e-7
                }
                self.assertTrue(planted, (operator, frame))
                for key in previous.keys() & planted.keys():
                    np.testing.assert_allclose(planted[key], previous[key], atol=1e-6)
                previous = planted
                lengths = [
                    np.linalg.norm(m[:3, 1])
                    for name, m in pose.items()
                    if name.endswith(("arm", "thigh", "shin"))
                ]
                np.testing.assert_allclose(lengths, 1, atol=0.02)

    def test_weight_transfer_leaves_the_trolley_locked(self):
        for operator in (front_jack, rear_jack):
            left, right = (_pose(operator, phase) for phase in (0.29, 0.67))
            for key in ("left_shoe", "right_shoe", "Trolley", "Saddle", "Lever"):
                np.testing.assert_array_equal(left[key], right[key])
            self.assertGreater(abs(left["torso"][1, 3] - right["torso"][1, 3]), 0.06)
            self.assertLess(left["torso"][2, 3], _pose(operator, 0.04)["torso"][2, 3])

    def test_nose_support_until_release(self):
        for phase in np.linspace(0.052, 0.929, 51):
            pose = _pose(front_jack, phase)
            pad = pose["Saddle"] @ (*PAD, 1)
            np.testing.assert_allclose(pad[:3], (2.28, 0, WheelChange(phase).lift), atol=1e-6)

    def test_operators_brace_before_the_car_drops(self):
        for operator in (front_jack, rear_jack):
            waiting, braced = (_pose(operator, p) for p in (0.68, 0.88))
            self.assertLess(braced["torso"][2, 3], waiting["torso"][2, 3] - 0.05)
            for key in ("left_shoe", "right_shoe", "Lever", "Saddle"):
                np.testing.assert_array_equal(waiting[key], braced[key])

    def test_front_trolley_keeps_moving_through_the_sidestep(self):
        # The saddle leads the operator's hips out of the car's path.
        poses = [_pose(front_jack, tick / 420) for tick in range(420, 450)]
        lane = np.array([pose["Trolley"][1, 3] for pose in poses])
        self.assertGreater(np.diff(lane).min(), 0.005)
        self.assertGreater(lane[8], 1.10)
        self.assertGreater(lane[8] - poses[8]["torso"][1, 3], 0.40)
