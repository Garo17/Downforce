"""Two hands drive one chequered flag over the Adelaide finish rail."""

from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, sqrt, tau
from typing import NamedTuple

import numpy as np

from .car_mesh import _Mesh
from .human_mesh import _upper_arm, forearm, hand, move
from .marshal_mesh import (
    _CLOTHES,
    _POLE,
    _REACH,
    FINISH_MOTION,
    _fabric,
    _height,
    _shoulder,
    marshal,
    shaft,
)
from .scene3d import rotation
from .trackside_idle import pivot

_UPPER = 0.315
_SPACING = 0.215


class FinishPose(NamedTuple):
    torso: np.ndarray
    right: tuple
    left: tuple
    pole: np.ndarray


def _grip(sign):
    # One palm over the shaft, the other under it. Roll the gloves about the
    # actual shaft centre, which sits just beyond the middle of the palm.
    grip = rotation(0.92 if sign == 1 else 0.92 - pi)
    grip[:3, 3] = (0, _POLE, 0 if sign == 1 else -_SPACING) - grip[:3, 1] * _POLE
    return grip


@lru_cache(maxsize=1)
def meshes():
    """Build the rigid pieces once. Only the joint transforms vary per frame."""
    _, torso, _ = marshal(0, 1, split=True, two_handed=True)
    upper, lower = _Mesh(), _Mesh()
    # _upper_arm drops the seam by 29 mm before building the sleeve.
    _upper_arm(upper, np.array((0, 0, 0.029)), (0, _UPPER, 0), None, _CLOTHES)
    forearm(lower, (0, 0, 0), (0, _REACH, 0), None, _CLOTHES)
    held = [shaft(butt=-0.33)]
    for sign in (1, -1):
        glove = _Mesh()
        hand(glove, (0, 0, 0), sign, _CLOTHES)
        grip = _grip(sign)
        held.append(move(glove.finish(), grip[:3, 3], grip[:3, :3]))
    pole = np.vstack(held)
    pole.setflags(write=False)
    return torso, upper.finish(), lower.finish(), pole


def _limb(start, end):
    x, y, z = end - start
    frame = rotation(atan2(-x, y), x=atan2(z, hypot(x, y)))
    frame[:3, 3] = start
    return frame


def _arm(torso, pole, sign):
    """Solve the two bone lengths with the elbow pointing out and down."""
    shoulder = torso[:3, :3] @ (_shoulder(0) * (sign, 1, 1)) + torso[:3, 3]
    palm = (pole @ _grip(sign))[:3, 3]
    line = palm - shoulder
    reach = np.linalg.norm(line)
    line /= reach
    along = (reach**2 + _UPPER**2 - _REACH**2) / (2 * reach)
    bend = np.array((sign * 0.70, -0.22, -1.0))
    bend -= line * (line @ bend)
    bend /= np.linalg.norm(bend)
    elbow = shoulder + along * line + sqrt(_UPPER**2 - along**2) * bend
    return _limb(shoulder, elbow), _limb(elbow, palm)


def _sweep(tick):
    phase = tau * (tick % FINISH_MOTION) / FINISH_MOTION
    return phase + 0.075 * sin(2 * phase) + 0.044 * sin(phase)


@lru_cache(maxsize=FINISH_MOTION)
def pose(tick):
    """Two low cuts per figure eight. Hips lead, then hands, then the tip."""
    phase = _sweep(tick)
    beat = 2 * phase
    torso = pivot(
        (0, 0, _height(0)),
        -0.35 * sin(phase + 0.30),
        0.08 * sin(phase + 0.46),
        -0.29 + 0.14 * cos(beat + 0.52),
    )
    yaw = 0.10 + 0.89 * sin(phase)
    pitch = 0.085 + 0.62 * cos(beat - 0.46) + 0.055 * sin(phase)
    centre = (
        0.025 + 0.128 * sin(phase + 0.14),
        0.535 - 0.047 * cos(beat + 0.25),
        1.31 + 0.185 * cos(beat + 0.12) + 0.035 * sin(phase),
    )
    pole = rotation(-yaw, x=pitch - pi / 2)
    pole[:3, 3] = centre - pole[:3, :3] @ (0, _POLE, -_SPACING / 2)
    return FinishPose(torso, _arm(torso, pole, 1), _arm(torso, pole, -1), pole)


def sheet(tick):
    phase = _sweep(tick)
    return _fabric(2 * phase, True, False, sweep=phase)
