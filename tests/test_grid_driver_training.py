"""Full-size 1989 controls, their practice teachers and learned corrections."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from downforce import grid_pedals, neural
from downforce.grid_policy import DRIVERS, DriverNet, drivers, load_drivers
from tools.train_grid_drivers import fit_car, forward, widen


class DriverControlTests(unittest.TestCase):
    def test_all_personal_hidden_layers_are_doubled_and_independent(self):
        models = drivers()
        self.assertEqual(set(models), set(range(7, 33)))
        for name, shape in (("pedals", (20, 96, 96, 2)), ("steering", (6, 80, 64, 3))):
            nets = [getattr(models[number], name)[-6:] for number in sorted(models)]
            inputs, first, second, outputs = shape
            for w, b, v, c, u, d in nets:
                self.assertEqual(w.shape, (inputs, first))
                self.assertEqual(v.shape, (first, second))
                self.assertEqual(u.shape, (second, outputs))
                self.assertEqual((b.size, c.size, d.size), shape[1:])
                self.assertTrue(np.any(u[second // 2 :]))
            for layer in (0, 2, 4):
                self.assertEqual(len({net[layer].tobytes() for net in nets}), 26)

    def test_widening_changes_controls_and_preserves_the_original_path(self):
        rng = np.random.default_rng(96)
        for base, outputs in ((grid_pedals.weights()[1:], 2), (neural.weights(), 1)):
            x = rng.uniform(-1, 1, (512, len(base[0]))).astype("f")
            targets = rng.uniform(0, 1, (len(x), outputs)).astype("f")
            trained = widen(base, x, targets, rng, epochs=4, strength=0.1)
            old = forward(base, x)[1]
            result = forward(trained, x)[1]
            self.assertGreater(
                np.max(abs(result[:, :outputs] - old[:, :outputs])), 1e-5
            )
            # Zeroing the new readout should reproduce the smaller network.
            trained[4][len(base[4]) :] = 0
            np.testing.assert_allclose(forward(trained, x)[1], old, atol=2e-5)

    def test_brake_gain_only_changes_the_braking_weights(self):
        data = np.random.default_rng(30).random((512, 29), dtype="f")
        base = DriverNet(grid_pedals.weights(), neural.weights())
        job = (30, data[:384], data[384:], base, 2, 0.05)
        plain, _ = fit_car((*job, 1.0))
        adjusted, _ = fit_car((*job, 1.05))
        plain.pedals[5][:, 1] *= 1.05
        for original, actual in zip(plain, adjusted, strict=True):
            for a, b in zip(original, actual, strict=True):
                np.testing.assert_array_equal(a, b)

    def test_reject_mixed_hidden_widths(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "drivers.npz"
        with np.load(DRIVERS, allow_pickle=False) as data:
            arrays = dict(data)
        arrays["s2"] = arrays["s2"][:, :40, :32]
        np.savez(path, **arrays)
        with self.assertRaisesRegex(ValueError, "driver weights"):
            load_drivers(path)
