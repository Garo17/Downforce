"""The nose fork and rear lever have different strokes but lift together."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange
from downforce.crew_tools import JACK_PIVOT
from downforce.front_jack import front_jack
from downforce.rear_jack import PIVOT, rear_jack


def _frame(operator, p):
    return {part.name.split("/")[-1]: part.model for part in operator((NAVY, True), WheelChange(p))}


class JackGeometryTests(unittest.TestCase):
    def test_pivots_stay_in_the_axles_through_both_strokes(self):
        for operator, pivot in ((front_jack, JACK_PIVOT), (rear_jack, PIVOT)):
            for phase in (*np.linspace(0.04, 0.11, 11), *np.linspace(0.90, 0.94, 11)):
                frame = _frame(operator, phase)
                for side in (-0.1, 0.1):
                    pin = (side, *pivot[1:], 1)
                    np.testing.assert_allclose(
                        frame["Lever"] @ pin, frame["Trolley"] @ pin, atol=1e-6
                    )

    def test_upright_front_fork_and_low_rear_stance_under_load(self):
        for phase in (0.22, 0.45, 0.69):
            front = _frame(front_jack, phase)
            rear = _frame(rear_jack, phase)
            # The nose operator can look over the front wheels without
            # standing a second body length away from the saddle.
            self.assertLess(front["torso"][0, 3] - front["Trolley"][0, 3], 1.45)
            self.assertGreater(front["head"][2, 3] - rear["head"][2, 3], 0.2)
            self.assertGreater(front["left_hand"][2, 3] - rear["left_hand"][2, 3], 0.25)
            self.assertGreater(rear["left_shoe"][1, 3] - rear["right_shoe"][1, 3], 0.55)
