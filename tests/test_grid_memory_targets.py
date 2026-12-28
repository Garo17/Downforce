"""Supervised labels for traffic, steering, slide recovery and race pace."""

import unittest

import numpy as np

from downforce.grid_memory import Intent
from downforce.grid_senses import INPUTS
from tools.grid_memory_targets import targets


class TargetTests(unittest.TestCase):
    def setUp(self):
        self.x = np.zeros((48, 2, len(INPUTS)), dtype="f")
        self.act = np.zeros((48, 2, 9), dtype="f")

    def sensor(self, name):
        return self.x[..., INPUTS.index(name)]

    def labels(self):
        y = targets(self.x, self.act)
        self.assertEqual(y.shape, (48, 2, len(Intent._fields)))
        self.assertTrue(np.all((0 <= y[..., 11:]) & (y[..., 11:] <= 1)))
        return Intent(*np.moveaxis(y, 2, 0))

    def test_missing_rival_gap_requires_fresh_practice(self):
        with self.assertRaisesRegex(ValueError, "duel gap"):
            targets(self.x, self.act[..., :8])

    def test_release_behind_the_rival_is_distinct_from_a_completed_pass(self):
        self.act[:16, :, 5] = 1
        self.act[:16, :, 8] = 9, -9
        # The newly nearest car ahead must not change which rival was beaten.
        self.sensor("front_distance")[:] = 0.3
        y = self.labels()
        np.testing.assert_array_equal(y.abandon[:4, 0], 0)
        np.testing.assert_array_equal(y.abandon[4:16, 0], 1)
        np.testing.assert_array_equal(y.abandon[16:, 0], 0)
        np.testing.assert_array_equal(y.abandon[:, 1], 0)

    def test_emergency_needs_traffic_danger_and_hard_braking_together(self):
        self.act[6, :, 1] = 1
        self.sensor("front_distance")[:, 1] = 0.25
        self.sensor("time_to_collision")[:, 1] = 0.05
        self.sensor("braking_margin")[:, 1] = -0.10
        self.sensor("time_to_collision")[2, 1] = 1
        self.sensor("braking_margin")[3, 1] = 1
        y = self.labels()
        np.testing.assert_array_equal(y.emergency[:, 0], 0)
        self.assertEqual(y.emergency[0, 1], 1)
        self.assertEqual(y.emergency[2, 1], 0)
        self.assertEqual(y.emergency[3, 1], 0)
        self.assertEqual(y.emergency[7, 1], 0)

    def test_turn_in_and_unwinding_have_different_labels(self):
        self.act[0, :, 2] = -0.1, 0.3
        self.act[3, :, 2] = -0.3, 0.1
        y = self.labels()
        np.testing.assert_allclose(y.correction[0], [0.2, 0.2])
        np.testing.assert_array_equal(y.steering_aggression[0], [1, 0.5])

    def test_throttle_opening_only_during_recovery_and_never_from_future_history(self):
        self.sensor("speed")[:] = 40 / 80
        self.sensor("side_speed")[[0, -1], 0] = 5 / 4
        self.sensor("side_speed")[-1, 1] = 5 / 4
        self.act[15:17, :, 0] = 0.1
        self.act[3, :, 0] = 0.1
        y = self.labels()
        np.testing.assert_array_equal(y.throttle_recovery[0], [1, 0.5])
        np.testing.assert_array_equal(y.throttle_recovery[12], [1, 0.5])
        np.testing.assert_array_equal(y.throttle_recovery[13], [0.5, 0.5])

    def test_forecasts_are_limited_to_twelve_decisions(self):
        self.sensor("speed")[12] = 0.75, 1.05
        original = self.labels()
        np.testing.assert_array_equal(original.entry_speed[0], [0.75, 1])
        self.x[13:] = 1
        self.act[13:] = 1
        changed = self.labels()
        for a, b in zip(original, changed, strict=True):
            np.testing.assert_array_equal(a[0], b[0])
