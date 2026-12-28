"""Period pit clothing for the summer DF-89 crew and the long-sleeved team."""

from functools import lru_cache
from itertools import pairwise
from math import copysign, cos, exp, sin

import numpy as np

from . import crew_gear
from .car_1989_mesh import NAVY
from .car_mesh import _circle, _Mesh, _unit
from .crew_cloth import cut, limb, loft, normals
from .crew_mesh import _radio, _wren
from .human_heads import head_mesh
from .human_mesh import INK, IVORY, LEATHER, METAL, SEAM, cloth_shade, move
from .scene3d import rotation

# Height over hips, half width, front and rear depth. A little spare cloth
# pools over the belt. The two flat runs across the yoke carry the team print.
_SHIRT = np.array(
    (
        (0.096, 0.166, 0.117, 0.119),
        (0.116, 0.172, 0.124, 0.128),
        (0.135, 0.189, 0.139, 0.142),
        (0.154, 0.190, 0.140, 0.142),
        (0.184, 0.179, 0.130, 0.131),
        (0.213, 0.184, 0.132, 0.129),
        (0.246, 0.183, 0.130, 0.130),
        (0.306, 0.194, 0.135, 0.135),
        (0.332, 0.202, 0.139, 0.138),
        (0.344, 0.205, 0.142, 0.138),
        (0.386, 0.215, 0.146, 0.140),
        (0.429, 0.222, 0.144, 0.140),
        (0.459, 0.228, 0.136, 0.138),
        (0.469, 0.230, 0.133, 0.137),
        (0.503, 0.226, 0.115, 0.126),
        (0.530, 0.208, 0.097, 0.108),
        (0.551, 0.145, 0.085, 0.095),
        (0.568, 0.076, 0.071, 0.065),
    )
)


def _curve(a, power):
    return copysign(abs(a) ** power, a)


def _fold(x, z):
    return (0.005 * sin(67 * x + 17 * z) + 0.004 * sin(103 * x - 30 * z)) * exp(
        -(((z - 0.17) / 0.085) ** 2)
    )


def _depth(x, z, side=1):
    width = np.interp(z, _SHIRT[:, 0], _SHIRT[:, 1])
    depth = np.interp(z, _SHIRT[:, 0], _SHIRT[:, 2 if side > 0 else 3])
    return side * (depth + _fold(x, z)) * (1 - min(1, abs(x / width)) ** 2.5) ** 0.32


def _fabric(m, suit, skin, *, stripe=None, buttoned=False):
    """Cut the shoulder inserts and the open V into the shirt surface."""
    section = [(_curve(x, 0.80), _curve(y, 0.64)) for x, y in _circle(28)]
    rings = np.asarray(
        [
            [
                (x * w, y * ((front if y > 0 else back) + _fold(x * w, z)), z)
                for x, y in section
            ]
            for z, w, front, back in _SHIRT
        ]
    )
    grid = np.concatenate((rings, normals(rings)), axis=2)
    banded = suit.long_sleeves or stripe is not None
    for i, (a, b) in enumerate(pairwise(grid)):
        base = suit.shirt
        if banded and 8 <= i <= 12:
            edge_colour = cloth_shade(suit.yoke, 0.77) if stripe is None else stripe
            base = suit.yoke if 9 <= i <= 11 else edge_colour
        for j in range(len(section)):
            front = section[j - 1][1] + section[j][1] > 0
            for triangle in ((a[j - 1], a[j], b[j]), (a[j - 1], b[j], b[j - 1])):
                left = triangle
                if front and i >= 11 and not buttoned:
                    left, neckline = cut(
                        left, [0.66 * (v[2] - 0.457) - abs(v[0]) for v in left]
                    )
                    if neckline:
                        _panel(m, skin, neckline)
                if left and not banded and i >= 9:
                    start, slope = (0.523, 0.59) if front else (0.486, 0.27)
                    edge = [z - start + slope * abs(x) for x, _, z, *_ in left]
                    below, panel = cut(left, edge)
                    if panel:
                        _panel(m, suit.shoulders, panel)
                    left = below
                if left:
                    _panel(m, base, left)
    m.face(skin, rings[-1], 0.08)
    neck = [
        [(w * x, offset + d * y, z) for x, y in _circle(16)]
        for z, w, d, offset in (
            (0.538, 0.082, 0.075, 0.0),
            (0.572, 0.066, 0.066, 0.009),
            (0.612, 0.059, 0.060, 0.016),
            (0.674, 0.061, 0.063, 0.026),
        )
    ]
    loft(m, neck, [skin] * 3)


def _panel(m, colour, panel):
    m.face(colour, [v[:3] for v in panel], 0.07, [_unit(v[3:]) for v in panel])


def _trim(m, suit, branded):
    band = suit.shirt if suit.long_sleeves else suit.shoulders
    shirt = suit.yoke if suit.long_sleeves else suit.shirt
    thread = cloth_shade(shirt, 0.79)

    def point(x, z, lift=0.003):
        return (x, _depth(x, z) + lift, z)

    def piping(path, tint, radius):
        for a, b in pairwise(path):
            m.rod(a, b, radius, tint, n=5, shine=0.11)

    # Stand and turned-down points, with a narrow bound edge on each leaf.
    # The collar stand is open at the throat, including on the long-sleeved kit.
    arc = _circle(24)[9:] + _circle(24)[:4]
    collar = [
        [(x * w, y * d + 0.008, z - 0.01 * max(0, y)) for x, y in arc]
        for z, w, d in (
            (0.540, 0.094, 0.081),
            (0.567, 0.085, 0.075),
            (0.587, 0.078, 0.069),
        )
    ]
    for a, b in pairwise(collar):
        for j in range(1, len(a)):
            m.face(band, (a[j - 1], a[j], b[j], b[j - 1]), 0.085)
    for sign in (-1, 1):
        flap = [
            (sign * x, y, z)
            for x, y, z in (
                (0.064, 0.048, 0.584),
                (0.113, 0.097, 0.528),
                (0.085, 0.141, 0.467),
                (0.036, 0.127, 0.516),
                (0.048, 0.082, 0.572),
            )
        ]
        centre = (sign * 0.077, 0.13, 0.531)
        for a, b in pairwise([*flap, flap[0]]):
            m.face(
                suit.shirt, (a, b, centre), 0.075, [_unit((sign * 0.2, 0.8, 0.58))] * 3
            )
        piping(flap[1:4], suit.trim, 0.0027)
        if not suit.long_sleeves:
            piping(
                [
                    point(sign * x, 0.519 - 0.59 * x)
                    for x in (0.089, 0.121, 0.153, 0.18, 0.203)
                ],
                suit.trim,
                0.0045,
            )
    piping([point(0, z) for z in (0.307, 0.336, 0.385, 0.428, 0.462)], thread, 0.0045)
    for z in (0.334, 0.387, 0.440):
        m.rod(point(0, z), point(0, z, 0.009), 0.0058, IVORY, n=8, caps=True)
    # Rounded pocket, curled top seam and a pen clipped over the opening.
    edge = [
        point(x, z, 0.005)
        for x, z in (
            (-0.137, 0.420),
            (-0.129, 0.341),
            (-0.09, 0.327),
            (-0.048, 0.341),
            (-0.043, 0.420),
            (-0.09, 0.423),
        )
    ]
    centre = point(-0.09, 0.38, 0.008)
    for a, b in pairwise([*edge, edge[0]]):
        m.face(shirt, (a, b, centre), 0.05, [_unit((-0.24, 1, 0))] * 3)
        m.rod(a, b, 0.0017, thread, n=4, shine=0.06)
    piping(
        [
            point(x, z, 0.008)
            for x, z in ((-0.136, 0.409), (-0.09, 0.412), (-0.043, 0.409))
        ],
        thread,
        0.002,
    )
    m.rod(
        point(-0.112, 0.405, 0.009), point(-0.116, 0.445, 0.008), 0.005, INK, caps=True
    )
    m.rod(
        point(-0.112, 0.390, 0.013),
        point(-0.116, 0.435, 0.013),
        0.002,
        METAL,
        caps=True,
    )
    if branded:
        letters = _Mesh()
        _wren(letters, 1, 0.087, 0.018, NAVY)
        _wren(letters, -1, 0, 0.045, NAVY)
        for x, _, z, nx, side, nz, *material in letters.vertices:
            y = _depth(x, z, side)
            slope = (_depth(x - 0.001, z, side) - _depth(x + 0.001, z, side)) / 0.002
            m.vertices.append(
                (x, y + side * 0.004, z, *_unit((side * slope, side, 0)), *material)
            )


def _belt(m, suit, role):
    # Shape the seat into the waistband instead of capping each leg at the hip.
    rows = (
        (-0.093, 0.119, 0.091, suit.trousers),
        (-0.061, 0.175, 0.125, suit.trousers),
        (0.008, 0.194, 0.143, suit.trousers),
        (0.062, 0.184, 0.139, suit.trousers),
        (0.067, 0.187, 0.141, INK),
        (0.106, 0.185, 0.139, LEATHER),
        (0.111, 0.178, 0.13, INK),
    )
    loft(
        m,
        [
            [(w * _curve(x, 0.79), d * _curve(y, 0.70), z) for x, y in _circle(20)]
            for z, w, d, _ in rows
        ],
        [col for *_, col in rows[1:]],
    )
    m.box((0, 0.145, 0.086), (0.068, 0.014, 0.041), METAL, 0.48)
    m.box((0, 0.154, 0.086), (0.052, 0.006, 0.026), INK)
    m.box((-0.014, 0.158, 0.086), (0.028, 0.006, 0.006), METAL)
    for side in (-1, 1):
        for face in (-1, 1):
            m.box(
                (side * 0.087, face * 0.132, 0.086),
                (0.018, 0.014, 0.056),
                suit.trousers,
                0.08,
            )
    if role == "chief":
        radio = _Mesh()
        _radio(radio)
        local = move(radio.finish(), (0, 0, -0.92))
        m.vertices.extend(move(local, (0, 0, 0), rotation(x=0.035)[:3, :3]))
    else:
        # Bellows pouch on the back of the hip, leaving the front free to bend.
        rings = [
            [
                (0.111 + w * _curve(x, 0.54), -0.142 + d * _curve(y, 0.57), z)
                for x, y in _circle(12)
            ]
            for w, d, z in (
                (0.041, 0.022, 0.002),
                (0.052, 0.032, 0.016),
                (0.054, 0.031, 0.076),
                (0.056, 0.034, 0.08),
                (0.054, 0.034, 0.117),
                (0.048, 0.026, 0.124),
            )
        ]
        loft(m, rings, [INK, INK, SEAM, LEATHER, INK], 0.13)
        m.rod((0.111, -0.174, 0.092), (0.111, -0.18, 0.092), 0.007, METAL, caps=True)


@lru_cache(maxsize=48)
def _torso(suit, skin, branded, role):
    mesh = _Mesh()
    _belt(mesh, suit, role)
    _fabric(mesh, suit, skin)
    _trim(mesh, suit, branded)
    return mesh.finish()


@lru_cache(maxsize=48)
def _arms(suit, skin, upper_length, lower_length):
    upper, lower = _Mesh(), _Mesh()
    cap = suit.shirt if suit.long_sleeves else suit.shoulders
    top = [
        (-0.215, 0.022, cap),
        (-0.180, 0.052, cap),
        (-0.101, 0.075, cap),
        (0.021, 0.086, cap),
        (0.162, 0.09, cap),
        (0.247, 0.087, cap),
        (0.38, 0.083, suit.shirt),
        (0.51, 0.081, suit.shirt),
        (0.566, 0.085, suit.shirt),
        (0.61, 0.084, suit.trim),
        (0.68, 0.083, suit.shirt),
    ]
    if suit.long_sleeves:
        top += [
            (0.77, 0.076, cap),
            (0.83, 0.08, cap),
            (0.88, 0.073, cap),
            (0.98, 0.068, cap),
        ]
        elbow = 0.069
        forearm = [
            (-0.04, 0.064, cap),
            (0.113, 0.074, cap),
            (0.25, 0.072, cap),
            (0.39, 0.064, cap),
            (0.48, 0.068, cap),
            (0.55, 0.058, cap),
            (0.62, 0.06, cap),
            (0.686, 0.052, suit.trim),
        ]
    else:
        top += [(0.69, 0.078, cloth_shade(suit.shirt, 0.84))]
        elbow = 0.052
        limb(
            upper,
            [
                (0.60, 0.067, skin),
                (0.76, 0.063, skin),
                (0.89, 0.054, skin),
                (1, 0.051, skin),
            ],
            upper_length,
            sides=12,
        )
        forearm = [
            (-0.05, 0.045, skin),
            (0.06, 0.054, skin),
            (0.22, 0.061, skin),
            (0.34, 0.059, skin),
            (0.50, 0.051, skin),
            (0.68, 0.04, skin),
            (0.75, 0.038, skin),
        ]
    limb(upper, top, upper_length, sides=16)
    upper.ball(
        (0, upper_length, 0),
        (elbow, elbow, elbow),
        cap if suit.long_sleeves else skin,
        0.09,
        12,
        7,
    )
    limb(lower, forearm, lower_length, sides=14)
    limb(
        lower,
        [
            (0.66, 0.049, INK),
            (0.69, 0.051, INK),
            (0.724, 0.051, SEAM),
            (0.748, 0.047, INK),
            (0.79, 0.044, INK),
            (0.89, 0.046, suit.gloves),
            (0.945, 0.041, suit.gloves),
        ],
        lower_length,
        0.13,
        sides=12,
    )
    return upper.finish(), lower.finish()


def sock(m, length, colour, skin):
    """Striped athletic sock over a shaped calf, in the knee-to-ankle frame."""
    rows = (
        (-0.03, 0.062, skin),
        (0.11, 0.060, skin),
        (0.24, 0.069, skin),
        (0.34, 0.07, skin),
        (0.48, 0.062, skin),
        (0.58, 0.051, skin),
        (0.585, 0.057, IVORY),
        (0.62, 0.057, IVORY),
        (0.649, 0.055, colour),
        (0.686, 0.054, IVORY),
        (0.715, 0.053, colour),
        (0.77, 0.05, IVORY),
        (0.87, 0.044, IVORY),
        (1.02, 0.044, IVORY),
    )
    rings = []
    for t, r, _ in rows:
        muscle = exp(-(((t - 0.33) / 0.21) ** 2))
        rings.append(
            [
                (r * x, t * length, -r * z * (1 + 0.051 * muscle) - 0.009 * muscle)
                for x, z in _circle(14)
            ]
        )
    loft(m, rings, [c for *_, c in rows[1:]])
    m.ball((0, 0, 0), (0.067, 0.066, 0.070), skin, 0.08, 12, 7)


@lru_cache(maxsize=48)
def _legs(colour, shorts, skin, thigh_length, shin_length):
    thigh, shin = _Mesh(), _Mesh()
    seam = cloth_shade(colour, 0.72)
    rows = [
        (-0.077, 0.092, colour),
        (0.015, 0.108, colour),
        (0.17, 0.115, colour),
        (0.36, 0.107, colour),
        (0.51, 0.099, colour),
        (0.568, 0.101, colour),
    ]
    if shorts:
        rows += [(0.588, 0.105, seam), (0.625, 0.105, colour), (0.636, 0.102, seam)]
        limb(
            thigh,
            [
                (0.55, 0.09, skin),
                (0.69, 0.086, skin),
                (0.85, 0.074, skin),
                (1.01, 0.065, skin),
            ],
            thigh_length,
            sides=14,
        )
        sock(shin, shin_length, colour, skin)
    else:
        rows += [
            (0.65, 0.093, colour),
            (0.76, 0.09, colour),
            (0.81, 0.095, colour),
            (0.868, 0.088, colour),
            (0.925, 0.091, colour),
            (1.02, 0.084, colour),
        ]
        limb(
            shin,
            [
                (0, 0.083, colour),
                (0.106, 0.087, colour),
                (0.19, 0.081, colour),
                (0.3, 0.086, colour),
                (0.55, 0.077, colour),
                (0.70, 0.072, colour),
                (0.77, 0.078, colour),
                (0.809, 0.073, colour),
                (0.838, 0.076, seam),
                (0.85, 0.071, seam),
            ],
            shin_length,
            sides=14,
        )
        shin.ball((0, 0, 0), (0.085, 0.084, 0.087), colour, 0.08, 12, 7)
        limb(shin, [(0.77, 0.045, IVORY), (1.01, 0.043, IVORY)], shin_length, sides=10)
    # Trouser crease and two pressed folds above the turned hem.
    rings = []
    for t, r, _ in rows:
        ripple = 0.0038 * sin(24 * t) * min(1, t * 4)
        rings.append(
            [
                (
                    x * (r + ripple * cos(i * 1.57)),
                    t * thigh_length + 0.008 * x * sin(16 * t),
                    -z * (r * 1.06 + ripple * sin(i * 2.36)),
                )
                for i, (x, z) in enumerate(_circle(16))
            ]
        )
    loft(thigh, rings, [c for *_, c in rows[1:]])
    return thigh.finish(), shin.finish()


def parts(role, head, suit, branded):
    """Keep the summer and coverall cuts on the same fourteen rigid parts."""
    from .crew_rig import FOREARM, SHIN, THIGH, UPPER_ARM

    result = {"torso": _torso(suit, head.skin, branded, role), "head": head_mesh(head)}
    upper, forearm = _arms(suit, head.skin, UPPER_ARM, FOREARM)
    thigh, shin = _legs(suit.trousers, suit.shorts, head.skin, THIGH, SHIN)
    for side in ("left_", "right_"):
        result[side + "shoe"] = crew_gear.shoe(suit.shoes)
        result[side + "shin"] = shin
        result[side + "thigh"] = thigh
        result[side + "upper_arm"] = upper
        result[side + "forearm"] = forearm
    if suit.kneepad:
        padded = np.concatenate((shin, crew_gear.knee_pad()))
        padded.setflags(write=False)
        result["right_shin"] = padded
    result["left_hand"] = crew_gear.glove(role, -1, suit.gloves)
    result["right_hand"] = crew_gear.glove(role, 1, suit.gloves)
    return result
