"""Seekable, per-person movement for trackside staff between duties."""

from functools import lru_cache
from math import floor, sin
from random import Random
from typing import NamedTuple

from .scene3d import rotation


def pivot(point, yaw=0, bank=0, pitch=0, *, heading=0):
    """Rotate a pre-posed mesh about a joint in its own coordinate system."""
    matrix = rotation(heading + yaw, bank, pitch)
    if heading:
        # Nod along the direction of a head already turned in the mesh.
        matrix @= rotation(-heading)
    matrix[:3, 3] = point - matrix[:3, :3] @ point
    return matrix


class Idle(NamedTuple):
    yaw: float
    pitch: float
    lean: float
    shift: float
    gesture: int
    strength: float


@lru_cache(maxsize=512)
def _rhythm(key):
    rng = Random(key)
    return rng.uniform(0.77, 1.23), rng.uniform(0, 90), rng.uniform(4.8, 8.6)


def personal_time(key, now):
    """A private pace for small repetitive tasks like writing or scanning."""
    speed, offset, _ = _rhythm(key)
    return now * speed + offset


@lru_cache(maxsize=2048)
def _action(key, beat):
    # Sample once per interval, independently of visibility and draw order.
    rng = Random(f"{key}:{beat}")
    length = rng.uniform(0.27, 0.78)
    start = rng.uniform(0, 1 - length)
    side = rng.choice((-1, 1))
    # A shuffled set avoids repeating one movement for several intervals.
    block, slot = divmod(beat, 6)
    gesture = Random(f"{key}:gestures:{block}").sample(range(6), 6)[slot]
    return (
        start,
        length,
        gesture,
        side * rng.uniform(0.19, 0.49),
        rng.uniform(-0.31, 0.12),
        rng.uniform(-0.055, 0.065),
        rng.uniform(-0.033, 0.033),
    )


def idle(key: str, now: float) -> Idle:
    """Angles in radians and lateral weight shift in metres.

    Each role interprets the gesture number. Its envelope always settles
    before the next choice, so a seek or an extra camera needs no history.
    """
    t = personal_time(key, now)
    position = t / _rhythm(key)[2]
    beat = floor(position)
    start, length, gesture, yaw, pitch, lean, shift = _action(key, beat)
    u = (position - beat - start) / length
    ramp = max(0.0, min(1.0, u * 4.5, (1 - u) * 3.3))
    strength = ramp * ramp * (3 - 2 * ramp)
    return Idle(
        0.055 * sin(0.83 * t) + yaw * strength,
        0.032 * sin(1.37 * t) + pitch * strength,
        0.013 * sin(1.59 * t) + lean * strength,
        0.011 * sin(0.59 * t) + shift * strength,
        gesture,
        strength,
    )
