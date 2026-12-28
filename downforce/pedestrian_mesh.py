"""Articulated Adelaide visitors in metres, walking along local +Y with Z up."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, pi, sin, sqrt, tau

import numpy as np

from . import crew_rig
from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .human_heads import Head, head_mesh
from .scene3d import rotation

_SIDES = (("left_", -1), ("right_", 1))
_STANCE = 0.60  # Fraction of the cycle that each foot bears weight.
_CREAM = 0xFFF2D5
_TEAL = 0x107875
_RED = 0xD44F37
_GOLD = 0xFBB94D
_GRIP = 0.222
_TRAY_HAND = np.array((_GRIP, -0.050, -0.044), dtype="f4")
_CUP_HAND = np.array((0.033, 0.030, -0.057), dtype="f4")
_CUP_HEIGHT = 0.121
_STRAW_TIP = (0.011, 0.005, 1.62 * _CUP_HEIGHT)
_MOUTH = (0, 0.107, 0.047)


@dataclass(frozen=True, slots=True)
class _Look:
    skin: int
    hair: int
    shirt: int
    shorts: bool
    trousers: int
    size: crew_rig.Proportions
    cap: int = 0
    glasses: bool = False
    stripe: int | None = None
    tank: bool = False


_SIZE = crew_rig.Proportions
_LOOKS = (
    _Look(
        0xDFA377,
        0x563327,
        0xC44641,
        True,
        0x436687,
        _SIZE((0.94, 0.9, 0.92), 0.94, 0.94),
        cap=1,
    ),
    _Look(
        0xAD704F,
        0x271A1C,
        0xECE2BE,
        False,
        0x3B5D7C,
        _SIZE(),
        stripe=0x28688D,
        glasses=True,
    ),
    _Look(
        0xEFBA95,
        0x916342,
        0x2B7F96,
        True,
        0xCCAE82,
        _SIZE((0.83, 0.85, 0.90), 0.92, 0.91),
        tank=True,
    ),
    _Look(
        0x83533D,
        0x1D181E,
        0xE7BA4C,
        True,
        0x314C52,
        _SIZE((1.04, 1.03, 1.04), 1.04, 1.03),
        cap=-1,
    ),
    _Look(
        0xD9966D,
        0x382830,
        0x7764AD,
        False,
        0x315B76,
        _SIZE((0.86, 0.88, 0.94), 0.96, 0.95),
        glasses=True,
    ),
    _Look(
        0xEBBB8E,
        0x79533C,
        0xDB7646,
        True,
        0x748180,
        _SIZE((1.12, 1.12, 0.94), 0.97, 0.97),
        stripe=_CREAM,
    ),
    _Look(
        0xAF785C,
        0x332727,
        0x387D60,
        True,
        0xDAC4A0,
        _SIZE((0.95, 1.0, 1.02), 1.05, 1.04),
        cap=1,
        glasses=True,
    ),
    _Look(
        0xD29977,
        0x664035,
        0xEDC49D,
        False,
        0x554969,
        _SIZE((0.81, 0.84, 0.91), 0.93, 0.92),
        tank=True,
    ),
)


def _fit(mesh, scale):
    return (
        mesh.finish()
        if scale == (1.0, 1.0, 1.0)
        else crew_rig._fit(mesh.finish(), scale)
    )


def _torso(look, role):
    m = _Mesh()
    vendor = role == "vendor"
    colour = _TEAL if vendor else look.shirt
    m.ball((0, 0, 0), (0.174, 0.123, 0.125), look.trousers, 0.08, 10, 5)
    rings = [
        (-0.028, 0.166, 0.129, colour),
        (0.086, 0.174, 0.140, colour),
        (0.272, 0.183, 0.141, colour),
        (0.302, 0.195, 0.144, colour),
        (0.340, 0.199, 0.144, look.stripe if look.stripe and not vendor else colour),
        (0.460, 0.212, 0.137, colour),
        (0.508, 0.218, 0.119, colour),
        (0.555, 0.093, 0.084, colour),
    ]
    human._loft(
        m,
        [
            ([(w * x, d * y, z) for x, y in _circle(12)], tint)
            for z, w, d, tint in rings
        ],
    )
    human._limb(
        m,
        (0, 0.018, 0.535),
        (0, 0.018, 0.679),
        [
            (0.0, 0.069, colour),
            (0.16, 0.073, colour),
            (0.42, 0.059, look.skin),
            (1.0, 0.052, look.skin),
        ],
        10,
    )
    if vendor:
        # A curved bib, with straps and a cup patch.
        for sign in (-1, 1):
            m.face(
                _RED,
                (
                    (0, 0.145, 0.053),
                    (0, 0.151, 0.442),
                    (sign * 0.094, 0.134, 0.442),
                    (sign * 0.146, 0.103, 0.053),
                )[::sign],
                0.08,
            )
            m.rod(
                (sign * 0.099, 0.127, 0.40), (sign * 0.102, 0.096, 0.546), 0.015, _RED
            )
            m.rod(
                (sign * 0.102, 0.096, 0.546), (sign * 0.110, -0.084, 0.549), 0.015, _RED
            )
            m.rod(
                (sign * 0.110, -0.084, 0.549), (sign * 0.008, -0.141, 0.24), 0.012, _RED
            )
        m.face(
            _CREAM,
            (
                (-0.025, 0.157, 0.277),
                (-0.035, 0.157, 0.346),
                (0.035, 0.157, 0.346),
                (0.025, 0.157, 0.277),
            ),
            0.08,
        )
        m.rod((0.0, 0.158, 0.345), (0.015, 0.158, 0.376), 0.006, _GOLD)
    elif look.stripe is None and not look.tank:
        m.box(
            (-0.063, 0.135, 0.415),
            (0.063, 0.008, 0.055),
            human.cloth_shade(colour, 0.83),
            0.1,
        )
    return _fit(m, look.size.torso)


def _legs(look):
    # The knee is shared by the two tapered sections. Socks end at the ankle.
    cloth, skin = look.trousers, look.skin
    knee = skin if look.shorts else cloth
    thigh, shin, shoe = _Mesh(), _Mesh(), _Mesh()
    rows = [(-0.08, 0.102, cloth), (0.40, 0.102, cloth)]
    if look.shorts:
        rows.extend(((0.72, 0.092, cloth), (0.745, 0.075, cloth), (0.77, 0.073, skin)))
    human._limb(
        thigh,
        (0, 0, 0),
        (0, crew_rig.THIGH, 0),
        [
            *rows,
            (0.91, 0.067 if look.shorts else 0.078, knee),
            (1.0, 0.064, knee),
        ],
        9,
    )
    shin.ball((0, 0, 0), (0.065, 0.067, 0.065), knee, 0.08, 8, 4)
    human._limb(
        shin,
        (0, 0, 0),
        (0, crew_rig.SHIN, 0),
        [
            (0, 0.064, knee),
            (0.27, 0.072, knee),
            (0.55, 0.062, knee),
            (0.77, 0.047, knee),
            (0.83, 0.048, _CREAM),
            (1.04, 0.044, _CREAM),
        ],
        9,
    )
    human._shoe(
        shoe, (0, 0), 0, 0, human.Shoes(upper=_CREAM, heel=cloth, stripe=look.shirt)
    )
    scale = (look.size.leg,) * 3
    return {
        "shoe": _fit(shoe, scale),
        "shin": _fit(shin, scale),
        "thigh": _fit(thigh, scale),
    }


def _arms(look, role):
    upper, lower = _Mesh(), _Mesh()
    skin = look.skin
    sleeve = _TEAL if role == "vendor" else look.shirt
    tank = look.tank and role != "vendor"
    upper.ball(
        (0, 0.011, 0), (0.075, 0.080, 0.073), skin if tank else sleeve, 0.08, 8, 5
    )
    rows = (
        [(0.06, 0.067, skin), (0.34, 0.068, skin)]
        if tank
        else [(0.05, 0.078, sleeve), (0.48, 0.078, sleeve), (0.51, 0.064, sleeve)]
    )
    human._limb(
        upper,
        (0, 0, 0),
        (0, crew_rig.UPPER_ARM, 0),
        [
            *rows,
            (0.58, 0.061, skin),
            (1.0, 0.048, skin),
        ],
        8,
    )
    lower.ball((0, 0, 0), (0.048, 0.050, 0.046), skin, 0.08, 8, 4)
    human._limb(
        lower,
        (0, 0, 0),
        (0, crew_rig.FOREARM, 0),
        [
            (0.0, 0.046, skin),
            (0.28, 0.054, skin),
            (0.76, 0.034, skin),
            (0.95, 0.030, skin),
        ],
        8,
    )
    scale = (look.size.arm,) * 3
    return {"upper_arm": _fit(upper, scale), "forearm": _fit(lower, scale)}


def _hand(skin, side, role):
    m = _Mesh()
    holding = role == "customer" and side > 0
    flat = role == "vendor"
    palm = (0.047, 0.052, 0.030) if flat else (0.026, 0.042, 0.042)
    m.ball((0, 0, 0), palm, skin, 0.1, 8, 5)
    for i, length in enumerate((0.046, 0.059, 0.061, 0.048)):
        offset = (i - 1.5) * 0.018
        if flat:
            root, tip = (offset, 0.032, 0.010), (offset, length + 0.025, 0.020)
        else:
            root = (0.010 * side, 0.018, offset)
            tip = (
                side * (0.033 if holding else -0.012),
                length + 0.004,
                offset - 0.006,
            )
        m.rod(root, tip, 0.010, skin, n=6, shine=0.1, caps=True)
    thumb = (
        (-0.039 * side, 0.004, 0.022)
        if flat
        else (
            side * (0.042 if holding else -0.022),
            0.010,
            0.026,
        )
    )
    m.ball(thumb, (0.014, 0.031, 0.014), skin, 0.1, 7, 4)
    return m.finish()


def _drink(m, x, y, z, tint, straw, height=_CUP_HEIGHT):
    rings = (
        (0, 0.027, tint),
        (0.36, 0.031, tint),
        (0.65, 0.036, _CREAM),
        (1.0, 0.040, tint),
        (1.018, 0.044, _CREAM),
        (1.13, 0.044, _CREAM),
        (1.20, 0.037, _CREAM),
    )
    human._loft(
        m,
        [
            ([(x + r * a, y + r * b, z + h * height) for a, b in _circle(8)], colour)
            for h, r, colour in rings
        ],
    )
    m.rod(
        (x, y, z + 1.17 * height),
        (x + _STRAW_TIP[0], y + _STRAW_TIP[1], z + 1.62 * height),
        0.005,
        straw,
        n=5,
        shine=0.18,
        caps=True,
    )


SALE_SLOT = (0.154, 0.058, 0.002)


@lru_cache(maxsize=2)
def tray(*, full=True):
    m = _Mesh()
    m.box((0, 0, -0.006), (0.52, 0.33, 0.016), _RED, 0.16)
    for side in (-1, 1):
        m.box((side * 0.253, 0, 0.012), (0.014, 0.33, 0.04), _RED, 0.16)
        m.box((0, side * 0.158, 0.012), (0.50, 0.014, 0.04), _RED, 0.16)
        m.box((0, side * 0.166, 0.011), (0.49, 0.002, 0.010), _GOLD, 0.12)
        m.box((side * _GRIP, _TRAY_HAND[1], -0.020), (0.069, 0.109, 0.018), _RED, 0.16)
    for row, y in enumerate((-0.075, 0.058)):
        for i, x in enumerate((-0.154, 0.0, 0.154)):
            if not full and (x, y) == SALE_SLOT[:2]:
                continue
            tint, straw = ((_GOLD, _RED), (_RED, _GOLD), (_TEAL, _RED))[(i + row) % 3]
            _drink(m, x, y, 0.002, tint, straw, height=0.115 + 0.011 * ((i + row) % 3))
    return m.finish()


@lru_cache(maxsize=24)
def rig(variant: int, role: str) -> dict[str, np.ndarray]:
    """Cache immutable vertex arrays for the numbered fan, vendor or customer."""
    look = _LOOKS[variant]
    head = Head(
        look.skin,
        look.hair,
        jaw=(60, 67, 56, 68, 55, 67, 65, 58)[variant],
        cap=1 if role == "vendor" else look.cap,
        cap_colour=_RED if role == "vendor" else look.shirt,
        peak=_TEAL if role == "vendor" else look.trousers,
        trim=_CREAM,
        part=(-1, 1, 1, -1, -1, 1, -1, 1)[variant],
        sunglasses=look.glasses,
        moustache=variant == 5,
        brow=139 + variant % 3,
    )
    bones = {"torso": _torso(look, role), "head": head_mesh(head)}
    shared = _legs(look) | _arms(look, role)
    for prefix, side in _SIDES:
        bones.update({prefix + name: mesh for name, mesh in shared.items()})
        bones[prefix + "hand"] = _hand(look.skin, side, role)
    if role == "vendor":
        bones["tray"] = tray()
    elif role == "customer":
        m = _Mesh()
        _drink(m, 0, 0, 0, _GOLD if variant % 2 else _RED, _TEAL)
        bones["drink"] = m.finish()
    return bones


def _smooth(t):
    return t * t * (3 - 2 * t)


def _foot(side, phase, stride, motion, leg):
    y = stride * (_STANCE / 2 - phase)
    lift = 0.0
    flare = 0.0
    if phase < _STANCE:
        # Roll from heel to flat stance, then raise the heel off a planted toe.
        heel = _smooth(max(0.0, 1 - phase / 0.105))
        toe = _smooth(max(0.0, (phase - 0.425) / (_STANCE - 0.425)))
        pitch = 0.155 * heel - 0.36 * toe
    else:
        swing = (phase - _STANCE) / (1 - _STANCE)
        step = _smooth(swing)
        clear = sin(pi * swing) ** 2
        y += stride * step
        lift = 0.105 * clear
        flare = 0.015 * clear
        pitch = -0.36 + 0.515 * step
    yaw = -side * 0.095
    shoe = rotation(yaw, x=motion * pitch)
    # Keep the heel or toe contact in place as the sole rocks about X.
    heel_or_toe = (-0.080 if pitch >= 0 else 0.212) * leg
    offset = heel_or_toe * (rotation(yaw)[:3, 1] - shoe[:3, 1])
    shoe[:3, 3] = offset + [
        side * (0.106 + motion * flare) * leg,
        motion * y + (1 - motion) * side * 0.055 * leg,
        motion * lift * leg,
    ]
    return shoe


def stride(variant: int, role: str) -> float:
    """Metres travelled through one complete gait cycle."""
    return (1.18 if role == "vendor" else 1.29) * _LOOKS[variant].size.leg


def _pivot(shoes, angle, progress):
    """Step around the planted shoe as the body turns to or from a stop."""
    pairs = 2 if abs(angle) > 2.1 else 1
    phase = progress * pairs
    pair = min(pairs - 1, int(phase))
    for side, shoe in zip((-1, 1), shoes, strict=True):
        swing = min(1, max(0, 2 * (phase - pair) - (side * angle > 0)))
        planted = (pair + _smooth(swing)) / pairs
        # Undo the body's rotation on the supporting foot. The free foot
        # clears the turf and lands where it will be after this pair of steps.
        shoe[:] = rotation(angle * (planted - _smooth(progress))) @ shoe
        shoe[2, 3] += 0.052 * min(1, abs(angle)) * sin(pi * swing) ** 2


def pose(
    variant: int,
    role: str,
    distance: float,
    motion: float,
    now: float,
    yaw: float = 0.0,
    pitch: float = 0.0,
    *,
    sip: float = 0.0,
    pivot: tuple[float, float] | None = None,
) -> dict[str, np.ndarray]:
    """Return local model matrices for travelled metres, gait weight and head aim."""
    size = _LOOKS[variant].size
    cycle = stride(variant, role)
    phase = (distance / cycle + 0.115 * variant) % 1.0
    across = motion * sin(tau * phase)
    along = motion * cos(tau * phase)
    breath = sin(2.2 * now) * (1.0 - motion)
    rise = 0.041 * motion * (0.5 - 0.5 * cos(2 * tau * phase))
    shoes = (
        _foot(-1, phase, cycle, motion, size.leg),
        _foot(1, (phase + 0.5) % 1.0, cycle, motion, size.leg),
    )
    if pivot is not None:
        _pivot(shoes, *pivot)
    hip_x = -0.020 * across
    sockets = ((hip_x - size.hip, 0.011 * along), (hip_x + size.hip, -0.011 * along))
    ankles = [shoe[:3, 3] + 0.086 * size.leg * shoe[:3, 2] for shoe in shoes]
    thigh, shin = crew_rig.THIGH * size.leg, crew_rig.SHIN * size.leg
    # Preserve a little knee flex even at the longest part of the stride.
    reach = (thigh + shin - 0.002 * size.leg) ** 2
    hip_height = min(
        [(0.932 - 0.055 * motion + rise + 0.003 * breath) * size.leg]
        + [
            ankle[2] + sqrt(reach - (ankle[0] - x) ** 2 - (ankle[1] - y) ** 2)
            for (x, y), ankle in zip(sockets, ankles, strict=True)
        ]
    )
    hips = (hip_x, 0.0, hip_height)
    torso = rotation(
        0.085 * along, y=0.026 * across, x=-0.042 * motion + 0.008 * breath
    )
    torso[:3, 3] = hips
    sip = _smooth(sip) if role == "customer" else 0.0
    head = rotation(yaw, x=pitch - 0.085 * sip)
    head[:3, 3] = torso[:3, 3] + torso[:3, :3] @ size.neck
    bones = {"torso": torso, "head": head}
    tray = rotation()
    tray[:3, 3] = (
        -0.010 * across,
        0.393,
        (0.927 - 0.024 * motion + 0.34 * rise + 0.002 * breath) * size.leg + 0.160,
    )
    cup = rotation(y=-0.26 * sip, x=0.46 * sip) @ rotation(1.72 * sip)
    for (prefix, side), shoe, ankle, socket in zip(
        _SIDES, shoes, ankles, sockets, strict=True
    ):
        hip = (*socket, hips[2])
        knee = crew_rig._joint(hip, ankle, thigh, shin, (0.13 * side, 1, 0))
        bones[prefix + "shoe"] = shoe
        bones[prefix + "shin"] = crew_rig._bone(knee, ankle, shin, hanging=True)
        bones[prefix + "thigh"] = crew_rig._bone(hip, knee, thigh, hanging=True)

        shoulder = torso[:3, 3] + torso[:3, :3] @ size.shoulder(side)
        hand = rotation()
        pole = (0.29 * side, -0.80, -0.72)
        if role == "vendor":
            palm = tray[:3, 3] + _TRAY_HAND * (side, 1, 1)
        elif role == "customer" and side > 0:
            carry = np.array(
                (0.237 * size.torso[0], 0.226 + 0.040 * along, hips[2] + 0.123)
            )
            lips = head[:3, 3] + head[:3, :3] @ _MOUTH
            axes = cup[:3, :3]
            cup[:3, 3] = (1 - sip) * (carry + _CUP_HAND) + sip * (
                lips - axes @ _STRAW_TIP
            )
            # Lift out in front of the chest and let the elbow swing forward
            # under the wrist as the straw approaches the mouth.
            cup[1, 3] += 0.095 * sin(pi * sip)
            pole = (0.29 + 0.42 * sip, -0.80 + 1.35 * sip, -0.72 - 0.68 * sip)
            palm = cup[:3, 3] - axes @ _CUP_HAND
            hand[:3, :3] = axes
        else:
            palm = (
                hips[0] + side * (0.222 * size.torso[0] + 0.030),
                0.038 + side * 0.190 * along,
                hips[2] - 0.107 * size.arm,
            )
        upper, lower = crew_rig.UPPER_ARM * size.arm, crew_rig.FOREARM * size.arm
        elbow = crew_rig._joint(shoulder, palm, upper, lower, pole)
        upper_arm = crew_rig._bone(shoulder, elbow, upper, hanging=True)
        forearm = crew_rig._bone(elbow, palm, lower, hanging=True)
        if role != "vendor" and (role != "customer" or side < 0):
            hand = forearm.copy()
            hand[:3, 1] /= np.linalg.norm(hand[:3, 1])
        hand[:3, 3] = palm
        bones[prefix + "upper_arm"], bones[prefix + "forearm"] = upper_arm, forearm
        bones[prefix + "hand"] = hand
    if role == "vendor":
        bones["tray"] = tray
    elif role == "customer":
        bones["drink"] = cup
    return bones
