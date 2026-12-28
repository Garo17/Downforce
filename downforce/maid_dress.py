"""Gathered apron, sash and dress for the Wren maid pit crew."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, sin

import numpy as np

from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .crew_mesh import _radio
from .crew_rig import PETITE, _fit
from .scene3d import rotation

_COTTON, _FOLD, _PIPING = 0xFAF8F3, 0xDAD9E6, 0xFFFEFA


@lru_cache(maxsize=2)
def waist(radio):
    m = _Mesh()
    # The sash covers both the top of the apron and the tucked-in bib.
    human._loft(
        m,
        [
            ([(w * x, d * y, z) for x, y in _circle(36)], col)
            for z, w, d, col in (
                (-0.092, 0.171, 0.132, _FOLD),
                (-0.028, 0.201, 0.159, _COTTON),
                (0.053, 0.188, 0.148, _COTTON),
                (0.100, 0.173, 0.135, _COTTON),
                (0.106, 0.180, 0.142, _FOLD),
                (0.122, 0.176, 0.139, _PIPING),
                (0.136, 0.175, 0.137, _COTTON),
                (0.162, 0.177, 0.141, _COTTON),
                (0.168, 0.173, 0.139, _PIPING),
            )
        ],
    )
    # Two gathered loops at the back. A valley runs down each loop.
    for s in (-1, 1):
        rings = []
        for x, y, z, depth, radius, tint in (
            (0.005, -0.156, 0.129, 0.017, 0.018, _FOLD),
            (0.060, -0.184, 0.137, 0.040, 0.042, _FOLD),
            (0.141, -0.186, 0.169, 0.065, 0.071, _COTTON),
            (0.212, -0.155, 0.189, 0.044, 0.081, _PIPING),
            (0.226, -0.150, 0.195, 0.018, 0.077, _COTTON),
            (0.227, -0.146, 0.196, 0.005, 0.064, _FOLD),
        ):
            rings.append(
                (
                    [
                        (
                            s * (x - a * 0.02),
                            y + s * b * depth * (0.63 + 0.75 * a**2),
                            z + a * radius,
                        )
                        for b, a in _circle(20)
                    ],
                    tint,
                )
            )
        human._loft(m, rings)
    m.ball((0, -0.172, 0.133), (0.055, 0.046, 0.043), _PIPING, 0.13, 16, 8)
    if radio:
        comms = _Mesh()
        _radio(comms)
        m.vertices.extend(human.move(comms.finish(), (-0.025, -0.021, -0.926)))
    return _fit(m.finish(), PETITE.torso)


def _drape(theta, t, lift=0.0):
    """Zero azimuth faces the car, t=1 is the hem."""
    gather = 0.010 * cos(16 * theta + t * 0.5) + 0.006 * sin(9 * theta - t)
    r = lift + (0.16 + t) * gather
    width = 0.132 + 0.208 * t**0.83 + r
    depth = 0.109 + 0.142 * t**0.87 + r
    z = 0.109 - 0.50 * t + t * (0.004 * sin(8 * theta) + 0.006 * cos(3 * theta))
    return width * sin(theta), depth * cos(theta), z


def _bands(m, rings):
    """Stitch adjacent rows. Surface normals follow the raised folds in the fabric."""
    points = np.array([row for row, _ in rings])
    along, across = np.gradient(points, axis=(0, 1))
    normals = np.cross(across, along)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    for i, (_, colour) in enumerate(rings[1:]):
        for j in range(points.shape[1] - 1):
            quad = (i, i + 1, i + 1, i), (j, j, j + 1, j + 1)
            m.face(colour, points[quad], 0.105, normals[quad])


@lru_cache(maxsize=12)
def skirt(colour, accent):
    m = _Mesh()
    angles = np.linspace(-pi, pi, 97)
    shadow = human.cloth_shade(colour, 0.66)
    # A turned-under hem and a scalloped petticoat.
    _bands(
        m,
        [
            ([_drape(a, t, offset) for a in angles], tint)
            for t, offset, tint in (
                (0, 0, colour),
                (0.10, 0, colour),
                (0.22, 0, colour),
                (0.46, 0, colour),
                (0.69, 0, colour),
                (0.89, 0, colour),
                (0.91, 0, accent),
                (0.98, 0, colour),
                (1, 0, shadow),
                (1, -0.009, shadow),
                (0.94, -0.012, shadow),
            )
        ],
    )
    _bands(
        m,
        [
            ([_drape(a, t + extra * cos(24 * a), distance) for a in angles], tint)
            for t, extra, distance, tint in (
                (0.92, 0, -0.018, _FOLD),
                (0.997, 0.003, -0.017, _FOLD),
                (1.017, 0.008, -0.014, _COTTON),
                (1.026, 0.01, -0.01, _PIPING),
            )
        ],
    )
    # Cut the apron on the same fluted surface, with gathered edges.
    apron = []
    for t, extent, lift, tint in (
        (0, 1, 0.004, _FOLD),
        (0.070, 1, 0.006, _COTTON),
        (0.22, 1, 0.007, _COTTON),
        (0.43, 1, 0.008, _COTTON),
        (0.62, 1, 0.008, _COTTON),
        (0.72, 1, 0.009, _COTTON),
        (0.732, 1, 0.009, accent),
        (0.755, 1, 0.011, _PIPING),
        (0.765, 1, 0.012, _FOLD),
        (0.833, 1.02, 0.015, _COTTON),
        (0.846, 1.02, 0.016, _PIPING),
    ):
        row = []
        for u in np.linspace(-1, 1, 109):
            a = u * extent * (1.03 - 0.155 * t)
            ruffle = max(0.0, t - 0.765) * cos(18 * pi * u)
            row.append(_drape(a, t * (1 - 0.19 * u**6) + 0.15 * ruffle, lift + 0.075 * ruffle))
        apron.append((row, tint))
    _bands(m, apron)
    for edge in (0, -1):
        for (a, _), (b, _) in pairwise(apron):
            m.rod(a[edge], b[edge], 0.0032, _PIPING, n=6, shine=0.1)
    return m.finish()


def skirt_pose(joints):
    """Swing the apron with the legs, independently of the bent-over torso."""
    left, right = joints["left_thigh"], joints["right_thigh"]
    axis = right[:3, 3] - left[:3, 3]
    yaw = atan2(axis[1], axis[0])
    hips = joints["torso"][:3, 3]
    # The front lifts over the advancing knees. The cloth hangs straight
    # when standing still, and gathers above the ground in a deep squat.
    forward = np.array((-sin(yaw), cos(yaw), 0))
    thighs = left[:3, 1] + right[:3, 1]
    pitch = min(1.15, max(0.0, atan2(forward @ thighs, -thighs[2]) - 0.10))
    model = rotation(yaw, x=pitch)
    # As the stance widens, turn the broad side of the dress across the
    # knees. Retain the resting front alignment on short, walking strides.
    knees = np.array([joints[side + "_shin"][:3, 3] - hips for side in ("left", "right")])
    x, y, _ = (knees[1] - knees[0]) @ model[:3, :3]
    spread = min(1.0, max(0.0, (hypot(x, y) - 0.37) / 0.22))
    model = model @ rotation(spread * atan2(y, max(0.25, x)))
    across, ahead, _ = np.max(np.abs(knees @ model[:3, :3]), axis=0)
    width = max(1.0, min(1.41, (across + 0.05) / 0.30))
    depth = max(1.0, min(1.20, (ahead + 0.05) / 0.22))

    # Project the elliptical hem onto world up. Shorten the hanging fabric
    # first, then gather any excess width in the very lowest crouches.
    drop = 0.422 * model[2, 2]
    rim = hypot(0.365 * width * model[2, 0], 0.28 * depth * model[2, 1])
    room = hips[2] - 0.017
    length = max(0.5, min(1.0, (room - rim) / drop))
    gather = min(1.0, (room - length * drop) / max(0.001, rim))
    model[:3, :3] *= (width * gather, depth * gather, length)
    model[:3, 3] = hips
    return model
