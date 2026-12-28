"""Live drivers vary smoothly without changing training inputs or driver state."""

import unittest
from itertools import pairwise
from unittest.mock import Mock

from downforce import driver_variation
from downforce.neural import Driver
from downforce.vehicle import Car


class DriverVariationTests(unittest.TestCase):
    def test_bounded_smooth_independent_channels(self):
        def readings(seed):
            return [
                driver_variation.command(seed, tick, (0.5, 0.5, -0.5))
                for tick in range(0, 1200, 4)
            ]

        samples = readings(0)
        self.assertNotEqual(samples, readings(1))
        self.assertEqual(samples, readings(0))
        for series in zip(*samples):
            factors = [abs(value) / 0.5 for value in series]
            self.assertTrue(0.95 <= min(factors) < 0.99)
            self.assertTrue(1.01 < max(factors) <= 1.05)
            # Even a swing from -5% to +5% takes several decisions.
            self.assertLess(max(abs(a - b) for a, b in pairwise(factors)), 0.02)
        for gas, brake, steer in samples:
            self.assertNotEqual(gas, brake)
            self.assertLess(steer, 0)

    def test_neutral_and_saturated_controls(self):
        command = driver_variation.command
        for tick in range(0, 240, 4):
            self.assertEqual(command(7, tick, (0, 0, 0)), (0, 0, 0))
            gas, brake, steer = command(7, tick, (1, 1, -1))
            self.assertTrue(0.95 <= gas <= 1)
            self.assertTrue(0.95 <= brake <= 1)
            self.assertTrue(-1 <= steer <= -0.95)

    def test_training_gets_exact_values_and_live_policy_varies_once_per_decision(self):
        sensed = (-0.4, 0.5, -0.2, 1, 0.3, 0.6)
        target = (0.8, 0.2, -0.4)

        def decision(seed=None):
            policy = Mock(return_value=target)
            driver = Driver(None, policy=policy, variation_seed=seed)
            driver.observe = Mock(return_value=sensed)
            car = Car(0, 0, 0)
            for _ in range(4):
                driver.controls(car)
            policy.assert_called_once()
            return policy.call_args.args[0], driver.command

        self.assertEqual(decision(), (sensed, target))
        inputs, controls = decision(42)
        self.assertEqual(inputs[3], sensed[3])
        for i, (raw, varied) in enumerate(zip(sensed + target, inputs + controls, strict=True)):
            if i != 3:  # Encoded gear
                self.assertNotEqual(raw, varied)
                self.assertTrue(0.95 <= varied / raw <= 1.05)
