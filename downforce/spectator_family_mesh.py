"""Seated children and the adults holding them in the grandstands."""

from functools import lru_cache
from itertools import pairwise

import numpy as np

from .car_mesh import _circle, _Mesh
from .spectator_heads import CAP, HAIR, INK, SHIRT, SKIN, WHITE, _ring, head
from .spectator_mesh import (
    CHIN,
    ELBOW_SEATED,
    LEGS,
    SHOULDER,
    _finger,
    _join,
    _legs,
    _torso,
)

KNEE = (0.11, 0.365, -0.006)
PALM = (0.143, 0.31, 0.078)
LAP_PALM = (0.13, 0.316, 0.096)
CLAP_PALM = (0.079, 0.31, 0.194)
_SHORTS = {0: 0x2C425B, 2: 0x8D623C, 5: 0x37566B, 13: 0x284B4C}


def _child_torso(m, variant):
    accent = WHITE if variant in (0, 13) else CAP
    rows = (
        (0.012, 0.158, 0.119, 0.013, SHIRT),
        (0.23, 0.163, 0.128, 0.022, SHIRT),
        (0.395, 0.18, 0.127, 0.029, SHIRT),
        (0.476, 0.181, 0.104, 0.037, accent),
        (0.528, 0.083, 0.077, 0.041, SHIRT),
        (0.544, 0.055, 0.061, 0.044, WHITE),
        (0.643, 0.056, 0.057, 0.049, SKIN),
    )
    previous = None
    for z, width, depth, y, colour in rows:
        ring = [(width * u, y + depth * v, z) for u, v in _circle(8)]
        if previous is not None:
            _join(m, previous, ring, colour, 0)
        previous = ring
    # A contrasting chest pocket and piping read at mid-distance.
    m.face(
        CAP,
        (
            (0.01, 0.155, 0.36),
            (0.075, 0.137, 0.36),
            (0.075, 0.137, 0.304),
            (0.01, 0.155, 0.304),
        ),
        0,
    )
    m.face(
        WHITE,
        (
            (0.01, 0.156, 0.36),
            (0.075, 0.138, 0.36),
            (0.075, 0.138, 0.348),
            (0.01, 0.156, 0.348),
        ),
        0,
    )


def _child_arm(m, variant, side, lap):
    palm = CLAP_PALM if variant == 0 else LAP_PALM if lap else PALM
    shoulder, elbow, palm = [
        (side * x, y, z) for x, y, z in (SHOULDER, ELBOW_SEATED, palm)
    ]
    upper, forearm = (6, 2) if side > 0 else (7, 3)
    cuff = tuple(0.54 * a + 0.46 * b for a, b in zip(shoulder, elbow))
    sleeve = CAP if variant in (0, 5) else SHIRT
    m.ball(shoulder, (0.064, 0.073, 0.066), sleeve, 0, n=6, m=3)
    m.rod(shoulder, cuff, 0.064, sleeve, n=6, caps=True, shine=upper)
    m.rod(cuff, elbow, 0.052 if lap else 0.046, SKIN, n=6, shine=upper)
    m.ball(elbow, (0.052, 0.052, 0.054), SKIN, upper, n=6, m=3)
    m.rod(elbow, palm, 0.043 if lap else 0.039, SKIN, n=6, shine=forearm)
    m.ball(palm, (0.034, 0.043, 0.050), SKIN, forearm, n=6, m=4)
    _finger(m, palm, elbow, forearm)
    x, y, z = palm
    m.ball(
        (x - side * 0.028, y + 0.009, z + 0.016),
        (0.018, 0.024, 0.025),
        SKIN,
        forearm,
        n=5,
        m=3,
    )


def _child_shoe(m, ankle, joint):
    x, y, z = ankle
    rows = (
        (y + 0.039, z - 0.060, 0.059, 0.104),
        (y + 0.040, z - 0.044, 0.063, 0.107),
        (y + 0.027, z - 0.012, 0.055, 0.088),
        (y + 0.004, z + 0.021, 0.044, 0.058),
    )
    sole, seam, instep, upper = [
        [(x + u * width, cy + v * depth, h) for u, v in _circle(8)]
        for cy, h, width, depth in rows
    ]
    m.face(INK, sole[::-1], joint)
    _join(m, sole, seam, WHITE, joint)
    _join(m, seam, instep, CAP, joint)
    _join(m, instep, upper, CAP, joint)
    m.face(CAP, upper, joint)
    for shift in (-0.014, 0.013):
        m.rod(
            (x - 0.028, y + 0.058 + shift, z + 0.013 - shift * 0.5),
            (x + 0.028, y + 0.058 + shift, z + 0.013 - shift * 0.5),
            0.005,
            WHITE,
            n=4,
            shine=joint,
        )


def _child_leg(m, variant, side, lap):
    cloth = _SHORTS[variant]
    x, y, z = KNEE
    knee = (side * x, y, z)
    cuff = (side * (x - 0.004), 0.272, 0.015)
    m.rod((side * 0.076, 0.009, 0.011), cuff, 0.086, cloth, n=6, caps=True, shine=LEGS)
    m.rod(cuff, knee, 0.063, SKIN, n=6, shine=LEGS)
    m.ball(knee, (0.066, 0.063, 0.067), SKIN, LEGS, n=6, m=3)
    joint = 9 if side > 0 else 10
    ankle = (side * (x + 0.013), 0.371 if lap else 0.409, -0.261 if lap else -0.319)
    m.rod(knee, (ankle[0], ankle[1], ankle[2] + 0.07), 0.047, SKIN, n=6, shine=joint)
    m.rod((ankle[0], ankle[1], ankle[2] + 0.08), ankle, 0.042, WHITE, n=6, shine=joint)
    m.rod(
        (ankle[0], ankle[1], ankle[2] + 0.076),
        (ankle[0], ankle[1], ankle[2] + 0.062),
        0.045,
        CAP,
        n=6,
        shine=joint,
    )
    _child_shoe(m, ankle, joint)


def _child_features(m, cheer):
    # The broad flat front of the portrait keeps the big eyes and button nose visible.
    def pair(colour, *points):
        for side in (-1, 1):
            m.face(colour, [(side * x, y, z) for x, y, z in points[::side]], 1)

    pair(SKIN, (0, 130, 83), (0, 113, 113), (15, 112, 76))
    pair(SKIN, (0, 130, 83), (15, 112, 76), (0, 111, 73))
    pair(
        WHITE,
        (14, 114, 110),
        (26, 114, 122),
        (43, 114, 122),
        (56, 114, 112),
        (39, 114, 103),
        (23, 114, 103),
    )
    pair(INK, (24, 115, 104), (24, 115, 121), (40, 115, 122), (41, 115, 104))
    pair(WHITE, (28, 116, 115), (28, 116, 120), (34, 116, 120), (34, 116, 115))
    pair(HAIR, (16, 114, 134), (25, 114, 140), (43, 113, 140), (55, 112, 133))
    bottom = 32 if cheer else 43
    pair(0x592D2C, (0, 108, bottom), (0, 109, 55), (35, 111, 62), (22, 110, bottom + 4))
    pair(WHITE, (0, 110, 48), (0, 110, 55), (27, 112, 60), (19, 111, 50))
    for side in (-1, 1):
        rim = [
            (side * x, y, z)
            for x, y, z in ((91, -4, 118), (93, -7, 77), (92, 29, 72), (97, 38, 113))[
                ::side
            ]
        ]
        for a, b in zip(rim[-1:] + rim[:-1], rim):
            m.face(SKIN, (a, b, (side * 118, 19, 94)), 1)


def _child_hat(m, brow, variant):
    base = _ring(113, 112, 126, 167)
    band = _ring(111, 111, 125, 194)
    top = _ring(83, 82, 91, 252)
    _join(m, brow, base, HAIR, 1)
    _join(m, base, band, CAP, 1)
    _join(m, band, top, CAP, 1)
    m.face(CAP, top, 1)
    if variant == 2:
        brim = _ring(151, 149, 157, 155)
        _join(m, brim, band, CAP, 1)
        _join(m, base, brim, WHITE, 1)
    else:
        peak = [
            (91, 56, 173),
            (97, 138, 167),
            (57, 187, 165),
            (-57, 187, 165),
            (-97, 138, 167),
            (-91, 56, 173),
        ]
        bottom = [(x, y, z - 5) for x, y, z in peak]
        _join(m, bottom, peak, WHITE, 1)
        m.face(SHIRT, peak, 1)
        m.face(INK, bottom[::-1], 1)
        m.face(
            WHITE, ((-15, 111, 209), (16, 111, 209), (16, 113, 191), (-15, 113, 191)), 1
        )


def _child_hair(m, brow, variant):
    crown = _ring(112, 112, 125, 203)
    top = _ring(76, 85, 86, 252)
    _join(m, brow, crown, HAIR, 1)
    _join(m, crown, top, HAIR, 1)
    m.face(HAIR, top, 1)
    if variant == 5:
        # Two short side ponytails with bright ties.
        for side in (-1, 1):
            m.ball((side * 117, -60, 138), (21, 21, 21), CAP, 1, n=6, m=3)
            m.ball((side * 132, -63, 101), (24, 24, 42), HAIR, 1, n=6, m=4)
        m.face(
            HAIR,
            (
                (-62, 111, 177),
                (53, 114, 190),
                (56, 113, 162),
                (20, 114, 148),
                (-17, 114, 157),
            ),
            1,
        )
    else:
        # The uneven hairline and crown give the curls a distinct outline.
        for x, y, z in ((-71, 56, 211), (-30, 91, 224), (21, 94, 227), (72, 58, 213)):
            m.ball((x, y, z), (42, 34, 37), HAIR, 1, n=6, m=3)
        m.face(
            CAP, ((-57, 113, 180), (57, 113, 180), (60, 112, 166), (-60, 112, 166)), 1
        )


def _child_head(variant, lap):
    # Use the same millimetre portrait coordinates as spectator_heads.
    m = _Mesh()
    chin = [(x, y, max(0, 20 - 0.35 * y)) for x, y, _ in _ring(65, 79, 61, 0)]
    cheek = _ring(106, 111, 113, 70)
    eyes = _ring(105, 112, 122, 121)
    brow = _ring(111, 109, 122, 155)
    m.face(SKIN, chin[::-1], 1)
    for a, b in pairwise((chin, cheek, eyes, brow)):
        _join(m, a, b, SKIN, 1)
    _child_features(m, variant in (0, 5, 13))
    if variant in (0, 2):
        _child_hat(m, brow, variant)
    else:
        _child_hair(m, brow, variant)
    vertices = m.finish().copy()
    # A younger child's head takes up more of the seated silhouette.
    # Drop the jaw below the neck pivot so it sits just above the collar.
    vertices[:, :3] *= 0.00138 if lap else 0.00118
    vertices[:, :3] += CHIN
    vertices[:, 2] -= 0.039 if lap else 0.026
    vertices.setflags(write=False)
    return vertices


def _supporting_arm(m, variant, side):
    x, y, z = (0.122, 0.356, 0.162) if variant == 2 else (0.129, 0.35, 0.181)
    shoulder = (side * SHOULDER[0], *SHOULDER[1:])
    cuff = (side * 0.222, 0.126, 0.282)
    elbow = (side * 0.247, 0.19, 0.172)
    wrist = (side * x, y, z)
    m.ball(shoulder, (0.082, 0.086, 0.071), SHIRT, 0, n=6, m=3)
    m.rod(shoulder, cuff, 0.078, SHIRT, n=6, caps=True, shine=0)
    m.rod(cuff, elbow, 0.054, SKIN, n=6, shine=0)
    # The elbow overlaps the sleeve. The forearm stays with the child during reactions.
    m.ball(elbow, (0.058, 0.057, 0.062), SKIN, LEGS, n=6, m=4)
    m.rod(elbow, wrist, 0.046, SKIN, n=6, shine=LEGS)
    m.ball(
        (side * (x - 0.012), y + 0.028, z + 0.021),
        (0.034, 0.040, 0.046),
        SKIN,
        LEGS,
        n=8,
        m=4,
    )
    for finger in range(4):
        h = z + 0.055 - 0.019 * finger
        m.rod(
            (side * (x - 0.007), y + 0.037, h),
            (side * (x - 0.057), y + 0.053 - 0.005 * finger, h + 0.007),
            0.011,
            SKIN,
            n=5,
            caps=True,
            shine=LEGS,
        )
    m.ball(
        (side * (x - 0.039), y + 0.011, z + 0.051),
        (0.021, 0.022, 0.029),
        SKIN,
        LEGS,
        n=6,
        m=3,
    )


def _with_head(m, portrait):
    vertices = np.concatenate((m.finish(), portrait))
    vertices.setflags(write=False)
    return vertices


@lru_cache(maxsize=8)
def child(variant, lap: bool):
    """A child in the normal seated local coordinates and gesture joints."""
    m = _Mesh()
    _child_torso(m, variant)
    m.ball((0, 0.04, 0), (0.17, 0.154, 0.096), _SHORTS[variant], LEGS, n=8, m=4)
    for side in (-1, 1):
        _child_leg(m, variant, side, lap)
        _child_arm(m, variant, side, lap)
    return _with_head(m, _child_head(variant, lap))


@lru_cache(maxsize=4)
def adult(variant):
    """A seated adult with hands resting around the hips of a child."""
    m = _Mesh()
    _legs(m, variant, False, lap=True)
    _torso(m, variant)
    for side in (-1, 1):
        _supporting_arm(m, variant, side)
    portrait = head(variant).copy()
    portrait[:, :3] += CHIN
    portrait[:, 9] = 1
    return _with_head(m, portrait)
