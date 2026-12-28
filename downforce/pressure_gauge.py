"""A direct tyre pressure gauge with its chuck mouth at the origin and grip at +Z."""

from functools import lru_cache
from itertools import pairwise
from math import cos, hypot, radians, sin, sqrt

import numpy as np

from .car_mesh import _circle, _Mesh

_BRASS, _DARK_BRASS = 0xCC9955, 0x896139
_STEEL, _NICKEL = 0x727E80, 0xC8D1CF
_RUBBER, _GRIP = 0x212628, 0x393E3F
_OXIDE, _RED, _LIP = 0x812C23, 0xC83C2E, 0xE45740
_IVORY, _INK, _HAND = 0xF1ECD7, 0x212D2E, 0xDA341E
_FACE_DEPTH = 0.015
_PRINT_DEPTH = _FACE_DEPTH + 0.0004
_AXLE_DEPTH = _FACE_DEPTH + 0.003
_DIAL_CENTRE = np.array((0, 0.008, 0.205), dtype=np.float32)
_TILT = 1 / sqrt(2)
# Columns point left along the dial, up along the dial and out towards the operator.
_DIAL_AXES = np.array(
    ((1, 0, 0), (0, _TILT, -_TILT), (0, _TILT, _TILT)), dtype=np.float32
)
_GLYPHS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "011", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "P": ("110", "101", "110", "100", "100"),
    "S": ("111", "100", "111", "001", "111"),
    "I": ("111", "010", "010", "010", "111"),
}


def _bearing(reading):
    # Seen from -Y, the game's camera projects local +X towards screen left.
    return radians(-40 + 260 * reading)


def _shell(mesh, profile, colour, shine, *, n):
    """Turn a radius and height profile around Z, starting on its underside."""
    circle = _circle(n)
    for (r0, z0), (r1, z1) in pairwise(profile):
        length = hypot(z1 - z0, r0 - r1)
        radial, axial = (z1 - z0) / length, (r0 - r1) / length
        lower = [(r0 * x, r0 * y, z0) for x, y in circle]
        upper = [(r1 * x, r1 * y, z1) for x, y in circle]
        normals = [(radial * x, radial * y, axial) for x, y in circle]
        for i in range(n):
            j = (i + 1) % n
            mesh.face(
                colour,
                (lower[i], lower[j], upper[j], upper[i]),
                shine,
                (normals[i], normals[j], normals[j], normals[i]),
            )


def _shank():
    mesh = _Mesh()
    # Recess the valve socket around its contact pin so the brass mouth seats on the stem.
    _shell(mesh, ((0.0058, 0.010), (0.0058, 0), (0.0115, 0)), _DARK_BRASS, 0.47, n=12)
    _shell(
        mesh,
        ((0.0115, 0), (0.014, 0.003), (0.014, 0.015), (0.011, 0.021), (0.007, 0.021)),
        _BRASS,
        0.6,
        n=12,
    )
    mesh.rod((0, 0, 0.010), (0, 0, 0.014), 0.0058, _RUBBER, n=12, caps=True)
    mesh.rod((0, 0, 0.004), (0, 0, 0.013), 0.002, _BRASS, n=6, caps=True)
    mesh.rod((0, 0, 0.016), (0, 0, 0.175), 0.007, _NICKEL, n=12, caps=True)
    mesh.rod((0, 0, 0.024), (0, 0, 0.032), 0.009, _DARK_BRASS, n=6, caps=True)
    mesh.rod((0, 0, 0.147), (0, 0, 0.157), 0.011, _STEEL, n=6, caps=True)
    _shell(
        mesh,
        (
            (0.007, 0.062),
            (0.013, 0.062),
            (0.017, 0.067),
            (0.017, 0.139),
            (0.013, 0.144),
            (0.007, 0.144),
        ),
        _RUBBER,
        0.12,
        n=12,
    )
    for z in (0.072, 0.077, 0.129, 0.134):
        _shell(
            mesh,
            (
                (0.0168, z),
                (0.0178, z + 0.001),
                (0.0178, z + 0.002),
                (0.0168, z + 0.003),
            ),
            _GRIP,
            0.16,
            n=12,
        )
    return mesh.finish()


def _print_label(mesh, label, centre, cell):
    x0 = centre[0] + (4 * len(label) - 1) * cell / 2
    y0 = centre[1] + 2.5 * cell
    for letter, glyph in enumerate(label):
        for row, bits in enumerate(_GLYPHS[glyph]):
            for col, bit in enumerate(bits):
                if bit == "1":
                    x, y, z = (
                        x0 - cell * (4 * letter + col + 1),
                        y0 - cell * row,
                        _PRINT_DEPTH,
                    )
                    mesh.face(
                        _INK,
                        (
                            (x, y - cell, z),
                            (x + cell, y - cell, z),
                            (x + cell, y, z),
                            (x, y, z),
                        ),
                        0.08,
                    )


def _dial():
    mesh = _Mesh()
    n = 32
    mesh.rod((0, 0, -0.022), (0, 0, 0.008), 0.046, _STEEL, n=n, shine=0.64, caps=True)
    _shell(mesh, ((0.044, -0.020), (0.051, -0.017), (0.055, -0.011)), _OXIDE, 0.2, n=n)
    _shell(mesh, ((0.055, -0.011), (0.055, 0.014)), _RED, 0.24, n=n)
    _shell(mesh, ((0.055, 0.014), (0.052, 0.020), (0.049, 0.020)), _LIP, 0.36, n=n)
    _shell(mesh, ((0.049, 0.020), (0.047, _FACE_DEPTH)), _NICKEL, 0.75, n=n)
    mesh.face(
        _IVORY, [(0.047 * x, 0.047 * y, _FACE_DEPTH) for x, y in _circle(n)], 0.16
    )
    for psi in range(41):
        angle = _bearing(psi / 40)
        x, y = cos(angle), sin(angle)
        inner = 0.037 if psi % 5 == 0 else 0.041
        half_width = 0.0012 if psi % 5 == 0 else 0.00055
        quad = [
            (r * x - t * y, r * y + t * x, _PRINT_DEPTH)
            for r, t in (
                (inner, -half_width),
                (0.045, -half_width),
                (0.045, half_width),
                (inner, half_width),
            )
        ]
        mesh.face(_INK if psi < 30 else _OXIDE, quad, 0.08)
        if psi % 10 == 0:
            _print_label(mesh, str(psi), (0.030 * x, 0.030 * y), 0.0015)
    _print_label(mesh, "PSI", (0, -0.018), 0.0012)
    return mesh.finish()


@lru_cache(maxsize=1)
def gauge():
    """Return the cached static mesh with the hand grip centred at z = 0.103 m."""
    dial = _dial().copy()
    dial[:, :3] = dial[:, :3] @ _DIAL_AXES.T + _DIAL_CENTRE
    dial[:, 3:6] = dial[:, 3:6] @ _DIAL_AXES.T
    mesh = np.concatenate((_shank(), dial))
    mesh.setflags(write=False)
    return mesh


@lru_cache(maxsize=1)
def needle():
    """Return the cached needle in dial space, with its tip pointing along +X."""
    mesh = _Mesh()
    outline = (
        (-0.014, -0.0038),
        (0.008, -0.0029),
        (0.041, 0),
        (0.008, 0.0029),
        (-0.014, 0.0038),
    )
    bottom = [(x, y, -0.0008) for x, y in outline]
    top = [(x, y, 0.0012) for x, y in outline]
    mesh.face(_HAND, top, 0.35)
    mesh.face(_OXIDE, bottom[::-1], 0.24)
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        mesh.face(_OXIDE, (bottom[i], bottom[j], top[j], top[i]), 0.24)
    mesh.rod((0, 0, -0.001), (0, 0, 0.002), 0.0045, _INK, n=12, caps=True)
    mesh.rod((0, 0, 0.001), (0, 0, 0.0027), 0.0021, _NICKEL, n=8, caps=True)
    return mesh.finish()


def needle_pose(reading):
    """Transform the needle into gauge space for a fraction of the 0–40 PSI scale."""
    angle = _bearing(max(0.0, min(1.0, reading)))
    c, s = cos(angle), sin(angle)
    pose = np.eye(4, dtype=np.float32)
    pose[:3, :3] = _DIAL_AXES @ np.array(
        ((c, -s, 0), (s, c, 0), (0, 0, 1)), dtype=np.float32
    )
    pose[:3, 3] = _DIAL_CENTRE + _AXLE_DEPTH * _DIAL_AXES[:, 2]
    return pose
