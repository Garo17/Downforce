"""Wren crew portraits. All dimensions in mm from the chin, +Y forwards.

The eyes, expressions and freckles are curved strips on the same surface as
the cheek. This keeps the profiles intact in the pit camera and in glTF,
without a texture atlas or a camera-facing plane.
"""

from functools import lru_cache
from itertools import pairwise
from math import exp, sqrt
from typing import NamedTuple

import numpy as np

from .car_mesh import _circle, _unit


class Portrait(NamedTuple):
    skin: int
    hair: int
    shade: int
    light: int
    iris: int
    glint: int


PORTRAITS = {
    "gun": Portrait(0xFFD0B1, 0x302D53, 0x1C1934, 0x645F90, 0xB05B17, 0xFFCB4A),
    "chief": Portrait(0xFFD2BC, 0xEE809B, 0xAF415F, 0xFFC1D0, 0x156780, 0x64E5DB),
    "carrier": Portrait(0xFFDBC9, 0xCEC3E1, 0x897EA8, 0xF6F2FF, 0x65469D, 0xC39EFF),
    "jack": Portrait(0xF8BD98, 0xCC6033, 0x853B27, 0xFFAB68, 0x386747, 0xACDA66),
}

# Height, half width, front depth, back, nose relief.
_PROFILE = (
    (5, 10, 81, 44, 0),
    (12, 31, 91, -4, 0),
    (26, 53, 98, -37, 0),
    (42, 68, 102, -48, 0),
    (57, 77, 101, -66, 1),
    (66, 81, 101, -78, 5),
    (72, 83, 101, -84, 11),
    (80, 85, 101, -89, 7),
    (95, 87, 100, -96, 4),
    (113, 88, 100, -102, 2),
    (130, 89, 103, -105, 0),
    (155, 90, 104, -108, 0),
    (181, 86, 96, -104, 0),
    (205, 74, 80, -88, 0),
    (223, 51, 53, -65, 0),
    (232, 21, 21, -31, 0),
)
_INK = 0x331D34


def _front(x, w, depth, back, relief):
    bulge = sqrt(max(0, 1 - (x / w) ** 2))
    return depth - 0.44 * (depth - back) * (1 - bulge) + relief * exp(-((x / 9) ** 2))


@lru_cache(maxsize=128)
def _section(z):
    for a, b in pairwise(_PROFILE):
        if z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return tuple(u + (v - u) * t for u, v in zip(a[1:], b[1:], strict=True))
    raise ValueError(z)


def _skin(m, skin):
    # More samples along the bridge of the nose and outer corners of the eyes.
    steps = (0.066, 0.13, 0.24, 0.36, 0.49, 0.61, 0.72, 0.8, 0.885, 0.95, 0.987)
    rings = []
    for z, w, front, back, nose in _PROFILE:
        centre = front - 0.44 * (front - back)
        xs = [1, *reversed(steps), 0, *(-x for x in steps), -1]
        ring = [(w * x, _front(w * x, w, front, back, nose), z) for x in xs]
        ring.extend((w * x, centre + y * (centre - back), z) for x, y in _circle(16)[9:])
        rings.append(ring)
    points = np.array(rings)
    normals = np.cross(np.roll(points, -1, 1) - np.roll(points, 1, 1), np.gradient(points, axis=0))
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    m.face(skin, rings[0][::-1], 0.04, [(0, 0, -1)] * len(rings[0]))
    for j, (a, b) in enumerate(pairwise(rings)):
        na, nb = normals[j : j + 2]
        for i in range(len(a)):
            m.face(
                skin, (a[i - 1], a[i], b[i], b[i - 1]), 0.04, (na[i - 1], na[i], nb[i], nb[i - 1])
            )
    # Blend warmth into the cheeks using the vertex colours.
    p = np.array(m.vertices)
    x, y, z = p[:, :3].T
    blush = np.exp(-(((abs(x) - 54) / 24) ** 2 + ((z - 77) / 14) ** 2)) * (y > 0)
    p[:, 7:9] -= blush[:, None] * (0.155, 0.085)
    m.vertices[:] = list(p)


def _strip(m, side, colour, lift, columns):
    """Stroke specified by (horizontal position, lower edge, upper edge)."""
    last = prev = None
    for u, low, high in columns:
        x = side * u
        edge = [(x, _front(x, *_section(z)) + lift, z) for z in (low, high)]
        normal = _unit((x / 106, 1, 0))
        if last is not None:
            m.face(colour, (*last, *edge[::-1]), 0.02, (prev, prev, normal, normal))
        last, prev = edge, normal


def _oval(m, x, z, w, h, colour, lift):
    outline = [(x + u * w, z + v * h) for u, v in _circle(12)]
    centre = (x, _front(x, *_section(z)) + lift, z)
    normal = _unit((x / 106, 1, 0))
    points = [(u, _front(u, *_section(v)) + lift, v) for u, v in outline]
    for i in range(len(points)):
        m.face(colour, (centre, points[i - 1], points[i]), 0.02, [normal] * 3)


def _eye(m, side, role, look):
    # The outer corner lifts on the gunner and relaxes on the carrier.
    tilt = {"gun": 3, "carrier": -3}.get(role, 1)
    lids = [
        (14, 97, 98),
        (19, 94, 105),
        (26, 92, 110),
        (34, 91, 113),
        (42, 92, 114),
        (50, 94, 113),
        (56, 97, 111),
        (61, 101, 107),
        (64, 104, 105),
    ]
    lids = [(x, a + tilt * (x - 35) / 28, b + tilt * (x - 35) / 28) for x, a, b in lids]
    _strip(m, side, 0xFFF9F1, 1.35, lids)
    cx = side * 36
    _oval(m, cx, 103, 12.6, 12.2, _INK, 2.4)
    _oval(m, cx, 102, 10.8, 10.2, look.iris, 3.0)
    _oval(m, cx, 97.8, 9.0, 5.2, look.glint, 3.5)
    _oval(m, cx, 105, 5.5, 8.4, 0x23192F, 4.1)
    _oval(m, cx - 4, 108.5, 3.55, 3.7, 0xFFFFFF, 4.65)
    _oval(m, cx + 5, 99, 1.7, 1.8, 0xFFFFF2, 4.7)
    # Winged upper lash, a broken lower lid and a thin swept eyebrow.
    width = (0.5, 1.5, 2.8, 3.6, 4.1, 4.8, 5.2, 5.9, 5.8)
    lash = [(x, top - 1.2, top + w) for (x, _, top), w in zip(lids, width, strict=True)]
    lash += [(68, 106 + tilt, 111 + tilt), (73, 113 + tilt, 113.6 + tilt)]
    _strip(m, side, _INK, 3.6, lash)
    for x, z in ((54, 114), (60, 111)):
        z += tilt
        _strip(m, side, _INK, 3.7, [(x, z - 3, z + 0.8), (x + 7, z + 5, z + 5.6)])
    _strip(m, side, 0x793E41, 2, [(x, a - 1.1, a + 0.4) for x, a, _ in lids[5:]])
    brow = 124 if role == "gun" else 129
    _strip(
        m,
        side,
        look.shade,
        1.6,
        [(15, brow, brow + 2), (32, 131, 135), (46, 132, 135), (61, 127, 128)],
    )
    if role == "jack":
        for x, z in ((26, 78), (37, 73), (47, 80), (53, 71), (59, 76), (65, 81)):
            _oval(m, side * x, z + side * (x % 4), 1.18, 1.3, 0xB35A44, 1.35)


def face(m, role, look=None, *, fang=True):
    if look is None:
        look = PORTRAITS[role]
    _skin(m, look.skin)
    for side in (-1, 1):
        _eye(m, side, role, look)
        _oval(m, 4.7 * side, 68, 1.65, 0.8, 0xCC735F, 1.0)
        m.ball((side * 86, 10, 89), (14, 23, 31), look.skin, 0.04, 10, 6)
        m.ball((side * 93, 18, 90), (9, 13, 20), 0xDD866E, 0.04, 8, 5)
    if role in ("chief", "jack"):
        depth = 30 if role == "chief" else 36
        _strip(
            m,
            1,
            0x832F43,
            1.3,
            [
                (-21, 49, 50),
                (-15, depth + 6, 48),
                (-7, depth + 1, 47),
                (1, depth, 47),
                (10, depth + 2, 48),
                (16, depth + 7, 50),
                (21, 51, 52),
            ],
        )
        _strip(
            m,
            1,
            0xFC878B,
            2,
            [(-12, depth + 4, depth + 5), (0, depth, depth + 9), (13, depth + 4, depth + 5)],
        )
        _strip(
            m,
            1,
            0xFFF8EA,
            2.3,
            [(-20, 48, 49), (-12, 44, 47), (0, 44, 46), (12, 45, 47), (20, 49, 50)],
        )
        if fang and role == "chief":
            _strip(m, 1, 0xFFF8EA, 2.6, [(10, 44, 46), (13, 40, 46), (15, 45, 46)])
    else:
        _strip(
            m,
            1,
            0x923D48,
            1.5,
            [
                (-19, 46, 47),
                (-15, 44, 46),
                (-7, 43, 45),
                (1, 43.5, 45),
                (10, 43, 45),
                (15, 44, 46),
                (19, 47, 48),
            ],
        )
