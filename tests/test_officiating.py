"""Evidence thresholds shared by Race Control and the pit wall."""

import unittest
from types import SimpleNamespace

from downforce.officiating import Offence, Officiating, wrong_way_motion
from downforce.track import Gate, LapTimer


class OfficiatingTests(unittest.TestCase):
    def test_motion_requires_longitudinal_speed(self):
        tangent = (1, 0)
        self.assertEqual(wrong_way_motion((0, 0), (-0.07, 0), tangent, 0.01), (0, False))
        self.assertEqual(wrong_way_motion((0, 0), (0, -0.1), tangent, 0.01), (0, False))
        self.assertEqual(wrong_way_motion((0, 0), (-0.1, 0), tangent, 0.01), (0.1, False))
        self.assertEqual(wrong_way_motion((0, 0), (0.1, 0), tangent, 0.01), (0, True))

    def test_one_warning_per_episode_then_immediate_black_flag(self):
        rules = Officiating(2)
        self.assertIsNone(rules.review(0, 14))
        self.assertEqual(rules.review(0, 1), Offence("Wrong-way driving", 1, False))
        self.assertIsNone(rules.review(0, 0))
        self.assertIsNone(rules.review(0, 29))
        self.assertEqual(rules.review(0, 1), Offence("Sustained wrong-way driving", 1, True))
        self.assertEqual(rules.strikes, [1, 0])

    def test_distinct_offences_count_towards_one_limit(self):
        rules = Officiating(2)
        self.assertEqual(rules.review(1, missed_checkpoint=True), Offence("Missed checkpoint", 1, False))
        self.assertEqual(rules.review(1, 15), Offence("Wrong-way driving", 2, False))
        self.assertIsNone(rules.review(1, forward=True))
        self.assertEqual(rules.review(1, 15), Offence("Wrong-way driving", 3, True))
        self.assertEqual(rules.strikes, [0, 3])

    def test_lap_timer_marks_only_real_checkpoint_misses(self):
        gates = tuple(Gate((x, 0), (1, 0), (x, -2), (x, 2)) for x in (0, 10, 20, 30))
        timer = LapTimer(SimpleNamespace(gates=gates))
        self.assertEqual(timer.step((-1, 0), (1, 0), 0.1), "start")
        self.assertEqual(timer.step((19, 0), (21, 0), 0.1), "invalid")
        self.assertTrue(timer.missed_checkpoint)
        timer.step((29, 0), (31, 0), 0.1)
        self.assertFalse(timer.missed_checkpoint)
        timer.step((-1, 0), (1, 0), 0.1)
        self.assertEqual(timer.step((-1, 0), (1, 0), 0.1), "invalid")
        self.assertTrue(timer.missed_checkpoint)
        self.assertEqual(timer.step((1, 0), (-1, 0), 0.1), "invalid")
        self.assertFalse(timer.missed_checkpoint)
