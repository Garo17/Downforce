"""Bare pit-wall hands in wrist space, with fingers pointing along local +Y."""

from functools import lru_cache
from itertools import pairwise
from math import cos, sin, tau

import numpy as np

from .car_mesh import _circle, _Mesh
from .human_mesh import INK, IVORY, METAL, cloth_shade

NIB = (-0.039, 0.07, -0.073)
DIAL = (0, 0.017, 0.043)
_RED = 0xF32324
_PEN = 0x1541BC
_ROOTS = (-0.029, -0.009, 0.011, 0.029)
_OPEN = (
    (
        (-0.031, 0.051, 0.002),
        (-0.034, 0.071, -0.003),
        (-0.036, 0.084, -0.009),
        (-0.037, 0.091, -0.012),
    ),
    (
        (-0.010, 0.054, 0.005),
        (-0.010, 0.079, 0.000),
        (-0.010, 0.094, -0.004),
        (-0.009, 0.101, -0.007),
    ),
    (
        (0.013, 0.050, 0.003),
        (0.015, 0.073, -0.003),
        (0.018, 0.087, -0.009),
        (0.019, 0.093, -0.012),
    ),
    (
        (0.033, 0.043, -0.001),
        (0.037, 0.060, -0.005),
        (0.040, 0.071, -0.012),
        (0.040, 0.076, -0.015),
    ),
)
_POINT = (
    (
        (-0.029, 0.051, 0.003),
        (-0.029, 0.072, -0.003),
        (-0.0285, 0.091, -0.012),
        (-0.0285, 0.100, -0.015),
    ),
    (
        (-0.007, 0.051, 0.002),
        (-0.005, 0.066, -0.013),
        (-0.007, 0.064, -0.033),
        (-0.011, 0.053, -0.035),
    ),
    (
        (0.013, 0.047, 0.001),
        (0.015, 0.060, -0.015),
        (0.014, 0.056, -0.034),
        (0.012, 0.046, -0.036),
    ),
    (
        (0.030, 0.042, -0.003),
        (0.032, 0.052, -0.016),
        (0.030, 0.048, -0.031),
        (0.028, 0.041, -0.032),
    ),
)
_STOPWATCH_GRIP = (
    (
        (-0.032, 0.041, 0.007),
        (-0.032, 0.053, 0.022),
        (-0.031, 0.049, 0.034),
        (-0.027, 0.044, 0.039),
    ),
    (
        (-0.011, 0.048, 0.006),
        (-0.013, 0.064, 0.020),
        (-0.015, 0.061, 0.034),
        (-0.016, 0.055, 0.039),
    ),
    (
        (0.011, 0.047, 0.003),
        (0.011, 0.063, 0.017),
        (0.008, 0.062, 0.031),
        (0.006, 0.055, 0.036),
    ),
    (
        (0.028, 0.040, 0.000),
        (0.026, 0.056, 0.016),
        (0.025, 0.054, 0.027),
        (0.023, 0.047, 0.033),
    ),
)
_PEN_GRIP = (
    (
        (-0.027, 0.045, 0.004),
        (-0.025, 0.062, -0.011),
        (-0.029, 0.060, -0.027),
        (-0.037, 0.059, -0.030),
    ),
    (
        (-0.009, 0.045, 0.000),
        (-0.009, 0.052, -0.017),
        (-0.016, 0.050, -0.031),
        (-0.024, 0.044, -0.032),
    ),
    (
        (0.012, 0.044, 0.000),
        (0.013, 0.054, -0.016),
        (0.012, 0.049, -0.031),
        (0.006, 0.040, -0.033),
    ),
    (
        (0.030, 0.040, -0.002),
        (0.030, 0.048, -0.016),
        (0.025, 0.043, -0.028),
        (0.020, 0.036, -0.030),
    ),
)


def _unit(vector):
    return vector / np.linalg.norm(vector)


def _surface(mesh, rings, colour, shades=None):
    for row, ((a, na), (b, nb)) in enumerate(pairwise(rings)):
        for j in range(len(a)):
            mesh.face(
                colour if shades is None else shades[row],
                (a[j - 1], a[j], b[j], b[j - 1]),
                0.12,
                (na[j - 1], na[j], nb[j], nb[j - 1]),
            )


def _palm(mesh, side, skin):
    # The narrow heel overlaps the forearm joint, then widens towards the knuckles.
    rings = []
    circle = _circle(10)
    for y, x, rx, rz in (
        (-0.025, 0.000, 0.022, 0.019),
        (-0.006, 0.000, 0.026, 0.023),
        (0.015, -0.002, 0.037, 0.024),
        (0.035, 0.000, 0.040, 0.020),
        (0.047, -0.002, 0.030, 0.013),
    ):
        rings.append(
            (
                [(side * (x + rx * a), y - 0.004 * a, rz * b) for a, b in circle],
                [_unit(np.array((side * a / rx, 0, b / rz))) for a, b in circle],
            )
        )
    _surface(mesh, rings, skin)
    mesh.face(skin, rings[0][0], 0.12, [(0, -1, 0)] * len(circle))
    mesh.face(skin, rings[-1][0], 0.12, [(0, 1, 0)] * len(circle))


def _digit(mesh, side, path, width, skin, tip_colour, *, thumb=False):
    points = np.array(path) * (side, 1, 1)
    across = np.array((side, 0, 0))
    rings = []
    circle = _circle(8)
    for i, (spread, depth) in enumerate(
        ((1, 1.03), (1.02, 0.94), (0.93, 0.88), (0.80, 0.75))
    ):
        centre = points[i]
        axis = _unit(points[i + 1] - points[max(i - 1, 0)])
        # Project across the hand so curled fingertip rings keep their grain.
        lateral = _unit(across - np.dot(across, axis) * axis)
        dorsal = np.cross(lateral, axis) * side
        rings.append(
            (
                [
                    centre + width * (a * spread * lateral + b * depth * dorsal)
                    for a, b in circle
                ],
                [_unit(a * lateral / spread + b * dorsal / depth) for a, b in circle],
            )
        )
    _surface(mesh, rings, skin, (skin, skin, cloth_shade(skin, 0.97)))
    surface, normals = rings[-1]
    end_normal = _unit(points[-1] - points[-2])
    # Round the fingertip with a smaller section before closing the end.
    pad = [points[-1] + 0.64 * (v - points[-2]) - 0.0022 * end_normal for v in surface]
    ends = [_unit(n + end_normal) for n in normals]
    _surface(mesh, (rings[-1], (pad, ends)), skin)
    for j in range(len(surface)):
        mesh.face(
            skin,
            (pad[j - 1], pad[j], points[-1]),
            0.12,
            (ends[j - 1], ends[j], end_normal),
        )
    # A small, close-fitting nail follows the dorsal face of the distal pad.
    for j in (1, 3):
        root = 0.4 if thumb else 0.28
        a, b = (
            v + root * (p - v)
            for v, p in ((surface[j], rings[-2][0][j]), (surface[2], rings[-2][0][2]))
        )
        for edge in (
            (a, b, surface[2], surface[j]),
            (surface[j], surface[2], pad[2], pad[j]),
        ):
            mesh.face(
                tip_colour,
                [p + 0.00045 * normals[2] for p in edge],
                0.17,
                (normals[j], normals[2], normals[2], normals[j]),
            )


def _marks(mesh, y, z, radius, colour, count, major_step):
    for j in range(count):
        a = tau * j / count
        x, dy = sin(a), cos(a)
        inner = radius * (0.74 if j % major_step == 0 else 0.88)
        w = 0.02 * radius
        mesh.face(
            colour,
            (
                (inner * x - w * dy, y + inner * dy + w * x, z),
                (radius * x - w * dy, y + radius * dy + w * x, z),
                (radius * x + w * dy, y + radius * dy - w * x, z),
                (inner * x + w * dy, y + inner * dy - w * x, z),
            ),
            0.12,
            [(0, 0, 1)] * 4,
        )


def _stopwatch(mesh):
    _, y, _ = DIAL
    for z0, z1, radius, colour in (
        (0.013, 0.034, 0.041, METAL),
        (0.034, 0.038, 0.039, INK),
        (0.038, 0.040, 0.036, IVORY),
    ):
        mesh.rod((0, y, z0), (0, y, z1), radius, colour, n=24, caps=True)
    _marks(mesh, y, 0.041, 0.034, INK, 30, 5)
    mesh.rod((0, 0.056, 0.026), (0, 0.073, 0.026), 0.006, METAL)
    mesh.rod((0, 0.068, 0.026), (0, 0.076, 0.026), 0.012, _RED, caps=True)


def _wristwatch(mesh):
    y = -0.012
    mesh.rod((0, y - 0.010, 0), (0, y + 0.010, 0), 0.028, INK, n=12)
    mesh.rod((0, y, 0.025), (0, y, 0.033), 0.019, METAL, n=14, caps=True)
    mesh.rod((0, y, 0.033), (0, y, 0.034), 0.016, INK, n=14, caps=True)
    _marks(mesh, y, 0.035, 0.014, IVORY, 12, 3)
    mesh.rod((0, y, 0.035), (-0.009, y - 0.002, 0.035), 0.001, IVORY, n=4)
    mesh.rod((0, y, 0.035), (0.006, y + 0.009, 0.035), 0.0007, IVORY, n=4)


@lru_cache(maxsize=48)
def hand(index, side, skin):
    """Build immutable open, pointing or prop-holding hands for the four stations."""
    mesh = _Mesh()
    _palm(mesh, side, skin)
    tip_colour = sum(
        min(round(1.06 * ((skin >> shift) & 0xFF)), 255) << shift
        for shift in (16, 8, 0)
    )
    if index == 3 and side < 0:
        fingers = _STOPWATCH_GRIP
        thumb = (
            (-0.022, 0.004, -0.005),
            (-0.041, 0.015, 0.003),
            (-0.047, 0.023, 0.019),
            (-0.045, 0.028, 0.033),
            (-0.041, 0.030, 0.037),
        )
    elif index == 3:
        fingers = _PEN_GRIP
        thumb = (
            (-0.022, 0.003, -0.003),
            (-0.040, 0.023, -0.005),
            (-0.046, 0.043, -0.014),
            (-0.044, 0.051, -0.024),
            (-0.039, 0.054, -0.028),
        )
    elif side > 0:
        fingers = _POINT
        thumb = (
            (-0.023, 0.001, -0.003),
            (-0.042, 0.018, -0.007),
            (-0.046, 0.038, -0.016),
            (-0.039, 0.050, -0.025),
            (-0.033, 0.054, -0.027),
        )
    else:
        fingers = _OPEN
        thumb = (
            (-0.022, 0.002, -0.003),
            (-0.043, 0.015, -0.006),
            (-0.052, 0.031, -0.009),
            (-0.055, 0.043, -0.013),
            (-0.056, 0.049, -0.016),
        )
    for x, width, finger in zip(
        _ROOTS, (0.0101, 0.0099, 0.0094, 0.0082), fingers, strict=True
    ):
        _digit(
            mesh, side, ((x, 0.024 - 0.10 * x, 0.001), *finger), width, skin, tip_colour
        )
    _digit(mesh, side, thumb, 0.013, skin, tip_colour, thumb=True)
    if index == 3 and side < 0:
        _stopwatch(mesh)
    elif index == 3:
        mesh.rod(NIB, (-0.035, 0.063, -0.039), 0.003, INK, caps=True)
        mesh.rod(
            (-0.035, 0.063, -0.039), (-0.015, -0.022, 0.105), 0.007, _PEN, caps=True
        )
        mesh.rod(
            (-0.015, -0.022, 0.105), (-0.014, -0.026, 0.112), 0.007, METAL, caps=True
        )
    elif index == 0 and side < 0:
        _wristwatch(mesh)
    return mesh.finish()
