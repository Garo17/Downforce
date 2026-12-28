"""Reproduce the shared neural driver from demonstrations on CPU or CUDA."""

import argparse
import os
import sys
import time
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from downforce.neural import DT, MODEL, Driver, Road
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


def labels(x):
    """Reference driver, adapted from the v0.1 film driver. Vectorised for
    counterfactual examples including emergency stops and recovery steering."""
    bearing, speed, delta, gear, load, risk = x.T
    v = (speed + 1) * 25
    lock = np.minimum(0.50, 0.052 + np.arctan(2.45 * 17 / (v * v + 50)))
    curvature = bearing / np.maximum(11, 0.70 * v)
    steer = np.clip((2.45 + 0.00415 * v * v) * curvature / lock, -0.96, 0.96)
    effort = delta * 16.5
    limit = np.array([0.425, 0.56, 0.68])[(gear + 1).astype(int)] * np.maximum(0.4, 1 - 0.53 * load)
    gas = np.clip(0.14 + effort * 0.065, 0, limit) * np.maximum(0, 1 - 2 * risk)
    brake = np.maximum(np.clip((-effort - 2.1) / 16.2, 0, 0.36), 0.65 * risk)
    return np.column_stack((steer, gas / 0.6, brake / 0.5))


def reference(obs):
    steer, gas, brake = labels(np.array([obs]))[0].tolist()
    return gas * 0.6, brake * 0.5, steer


def _demonstrate(track, pace):
    observations = []

    def demonstrate(obs):
        observations.append(obs)
        return reference(obs)

    driver = Driver(Road(track), pace, demonstrate)
    car = Car(*track.spawn)
    timer = LapTimer(track)
    seconds = min(900, max(180, 30 + track.length / 12))
    for _ in range(int(seconds / DT)):
        pos = car.x, car.y
        car.step(DT, *driver.controls(car), track)
        timer.step(pos, (car.x, car.y), DT, car.road_height)
        if timer.laps:
            break
    print(track.path.stem, "reverse" if track.reverse else "forward", "demo lap", timer.last, flush=True)
    return observations if timer.last is not None else []


def examples(rng, player_track=None):
    observations = []
    for name in ("Goldstone", "Mizuki"):
        track = Track(ROOT / "circuits" / f"{name}.png")
        for reverse, pace in ((False, 1.0), (True, 0.76)):
            track.set_start(*track.route[0], reverse=reverse)
            lap = _demonstrate(track, pace)
            if not lap:
                raise RuntimeError("No valid demonstration")
            observations.extend(lap)
    if player_track is not None:
        player_observations = _demonstrate(player_track, 1.0) + _demonstrate(player_track, 0.76)
        if not player_observations:
            raise ValueError(f"No valid demonstration on {player_track.path.stem}. Check its route and start.")
        # Give the selected layout more influence while keeping the originals
        # and the synthetic recovery and traffic examples.
        observations.extend(player_observations * 4)
    print(len(observations), "driving observations in the training set", flush=True)
    # Sample the rest of the observation space. The line follower seldom
    # spins out or encounters traffic during a solo demonstration.
    n = 42000
    v = rng.uniform(0, 55, n)
    gear = np.where(v < 24, -1, np.where(v < 35, 0, 1))
    steer = np.clip(rng.normal(0, 0.33, n) * (24 / (v + 4)), -1.98, 1.98)
    demand = np.clip(rng.normal(0, 0.8, n), -1, 1)
    load = rng.uniform(0, 1.6, n)
    risk = rng.uniform(0, 1, n) * (rng.random(n) < 0.32)
    x = np.vstack([observations, np.column_stack([steer, v / 25 - 1, demand, gear, load, risk])])
    x = np.concatenate([x, x * [-1, 1, 1, 1, 1, 1]]).astype(np.float32)
    return x, labels(x).astype(np.float32)


def _cuda_backend():
    import cupy

    if not cupy.is_available():
        raise RuntimeError("No compatible CUDA device")
    # Device discovery can succeed before a runtime or kernel fails to start.
    probe = cupy.ones((2, 2), dtype="f")
    (probe @ probe).sum().item()
    return cupy


class _CudaFit:
    """Batch operations that would otherwise launch several kernels per step."""

    def __init__(self, xp, params):
        self.weights = xp.concatenate([param.ravel() for param in params])
        self.first = xp.zeros_like(self.weights)
        self.second = xp.zeros_like(self.weights)
        self.params = []
        gradient_args = []
        gradient_select = []
        start = 0
        for i, param in enumerate(params):
            stop = start + param.size
            self.params.append(self.weights[start:stop].reshape(param.shape))
            gradient_args.append(f"raw float32 g{i}")
            gradient_select.append(f"i < {stop} ? g{i}[i - {start}] : ")
            start = stop
        # The six gradient arrays cover adjacent slices of the optimizer state.
        # Read them directly to avoid concatenating a gradient array each batch.
        gradient = "float g = " + "".join(gradient_select) + "0.0f;"
        self.adam = xp.ElementwiseKernel(
            ", ".join([*gradient_args, "float32 rate", "float32 variance_correction"]),
            "float32 p, float32 m, float32 s",
            gradient + """
            m = 0.9f * m + 0.1f * g;
            s = 0.999f * s + 0.001f * g * g;
            p -= rate * m / (sqrtf(s * variance_correction) + 1.0e-8f);
            """,
            "gp1_adam",
        )
        self.relu = xp.ElementwiseKernel(
            "float32 product, float32 bias", "float32 activation",
            "activation = fmaxf(product + bias, 0.0f);", "gp1_relu",
        )
        self.relu_gradient = xp.ElementwiseKernel(
            "float32 gradient, float32 activation", "float32 delta",
            "delta = activation > 0.0f ? gradient : 0.0f;", "gp1_relu_gradient",
        )
        self.output_delta = xp.ElementwiseKernel(
            "float32 product, float32 bias, float32 target, float32 scale", "float32 delta",
            "delta = (product + bias - target) * scale;", "gp1_output_delta",
        )

    def step(self, x, y, rate, correction):
        w, b, v, c, u, d = self.params
        h = self.relu(x @ w, b)
        k = self.relu(h @ v, c)
        dz = self.output_delta(k @ u, d, y, np.float32(1 / len(x)))
        dk = self.relu_gradient(dz @ u.T, k)
        dh = self.relu_gradient(dk @ v.T, h)
        grads = [x.T @ dh, dh.sum(0), h.T @ dk, dk.sum(0), k.T @ dz, dz.sum(0)]
        self.adam(*grads, rate, correction, self.weights, self.first, self.second)
        return dz


def _fit_cuda(x, y, rng, xp, batch_size, params):
    x, y = xp.asarray(x), xp.asarray(y)
    fit = _CudaFit(xp, [xp.asarray(param) for param in params])
    step = 0
    for epoch in range(100):
        order = xp.asarray(rng.permutation(len(x)))
        batch_x, batch_y = x[order], y[order]
        lr = 0.004 if epoch < 50 else (0.0015 if epoch < 84 else 0.0004)
        report = epoch % 10 == 9
        loss = 0
        for offset in range(0, len(x), batch_size):
            batch = slice(offset, offset + batch_size)
            step += 1
            rate = np.float32(lr / (1 - 0.9**step))
            correction = np.float32(1 / (1 - 0.999**step))
            data = batch_x[batch]
            delta = fit.step(data, batch_y[batch], rate, correction)
            if report:
                loss += xp.square(delta).sum(dtype=xp.float64) * len(data)**2
        if report:
            print(epoch + 1, "training RMSE", round((float(loss) / y.size) ** 0.5, 5), flush=True)
    return [xp.asnumpy(param) for param in fit.params]


def _fit(x, y, rng, xp, batch_size):
    print(f"Training with {'CPU' if xp is np else 'CUDA'}", flush=True)
    params = []
    for a, b in [(6, 40), (40, 32), (32, 3)]:
        params.extend([rng.normal(0, (1 / a) ** 0.5, (a, b)).astype("f"), np.zeros(b, "f")])
    if xp is not np:
        result = _fit_cuda(x, y, rng, xp, batch_size, params)
    else:
        result = _fit_cpu(x, y, rng, batch_size, params)
    if any(not np.isfinite(param).all() for param in result):
        raise ArithmeticError("Training produced non-finite weights")
    return result


def _fit_cpu(x, y, rng, batch_size, params):
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    w, b, v, c, u, d = params
    step = 0
    for epoch in range(100):
        order = rng.permutation(len(x))
        lr = 0.004 if epoch < 50 else (0.0015 if epoch < 84 else 0.0004)
        report = epoch % 10 == 9
        loss = 0
        for offset in range(0, len(x), batch_size):
            idx = order[offset : offset + batch_size]
            a = x[idx]
            h = np.maximum(0, a @ w + b)
            k = np.maximum(0, h @ v + c)
            error = k @ u + d - y[idx]
            if report:
                loss += np.square(error).sum(dtype=np.float64)
            dz = error / len(idx)
            dk = (dz @ u.T) * (k > 0)
            dh = (dk @ v.T) * (h > 0)
            grads = [a.T @ dh, dh.sum(0), h.T @ dk, dk.sum(0), k.T @ dz, dz.sum(0)]
            step += 1
            for p, m, s, g in zip(params, first, second, grads):
                m *= 0.9
                m += 0.1 * g
                s *= 0.999
                s += 0.001 * (g * g)
                p -= (lr / (1 - 0.9**step)) * m / (np.sqrt(s / (1 - 0.999**step)) + 1e-8)
        if report:
            print(epoch + 1, "training RMSE", round((float(loss) / y.size) ** 0.5, 5), flush=True)
    return params


def _train_weights(x, y, rng, device, batch_size):
    if device != "cpu":
        try:
            # Training data, permutations, and optimizer state remain on-device
            # between batches. Retry cleanly even after a late kernel failure.
            print("Starting CUDA.", flush=True)
            return _fit(x, y, deepcopy(rng), _cuda_backend(), batch_size)
        except Exception as exc:  # noqa: BLE001 - optional CUDA libraries raise vendor-specific errors
            print(f"CUDA training failed ({exc}). Restarting on CPU.", flush=True)
    return _fit(x, y, rng, np, batch_size)


def train(*, device="cpu", output=MODEL, player_track=None):
    start = time.perf_counter()
    rng = np.random.default_rng(1967)
    x, y = examples(rng, player_track)
    batch_size = 2048 if player_track is not None else 512
    fit_start = time.perf_counter()
    params = _train_weights(x, y, rng, device, batch_size)
    print(f"Network setup and fitting took {time.perf_counter() - fit_start:.2f}s.", flush=True)
    if output.suffix != ".npz":
        output = output.with_name(output.name + ".npz")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".npz", delete=False) as stream:
        temp = Path(stream.name)
    try:
        np.savez(temp, **{f"p{i}": p for i, p in enumerate(params)})
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    print(f"Trained on {len(x)} examples in {time.perf_counter() - start:.2f}s. Saved {output}")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    parser.add_argument("--output", type=Path, default=MODEL)
    options = parser.parse_args()
    train(device=options.device, output=options.output)
