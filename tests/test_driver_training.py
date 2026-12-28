import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np

from downforce import app, neural
from downforce.driver_learning import circuit_key
from downforce.track import Track
from tools import driver_training, train_rival

CIRCUIT = Path(__file__).resolve().parents[1] / "circuits" / "Sandwort.png"


class DriverTrainingTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("cupy"), "Requires optional CuPy")
    def test_cuda_fitting_produces_equivalent_controls(self):
        try:
            gpu = train_rival._cuda_backend()
        except (ImportError, OSError, RuntimeError) as exc:
            self.skipTest(str(exc))
        samples = np.random.default_rng(42).uniform(-1, 1, (65, 6)).astype("f")
        targets = train_rival.labels(samples).astype("f")
        controls = []
        for backend in (np, gpu):
            params = train_rival._fit(samples, targets, np.random.default_rng(1967), backend, 32)
            controls.append([neural.predict(sample, params=params) for sample in samples])
        np.testing.assert_allclose(controls[0], controls[1], atol=0.01)

    def test_available_cuda_fits_on_the_selected_backend(self):
        gpu = object()
        expected = object()
        with (
            patch.object(train_rival, "_cuda_backend", return_value=gpu),
            patch.object(train_rival, "_fit", return_value=expected) as fit,
        ):
            params = train_rival._train_weights(None, None, np.random.default_rng(1967), "auto", 2048)
        self.assertIs(params, expected)
        fit.assert_called_once()
        self.assertIs(fit.call_args.args[3], gpu)

    def test_cpu_and_late_cuda_fallback_start_with_the_same_random_state(self):
        def fit(_x, _y, rng, backend, _batch_size):
            values = rng.permutation(16)
            if backend is gpu:
                raise RuntimeError("CUDA stopped in mid-run")
            return values

        gpu = object()
        with (
            patch.object(train_rival, "_cuda_backend", return_value=gpu) as discover,
            patch.object(train_rival, "_fit", side_effect=fit) as optimise,
        ):
            cpu = train_rival._train_weights(None, None, np.random.default_rng(1967), "cpu", 512)
            discover.assert_not_called()
            retried = train_rival._train_weights(None, None, np.random.default_rng(1967), "cuda", 512)
        np.testing.assert_array_equal(retried, cpu)
        self.assertEqual(optimise.call_count, 3)
        self.assertIs(optimise.call_args.args[3], np)

    def test_player_track_uses_the_marked_start_and_direction(self):
        track = Track(CIRCUIT)
        anchor = track.route[len(track.route) // 2]
        track.set_start(*anchor, reverse=True)
        with tempfile.TemporaryDirectory() as folder, patch.object(train_rival, "train") as fit:
            output = Path(folder) / "Sandwort.npz"
            driver_training.main([
                "train", str(CIRCUIT), "--device", "auto", "--output", str(output),
                "--start", *(str(value) for value in anchor), "--reverse",
            ])
        options = fit.call_args.kwargs
        self.assertEqual(options["device"], "auto")
        self.assertEqual(options["output"], output)
        self.assertEqual(circuit_key(options["player_track"]), circuit_key(track))

    def test_play_binds_weights_to_profile_and_keeps_stock_profile_separate(self):
        self.addCleanup(neural.weights.cache_clear)
        params = neural.weights()
        with tempfile.TemporaryDirectory() as folder, patch.object(neural, "_local_weights", None):
            base = Path(folder)
            original = base / "first.npz"
            duplicate = base / "second.npz"
            updated = base / "updated.npz"
            for path, delta in ((original, 0), (duplicate, 0), (updated, 1)):
                np.savez(path, **{f"p{i}": part + delta for i, part in enumerate(params)})

            profiles = []

            def record(_args):
                profiles.append((app.data_dir(), neural.weights()[0]))

            with patch.object(app, "main", side_effect=record):
                for model in (original, duplicate, updated):
                    with patch.dict(os.environ, DOWNFORCE_HOME=folder):
                        driver_training.main(["play", str(model), "--software"])
            (first, standard), (second, _), (third, changed) = profiles
            self.assertEqual(first, second)
            self.assertNotEqual(first, third)
            self.assertEqual(first.parent, base / "trained-drivers")
            self.assertEqual(third.parent, first.parent)
            np.testing.assert_array_equal(standard, params[0])
            np.testing.assert_array_equal(changed, params[0] + 1)
