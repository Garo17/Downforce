"""Distil the two DF-89 driving styles into a shared pedal and shift network."""

import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from downforce.adelaide_1989 import AttackDriver, Driver1989
from downforce.grid_pedals import MODEL, SHAPES
from downforce.performance_1989 import SIX_SPEED

STYLES = (Driver1989, AttackDriver)


def gearbox():
    """Fit signed shift margins. The hold logit wins between the two limits."""
    ratios = SIX_SPEED
    speed = np.linspace(0, 100, 201)
    x = np.column_stack((speed, np.ones_like(speed)))
    out = []
    for style in STYLES:
        for gear in range(1, 7):
            scores = np.zeros((len(speed), 3))
            scores[:, 0] = (
                ratios[gear - 1] * style.downshift - speed if gear > 1 else -1
            )
            scores[:, 2] = speed - ratios[gear] * style.upshift if gear < 6 else -1
            out.append(np.linalg.lstsq(x, scores, rcond=None)[0])
    return np.array(out)


def examples(rng, n):
    mode = rng.integers(12, size=n)
    gear = mode % 6 + 1
    attack = mode >= 6
    low = rng.choice([1.0, 0.96, 0.92], n)
    delta = np.clip(rng.normal(0, 9, n), -8, 6)
    load = rng.uniform(0, 1.6, n)
    risk = rng.random(n) ** 2 * (rng.random(n) < 0.50)
    push = rng.choice([0.55, 0.7, 0.95, 1.0], n) * (rng.random(n) < 0.4)
    slip = rng.uniform(0, 0.20, n)
    speed = rng.uniform(0, 70, n)
    hold = rng.random(n) < 0.035
    x = np.column_stack(
        (
            delta / 6,
            load,
            (1 - low) * 10,
            risk * 3,
            push,
            push * slip * 10,
            push * np.minimum(1, speed / 15),
            hold,
            np.eye(12)[mode],
        )
    )

    def setting(name):
        return np.where(attack, getattr(AttackDriver, name), getattr(Driver1989, name))

    limit = np.array([s.throttle[1:7] for s in STYLES]).ravel()[mode]
    gas = np.clip(0.13 + setting("gas_gain") * delta, 0, limit)
    gas *= 1 - setting("lateral_cut") * load
    brake = np.clip(-setting("brake_gain") * delta, 0, setting("max_brake"))
    unwind = (
        (gear <= 2)
        & (push > 0)
        & (gas > 0.02)
        & (brake < 0.10)
        & (slip < 0.118)
        & (speed > 10)
    )
    gas = np.where(unwind, np.maximum(gas, 0.62 + 0.30 * push), gas)
    gas *= np.maximum(0, 1 - 3 * risk) * np.where(gear <= 3, low, 1)
    brake = np.maximum(brake, risk)
    # Train a small margin past each stop to avoid dragging the brakes at speed.
    gas = np.where(hold, -0.03, np.where(gas == 0, -0.006, gas))
    brake = np.where(hold, 1.03, np.where(brake == 0, -0.006, brake))
    return x.astype("f"), np.column_stack((gas, brake)).astype("f")


def train():
    rng = np.random.default_rng(198926)
    x, y = examples(rng, 131072)
    params = [
        (rng.standard_normal(shape) * (1 / shape[0]) ** 0.5).astype("f")
        if len(shape) == 2
        else np.zeros(shape, "f")
        for shape in SHAPES[1:]
    ]
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    step = 0
    for epoch in range(90):
        lr = 0.003 if epoch < 50 else (0.001 if epoch < 75 else 0.0002)
        loss = 0
        for idx in rng.permutation(len(x)).reshape(-1, 512):
            a = x[idx]
            w, b, v, c, u, d = params
            h = np.maximum(0, a @ w + b)
            k = np.maximum(0, h @ v + c)
            error = k @ u + d - y[idx]
            loss += float(np.square(error).sum())
            dz = error / len(idx)
            dk = (dz @ u.T) * (k > 0)
            dh = (dk @ v.T) * (h > 0)
            grads = [a.T @ dh, dh.sum(0), h.T @ dk, dk.sum(0), k.T @ dz, dz.sum(0)]
            step += 1
            for p, m, s, g in zip(params, first, second, grads):
                m *= 0.9
                m += 0.1 * g
                s *= 0.999
                s += 0.001 * g * g
                p -= (
                    (lr / (1 - 0.9**step)) * m / (np.sqrt(s / (1 - 0.999**step)) + 1e-8)
                )
        if epoch % 10 == 9:
            print(
                epoch + 1, "training RMSE", round((loss / y.size) ** 0.5, 5), flush=True
            )
    model = [gearbox(), *params]
    np.savez(MODEL, **{f"p{i}": p for i, p in enumerate(model)})


if __name__ == "__main__":
    train()
