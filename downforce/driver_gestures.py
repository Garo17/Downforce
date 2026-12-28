"""One-handed reactions sampled from race and grid time."""

from math import cos, sin, tau
from typing import NamedTuple

import numpy as np

from .clutch import RESTART_TIME

PROTEST_TIME = 1.65
VICTORY_TIME = 2.75
GRID_WARNING_TIME = 2.8


class ArmGesture(NamedTuple):
    kind: str
    age: float
    weight: float


def _ease(value):
    t = min(1.0, max(0.0, value))
    return t * t * (3 - 2 * t)


def gesture(kind, age, duration, *, strength=1.0):
    """Ease off the rim and back onto it at the end of the reaction."""
    if not 0 < age < duration or strength <= 0:
        return None
    weight = strength * _ease(age / 0.30) * _ease((duration - age) / 0.38)
    return ArmGesture(kind, float(age), float(weight))


def note_contact(car, elapsed):
    # Leave time to regain the wheel between gestures in sustained traffic.
    if elapsed - car.contact_gesture_at >= 4.0:
        car.contact_gesture_at = elapsed


def sample_gesture(car, elapsed, victory_age):
    """Give the driver's immediate work priority over a reaction."""
    if (car.visor and car.visor.phase) or car.wheel_loss:
        return None
    speed = abs(car.speed)
    if car.clutch and car.clutch.stalled and speed < 2.0:
        return gesture("stall", RESTART_TIME - car.clutch.restart, RESTART_TIME)

    protest_age = elapsed - car.contact_gesture_at - 0.23
    if victory_age is None and not 0 < protest_age < PROTEST_TIME:
        return None
    load = max(abs(car._lat_g) / 0.95, max(0.0, -car._long_g) / 0.85, abs(car.steering) / 0.21)
    available = _ease((1.0 - load) / 0.42)
    if victory_age is not None:
        return gesture("victory", victory_age, VICTORY_TIME, strength=available)
    if 2.5 < speed < 67 and not car.contact:
        return gesture("protest", protest_age, PROTEST_TIME, strength=available)
    return None


def raised_hand(grip, pivot, action, shoulder, reach, *, cockpit=False):
    """Take the left wrist from its current grip into chassis-space motion."""
    from .scene3d import rotation

    age, weight = action.age, action.weight
    if action.kind == "stall":
        wave = sin(tau * 2.35 * age)
        target = (0.23, -0.23 - 0.037 * wave, 0.883)
        turn = (0.30, -1.36, -0.25 + 0.44 * wave)
    elif action.kind == "victory":
        pump = cos(tau * 1.65 * (age - 0.32))
        target = (0.19 + 0.022 * pump, -0.25, 0.804 + 0.061 * pump)
        turn = (0.07, -1.30 - 0.19 * pump, -0.31)
    else:
        flick = sin(tau * 2.0 * (age - 0.14))
        target = (0.255 + 0.035 * flick, -0.276, 0.79 + 0.032 * flick)
        turn = (-0.44, -0.87 - 0.14 * flick, 0.81)
    if cockpit:
        # The driver's eye is above and behind the wheel. Bring the signal
        # forward and inboard enough to be seen through the windscreen.
        target = np.array(target) + (0.092, 0.110, -0.031)
    wrist = grip[:3, :3] @ pivot + grip[:3, 3]
    direction = rotation(*(weight * angle for angle in turn)) @ grip
    travel = np.asarray(target) - wrist
    wrist += weight * travel
    wrist += 4 * weight * (1 - weight) * np.array((-0.025, -0.042, 0.045))
    extension = wrist - shoulder
    distance = np.linalg.norm(extension)
    if distance > reach:
        wrist = shoulder + extension * (reach / distance)
    direction[:3, 3] = wrist - direction[:3, :3] @ pivot
    return direction
