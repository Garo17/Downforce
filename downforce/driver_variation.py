"""Small, smoothly changing errors in live AI perception and control."""

from functools import lru_cache
from random import Random

MAX_ERROR = 0.05
INTERVAL = 36  # 300 ms at 120 Hz, spanning nine driver decisions


def driver_seed(seed, index):
    """Keep each driver's stream independent of running order and retirements."""
    return None if seed is None else seed * 32 + index


@lru_cache(maxsize=512)
def _sample(seed, channel, interval, size):
    # Keyed samples let a saved driver resume from its tick alone. Never draw
    # from the race RNG or change another channel when a sensor goes unused.
    rng = Random(f"{seed}/{channel}/{interval}")
    return tuple(rng.uniform(-MAX_ERROR, MAX_ERROR) for _ in range(size))


def vary(seed, ticks, channel, values, *, fixed=()):
    """Scale continuous inputs without moving zero or changing a signal's sign."""
    if seed is None:  # Training and reference runs use the exact values.
        return values
    interval, phase = divmod(ticks + seed % INTERVAL, INTERVAL)
    start = _sample(seed, channel, interval, len(values))
    end = _sample(seed, channel, interval + 1, len(values))
    t = phase / INTERVAL
    blend = t * t * (3 - 2 * t)
    return tuple(
        value if i in fixed else value * (1 + start[i] + blend * (end[i] - start[i]))
        for i, value in enumerate(values)
    )


def wheel_inputs(seed, ticks, values):
    # The fourth feature is an encoded gear, even when it looks like a float.
    return vary(seed, ticks, "wheel", values, fixed=(3,))


def command(seed, ticks, values):
    if seed is None:
        return values
    gas, brake, steer = vary(seed, ticks, "controls", values)
    return min(1, max(0, gas)), min(1, max(0, brake)), min(1, max(-1, steer))
