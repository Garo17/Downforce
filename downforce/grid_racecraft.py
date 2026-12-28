"""Learned pair decisions for the Adelaide grid, evaluated at 30 Hz."""

from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL = Path(__file__).with_name("data") / "grid_racecraft.npz"


@lru_cache(maxsize=1)
def weights():
    """One initiation network and a continuation head for each manoeuvre."""
    heads = []
    with np.load(MODEL, allow_pickle=False) as data:
        for i in range(5):
            params = tuple(data[f"{i}_{name}"] for name in ("w", "b", "v", "u"))
            w, b, v, u = params
            if (
                w.shape != (2 if i else 5, b.size)
                or b.ndim != 1
                or v.shape != (b.size, len(u))
                or u.shape != (len(u), 3 if i else 4)
                or not all(np.isfinite(p).all() for p in params)
            ):
                raise ValueError("Invalid grid racecraft weights")
            for p in params:
                p.flags.writeable = False
            heads.append(params)
    return tuple(heads)


def _predict(head, x):
    w, b, v, u = head
    # Binary hidden activations keep a marginal pass decision discrete.
    h = np.asarray(x, dtype=float) @ w + b > 0
    return np.maximum(0, h @ v + 1) @ u


def challenge(mid, gap, closing, space, attack):
    """Return an initial manoeuvre or stay in line with the car ahead."""
    scores = _predict(weights()[0], (mid, gap, closing, space, attack))
    mode = int(scores.argmax())
    return mode + 1 if scores[mode] > 0.5 else None


def challenges(observations):
    """Evaluate all adjacent pairs before assigning any of them a lane."""
    samples = np.asarray(observations, dtype=float).reshape(-1, 5)
    scores = _predict(weights()[0], samples)
    modes = np.where(scores.max(axis=1) > 0.5, scores.argmax(axis=1) + 1, 0)
    return [mode or None for mode in modes.tolist()]


def hold(mid, gap, mode):
    """Predict whether to stay paired and how much each driver should lift."""
    keep, inside, outside = _predict(weights()[mode], (mid, gap))
    return bool(keep > 0.5), float(inside), float(outside)
