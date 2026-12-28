"""Arrival signals, gaze and bracing before the DF-89 service begins."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange
from downforce.front_jack import front_jack
from downforce.pit_chief import _chief


def _pose(operator, seconds):
    parts = operator((NAVY, True), WheelChange(seconds / 7))
    return {part.name.split("/")[-1]: part.model for part in parts}


class ArrivalGuideTests(unittest.TestCase):
    def test_chief_turns_the_palm_before_full_extension_and_rocks_back(self):
        guide, turn, stop, brace = (_pose(_chief, t) for t in (-1.0, -0.62, -0.44, -0.1))
        self.assertLess(guide["right_hand"][2, 1], 0.3)
        self.assertGreater(turn["right_hand"][2, 1], 0.95)
        self.assertGreater(stop["right_hand"][2, 3] - turn["right_hand"][2, 3], 0.13)
        self.assertGreater(stop["right_hand"][2, 3] - guide["right_hand"][2, 3], 0.40)
        self.assertGreater(brace["head"][0, 3] - stop["head"][0, 3], 0.10)
        for shoe in ("left_shoe", "right_shoe"):
            np.testing.assert_array_equal(guide[shoe], brace[shoe])
        # Absorb the movement at the elbow without taking the board away.
        np.testing.assert_allclose(stop["left_hand"][:3, 3], brace["left_hand"][:3, 3], atol=0.01)

    def test_jack_checks_saddle_reacquires_car_and_flexes_into_the_advance(self):
        waiting, check, approach, catch, recover = (
            _pose(front_jack, t) for t in (-2.4, -1.86, -1.43, -0.18, 0.22)
        )
        self.assertLess(check["head"][2, 1], -0.35)
        self.assertGreater(approach["head"][2, 1], -0.09)
        self.assertLess(catch["head"][2, 1], -0.45)
        self.assertLess(approach["torso"][2, 3], waiting["torso"][2, 3] - 0.035)
        self.assertLess(catch["torso"][2, 3], recover["torso"][2, 3] - 0.06)
        for key in ("left_shoe", "right_shoe", "Saddle", "Lever"):
            np.testing.assert_array_equal(waiting[key], approach[key])

    def test_continuous_motion_through_braking_and_first_lift(self):
        for operator in (_chief, front_jack):
            previous = _pose(operator, -2.5)
            for tick in range(-149, 28):
                pose = _pose(operator, tick / 60)
                for key in ("head", "left_hand", "right_hand"):
                    step = pose[key][:3, 3] - previous[key][:3, 3]
                    self.assertLess(np.linalg.norm(step), 0.04, (key, tick))
                # Every link keeps its original length through the weight transfer.
                axes = np.array(list(pose.values()))[:, :3, :3]
                np.testing.assert_allclose(np.linalg.det(axes), 1.0, atol=2e-6)
                previous = pose
