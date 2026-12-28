"""Maid Service. Four mechanics using the shared pit crew's hands and feet."""

from functools import lru_cache

import numpy as np

from . import human_mesh as human
from . import crew_gear, maid_dress, maid_heads, maid_uniform
from .car_mesh import _Mesh
from .catgirl_rig import _mirror
from .constructors_1989 import GOLD
from .crew_rig import PETITE as SIZE
from .crew_rig import SHIN, THIGH, _fit, _padded_shin

_HOSE, _SHOE = 0x242437, 0x1A1D2D


@lru_cache(maxsize=12)
def _legs(colour, accent):
    shin, thigh = _Mesh(), _Mesh()
    shoe = crew_gear.shoe(
        human.Shoes(upper=_SHOE, heel=_SHOE, stripe=colour, sole=human.INK), buckle=accent
    )
    human._limb(
        shin,
        (0, SHIN, 0),
        (0, 0, 0),
        [
            (0, 0.047, _HOSE),
            (0.16, 0.048, _HOSE),
            (0.18, 0.052, 0xFAF8F3),
            (0.23, 0.051, 0xFAF8F3),
            (0.25, 0.050, 0xDAD9E6),
            (0.46, 0.056, _HOSE),
            (0.66, 0.071, _HOSE),
            (0.82, 0.068, _HOSE),
            (1.03, 0.061, _HOSE),
        ],
        14,
    )
    shin.ball((0, 0, 0), (0.067, 0.067, 0.066), _HOSE, 0.09)
    human._limb(
        thigh,
        (0, 0, 0),
        (0, THIGH, 0),
        [(-0.10, 0.083, _HOSE), (0.23, 0.094, _HOSE), (0.80, 0.077, _HOSE), (1.02, 0.065, _HOSE)],
        14,
    )
    calf = _fit(shin.finish(), (0.79, SIZE.leg, 0.82))
    return {
        "shoe": _fit(shoe, (0.84, SIZE.leg, SIZE.leg)),
        "shin": calf,
        "thigh": _fit(thigh.finish(), (SIZE.torso[0], SIZE.leg, SIZE.torso[1])),
    }, _padded_shin(calf, SIZE)


@lru_cache(maxsize=32)
def _assemble(role, colour, branded, alternate, accent):
    skin = maid_heads.PORTRAITS[role].skin
    upper = maid_uniform.upper_body(role, colour, branded, accent, skin)
    head = maid_heads.head(role, colour, accent)
    torso = np.concatenate((_fit(upper["torso"], SIZE.torso), maid_dress.waist(role == "chief")))
    torso.setflags(write=False)
    parts = {"torso": torso, "head": _mirror(head) if alternate else head}
    lower, padded = _legs(colour, accent)
    forearm = _fit(upper["left_forearm"], (0.78, SIZE.arm, 0.78))
    for prefix in ("left_", "right_"):
        for name, mesh in lower.items():
            parts[prefix + name] = mesh
        arm = prefix + "upper_arm"
        parts[arm] = _fit(upper[arm], (0.78, SIZE.arm, 0.78))
        parts[prefix + "forearm"] = forearm
    if role == "gun":
        parts["right_shin"] = padded
    for name in ("left_hand", "right_hand"):
        parts[name] = _fit(upper[name], SIZE.glove)
    parts["skirt"] = maid_dress.skirt(colour, accent)
    return parts


def rig(role, colour, branded=True, variant=None, *, accent=GOLD):
    """Fourteen shared body parts plus the independently moving dress."""
    return _assemble(role, colour, branded, variant in ("alternate", "fresh_alt"), accent)
