"""Wren School Motor Club. Rigid parts follow the standard Wren pit choreography."""

from functools import lru_cache
from itertools import pairwise
from math import copysign, cos, sin, tau

import numpy as np

from . import human_mesh as human
from . import crew_gear, school_uniform, schoolgirl_heads
from .car_mesh import _circle, _Mesh
from .catgirl_rig import _mirror
from .constructors_1989 import GOLD
from .crew_rig import PETITE as SIZE
from .crew_rig import SHIN, THIGH, _fit, _padded_shin

_LEGGINGS = 0x292A3D
_WHITE = 0xF9F7F6
_ORIGIN = (0, 0, 0)


def _curve(x, power):
    return copysign(abs(x) ** power, x)


@lru_cache(maxsize=8)
def _waist(colour):
    # The blouse tucks inside a high, doubled waistband. Keep the yoke on
    # the torso so the join stays closed as a carrier leans over the tyre.
    mesh = _Mesh()
    rings = []
    edge = human.cloth_shade(colour, 0.66)
    for z, width, depth, tint in (
        (-0.076, 0.154, 0.078, edge),
        (-0.018, 0.181, 0.102, colour),
        (0.058, 0.184, 0.126, colour),
        (0.101, 0.174, 0.137, colour),
        (0.104, 0.177, 0.138, edge),
        (0.141, 0.170, 0.136, human.cloth_shade(colour, 0.8)),
        (0.146, 0.166, 0.133, edge),
    ):
        rings.append(
            ([(width * _curve(x, 0.84), depth * _curve(y, 0.71), z) for x, y in _circle(28)], tint)
        )
    human._loft(mesh, rings)
    return mesh.finish()


def _pleats(mesh, colour):
    """A split skirt, with each closed panel moving on its own thigh.

    Gather at the outer hip, then extend further inwards across the centre
    line at the hem. The folds can overlap in a standing pose and separate
    as the gunner plants one knee. Local +Y runs from hip to knee.
    """
    sections = (
        # Length, inside width, outside width, front/back depth, fold depth.
        (-0.077, 0.147, 0.076, 0.111, 0.002),
        (-0.034, 0.170, 0.094, 0.139, 0.006),
        (0.175, 0.175, 0.112, 0.149, 0.011),
        (0.397, 0.202, 0.142, 0.171, 0.015),
        (0.406, 0.202, 0.142, 0.171, 0.015),
    )
    rings = []
    for length, inside, outside, depth, fold in sections:
        ring = []
        for i in range(14):
            for t, inset in ((0, 0), (0.09, fold), (0.21, fold * 0.45)):
                a = tau * (i + t + 0.25) / 14
                x, z = _curve(cos(a), 0.76), -_curve(sin(a), 0.48)
                ring.append(
                    (x * ((outside if x > 0 else inside) - inset), length, z * (depth - inset))
                )
        rings.append(ring)
    edge = human.cloth_shade(colour, 0.66)
    folds = (colour, edge, human.cloth_shade(colour, 0.86))
    for j, (a, b) in enumerate(pairwise(rings)):
        for i in range(len(a)):
            tint = folds[i % 3] if j < len(rings) - 2 else edge
            mesh.face(tint, (a[i - 1], a[i], b[i], b[i - 1]), 0.065)
    for ring in (rings[0][::-1], rings[-1]):
        centre = (0, ring[0][1], 0)
        for i in range(len(ring)):
            mesh.face(edge, (centre, ring[i - 1], ring[i]), 0.03)


@lru_cache(maxsize=8)
def _legs(colour):
    shin, thigh = _Mesh(), _Mesh()
    shoe = crew_gear.shoe(
        human.Shoes(upper=_WHITE, sole=0xC5CBD2, stripe=colour, laces=_WHITE, heel=0xE5E8EF)
    )
    # Full length navy underlayer and striped club socks over the ankle.
    uniform = human.Uniform(_WHITE, colour, trousers=colour, shorts=True)
    human._shin(shin, (0, SHIN, 0), _ORIGIN, uniform, _LEGGINGS)
    human._limb(
        thigh,
        _ORIGIN,
        (0, THIGH, 0),
        (
            (-0.06, 0.078, _LEGGINGS),
            (0.24, 0.092, _LEGGINGS),
            (0.77, 0.071, _LEGGINGS),
            (1.01, 0.067, _LEGGINGS),
        ),
        12,
    )
    _pleats(thigh, colour)
    right = _fit(thigh.finish(), (SIZE.torso[0], SIZE.leg, SIZE.torso[1]))
    calf = (0.79, SIZE.leg, 0.82)
    shared = {
        "shoe": _fit(shoe, (0.84, SIZE.leg, SIZE.leg)),
        "shin": _fit(shin.finish(), calf),
        "thigh": right,
    }
    return shared, _mirror(right), _padded_shin(shared["shin"], SIZE)


@lru_cache(maxsize=32)
def _assemble(role, colour, branded, alternate, accent):
    skin = schoolgirl_heads.PORTRAITS[role].skin
    upper = school_uniform.upper_body(role, colour, branded, accent, skin)
    head = schoolgirl_heads.head(role, colour, accent)
    torso = _fit(np.concatenate((upper["torso"], _waist(colour))), SIZE.torso)
    parts = {"torso": torso, "head": _mirror(head) if alternate else head}
    lower, left, padded = _legs(colour)
    sleeve = _fit(upper["left_upper_arm"], (0.78, SIZE.arm, 0.78))
    forearm = _fit(upper["left_forearm"], (0.78, SIZE.arm, 0.78))
    for prefix in ("left_", "right_"):
        for name, mesh in lower.items():
            parts[prefix + name] = mesh
        parts[prefix + "upper_arm"] = sleeve
        parts[prefix + "forearm"] = forearm
    parts["left_thigh"] = left
    if role == "gun":
        parts["right_shin"] = padded
    for name in ("left_hand", "right_hand"):
        parts[name] = _fit(upper[name], SIZE.glove)
    return parts


def rig(role, colour, branded=True, variant=None, *, accent=GOLD):
    """Use the common 14 joints and mirror the second pair of mechanics."""
    return _assemble(role, colour, branded, variant in ("alternate", "fresh_alt"), accent)
