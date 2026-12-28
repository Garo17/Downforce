"""Planted two-handed lifts of flat DF-89 slicks, with +Y forward and +Z up."""

from math import atan2, cos, pi, sin

import numpy as np

from . import crew_rig
from . import garage_mesh as garage
from . import pedestrian_mesh as people
from .car_mesh import tyre_half_width
from .drink_handover import _mix
from .scene3d import rotation

_CARRY = (0.0, 0.54, 1.0)


def _rim_grip(centre, front, side):
    """Curl the existing jack gloves around the near shoulders of the slick."""
    angle = 0.46
    radius = (0.306 if front else 0.344) + 0.034
    wrist = rotation(-side * angle, y=side * pi / 2, x=-0.30)
    wrist[:3, 3] = centre + (
        side * radius * cos(angle),
        -radius * sin(angle),
        0.80 * tyre_half_width(front, True),
    )
    return wrist


def pose(variant, now, front, reach, height, grip, lift, *, pivot=None):
    """Return the body bones and wheel centre for grasping, lifting or setting down.

    Grip from 0 to 1 crouches and closes the hands while the tyre stays put.
    With the grip closed, lift from 0 to 1 raises the tyre and straightens the
    mechanic. Use pivot at either standing endpoint for a planted step turn.
    """
    bones = people.pose(variant, "fan", 0, 0, now, pivot=pivot)
    grip, lift = people._smooth(float(grip)), people._smooth(float(lift))
    # Raise the wheel clear of the deck or the next tyre before drawing it in.
    centre = np.array(
        (
            0,
            reach + lift**3 * (_CARRY[1] - reach),
            height + lift * (_CARRY[2] - height),
        ),
        dtype="f4",
    )
    if grip == 0:
        return bones, centre

    size = people._LOOKS[variant].size
    low = (0.75 - height) / 0.60
    crouch = grip * (1 - lift)
    torso = bones["torso"]
    rest_pitch = atan2(torso[2, 1], torso[2, 2])
    pitch = rest_pitch - crouch * (0.34 + 0.62 * low) - grip * 0.08
    hips = torso[:3, 3] + (
        0,
        -crouch * (0.045 + 0.065 * low),
        -crouch * (0.10 + 0.36 * low) * size.leg,
    )
    bend(bones, size, hips, pitch, crouch)
    head = rotation(x=grip * (-0.65 + 0.43 * lift))
    head[:3, 3] = hips + bones["torso"][:3, :3] @ size.neck
    bones["head"] = head

    for prefix, side in garage._SIDES:
        wrist = _mix(bones[prefix + "hand"], _rim_grip(centre, front, side), grip)
        wrist[0, 3] += side * 0.085 * sin(pi * grip)
        pole = ((0.29 + 0.42 * grip) * side, -0.80 + 0.44 * grip, -0.72)
        garage._arm(bones, size, prefix, side, wrist, pole)

    return bones, centre


def bend(bones, size, hips, pitch, crouch):
    """Flex the hips and knees over planted shoes for work at the stack."""
    bones["torso"] = rotation(x=pitch)
    bones["torso"][:3, 3] = hips
    if not crouch:
        return
    thigh, shin = crew_rig.THIGH * size.leg, crew_rig.SHIN * size.leg
    for prefix, side in garage._SIDES:
        shoe = bones[prefix + "shoe"]
        ankle = shoe[:3, 3] + 0.086 * size.leg * shoe[:3, 2]
        hip = hips + (side * size.hip, 0, 0)
        knee = crew_rig._joint(
            hip, ankle, thigh, shin, ((0.13 + 1.05 * crouch) * side, 1, 0)
        )
        bones[prefix + "thigh"] = crew_rig._bone(hip, knee, thigh, hanging=True)
        bones[prefix + "shin"] = crew_rig._bone(knee, ankle, shin, hanging=True)
