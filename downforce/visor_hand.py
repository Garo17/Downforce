"""Shared chassis-space timing and contact points for a driver's left hand."""

from math import atan2, hypot

import numpy as np

from .scene3d import rotation
from .visor import PINCH, RELEASE

DF89_TAB = (0.121, -0.121, 0.750)
SIGMA_TAB = (0.131, -0.104, 0.787)
GP_TAB = (0.177, -0.096, 0.750)
_PULL = np.array((0.105, -0.150, 0.025))
_LIFT_ARC = np.array((-0.025, -0.045, 0.034))
_RETURN_ARC = np.array((-0.036, -0.027, 0.013))


def _ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def tearoff_contact(tab, phase):
    """Where the peel tab sits between the driver's glove pads until release."""
    return np.asarray(tab) + _PULL * _ease((phase - PINCH) / (RELEASE - PINCH))


def tearoff_hand(grip, pad, peel_contact, phase):
    """Pose a rigid glove by its contact pad, departing and returning on an arc."""
    idle = grip[:3, :3] @ pad + grip[:3, 3]
    reaching = _ease(phase / PINCH)
    returning = _ease((phase - RELEASE) / (1 - RELEASE))
    sweep = _ease((phase - PINCH) / (RELEASE - PINCH))
    contact = idle + reaching * (peel_contact - idle) * (1 - returning)
    contact += 4 * reaching * (1 - reaching) * _LIFT_ARC
    contact += 4 * returning * (1 - returning) * _RETURN_ARC
    turn = reaching * (1 - returning)
    raised = rotation(z=(0.31 - 0.65 * sweep) * turn, y=-0.93 * turn, x=-0.84 * turn)
    # Steered gloves retain rim roll while the fingers come off it.
    roll = atan2(grip[2, 1], grip[1, 1])
    posed = raised @ rotation(x=-turn * roll) @ grip
    posed[:3, 3] = contact - posed[:3, :3] @ pad
    return posed


def arm_frame(start, end):
    """Aim along a sleeve with its seam facing outward."""
    x, y, z = end - start
    return rotation(y=atan2(-z, x)) @ rotation(z=atan2(y, hypot(x, z)))
