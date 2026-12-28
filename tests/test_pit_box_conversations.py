"""The idle service crew can meet a teammate's gaze without moving any equipment."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, crew
from downforce.staff_attention import StaffAttention


def _frame(phase, now=None, **options):
    attention = None if now is None else StaffAttention(now, ())
    return {
        part.name: part.model
        for part in crew(
            WheelChange(phase), NAVY, True, True, attention=attention, **options
        )
    }


class PitBoxConversationsTests(unittest.TestCase):
    def test_fitters_and_gunners_turn_towards_their_same_side_partners(self):
        samples = (
            (-0.48, 0, "FL fitter", "RL fitter", {"schoolgirls": True}),
            (1.51, 10.5, "FL gun", "RL gun", {"tyres": False}),
            (-0.48, 11.9, "FR fitter", "RR fitter", {}),
        )
        for phase, now, front, rear, options in samples:
            with self.subTest(front=front, now=now):
                neutral = _frame(phase, **options)
                visible = _frame(phase, now, **options)
                for worker, partner in ((front, rear), (rear, front)):
                    head = visible[f"{worker}/head"]
                    direction = visible[f"{partner}/head"][:2, 3] - head[:2, 3]
                    direction /= np.linalg.norm(direction)
                    self.assertGreater(head[:2, 1] @ direction, 0.9)
                    self.assertGreater(
                        (head[:2, 1] - neutral[f"{worker}/head"][:2, 1]) @ direction,
                        0.06,
                    )
                for name, model in visible.items():
                    if name.endswith("/head"):
                        np.testing.assert_array_equal(
                            model[:3, 3], neutral[name][:3, 3]
                        )
                    else:
                        np.testing.assert_array_equal(model, neutral[name])

    def test_crew_stop_talking_during_car_movements_and_service(self):
        for phase in (-0.20, 0.15, 0.50, 0.85, 1.15):
            with self.subTest(phase=phase):
                neutral = _frame(phase)
                visible = _frame(phase, 0)
                for name, model in visible.items():
                    np.testing.assert_array_equal(model, neutral[name])

    def test_seek_back_to_a_conversation_reproduces_the_same_pose(self):
        first = _frame(-0.48, 0)
        later = _frame(-0.48, 4)
        seeked = _frame(-0.48, 0)
        for name in ("FL fitter/head", "RL fitter/head"):
            self.assertFalse(np.array_equal(first[name], later[name]))
            np.testing.assert_array_equal(first[name], seeked[name])
