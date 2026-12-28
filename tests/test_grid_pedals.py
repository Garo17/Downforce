"""Control responses from the packaged DF-89 pedal and gearbox network."""

import unittest

from downforce.grid_pedals import predict, weights


class GridPedalTests(unittest.TestCase):
    def test_launch_release_and_clear_straight(self):
        for attack in (False, True):
            for low in (0.92, 0.96, 1):
                inputs = (32, 0, 1, 0, attack, low, 0, 0, 0)
                self.assertEqual(predict(*inputs, -1 / 120), (0, 1, 0))
                gas, brake, shift = predict(*inputs, 0)
                self.assertGreater(gas, 0.43)
                self.assertLess(brake, 0.01)
                self.assertEqual(shift, 0)
            gas, brake, shift = predict(12, 76, 6, 0, attack, 1, 0, 0, 0, 30)
            self.assertGreater(gas, 0.98)
            self.assertLess(brake, 0.01)
            self.assertEqual(shift, 0)

    def test_pedals_react_to_traffic_speed_and_slip(self):
        inputs = (9, 20, 1, 1, True, 1)
        clear, following, emergency = (
            predict(*inputs, risk, 0, 0, 10) for risk in (0, 0.15, 0.95)
        )
        self.assertGreater(clear[0], following[0])
        self.assertLess(clear[1], following[1])
        self.assertLess(emergency[0], 0.01)
        self.assertGreater(emergency[1], 0.90)
        exit_gas = predict(*inputs, 0, 1, 0.05, 10)[0]
        slide_gas = predict(*inputs, 0, 1, 0.17, 10)[0]
        self.assertGreater(exit_gas, slide_gas + 0.25)
        # High-speed exits should still track the requested speed.
        for gear in (3, 4, 5, 6):
            gas, brake, _ = predict(1, 13 * gear, gear, 0, True, 1, 0, 1, 0, 10)
            self.assertAlmostEqual(gas, 0.30, delta=0.05)
            self.assertLess(brake, 0.02)
        gas, brake, _ = predict(-12, 70, 5, 0.3, True, 1, 0, 0, 0, 30)
        self.assertLess(gas, 0.01)
        self.assertGreater(brake, 0.95)

    def test_shift_hysteresis_and_gear_limits(self):
        def shift(speed, gear, attack):
            return predict(0, speed, gear, 0, attack, 1, 0, 0, 0, 10)[2]

        self.assertEqual(shift(30, 1, False), 1)
        self.assertEqual(shift(30, 1, True), 0)
        for attack in (False, True):
            for gear in range(1, 7):
                self.assertEqual(shift(0, gear, attack), -int(gear > 1))
                self.assertEqual(shift(95, gear, attack), int(gear < 6))
            self.assertEqual(shift(29, 1, attack), 0)
            self.assertEqual(shift(29, 2, attack), 0)
        self.assertTrue(all(not p.flags.writeable for p in weights()))
