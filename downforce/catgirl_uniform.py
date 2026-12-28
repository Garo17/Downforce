"""The optional Wren pit crew's uniform and fur tails on the existing rig."""

from functools import lru_cache
from itertools import pairwise
from math import copysign, cos, sin

import numpy as np

from . import human_mesh as human
from .car_mesh import _circle, _Mesh, _unit
from .catgirl_faces import PORTRAITS
from .crew_cloth import cut as _cut, limb as _limb_loft, loft as _smooth_loft, normals as _normals
from . import crew_gear
from .crew_mesh import _radio, _wren
from .crew_rig import (
    FOREARM,
    PETITE,
    SHIN,
    THIGH,
    UPPER_ARM,
    _fit,
    _padded_shin,
)
from .scene3d import rotation

_WHITE = 0xF3F1F3
_STITCH = 0x9D9AA9
_LEATHER = 0x252532
_TIPS = {"gun": 0xFFF0E5, "chief": 0xFFC1CC, "carrier": 0xF2E8F4, "jack": 0xFFE6BD}

# Height, half width, front depth and back depth, from the hips to the collar.
_PROFILE = np.array(
    [
        (-0.081, 0.146, 0.100, 0.110),
        (-0.032, 0.180, 0.126, 0.136),
        (0.036, 0.183, 0.124, 0.138),
        (0.086, 0.169, 0.118, 0.126),
        (0.121, 0.155, 0.113, 0.115),
        (0.155, 0.152, 0.117, 0.113),
        (0.196, 0.137, 0.111, 0.105),
        (0.237, 0.136, 0.108, 0.102),
        (0.283, 0.148, 0.123, 0.106),
        (0.331, 0.157, 0.143, 0.111),
        (0.381, 0.173, 0.147, 0.117),
        (0.433, 0.180, 0.137, 0.119),
        (0.482, 0.199, 0.117, 0.113),
        (0.515, 0.195, 0.096, 0.100),
        (0.545, 0.154, 0.079, 0.084),
        (0.565, 0.057, 0.067, 0.051),
    ]
)
_SECTION = tuple((copysign(abs(x) ** 0.86, x), copysign(abs(y) ** 0.68, y)) for x, y in _circle(24))


def _depth(x, z, side=1):
    width = np.interp(z, _PROFILE[:, 0], _PROFILE[:, 1])
    depth = np.interp(z, _PROFILE[:, 0], _PROFILE[:, 2 if side > 0 else 3])
    y = (1 - min(1, abs(x / width)) ** (2 / 0.86)) ** 0.34
    return float(side * y * depth)


def _trace(m, points, colour, radius, offset=0.004):
    points = [(x, _depth(x, z) + offset, z) for x, z in points]
    for a, b in pairwise(points):
        m.rod(a, b, radius, colour, n=5, shine=0.12, caps=True)


def _shirt(m, uniform, branded, skin):
    rings = np.array(
        [
            [(x * width, y * (front if y > 0 else back), z) for x, y in _SECTION]
            for z, width, front, back in _PROFILE
        ]
    )
    cloth = (uniform.trousers,) * 3 + (_LEATHER,) + (_WHITE,) * 11
    normals = _normals(rings)
    vertices = np.concatenate((rings, normals), axis=2)
    m.face(uniform.trousers, rings[0][::-1], 0.08)
    for i, (a, b) in enumerate(pairwise(vertices)):
        for j in range(len(_SECTION)):
            front = _SECTION[j - 1][1] + _SECTION[j][1] > 0
            for triangle in ((a[j - 1], a[j], b[j]), (a[j - 1], b[j], b[j - 1])):
                # The team-colour yoke follows a continuous cut from the neckline
                # down to the side seam. The skin V is part of that surface.
                edge = 0.516 if front else 0.453
                slope = 0.55 if front else 0.20
                panels = []
                for panel, colour in zip(
                    _cut(
                        triangle,
                        [z - edge + slope * abs(x) for x, _, z, *_ in triangle],
                    ),
                    (cloth[i], uniform.shoulders),
                    strict=True,
                ):
                    closed, open_neck = (
                        _cut(
                            panel,
                            [0.67 * (z - 0.476) - abs(x) for x, _, z, *_ in panel],
                        )
                        if panel and front
                        else (panel, [])
                    )
                    panels.extend(((closed, colour), (open_neck, skin)))
                for panel, colour in panels:
                    if panel:
                        m.face(
                            colour,
                            [v[:3] for v in panel],
                            0.09,
                            [_unit(v[3:]) for v in panel],
                        )
    m.face(skin, rings[-1], 0.08)
    neck = [
        [(rx * x, offset + ry * y, z) for x, y in _circle(20)]
        for z, offset, rx, ry in (
            (0.547, 0.008, 0.057, 0.062),
            (0.575, 0.012, 0.053, 0.056),
            (0.604, 0.019, 0.044, 0.051),
            (0.647, 0.029, 0.044, 0.047),
        )
    ]
    _smooth_loft(m, neck, [skin] * (len(neck) - 1))

    # A short metal zip and folded pointed collar over the pale blouse.
    for sign in (-1, 1):
        _trace(
            m,
            [(sign * 0.049, 0.492), (sign * 0.074, 0.480), (sign * 0.107, 0.465)],
            uniform.trim,
            0.0048,
        )
        m.face(
            _WHITE,
            [
                (sign * x, y, z)
                for x, y, z in (
                    (0.052, 0.067, 0.568),
                    (0.099, 0.101, 0.532),
                    (0.062, 0.132, 0.492),
                    (0.035, 0.115, 0.525),
                )
            ],
            0.09,
            [_unit((0, 0.83, 0.56))] * 4,
        )
    _trace(m, [(0, 0.412), (0, 0.441), (0, 0.475)], _STITCH, 0.0048, 0.004)
    _trace(m, [(0, 0.412), (0, 0.436)], human.METAL, 0.0027, 0.008)
    _trace(m, [(0, 0.457), (0, 0.477)], human.METAL, 0.004, 0.009)

    _trace(m, [(-0.123, 0.407), (-0.089, 0.409), (-0.048, 0.407)], _STITCH, 0.0017)
    _trace(
        m,
        [
            (-0.120, 0.404),
            (-0.114, 0.358),
            (-0.089, 0.352),
            (-0.064, 0.357),
            (-0.051, 0.404),
        ],
        0xD3D0D8,
        0.0015,
    )
    _trace(m, [(-0.094, 0.381), (-0.100, 0.429)], uniform.shoulders, 0.0046, 0.006)
    _trace(m, [(-0.093, 0.391), (-0.097, 0.419)], human.METAL, 0.0016, 0.010)
    if branded:
        letters = _Mesh()
        _wren(letters, 1, 0.087, 0.017, uniform.shoulders)
        _wren(letters, -1, 0, 0.039, uniform.shoulders)
        for x, y, z, nx, ny, nz, r, g, b, shine in letters.vertices:
            m.vertices.append((x, _depth(x, z, ny) + ny * 0.004, z, nx, ny, nz, r, g, b, shine))

    buckle = 0.119
    m.box((0, buckle, 0.106), (0.057, 0.013, 0.036), human.METAL, 0.49)
    m.box((0, buckle + 0.008, 0.106), (0.042, 0.007, 0.023), _LEATHER)
    m.box((-0.012, buckle + 0.012, 0.106), (0.013, 0.004, 0.004), human.METAL)
    for sign in (-1, 1):
        m.box((sign * 0.084, 0.111, 0.106), (0.016, 0.013, 0.053), uniform.trousers, 0.08)
        m.box((sign * 0.083, -0.120, 0.106), (0.016, 0.013, 0.053), uniform.trousers, 0.08)


def _tail(m, role, size):
    base, tip = PORTRAITS[role].hair, _TIPS[role]
    # The first two points bury the root at the back of the waistband.
    # The curve sweeps behind the feet before rising and curling inward.
    profile = np.array(
        [
            (0.000, -0.107, 0.041, 0.035),
            (0.051, -0.182, 0.032, 0.042),
            (0.163, -0.227, 0.068, 0.050),
            (0.318, -0.251, 0.135, 0.054),
            (0.374, -0.242, 0.248, 0.047),
            (0.336, -0.221, 0.362, 0.031),
            (0.270, -0.200, 0.388, 0.004),
        ]
    )
    # Fit the root to the waistband but leave room for the curl to clear
    # the sleeves. Scale the curve before lofting so the fur stays round.
    profile[:, 0] *= size.leg
    profile[:, 1] *= size.torso[1]
    profile[:, 2:] *= size.torso[2]
    knots = np.concatenate(
        (2 * profile[:1] - profile[1:2], profile, 2 * profile[-1:] - profile[-2:-1])
    )
    rows = []
    segments = 6
    for a, b, c, d in zip(knots, knots[1:], knots[2:], knots[3:]):
        for t in np.arange(segments) / segments:
            rows.append(
                b
                + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (-a + 3 * b - 3 * c + d)))
            )
    rows.append(profile[-1])
    rings = []
    for i, ((x, y, z, radius), tangent) in enumerate(
        zip(rows, np.gradient(rows, axis=0), strict=True)
    ):
        axis = _unit(tangent[:3])
        u = np.array(_unit(np.cross(axis, (0, 1, 0))))
        v = np.cross(axis, u)
        rings.append(
            [
                (x, y, z)
                + (u * c + v * s) * radius * (1 + 0.048 * cos(j * 2.3 + 0.56 * i))
                + 0.0037 * sin(2.3 * j + 0.47 * i) * np.array(axis)
                for j, (c, s) in enumerate(_circle(12))
            ]
        )
    shades = [base] * (len(rows) - 1)
    if role == "jack":
        for start, end in ((8, 11), (15, 19), (23, 27)):
            shades[start:end] = [0x924228] * (end - start)
    shades[-7:] = [tip] * 7
    _smooth_loft(m, rings, shades, 0.06)


def _forearm(m, colour, skin, length):
    _limb_loft(
        m,
        (
            (-0.08, 0.038, skin),
            (0.02, 0.047, skin),
            (0.22, 0.055, skin),
            (0.38, 0.053, skin),
            (0.57, 0.044, skin),
            (0.75, 0.037, skin),
            (0.84, 0.035, skin),
        ),
        length,
        0.10,
    )
    # The cuff overlaps the palm to allow the glove to flex on its own bone.
    _limb_loft(
        m,
        (
            (0.72, 0.043, human.INK),
            (0.75, 0.046, human.INK),
            (0.78, 0.047, human.SEAM),
            (0.81, 0.045, human.INK),
            (0.91, 0.046, colour),
            (1, 0.042, colour),
        ),
        length,
        0.12,
    )


def _upper_arm(m, uniform, skin, length):
    for rows in (
        (
            (-0.168, 0.019, uniform.shoulders),
            (-0.132, 0.047, uniform.shoulders),
            (-0.048, 0.069, uniform.shoulders),
            (0.074, 0.076, uniform.shoulders),
            (0.22, 0.075, uniform.shoulders),
            (0.37, 0.071, uniform.shoulders),
            (0.58, 0.065, _WHITE),
            (0.625, 0.067, _WHITE),
            (0.687, 0.067, uniform.trim),
            (0.745, 0.065, _WHITE),
        ),
        ((0.66, 0.058, skin), (0.79, 0.055, skin), (1, 0.048, skin)),
    ):
        _limb_loft(m, rows, length)
    m.ball((0, length, 0), (0.048, 0.047, 0.049), skin, 0.11, 12, 7)


def _leg(uniform, sign, thigh_length, shin_length):
    thigh, shin = _Mesh(), _Mesh()
    _limb_loft(
        thigh,
        [
            (-0.075, 0.095, uniform.trousers),
            (0.025, 0.108, uniform.trousers),
            (0.26, 0.108, uniform.trousers),
            (0.52, 0.092, uniform.trousers),
            (0.70, 0.080, uniform.trousers),
            (0.77, 0.082, uniform.trousers),
            (0.88, 0.074, uniform.trousers),
            (1.04, 0.072, uniform.trousers),
        ],
        thigh_length,
    )
    pocket = [
        (sign * x, y, z)
        for x, y, z in (
            (0.091, 0.09, 0.057),
            (0.117, 0.09, -0.013),
            (0.093, 0.225, -0.016),
            (0.077, 0.224, 0.061),
        )
    ]
    normal = _unit((sign * 0.93, 0, 0.37))
    thigh.face(uniform.trousers, pocket, 0.10, [normal] * 4)
    for a, b in pairwise([*pocket, pocket[0]]):
        thigh.rod(a, b, 0.0023, uniform.seams, n=5)
    flap = [
        (sign * x, y, z)
        for x, y, z in (
            (0.091, 0.087, 0.060),
            (0.118, 0.088, -0.016),
            (0.118, 0.137, -0.019),
            (0.096, 0.152, 0.055),
        )
    ]
    thigh.face(uniform.seams, flap, 0.09, [normal] * 4)
    thigh.ball((sign * 0.109, 0.124, 0.028), (0.005, 0.006, 0.006), uniform.trim, 0.3, 8, 5)
    _limb_loft(
        shin,
        [
            (-0.04, 0.075, uniform.trousers),
            (0.13, 0.077, uniform.trousers),
            (0.27, 0.080, uniform.trousers),
            (0.39, 0.076, uniform.trousers),
            (0.57, 0.064, uniform.trousers),
            (0.78, 0.060, uniform.trousers),
            (0.88, 0.055, uniform.seams),
            (0.98, 0.057, uniform.trousers),
            (1.015, 0.054, uniform.trousers),
        ],
        shin_length,
    )
    shin.ball((0, 0, 0), (0.075, 0.074, 0.076), uniform.trousers, 0.09, 12, 7)
    return thigh.finish(), shin.finish()


@lru_cache(maxsize=16)
def body(role, colour, branded, accent, size=PETITE):
    """Body without fur. The same clothing fits either side of the car."""
    skin = PORTRAITS[role].skin
    uniform = human.Uniform(
        _WHITE,
        accent,
        shoulders=colour,
        trousers=colour,
        gloves=colour,
        seams=human.cloth_shade(colour, 0.68),
        shoes=human.Shoes(upper=colour, heel=colour, stripe=_WHITE, laces=_WHITE, sole=_WHITE),
    )
    torso, upper, lower = _Mesh(), _Mesh(), _Mesh()
    _shirt(torso, uniform, branded, skin)
    if role == "chief":
        radio = _Mesh()
        _radio(radio)
        local = human.move(radio.finish(), (0, 0, -0.92))
        torso.vertices.extend(human.move(local, (-0.013, -0.027, 0), rotation(x=0.035)[:3, :3]))
    _upper_arm(upper, uniform, skin, UPPER_ARM)
    _forearm(lower, colour, skin, FOREARM - 0.023)
    forearm = _fit(lower.finish(), (0.78, size.arm, 0.78))
    result = {"torso": _fit(torso.finish(), size.torso)}
    shoe = _fit(crew_gear.shoe(uniform.shoes), (0.84, size.leg, size.leg))
    upper = _fit(upper.finish(), (0.80, size.arm, 0.80))
    for prefix, sign in (("left_", -1), ("right_", 1)):
        thigh, shin = _leg(uniform, sign, THIGH, SHIN)
        result[prefix + "shoe"] = shoe
        result[prefix + "shin"] = _fit(shin, (0.80, size.leg, 0.83))
        result[prefix + "thigh"] = _fit(thigh, (size.torso[0], size.leg, size.torso[1]))
        result[prefix + "upper_arm"] = upper
        result[prefix + "forearm"] = forearm
    if role == "gun":
        result["right_shin"] = _padded_shin(result["right_shin"], size)
    for prefix, sign in (("left_", -1), ("right_", 1)):
        result[prefix + "hand"] = _fit(crew_gear.glove(role, sign, colour), size.glove)
    return result


@lru_cache(maxsize=4)
def tail_mesh(role, size=PETITE):
    tail = _Mesh()
    _tail(tail, role, size)
    return tail.finish()
