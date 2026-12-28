"""Shared crowd models. The origin is the hip, local +Y faces the circuit.

The last vertex component selects a joint in spectator_shader. Colours marked
with a palette swatch are replaced per instance. No mesh changes during play.
"""

from functools import lru_cache
from itertools import pairwise

import numpy as np

from .car_mesh import _circle, _Mesh
from .spectator_heads import CAP, INK, SHIRT, SKIN, WHITE, head
from .spectators import BEARERS, CLAPPING, POSES

_DENIM = (0x24324B, 0x395675, 0x39434D, 0xA69271, 0x4A7091)
# These pivots are also used by the vertex shader.
SHOULDER = (0.183, 0.035, 0.455)
ELBOW = (0.272, 0.155, 0.727)
ELBOW_SEATED = (0.261, 0.106, 0.194)
ELBOW_STANDING = (0.26, 0.02, 0.189)
# Resting, clapping and folded hands, in shader order.
PALMS_SEATED = ((0.146, 0.344, 0.086), (0.087, 0.343, 0.176), (0.055, 0.27, 0.123))
PALMS_STANDING = ((0.228, 0.108, -0.115), (0.095, 0.227, -0.036), (0.098, 0.243, 0.024))
FOLDED = (3, 6, 12, 15)
GRIP = (0.316, 0.246, 1.039)
CHIN = (0, 0.052, 0.594)
HOIST = 1.03
DROP = 0.61
LEGS = 8
_NECK = 0.59


def _torso(m, variant):
    # A tucked hem, a broad shoulder seam and a contrasting ribbed collar.
    ring = _circle(8)
    rows = [
        (-0.045, 0.201, 0.153, 0, SHIRT),
        (0.34, 0.218, 0.146, 0.021, SHIRT),
        (0.41, 0.224, 0.145, 0.029, WHITE if variant % 5 == 1 else SHIRT),
        (0.485, 0.223, 0.118, 0.034, CAP if variant in (3, 11) else SHIRT),
        (0.538, 0.094, 0.09, 0.038, CAP if variant % 4 == 0 else SHIRT),
        (0.548, 0.068, 0.069, 0.038, WHITE if variant % 3 else INK),
        (0.654, 0.064, 0.066, 0.046, SKIN),
    ]
    last = None
    for h, w, d, y, paint in rows:
        points = [(u * w, y + v * d, h) for u, v in ring]
        if last:
            for i in range(len(points)):
                m.face(paint, (last[i - 1], last[i], points[i], points[i - 1]), 0)
        last = points
    if variant % 3 == 0:
        # A woven chest patch with a diagonal sash.
        m.face(
            WHITE,
            (
                (0.04, 0.165, 0.43),
                (0.115, 0.145, 0.43),
                (0.115, 0.145, 0.37),
                (0.04, 0.165, 0.37),
            ),
            0,
        )
        m.face(
            CAP,
            (
                (0.04, 0.167, 0.40),
                (0.115, 0.147, 0.43),
                (0.115, 0.147, 0.405),
                (0.04, 0.167, 0.375),
            ),
            0,
        )


def _join(m, a, b, colour, joint):
    for i in range(len(a)):
        m.face(colour, (a[i - 1], a[i], b[i], b[i - 1]), joint)


def _shoe(m, foot, colour):
    x, y, z = foot
    sole = [(x + u * 0.073, y + 0.053 + v * 0.139, z - 0.09) for u, v in _circle(8)]
    seam = [(a, b, h + 0.024) for a, b, h in sole]
    top = [(x + u * 0.063, y + v * 0.086, z + 0.038) for u, v in _circle(8)]
    _join(m, sole, seam, 0xC6C8BC, LEGS)
    _join(m, seam, top, colour, LEGS)
    m.face(colour, top, LEGS)
    m.face(INK, sole[::-1], LEGS)


def _legs(m, variant, standing, *, lap=False):
    cloth = _DENIM[variant % len(_DENIM)]
    if standing:
        m.ball((0, 0, -0.048), (0.175, 0.122, 0.107), cloth, LEGS, n=8, m=4)
    for side in (-1, 1):
        # Bring the knees together to support a small child on the thighs.
        x = side * (0.098 if lap else 0.125 + (variant % 4) * 0.012)
        step = side * (0.05 + (variant % 3) * 0.031)
        if standing:
            foot = (x * 1.1, step, -0.78)
            # One continuous trouser leg, with a break at the ankle.
            rings = [
                [(cx + u * w, cy + v * d, h) for u, v in _circle(6)]
                for cx, cy, h, w, d in (
                    (foot[0], step, -0.795, 0.078, 0.087),
                    (foot[0], step, -0.735, 0.082, 0.09),
                    (x, step * 0.5 + 0.033, -0.39, 0.072, 0.084),
                    (side * 0.092, 0, -0.09, 0.099, 0.117),
                    (side * 0.082, 0, 0.016, 0.083, 0.102),
                )
            ]
            for a, b in pairwise(rings):
                _join(m, a, b, cloth, LEGS)
            _shoe(m, foot, INK if variant % 3 else WHITE)
        else:
            if lap:
                thigh = shin = shoe = LEGS
            else:
                # Fractional joint tags distinguish the thigh, shin and shoe
                # when a seated spectator gets up for an aisle journey.
                thigh, shin, shoe = LEGS + 0.25, LEGS + 0.50, LEGS + 0.75
            hip = (side * 0.09, 0.0, 0.015)
            knee = (x, 0.365, -0.006)
            foot = (x, 0.349 + step * 0.42, -0.345)
            m.rod(hip, knee, 0.092, cloth, n=6, shine=thigh, caps=True)
            m.rod(knee, foot, 0.071, cloth, n=5, shine=shin)
            m.ball(knee, (0.092, 0.083, 0.092), cloth, thigh, n=6, m=3)
            m.box(
                (foot[0], foot[1] + 0.05, foot[2] - 0.044),
                (0.142, 0.258, 0.092),
                INK if variant % 3 else WHITE,
                shoe,
            )


def _finger(m, palm, elbow, forearm, size=1.0):
    # A tucked index finger extends along the forearm during a point.
    axis = np.subtract(palm, elbow)
    axis *= size / np.linalg.norm(axis)
    m.rod(
        palm - 0.028 * axis,
        palm + 0.032 * axis,
        0.013 * size,
        SKIN,
        n=5,
        caps=True,
        shine=forearm + 9,
    )


def _arm(m, variant, side, standing):
    grip = variant in BEARERS and side > 0
    elbow = ELBOW_STANDING if standing else ELBOW_SEATED
    upper, joint = (6, 2) if side > 0 else (7, 3)
    if grip:
        elbow, palm = ELBOW, GRIP
    else:
        palms = PALMS_STANDING if standing else PALMS_SEATED
        palm = palms[1 if variant in CLAPPING else 2 if variant in FOLDED else 0]
    shoulder, elbow, palm = [(side * x, y, z) for x, y, z in (SHOULDER, elbow, palm)]
    cuff = np.add(np.multiply(shoulder, 0.39), np.multiply(elbow, 0.61))
    m.ball(shoulder, (0.082, 0.086, 0.071), SHIRT, 0, n=5, m=3)
    m.rod(shoulder, cuff, 0.081, SHIRT, n=6, caps=True, shine=upper)
    m.rod(cuff, elbow, 0.055, SKIN, n=5, shine=upper)
    m.ball(elbow, (0.061, 0.061, 0.065), SKIN, upper, n=6, m=4)
    m.rod(elbow, palm, 0.044, SKIN, n=5, shine=joint)
    if grip:
        # Fingers curl around the shaft and the thumb crosses the knuckles.
        m.ball(palm, (0.057, 0.054, 0.065), SKIN, joint, n=6, m=4)
        x, y, z = palm
        for j in range(4):
            h = z + (1.5 - j) * 0.024
            m.rod(
                (x - 0.036, y + 0.041, h),
                (x + 0.026, y + 0.049, h),
                0.015,
                SKIN,
                n=5,
                caps=True,
                shine=joint,
            )
        x, y, z = palm
        m.ball(
            (x - side * 0.041, y + 0.035, z + 0.013),
            (0.024, 0.024, 0.037),
            SKIN,
            joint,
            n=4,
            m=3,
        )
    else:
        m.ball(palm, (0.042, 0.054, 0.078), SKIN, joint, n=6, m=5)
        if variant not in BEARERS:
            _finger(m, palm, elbow, joint, 1.2)


def _flag(m):
    """The pole, end caps and subdivided sail all share the hand's pivot."""
    x, y, z = GRIP
    m.rod((x, y, z - 0.19), (x, y, z + HOIST + 0.03), 0.015, 0xF4D49C, n=6, shine=4)
    for h in (-0.185, HOIST + 0.028):
        m.ball((x, y, z + h), (0.024, 0.024, 0.031), INK, 4, n=5, m=3)
    # Use the colour slot for continuous UV. The shader scales the width
    # to the design's aspect ratio and bends the cloth from this rest pose.
    for i in range(16):
        for j in range(4):
            for a, b in ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)):
                u, v = (i + a) / 16, (j + b) / 4
                m.vertices.append((x + u, y, z + HOIST - v * DROP, 0, 1, 0, u, v, 0, 5))


def _distant(m, standing):
    """Compact silhouette for the sun map and subpixel facial detail."""

    def ring(w, d, h):
        return [(w * x, d * y, h) for x, y in _circle(4)]

    waist, chest = ring(0.22, 0.17, -0.03), ring(0.29, 0.18, 0.46)
    jaw, brow = ring(0.105, 0.11, _NECK), ring(0.13, 0.14, 0.77)
    for low, high, paint, joint in (
        (waist, chest, SHIRT, 0),
        (chest, jaw, SHIRT, 0),
        (jaw, brow, SKIN, 1),
    ):
        _join(m, low, high, paint, joint)
    for i in range(4):
        m.face(CAP, (brow[i - 1], brow[i], (0, 0, 0.88)), 1)
    if standing:
        m.box((0, 0, -0.435), (0.31, 0.17, 0.87), _DENIM[0], LEGS)
    else:
        m.box((0, 0.21, -0.01), (0.35, 0.4, 0.15), _DENIM[1], LEGS)


@lru_cache(maxsize=34)
def model(index):
    """Sixteen seated and sixteen standing models, plus two distant ones."""
    m = _Mesh()
    standing, variant = divmod(index, POSES)
    if index >= 2 * POSES:
        _distant(m, index == 2 * POSES + 1)
        silhouette = m.finish().copy()
        # The near mesh overlaps the neck with a separate portrait. This
        # silhouette shares the seam, so keep its lower ring on the torso.
        silhouette[silhouette[:, 2] == _NECK, 9] = 0
        silhouette.setflags(write=False)
        return silhouette
    _legs(m, variant, standing)
    _torso(m, variant)
    for side in (-1, 1):
        _arm(m, variant, side, standing)
    if variant in BEARERS:
        _flag(m)
    face = head((variant + 6 * standing) % POSES).copy()
    face[:, :3] += CHIN
    face[:, 9] = 1
    return np.concatenate((m.finish(), face))
