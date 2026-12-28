"""Learned throttle, brake and gear selection for the DF-89 grid."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from .neural import clip
from .performance_1989 import SIX_SPEED

MODEL = Path(__file__).with_name("data") / "grid_pedals.npz"
SHAPES = ((12, 2, 3), (20, 48), (48,), (48, 48), (48,), (48, 2), (2,))
MODES = np.eye(12, dtype="f")


@lru_cache(maxsize=1)
def weights():
    with np.load(MODEL, allow_pickle=False) as model:
        params = tuple(model[f"p{i}"] for i in range(len(SHAPES)))
    for p, shape in zip(params, SHAPES, strict=True):
        if p.shape != shape or not np.isfinite(p).all():
            raise ValueError("Invalid DF-89 pedal network")
        p.flags.writeable = False
    return params


def _learned_gear(gear, redline_speeds):
    """Use the fifth-gear neurons for the extra ratio and keep sixth for top."""
    if gear >= 6 and redline_speeds is not None and 7 in redline_speeds:
        return gear - 1
    return gear


def encode(
    delta,
    speed,
    gear,
    load,
    attack,
    low_gear,
    risk,
    exit_push,
    slip,
    age,
    *,
    redline_speeds=None,
):
    mode = _learned_gear(gear, redline_speeds) - 1 + 6 * int(attack)
    x = np.empty(20, dtype=np.float32)
    x[:8] = (
        clip(delta / 6, -8 / 6, 1),
        load,
        (1 - low_gear) * 10,
        risk * 3,
        exit_push,
        exit_push * min(2, slip * 10),
        exit_push * min(1, speed / 15),
        clip(-120 * age, 0, 1),
    )
    x[8:] = MODES[mode]
    return x


def predict(
    delta,
    speed,
    gear,
    load,
    attack,
    low_gear,
    risk,
    exit_push,
    slip,
    age,
    *,
    params=None,
    redline_speeds=None,
    shift_bias=0.0,
):
    """Predict pedal travel and a down, hold or up command before actuator lag."""
    shifts, w, b, v, c, u, d = weights() if params is None else params
    shift_speed = speed + shift_bias
    if redline_speeds is not None:
        # Compare revs in the lower gear when deciding to downshift, and in
        # the current gear for an upshift. Pedals still see actual road speed.
        learned = _learned_gear(gear, redline_speeds)
        lower = int(gear > 1 and speed < redline_speeds[gear - 1])
        shift_speed *= SIX_SPEED[learned - lower] / redline_speeds[gear - lower]
        gear = learned
    mode = gear - 1 + 6 * int(attack)
    shift = int((shift_speed * shifts[mode, 0] + shifts[mode, 1]).argmax()) - 1
    x = encode(delta, speed, gear, load, attack, low_gear, risk, exit_push, slip, age)
    h = np.maximum(0, x @ w + b)
    k = np.maximum(0, h @ v + c)
    gas, brake = (k @ u + d).tolist()
    return clip(gas, 0, 1), clip(brake, 0, 1), shift
