"""Swept locks, feline ears and role-specific silhouettes for the Wren mechanics.

Coordinates follow catgirl_faces. A lock is a curved, tapered solid with a
flattened section across the scalp and a rounder section on loose hair.
"""

from itertools import pairwise
from math import cos, sin, tau

import numpy as np

from .car_mesh import _circle, _unit


def _surface(m, rings, colour, *, gloss=0.12):
    """Smooth loft of closed contours. Keep the winding of each ring."""
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(around, np.gradient(rings, axis=0))
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    for j, (a, b) in enumerate(pairwise(rings)):
        na, nb = normals[j : j + 2]
        for i in range(len(a)):
            m.face(
                colour,
                (a[i - 1], a[i], b[i], b[i - 1]),
                gloss,
                (na[i - 1], na[i], nb[i], nb[i - 1]),
            )


def _lock(m, colour, path, out=(0, 1, 0), thick=0.48):
    """Interpolate centreline and half width together with a cubic spline."""
    keys = np.asarray(path, float)
    slope = np.gradient(keys, axis=0)
    steps = 3
    curve = np.empty((len(keys) - 1, steps, 4))
    for i in range(steps):
        t = i / steps
        curve[:, i] = (
            keys[:-1]
            + (keys[1:] - keys[:-1]) * t * t * (3 - 2 * t)
            + t * (1 - t) * ((1 - t) * slope[:-1] - t * slope[1:])
        )
    curve = np.vstack((curve.reshape(-1, 4), keys[-1]))
    centre, radii = curve[:, :3], curve[:, 3:4]
    tangent = np.gradient(centre, axis=0)
    side = np.cross(tangent, out)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    normal = np.cross(side, tangent)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    # Keep the broadest face on the outside of the curl.
    rings = np.stack(
        [centre + radii * (x * side - y * thick * normal) for x, y in _circle(7)], axis=1
    )
    _surface(m, rings, colour)
    for ring, axis in ((rings[0], -tangent[0]), (rings[-1], tangent[-1])):
        m.face(colour, ring, 0.08, [_unit(axis)] * len(ring))


def _ear(m, side, look):
    # Concave inner cup framed by a raised velvet rim. Its face is angled
    # outwards slightly so the white inner fur still reads at three quarters.
    outline = [
        (20, 208),
        (28, 234),
        (46, 259),
        (70, 281),
        (96, 304),
        (102, 306),
        (107, 299),
        (113, 265),
        (115, 229),
        (110, 200),
        (101, 178),
        (67, 191),
    ]

    def ring(scale, depth):
        points = []
        for x, z in outline[::side]:
            x = 78 + (x - 78) * scale
            z = 237 + (z - 237) * scale
            points.append((side * x, depth + 0.23 * (78 - x) - 0.18 * (z - 237), z))
        return points

    rear, rim, edge, inner = (ring(*s) for s in ((0.76, -23), (1, 16), (0.78, 26), (0.58, 12)))
    for a, b, tint in ((rear, rim, look.hair), (rim, edge, look.light), (edge, inner, 0xCC7884)):
        for i in range(len(a)):
            m.face(tint, (a[i - 1], a[i], b[i], b[i - 1]), 0.06)
    m.face(0xFAAFAC, inner, 0.05)
    for i in range(len(rear)):
        m.face(look.shade, (rear[i], rear[i - 1], (side * 76, -40, 228)), 0.07)
    for i, (x, z) in enumerate(((46, 250), (60, 262), (82, 269), (96, 243))):
        _lock(
            m,
            0xFFF0DA if i != 1 else 0xFFE4D2,
            [
                (side * (77 + 5 * i), 28, 207, 14),
                (side * (66 + 6 * i), 31, 232, 12),
                (side * x, 25, z, 0.9),
            ],
        )


def _crown(m, look):
    rings = []
    for z, width, depth, drop in (
        (111, 85, 91, 80),
        (152, 104, 115, 83),
        (188, 102, 115, 32),
        (217, 85, 97, 8),
        (239, 57, 65, 1),
        (250, 25, 31, 0),
        (252, 6, 7, 0),
    ):
        ring = []
        for x, y in _circle(28):
            t = (1 - y) / 2
            height = z - drop * t
            if z == 111:
                # Tuck the hairline inside the forehead, above the eyes.
                height += 57 * max(0, y)
            ring.append((width * x, depth * y - 6, height))
        rings.append(ring)
    _surface(m, rings, look.hair)
    m.face(look.hair, rings[-1], 0.1)


def _fringe(m, role, look, *, pins=True):
    # Break up the hairline with an asymmetric part and a few finer flyaways.
    style = {
        "gun": (32, -11, -29, 119),
        "chief": (-12, -4, 16, 116),
        "carrier": (0, 2, 18, 111),
        "jack": (-28, 10, 37, 126),
    }
    part, mid, tip, length = style[role]
    for side in (-1, 1):
        x = side * 68
        _lock(
            m,
            look.shade,
            [(part, 36, 233, 10), (0.70 * x, 77, 194, 34), (x, 77, 156, 21), (x * 1.13, 66, 94, 1)],
        )
        _lock(
            m,
            look.hair,
            [
                (part, 30, 240, 8),
                (0.70 * x, 79, 207, 32),
                (x * 1.04, 84, 165, 23),
                (x * 1.28, 67, 120, 12),
                (x * 1.53, 59, 102, 0.8),
            ],
        )
        _lock(
            m,
            look.hair,
            [
                (0.73 * x, 57, 192, 14),
                (1.2 * x, 75, 138, 21),
                (1.24 * x, 73, 91, 13),
                (0.93 * x, 83, 65 if role != "gun" else 50, 1),
            ],
        )
        _lock(
            m,
            look.hair,
            [
                (x, 87, 172, 6),
                (1.18 * x, 86, 134, 10),
                (1.11 * x, 88, 98, 6),
                (0.89 * x, 86, 84, 0.6),
            ],
        )
        _lock(
            m, look.light, [(x, 86, 185, 0.7), (1.14 * x, 86, 166, 2.5), (1.27 * x, 78, 140, 0.6)]
        )
        _lock(
            m,
            look.hair,
            [
                (part, 62, 226, 10),
                (x * 0.46, 100, 192, 33),
                (x * 0.64, 104, 160, 20),
                (x * 0.86, 101, 126 if side == -1 else 134, 1),
            ],
        )
    _lock(
        m,
        look.hair,
        [
            (part, 42, 240, 6),
            (part, 96, 208, 26),
            (mid, 113, 159, 23),
            (tip * 0.76, 114, 129, 10),
            (tip, 114, length, 0.7),
        ],
    )
    _lock(
        m,
        look.light,
        [(part, 100, 213, 0.8), ((part + mid) / 2 - 3, 123, 179, 3.6), (mid - 2, 126, 159, 0.6)],
    )
    _lock(
        m,
        look.hair,
        [
            (part, 71, 227, 6),
            (mid - 11, 119, 177, 8),
            (mid - 13, 120, 137, 6),
            (tip - 20, 114, length - 9, 0.5),
        ],
    )
    side = -1 if role in ("chief", "carrier") else 1
    _lock(
        m,
        look.hair,
        [
            (part, 47, 231, 10),
            (part + 23 * side, 92, 206, 18),
            (46 * side, 107, 162, 16),
            (66 * side, 100, 129, 8),
            (81 * side, 88, 120, 0.7),
        ],
    )
    if role in ("jack", "chief"):
        _lock(m, look.hair, [(part, 0, 240, 6), (part - 23, 18, 262, 4), (part - 52, 45, 244, 0.8)])
    if pins and role == "gun":
        for z in (158, 172):
            a, b = (51, 115, z + 9), (87, 92, z - 5)
            m.rod(a, b, 3.3, 0xFFBF1F, n=6, caps=True)
            m.rod((53, 117, z + 10), (82, 98, z), 1.1, 0xFFE593, n=4)


def _nape(m, role, look):
    # Overlapping scalloped tufts on the back of the bob and below the ears.
    bob = role == "gun"
    for i in range(11):
        angle = (i - 5) * tau / 18
        x, y = sin(angle), -cos(angle)
        end = (12 if bob else 52) + (i * 7 % 19) - 19 * abs(x)
        reach = 116 if bob else 90
        _lock(
            m,
            look.hair,
            [
                (44 * x + 12 * y, 50 * y, 226, 15),
                (86 * x + 14 * y, 101 * y - 9 * x, 181, 27),
                (99 * x + 10 * y, 115 * y - 8 * x, 130, 31),
                (105 * x, 121 * y, 88, 29),
                (reach * x - 9 * y, reach * y + 9 * x, end + 27, 17),
                (0.78 * reach * x - 23 * y, 0.82 * reach * y + 23 * x, end, 1),
            ],
            out=(x, y, 0),
            thick=0.58,
        )
    for s in (-1, 1):
        _lock(
            m,
            look.hair,
            [
                (s * 52, 16, 223, 8),
                (s * 97, 32, 178, 24),
                (s * 108, 32, 115, 17),
                (s * 114, 33, 52, 12),
                (s * 98, 54, 21 if bob else 45, 0.6),
            ],
            out=(s, 0.4, 0),
        )
        if bob:
            _lock(
                m,
                look.hair,
                [
                    (s * 65, 33, 198, 15),
                    (s * 90, 68, 143, 20),
                    (s * 100, 63, 75, 21),
                    (s * 94, 61, 28, 12),
                    (s * 70, 63, 4, 0.7),
                ],
                out=(s, 1, 0),
            )


def _ponytail(m, role, look, side):
    # A high tumbling ponytail for the chief, a low side tie for the carrier.
    if role == "chief":
        root = (21, -109, 189)
        path = [(42, -162, 191), (81, -205, 148), (120, -214, 57), (140, -192, 0), (128, -151, -46)]
        spread = (0.7, -0.25, 0)
    else:
        root = (76, -73, 98)
        path = [
            (114, -113, 98),
            (158, -137, 64),
            (168, -134, 11),
            (178, -116, -40),
            (207, -92, -61),
        ]
        spread = (0.18, -0.7, 0)
    x, y, z = root
    m.ball((side * x, y, z), (41, 36, 35), 0x202843, 0.21, 10, 6)
    for i in (-1, 0, 1, 2):
        locks = [(side * x, y, z, 28)]
        for j, (px, py, pz) in enumerate(path):
            k = (16, 27, 28, 22, 29)[j] * i
            radius = (44, 47, 38, 19, 1)[j]
            locks.append((side * (px + spread[0] * k), py + spread[1] * k, pz - 12 * i, radius))
        _lock(
            m,
            look.shade if i == -1 else look.hair,
            locks,
            out=(0.15, 0.95, 0.1) if role == "chief" else (side, 0.5, 0.2),
            thick=0.76,
        )
    # Small ribbon curl peeled off the outside of the tied bundle.
    _lock(
        m,
        look.hair,
        [
            (side * (px + 26), py - 30, pz + 9, r)
            for (px, py, pz), r in zip(path, (7, 12, 10, 7, 0.6), strict=True)
        ],
    )


def _braid(m, look, side):
    # Two alternating diagonal plaits, tapering into a navy elastic and brush.
    for i in range(6):
        sign = side * (-1) ** i
        x, y, z = side * (81 + 11 * i), -69 - 7 * i, 100 - 24 * i
        r = 24 - 1.8 * i
        _lock(
            m,
            look.hair if i % 2 else 0xEA8144,
            [
                (x - sign * 16, y, z + 18, 12),
                (x + sign * 10, y - 8, z, r),
                (x + sign * 12, y, z - 14, r),
                (x - sign * 7, y, z - 38, 7),
            ],
            out=(0, 1, 0),
            thick=1.08,
        )
    m.ball((side * 141, -107, -47), (20, 21, 12), 0x25344B, 0.21, 10, 5)
    _lock(
        m,
        look.hair,
        [(side * 141, -107, -48, 12), (side * 149, -106, -70, 18), (side * 171, -107, -91, 1)],
        thick=0.9,
    )


def hair(m, role, look, side):
    _crown(m, look)
    _nape(m, role, look)
    for s in (-1, 1):
        _ear(m, s, look)
    _fringe(m, role, look)
    if role in ("carrier", "chief"):
        _ponytail(m, role, look, side)
    if role == "jack":
        _braid(m, look, side)
