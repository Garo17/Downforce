"""Batched inference for the individual DF-89 GRUs. No training dependencies."""

import hashlib
import warnings
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .grid_senses import INPUTS

MODEL = Path(__file__).with_name("data") / "grid_memory.npz"
REINFORCED = MODEL.with_name("grid_reinforced.npz")
HIDDEN = 128
WINDOW = 60
NUMBERS = tuple(range(7, 33))


class Intent(NamedTuple):
    gas: float
    brake: float
    steering: float
    shift: float
    line: float
    brake_lead: float
    correction: float
    commit: float
    defend: float
    risk: float
    gap: float
    abandon: float = 0.0
    emergency: float = 0.0
    steering_aggression: float = 0.5
    throttle_recovery: float = 0.5
    entry_speed: float = 0.0


def _shapes(inputs, hidden, outputs):
    n = len(NUMBERS)
    return {
        "mean": (inputs,),
        "scale": (inputs,),
        "wi": (n, 3 * hidden, inputs),
        "wh": (n, 3 * hidden, hidden),
        "bi": (n, 3 * hidden),
        "bh": (n, 3 * hidden),
        "out": (n, outputs, hidden),
        "bias": (n, outputs),
    }


def _parameter(value, key, shape):
    a = np.ascontiguousarray(value, dtype="f")
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError(f"Invalid recurrent parameter {key}")
    a.flags.writeable = False
    return a


# The old controller can still teach the expanded GRU or run as a reference.
# Its 76 measurements are an exact prefix of the new schema.
LEGACY_INPUTS = INPUTS[:76]
LEGACY_OUTPUTS = Intent._fields[:11]


def load_base(path):
    with np.load(path, allow_pickle=False) as data:
        schema = tuple(data["inputs"]), tuple(data["outputs"])
        if tuple(data["numbers"]) != NUMBERS or data["window"].item() != WINDOW:
            raise ValueError("Incompatible Adelaide recurrent driver schema")
        recurrent = data["wh"]
        if recurrent.ndim != 3:
            raise ValueError("Invalid recurrent parameter wh")
        hidden = recurrent.shape[-1]
        if not (
            (schema == (INPUTS, Intent._fields) and hidden in (64, HIDDEN))
            or (schema == (LEGACY_INPUTS, LEGACY_OUTPUTS) and hidden == 64)
        ):
            raise ValueError("Incompatible Adelaide recurrent driver schema")
        shapes = _shapes(len(schema[0]), hidden, len(schema[1]))
        return {
            key: _parameter(recurrent if key == "wh" else data[key], key, shape)
            for key, shape in shapes.items()
        }


@lru_cache(maxsize=1)
def weights():
    return load_base(MODEL)


@lru_cache(maxsize=1)
def reinforced_weights():
    return load_readout(weights(), MODEL, REINFORCED)


def load_readout(base, model, readout):
    """The readout is meaningful only with the same trained hidden units."""
    if not readout.is_file():
        return base
    with np.load(readout, allow_pickle=False) as data:
        if data["base"].item() != hashlib.sha256(model.read_bytes()).hexdigest():
            warnings.warn(
                "GRUs changed. Using their original outputs until RL is retrained."
            )
            return base
        if (
            tuple(data["outputs"]) != Intent._fields[: base["bias"].shape[1]]
            or tuple(data["numbers"]) != NUMBERS
        ):
            raise ValueError("Incompatible reinforced driver schema")
        return dict(
            base,
            out=_parameter(data["out"], "out", base["out"].shape),
            bias=_parameter(data["bias"], "bias", base["bias"].shape),
        )


class Memory:
    """One independently trained matrix and one hidden state per car number."""

    def __init__(self, *, reinforced=True, params=None):
        if params is None:
            params = reinforced_weights() if reinforced else weights()
            reinforced = params is not weights()
        self.params = params
        self.reinforced = reinforced
        self.state = np.zeros((len(NUMBERS), params["wh"].shape[-1]), dtype="f")

    def step(self, rows, active):
        p = self.params
        x = np.asarray(rows, dtype="f")
        width = p["mean"].size
        if x.shape == (len(NUMBERS), len(INPUTS)) and width == len(LEGACY_INPUTS):
            x = x[:, :width]
        if x.shape != (len(NUMBERS), width):
            raise ValueError("Unexpected Adelaide telemetry shape")
        x = np.clip((x - p["mean"]) * p["scale"], -4, 4)
        xi = (p["wi"] @ x[..., None])[..., 0] + p["bi"]
        hh = (p["wh"] @ self.state[..., None])[..., 0] + p["bh"]
        split = 2 * self.state.shape[1]
        gates = xi[:, :split] + hh[:, :split]
        reset, keep = np.split(1 / (1 + np.exp(-np.clip(gates, -40, 40))), 2, axis=1)
        candidate = np.tanh(xi[:, split:] + reset * hh[:, split:])
        self.state[:] = candidate + keep * (self.state - candidate)
        if len(active) < len(NUMBERS):
            for i in range(len(NUMBERS)):
                if i not in active:
                    self.state[i].fill(0)
        y = (p["out"] @ self.state[..., None])[..., 0] + p["bias"]
        # Only the wheel, shift vote and lateral target are signed.
        np.clip(y, -1, 1, out=y)
        np.maximum(y[:, :2], 0, out=y[:, :2])
        np.maximum(y[:, 5:], 0, out=y[:, 5:])
        return [Intent(*values) for values in y.tolist()]
