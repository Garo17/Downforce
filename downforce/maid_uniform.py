"""Maid pit uniforms on the common crew skeleton."""

from functools import lru_cache
from itertools import pairwise
from math import copysign, cos, pi, sin, tau

import numpy as np

from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .catgirl_uniform import _forearm
from . import crew_gear
from .crew_cloth import limb as _limb_loft, loft as _smooth_loft
from .crew_mesh import _wren
from .school_uniform import _PROFILE, _fold_depth, _front

_WHITE = 0xFAF5F5
_LINEN = 0xEAE3ED
_THREAD = 0xFFF9F0
_SEAM = 0xC9BECE
_FRONT = (0, 1, 0)


def _curve(value, power):
    return copysign(abs(value) ** power, value)


def _cloth(m, points, colours, outward=_FRONT, shine=0.09):
    """Smooth the fabric in both directions, including the crests of folds."""
    points = np.asarray(points)
    normals = np.cross(np.gradient(points, axis=0), np.gradient(points, axis=1))
    normals *= np.sign(np.sum(normals * outward, axis=2, keepdims=True))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    for i in range(points.shape[0] - 1):
        for j, colour in enumerate(colours):
            corners = (i, i, i + 1, i + 1), (j, j + 1, j + 1, j)
            m.face(colour, points[corners], shine, normals[corners])


def _pipe(m, points, colour, radius, shine=0.14):
    for a, b in pairwise(points):
        m.rod(a, b, radius, colour, n=4, shine=shine)


def _dress(m, colour, skin):
    section = [(_curve(x, 0.86), _curve(y, 0.70)) for x, y in _circle(40)]
    rings = [
        [
            (x * width, y * ((front if y > 0 else back) + _fold_depth(x * width, z)), z)
            for x, y in section
        ]
        for z, width, front, back in _PROFILE
    ]
    _smooth_loft(m, rings, [colour] * (len(rings) - 1), 0.12)
    neck = [
        [(x * width, cy + y * depth, z) for x, y in _circle(24)]
        for z, cy, width, depth in (
            (0.565, 0.002, 0.056, 0.049),
            (0.582, 0.007, 0.053, 0.049),
            (0.613, 0.018, 0.044, 0.047),
            (0.649, 0.029, 0.044, 0.045),
        )
    ]
    _smooth_loft(m, neck, [skin] * (len(neck) - 1))


def _bib(m, colour, accent, branded):
    def point(u, v):
        width = 0.094 + 0.027 * v
        scallop = (0.0035 * cos(u * 5 * pi) + 0.002 * cos(u * 10 * pi)) * v**10
        z = 0.151 + (0.225 + 0.021 * u**2) * v + scallop
        gather = 0.006 * (1 - v) * sin((3.0 * u + 1.45 * v) * pi)
        return _front(u * width, z, 0.010 + gather)

    us = np.linspace(-1, 1, 41)
    vs = (0, 0.075, 0.17, 0.28, 0.39, 0.51, 0.64, 0.77, 0.89, 0.959, 1.0)
    _cloth(m, [[point(u, v) for v in vs] for u in us], (_WHITE,) * 9 + (_THREAD,))
    _pipe(m, [point(u, 0.971) for u in us], accent, 0.00165, 0.37)

    if branded:
        wordmark = _Mesh()
        # Use the existing Wren glyphs with the same forward-facing stitch.
        _wren(wordmark, 1, 0.033, 0.016, human.cloth_shade(colour, 0.74))
        for x, _, z, nx, ny, nz, r, g, b, shine in wordmark.vertices:
            height = z - 0.053
            x += 0.18 * (height - 0.350)
            v = (height - 0.151) / 0.225
            _, y, _ = point(x / (0.094 + 0.027 * v), v)
            m.vertices.append((x, y + 0.0026, height, nx, ny, nz, r, g, b, shine))


def _strap_path():
    # Centreline from the front waist up over the shoulder to the rear waist.
    knots = np.asarray(
        (
            (0.103, 0.110, 0.153),
            (0.111, 0.121, 0.236),
            (0.117, 0.143, 0.337),
            (0.123, 0.140, 0.419),
            (0.128, 0.119, 0.485),
            (0.132, 0.076, 0.536),
            (0.132, 0.023, 0.565),
            (0.131, -0.028, 0.565),
            (0.125, -0.076, 0.538),
            (0.116, -0.104, 0.485),
            (0.106, -0.118, 0.410),
            (0.100, -0.118, 0.319),
            (0.098, -0.113, 0.233),
            (0.101, -0.115, 0.153),
        )
    )
    knots = np.vstack((2 * knots[0] - knots[1], knots, 2 * knots[-1] - knots[-2]))
    rows = []
    for a, b, c, d in zip(knots, knots[1:], knots[2:], knots[3:]):
        for t in np.arange(8) / 8:
            rows.append(
                b
                + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (-a + 3 * b - 3 * c + d)))
            )
    rows = np.vstack((rows, knots[-2]))
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=1))]
    samples = np.linspace(0, distance[-1], 93)
    return np.column_stack([np.interp(samples, distance, values) for values in rows.T]), samples


def _straps(m, accent):
    path, distance = _strap_path()
    tangent = np.gradient(path, axis=0)
    normals = np.cross(tangent, (1, 0, 0))
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    phase = tau * 19 * distance
    for sign in (-1, 1):
        strap, ruffle = [], []
        for (x, y, z), normal, angle in zip(path, normals, phase, strict=True):
            crown = np.exp(-(((z - 0.535) / 0.14) ** 2))
            width = 0.013 + 0.029 * crown
            flare = min(1.0, (z - 0.148) * 8)
            strap.append(
                [
                    np.array((sign * (x + u * 0.017), y, z)) + normal * (0.0045 * (1 - u * u))
                    for u in (-1, -0.65, 0, 0.65, 1)
                ]
            )
            ruffle.append(
                [
                    np.array(
                        (
                            sign * (x + 0.016 + u * width * (0.90 + 0.15 * cos(angle))),
                            y,
                            z,
                        )
                    )
                    + normal
                    * (
                        0.001
                        + flare * (0.025 + 0.009 * crown) * sin(u * pi * 0.82)
                        + 0.012 * flare * (0.44 + 0.56 * crown) * sin(angle - 1.9 * u) * u
                    )
                    for u in (0, 0.18, 0.36, 0.58, 0.78, 1)
                ]
            )
        outward = normals[:, None, :]
        ruffle = np.asarray(ruffle)
        under = ruffle - 0.002 * outward
        _cloth(m, ruffle, (_LINEN, _WHITE, _WHITE, _THREAD, _WHITE), outward)
        _cloth(m, under, (_SEAM, _LINEN, _LINEN, _WHITE, _LINEN), -outward)
        for i in range(len(ruffle) - 1):
            m.face(
                _THREAD,
                (ruffle[i, -1], under[i, -1], under[i + 1, -1], ruffle[i + 1, -1]),
                0.09,
            )
        _cloth(m, strap, (_THREAD, _WHITE, _WHITE, _LINEN), outward)
        strap = np.asarray(strap)[::2]
        top = normals[::2] * 0.001
        _pipe(m, strap[:, 1] + top, _SEAM, 0.0009)
        _pipe(m, strap[:, 3] + top, accent, 0.0011, 0.29)


def _collar(m, accent):
    rings = [
        [(width * x, offset + depth * y, z - drop * max(0, y) ** 8) for x, y in _circle(28)]
        for z, width, depth, offset, drop in (
            (0.558, 0.075, 0.062, 0.004, 0.013),
            (0.567, 0.067, 0.060, 0.005, 0.011),
            (0.603, 0.050, 0.052, 0.015, 0.016),
            (0.608, 0.049, 0.050, 0.016, 0.018),
        )
    ]
    # Skin fills the open neck inside the collar. Avoid a visible top cap.
    for a, b in pairwise(rings):
        for i in range(len(a)):
            m.face(_WHITE, (a[i - 1], a[i], b[i], b[i - 1]), 0.09)
    for sign in (-1, 1):
        _cloth(
            m,
            [
                [_front(sign * x, z, lift) for x, z, lift in row]
                for row in (
                    (
                        (0.002, 0.578, 0.017),
                        (0.030, 0.600, 0.009),
                        (0.050, 0.596, 0.004),
                    ),
                    (
                        (0.006, 0.538, 0.022),
                        (0.033, 0.554, 0.027),
                        (0.073, 0.553, 0.010),
                    ),
                    (
                        (0.013, 0.518, 0.020),
                        (0.016, 0.514, 0.020),
                        (0.022, 0.515, 0.019),
                    ),
                )
            ],
            (_THREAD, _LINEN),
        )
    _cloth(
        m,
        [
            [_front(-width, z, 0.005), _front(0, z, 0.009), _front(width, z, 0.005)]
            for z, width in (
                (0.372, 0.026),
                (0.434, 0.033),
                (0.518, 0.042),
                (0.553, 0.057),
                (0.577, 0.009),
            )
        ],
        (_LINEN, _WHITE),
    )
    for z in (0.400, 0.428):
        m.ball(_front(0, z, 0.011), (0.0044, 0.0029, 0.0044), accent, 0.40, 10, 6)


def _bow(m, colour, accent):
    dark = human.cloth_shade(colour, 0.64)
    fold = human.cloth_shade(colour, 0.83)
    for sign in (-1, 1):
        tail = []
        for i, (x0, x1, z0, z1, lift) in enumerate(
            (
                (0.000, 0.025, 0.495, 0.508, 0.021),
                (0.013, 0.043, 0.461, 0.482, 0.026),
                (0.027, 0.071, 0.421, 0.443, 0.023),
                (0.028, 0.080, 0.407, 0.429, 0.017),
            )
        ):
            tail.append(
                [
                    _front(
                        sign * (x0 + (x1 - x0) * u),
                        z0 + (z1 - z0) * u + (0.009 * sin(pi * u) if i == 3 else 0),
                        lift + 0.012 * sin(pi * u),
                    )
                    for u in (0, 0.23, 0.48, 0.74, 1)
                ]
            )
        _cloth(m, tail, (dark, colour, colour, fold), shine=0.17)
        _pipe(m, [row[-1] for row in tail[1:]], accent, 0.0009, 0.27)

        rings = [
            [
                (sign * x, y + depth * c * (1 - 0.38 * cos(3 * pi * s)), z + height * s)
                for c, s in _circle(24)
            ]
            for x, y, z, depth, height in (
                (0.008, 0.131, 0.504, 0.013, 0.012),
                (0.023, 0.127, 0.506, 0.020, 0.021),
                (0.047, 0.118, 0.509, 0.021, 0.030),
                (0.066, 0.112, 0.510, 0.015, 0.034),
                (0.075, 0.112, 0.511, 0.006, 0.031),
                (0.078, 0.112, 0.512, 0.002, 0.012),
            )
        ]
        _smooth_loft(m, rings if sign > 0 else [ring[::-1] for ring in rings], [colour] * 5, 0.17)

    m.ball((0, 0.146, 0.504), (0.018, 0.019, 0.017), fold, 0.16, 16, 10)
    _brooch(m, accent)


def _brooch(m, accent):
    bright = _THREAD
    edge = human.cloth_shade(accent, 0.68)
    for sign in (-1, 1):
        for points in (
            (
                (0.003, 0.505),
                (0.013, 0.513),
                (0.030, 0.516),
                (0.023, 0.508),
                (0.010, 0.502),
            ),
            (
                (0.002, 0.501),
                (0.011, 0.506),
                (0.024, 0.510),
                (0.017, 0.500),
                (0.009, 0.496),
            ),
            (
                (0.001, 0.497),
                (0.009, 0.500),
                (0.017, 0.503),
                (0.012, 0.495),
                (0.005, 0.492),
            ),
        ):
            outline = [(sign * x, 0.164 - 0.15 * x, z) for x, z in points]
            centre = np.mean(outline, axis=0) + (0, 0.0035, 0)
            for i, (a, b) in enumerate(pairwise([*outline, outline[0]])):
                tint = (accent, bright, accent, edge, edge)[i]
                m.face(tint, (a, b, centre), 0.49)
    m.ball((0, 0.166, 0.503), (0.007, 0.005, 0.0105), accent, 0.48, 12, 8)


def _sleeve(m, colour, accent, skin, length, sign):
    rings = []
    for t, radius, gather in (
        (-0.180, 0.021, 0.001),
        (-0.126, 0.051, 0.002),
        (-0.045, 0.080, 0.004),
        (0.093, 0.096, 0.006),
        (0.215, 0.103, 0.008),
        (0.338, 0.102, 0.010),
        (0.440, 0.091, 0.011),
        (0.516, 0.077, 0.009),
        (0.547, 0.068, 0.004),
    ):
        ring = []
        for i, (x, z) in enumerate(_circle(32)):
            r = radius + gather * cos(tau * 8 * i / 32 + t * 2.4)
            ring.append((x * r, t * length, -z * r * 0.92))
        rings.append(ring)
    _smooth_loft(m, rings, [colour] * (len(rings) - 1), 0.13)
    _limb_loft(
        m,
        (
            (0.526, 0.068, _LINEN),
            (0.542, 0.073, _WHITE),
            (0.568, 0.073, _WHITE),
            (0.647, 0.070, _WHITE),
            (0.670, 0.068, _THREAD),
            (0.687, 0.063, _LINEN),
        ),
        length,
    )
    _limb_loft(m, ((0.614, 0.058, skin), (0.788, 0.055, skin), (1, 0.048, skin)), length, 0.1)
    m.ball((0, length, 0), (0.048, 0.047, 0.048), skin, 0.10, 12, 7)
    m.ball(
        (sign * 0.068, length * 0.602, 0.014),
        (0.007, 0.010, 0.010),
        accent,
        0.45,
        12,
        7,
    )


@lru_cache(maxsize=32)
def upper_body(role, colour, branded, accent, skin):
    """Build the dress bodice and articulated arms at the standard rig anchors."""
    from .crew_rig import FOREARM, UPPER_ARM

    torso, lower = _Mesh(), _Mesh()
    _dress(torso, colour, skin)
    _bib(torso, colour, accent, branded)
    _straps(torso, accent)
    _collar(torso, accent)
    _bow(torso, colour, accent)
    _forearm(lower, colour, skin, FOREARM - 0.023)
    forearm = lower.finish()
    parts = {"torso": torso.finish()}
    for prefix, sign in (("left_", -1), ("right_", 1)):
        upper = _Mesh()
        _sleeve(upper, colour, accent, skin, UPPER_ARM, sign)
        parts[prefix + "upper_arm"] = upper.finish()
        parts[prefix + "forearm"] = forearm
        parts[prefix + "hand"] = crew_gear.glove(role, sign, colour)
    return parts
