"""Posed race personnel, in metres. +Y faces forward and Z is up.

The origin is on the ground between the feet. Limb joints and prop anchors
are in that same frame. Omit the hand to animate a forearm, or the elbow for
a whole arm. Clothing details use shirt-local coordinates above the hips.
"""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from .car_mesh import _circle, _Mesh
from .human_heads import Head, head_mesh
from .scene3d import rotation

IVORY, SOLE, LEATHER, CANVAS = 0xFFF6DE, 0xBAAC92, 0x2D3038, 0x29354D
INK, SEAM, METAL = 0x141C2B, 0x49546B, 0xB2BBC5
Point = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Shoes:
    upper: int = IVORY
    sole: int = SOLE
    stripe: int = CANVAS
    laces: int = SOLE
    heel: int = 0xE2D6BB


@dataclass(frozen=True, slots=True)
class Uniform:
    shirt: int
    trim: int
    yoke: int = IVORY
    trousers: int = CANVAS
    seams: int = SEAM
    gloves: int = LEATHER
    shoes: Shoes = Shoes()
    long_sleeves: bool = False
    shoulders: int | None = None
    shorts: bool = False
    kneepad: bool = False


@dataclass(frozen=True, slots=True)
class Side:
    knee: Point
    boot: tuple[tuple[float, float], float, float]  # ankle XY, toe yaw, heel pitch
    elbow: Point | None
    hand: Point | None
    horizontal_grip: bool = False


@dataclass(frozen=True, slots=True)
class Stance:
    hips: float
    lean: float
    yaw: float
    pitch: float
    left: Side
    right: Side
    breadth: float = 1.0


def cloth_shade(colour, strength):
    """Darken a packed team colour for seams and the insides of folds."""
    return sum(round(((colour >> bit) & 255) * strength) << bit for bit in (16, 8, 0))


def move(data, xyz, axes=None):
    out = data.copy()
    if axes is not None:
        out[:, :3] = data[:, :3] @ axes.T
        out[:, 3:6] = data[:, 3:6] @ axes.T
    out[:, :3] += xyz
    out.setflags(write=False)
    return out


def _loft(m, rings):
    """Connect cross-sections listed anticlockwise as seen from the last ring."""
    first, _ = rings[0]
    m.face(rings[1][1], first[::-1], 0.09)
    for (a, _), (b, col) in pairwise(rings):
        for j in range(len(a)):
            m.face(col, (a[j - 1], a[j], b[j], b[j - 1]), 0.09)
    m.face(rings[-1][1], rings[-1][0], 0.09)


def _limb(m, start, end, rows, sides=9):
    # A consistent longitudinal grain keeps seams aligned around an elbow.
    start = np.asarray(start)
    axis = np.subtract(end, start)
    d = axis / np.linalg.norm(axis)
    u = np.cross(d, (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0))
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    ring = np.array(_circle(sides)) @ np.array([u, v])
    _loft(m, [(start + t * axis + radius * ring, col) for t, radius, col in rows])


def _shoe(m, ankle, yaw, pitch, shoes):
    """Period court shoe. Pivot a raised heel at the toe, preserving floor contact."""
    shoe = _Mesh()
    outline = (
        (0.055, -0.047),
        (0.063, 0.105),
        (0.055, 0.188),
        (0.036, 0.212),
        (-0.036, 0.212),
        (-0.060, 0.185),
        (-0.064, 0.105),
        (-0.054, -0.047),
        (-0.038, -0.08),
        (0.038, -0.08),
    )
    rows = []
    for scale, height, colour in (
        (0.96, 0, INK),
        (1.0, 0.012, INK),
        (1.0, 0.031, shoes.sole),
        (0.99, 0.041, shoes.upper),
        (0.95, 0.067, shoes.heel),
        (0.77, 0.125, shoes.upper),
    ):
        points = []
        for x, y in outline:
            z = height
            if height > 0.1:
                z -= max(0, y - 0.033) * 0.31
            points.append((x * scale, y, z))
        rows.append((points, colour))
    _loft(shoe, rows)
    for sign in (-1, 1):
        for y in (0.004, 0.049):
            pts = [
                (sign * x, y + off, z)
                for x, off, z in (
                    (0.061, 0, 0.04),
                    (0.064, 0.025, 0.04),
                    (0.049, 0.073, 0.116),
                    (0.048, 0.047, 0.12),
                )
            ]
            shoe.face(shoes.stripe, pts, 0.09, [(sign, 0, 0)] * 4)
    for i in range(4):
        shoe.box((0, 0.056 + 0.019 * i, 0.12 - 0.006 * i), (0.071, 0.009, 0.01), shoes.laces)
    turn = rotation(yaw, x=-pitch)[:3, :3]
    shoe = shoe.finish()
    base = np.array([*ankle, -(shoe[:, :3] @ turn[2]).min()])
    m.vertices.extend(move(shoe, base, turn))
    return base + turn @ [0, 0, 0.086]


def _leg(m, hip, knee, boot, uniform, skin=None):
    ankle = _shoe(m, *boot, uniform.shoes)
    _shin(m, ankle, knee, uniform, skin)
    if uniform.kneepad and hip[0] > 0:
        _kneepad(m, ankle, knee)
    _thigh(m, knee, hip, uniform, skin)


def _kneepad(m, ankle, knee):
    """The wheel gunner's kneeling pad wraps around the top of the right shin."""
    direction = np.subtract(ankle, knee)
    front = np.cross((1, 0, 0), direction)
    front /= np.linalg.norm(front)
    _limb(m, knee, ankle, [(0.10, 0.072, INK), (0.19, 0.069, INK)], 10)
    m.ball(knee, (0.080, 0.081, 0.080), LEATHER, 0.09, 10, 6)
    m.ball(knee + 0.039 * front, (0.073, 0.063, 0.063), INK, 0.12, 10, 6)


def _shin(m, ankle, knee, uniform, skin=None):
    if uniform.shorts:
        # Ribbed crew sock over a narrowing ankle. Its turned-over welt and
        # two woven bands travel with the calf even when the heel lifts.
        _limb(
            m,
            ankle,
            knee,
            [
                (0, 0.047, IVORY),
                (0.19, 0.047, IVORY),
                (0.265, 0.051, IVORY),
                (0.295, 0.052, uniform.trousers),
                (0.335, 0.054, IVORY),
                (0.365, 0.055, uniform.trousers),
                (0.406, 0.057, IVORY),
                (0.420, 0.052, IVORY),
                (0.62, 0.069, skin),
                (0.76, 0.068, skin),
                (0.91, 0.058, skin),
                (1.0, 0.068, skin),
            ],
            10,
        )
        m.ball(knee, (0.072, 0.074, 0.072), skin, 0.09, 9, 5)
        return
    _limb(m, ankle, knee, [(0, 0.045, IVORY), (0.42, 0.049, IVORY)], 8)
    _limb(
        m,
        ankle,
        knee,
        [
            (0.18, 0.072, uniform.seams),
            (0.23, 0.077, uniform.seams),
            (0.26, 0.072, uniform.trousers),
            (0.31, 0.081, uniform.trousers),
            (0.37, 0.074, uniform.trousers),
            (0.72, 0.093, uniform.trousers),
            (0.88, 0.085, uniform.trousers),
            (0.94, 0.098, uniform.trousers),
            (1.04, 0.092, uniform.trousers),
        ],
    )
    m.ball(knee, (0.098, 0.104, 0.097), uniform.trousers, 0.09, 9, 5)


def _thigh(m, knee, hip, uniform, skin=None):
    if uniform.shorts:
        _limb(
            m,
            knee,
            hip,
            [
                (0, 0.066, skin),
                (0.16, 0.079, skin),
                (0.36, 0.090, skin),
                (0.355, 0.106, uniform.seams),
                (0.390, 0.107, uniform.trousers),
                (0.425, 0.103, uniform.trousers),
                (0.71, 0.119, uniform.trousers),
                (1.08, 0.106, uniform.trousers),
            ],
            10,
        )
        return
    _limb(
        m,
        knee,
        hip,
        [
            (-0.025, 0.097, uniform.trousers),
            (0.11, 0.101, uniform.trousers),
            (0.16, 0.094, uniform.trousers),
            (0.21, 0.102, uniform.trousers),
            (0.7, 0.119, uniform.trousers),
            (1.08, 0.106, uniform.trousers),
        ],
        10,
    )


def _upper_arm(m, shoulder, elbow, skin, uniform):
    colour, accent = uniform.shirt, uniform.trim
    cap = colour if uniform.shoulders is None else uniform.shoulders
    if uniform.long_sleeves:
        # A dropped shoulder seam continues the slope of the jacket collar.
        shoulder = shoulder + (0, 0, -0.029)
        m.ball(shoulder, (0.092, 0.096, 0.077), colour, 0.09, 10, 6)
    else:
        m.ball(shoulder, (0.092, 0.094, 0.093), cap, 0.09, 9, 5)
    rows = [
        (-0.035, 0.083, cap),
        (0.18, 0.097, cap),
        (0.48, 0.09, colour),
        (0.60, 0.092, colour),
        (0.67, 0.091, accent),
        (0.74, 0.09, colour),
    ]
    if uniform.long_sleeves:
        _limb(m, shoulder, elbow, [*rows, (0.84, 0.077, colour), (1, 0.072, colour)])
        m.ball(elbow, (0.073, 0.075, 0.074), colour, 0.09, 9, 5)
    else:
        _limb(m, shoulder, elbow, rows)
        _limb(m, shoulder, elbow, [(0.54, 0.071, skin), (1, 0.052, skin)])
        m.ball(elbow, (0.053, 0.055, 0.054), skin, 0.12, 8, 5)


def forearm(m, elbow, glove, skin, uniform):
    """The glove coordinate is the centre of the palm, beyond the wrist."""
    if uniform.long_sleeves:
        _limb(
            m,
            elbow,
            glove,
            [
                (0, 0.072, uniform.shirt),
                (0.19, 0.078, uniform.shirt),
                (0.43, 0.067, uniform.shirt),
                (0.60, 0.059, uniform.shirt),
                (0.65, 0.064, uniform.shirt),
                (0.70, 0.052, uniform.trim),
                (0.75, 0.049, INK),
            ],
        )
    else:
        _limb(
            m,
            elbow,
            glove,
            [
                (0, 0.053, skin),
                (0.24, 0.062, skin),
                (0.57, 0.046, skin),
                (0.85, 0.036, skin),
            ],
        )
    _limb(
        m,
        elbow,
        glove,
        [
            (0.68, 0.049, INK),
            (0.715, 0.051, uniform.seams),
            (0.795, 0.045, INK),
            (0.89, 0.05, uniform.gloves),
            (1, 0.046, uniform.gloves),
        ],
    )


def hand(m, centre, sign, uniform, horizontal=False):
    # A padded palm, four curled fingers and a thumb on the inboard side.
    x, y, z = centre
    palm = (0.045, 0.052, 0.061)
    if horizontal:
        palm = (0.059, 0.049, 0.045)
    m.ball(centre, palm, uniform.gloves, 0.19, 9, 6)
    for j in range(4):
        t = (j - 1.5) * 0.024
        if horizontal:
            a, b = (x + t, y + 0.013, z + 0.025), (x + t, y + 0.04, z - 0.022)
        else:
            a, b = (
                (x + sign * 0.026, y + 0.02, z + t),
                (x - sign * 0.019, y + 0.05, z + t),
            )
        m.rod(a, b, 0.013, uniform.gloves, n=6, shine=0.14, caps=True)
    m.ball((x - sign * 0.033, y + 0.008, z + 0.018), (0.023, 0.043, 0.024), INK, 0.16, 7, 4)


def _shirt(uniform, skin, markings):
    colour, accent = uniform.shirt, uniform.trim
    band = accent if uniform.shoulders is None else colour
    top = colour if uniform.shoulders is None else uniform.shoulders
    m = _Mesh()
    section = (
        (1, -0.44),
        (1, 0.44),
        (0.86, 0.79),
        (0.62, 1),
        (-0.62, 1),
        (-0.86, 0.79),
        (-1, 0.44),
        (-1, -0.44),
        (-0.86, -0.79),
        (-0.62, -1),
        (0.62, -1),
        (0.86, -0.79),
    )
    _loft(
        m,
        [
            ([(u * w, v * depth, h) for u, v in section], tint)
            for h, w, depth, tint in (
                (-0.042, 0.177, 0.124, uniform.trousers),
                (0.066, 0.185, 0.139, uniform.trousers),
                (0.07, 0.187, 0.142, INK),
                (0.11, 0.185, 0.141, LEATHER),
                (0.123, 0.18, 0.13, colour),
                (0.143, 0.194, 0.15, colour),
                (0.188, 0.184, 0.14, colour),
                (0.21, 0.189, 0.14, colour),
                (0.315, 0.20, 0.141, colour),
                (0.337, 0.214, 0.142, colour),
                (0.354, 0.216, 0.143, band),
                (0.452, 0.225, 0.143, uniform.yoke),
                (0.471, 0.223, 0.141, band),
                (0.523, 0.214, 0.12, top),
                (0.56, 0.111, 0.099, top),
            )
        ],
    )
    m.box((0, 0.145, 0.09), (0.062, 0.014, 0.043), METAL, 0.64)
    m.box((0, 0.153, 0.09), (0.041, 0.006, 0.025), INK)
    if uniform.shoulders is not None:
        # Leave a white centre between the coloured shoulder inserts. Follow
        # the two slopes of the upper chest and the back, clear of the logo.
        for sign in (-1, 1):
            bib = [
                [(side * x, sign * depth, height) for side in (-1, 1)]
                for x, depth, height in (
                    (0.137, 0.143, 0.471),
                    (0.099, 0.122, 0.523),
                    (0.065, 0.101, 0.56),
                )
            ]
            for a, b in pairwise(bib):
                m.face(colour, (*a, *b[::-1])[::-sign], 0.07)
        # Breast pocket with a folded top edge and clipped pen.
        m.box((-0.076, 0.145, 0.374), (0.093, 0.006, 0.096), 0xE3E5E0, 0.05)
        m.box((-0.076, 0.149, 0.378), (0.085, 0.004, 0.085), colour, 0.05)
        m.box((-0.103, 0.153, 0.418), (0.01, 0.008, 0.046), INK)
        m.box((-0.103, 0.158, 0.413), (0.005, 0.003, 0.032), METAL)
        # Belt pouch with a flap and press stud on the rear hip.
        m.box((0.116, -0.147, 0.062), (0.089, 0.058, 0.124), INK)
        m.box((0.116, -0.178, 0.093), (0.092, 0.009, 0.05), LEATHER)
        m.rod((0.116, -0.181, 0.081), (0.116, -0.186, 0.081), 0.006, METAL, caps=True)
    for sign in (-1, 1):
        m.box((sign * 0.095, 0.143, 0.09), (0.021, 0.012, 0.06), uniform.trousers)
        flap = [
            (sign * x, y, z)
            for x, y, z in (
                (0.079, 0.06, 0.576),
                (0.119, 0.111, 0.535),
                (0.076, 0.15, 0.477),
                (0.019, 0.143, 0.526),
            )
        ]
        m.face(colour, flap, 0.08, [(0, 0.8, 0.6)] * 4)
        m.rod(flap[2], flap[3], 0.004, accent, n=4, shine=0.09)
    m.face(skin, [(0, 0.144, 0.474), (-0.061, 0.104, 0.56), (0.061, 0.104, 0.56)], 0.10)
    m.rod((0, 0, 0.54), (0, 0, 0.585), 0.086, colour, n=10, caps=True, shine=0.07)
    m.box((0, 0.144, 0.416), (0.006, 0.004, 0.129), uniform.trousers, 0.04)
    for i in range(3):
        m.rod(
            (0, 0.143, 0.45 - i * 0.04),
            (0, 0.149, 0.45 - i * 0.04),
            0.005,
            IVORY,
            caps=True,
        )
    if markings:
        markings(m)
    return m.finish()


def person(
    pose: Stance,
    head: Head,
    uniform: Uniform,
    *,
    markings=None,
    equipment=None,
    split_hips=False,
):
    """Return body and head, optionally prepending planted legs for waist turns."""
    m = _Mesh()
    lower = _Mesh() if split_hips else m
    pelvis = (0, 0, pose.hips)
    tilt = rotation(x=-pose.lean)[:3, :3]
    lower.ball(pelvis, (0.196 * pose.breadth, 0.144, 0.137), uniform.trousers, 0.08, 12, 6)
    shirt = _shirt(uniform, head.skin, markings)
    if pose.breadth != 1:
        # Apply the inverse transpose to normals when changing the chest width.
        shirt = shirt.copy()
        shirt[:, 0] *= pose.breadth
        shirt[:, 3] /= pose.breadth
        shirt[:, 3:6] /= np.linalg.norm(shirt[:, 3:6], axis=1, keepdims=True)
    m.vertices.extend(move(shirt, pelvis, tilt))
    for sign, side in ((-1, pose.left), (1, pose.right)):
        _leg(
            lower,
            (0.1 * sign * pose.breadth, 0, pose.hips),
            side.knee,
            side.boot,
            uniform,
            head.skin,
        )
        if side.elbow is None:
            continue
        shoulder = pelvis + tilt @ [0.206 * sign * pose.breadth, 0, 0.493]
        _upper_arm(m, shoulder, side.elbow, head.skin, uniform)
        if side.hand is not None:
            forearm(m, side.elbow, side.hand, head.skin, uniform)
            hand(m, side.hand, sign, uniform, side.horizontal_grip)
    neck = pelvis + tilt @ [0, 0, 0.51]
    chin = pelvis + tilt @ [0, 0.038, 0.612]
    turn = rotation(pose.yaw, x=pose.pitch)[:3, :3]
    _limb(
        m,
        neck,
        chin + turn @ [0, -0.019, 0.10],
        [(0, 0.073, head.skin), (1, 0.058, head.skin)],
        10,
    )
    if equipment:
        equipment(m)
    meshes = m.finish(), move(head_mesh(head), chin, turn)
    return (lower.finish(), *meshes) if split_hips else meshes
