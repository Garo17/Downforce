"""Adelaide's medical centre. Sample the treatment bay on the incident clock."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

import numpy as np

from . import crew_rig
from . import human_mesh as human
from .car_mesh import _Mesh
from .crew_motion import _at, _point, ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL, Uniform
from .media_control import _type
from .medical_crew import _HIP, _driver, _stretcher, _tube
from .medical_mesh import GREEN, TEAL, WHITE, _cross, _text
from .scene3d import rotation

_BLUE, _SKY, _SEA, _TILE = 0x164D88, 0x88D4EF, 0x169994, 0xCEDFD9
_RED, _YELLOW, _GLOW = 0xD23A31, 0xFFB828, 0x5AFFA1
_HEIGHT = 0.86
_BED = _at(0, 0.065, _HEIGHT)
_STATIONS = (
    _at(-0.34, -0.555),
    _at(-1.96, 0.08, yaw=-0.98),
    _at(1.01, -0.435, yaw=0.69),
)
_KNOB = (-1.421, 0.009, 1.182)
_HEADS = (
    Head(0xAE6642, 0x36353C, 71, cap=0, moustache=True),
    Head(0xE1A879, 0x804026, 59, cap=0, part=-1, brow=137, nose=114),
    Head(0xC6875C, 0x302323, 64, cap=0, brow=138, nose=119),
)


def shot(t):
    """Establish the bay, follow the monitor nurse, then the chart handover."""
    if t < 2.7:
        return (-0.15, -0.14, 1.14), (0.32, 5.7, 1.34), 4.98
    if t < 5:
        return (-1.07, -0.14, 1.335), (1.09, 2.91, 0.46), 2.24
    return (0.25, -0.19, 1.325), (-0.85, 3.15, 0.59), 2.34


def _label(m, name, pos, w, h, tint):
    _text(m, name, pos, w, h, tint, (0, 1, 0))


def _trolley(m):
    """The ambulance litter locks onto an X frame with four swivel castors."""
    for side in (-1, 1):
        y = 0.065 + side * 0.20
        m.rod((-0.79, y, 0.18), (0.79, y, 0.18), 0.032, METAL)
        for end in (-1, 1):
            x = end * 0.725
            m.rod((x, y, 0.18), (-x, y + 0.05 * end, _HEIGHT - 0.10), 0.032, WHITE)
            m.rod((x, y, 0.082), (x, y, 0.18), 0.027, INK)
            m.rod(
                (x, y - 0.04, 0.084), (x, y + 0.04, 0.084), 0.084, INK, n=16, caps=True
            )
            m.rod(
                (x, y - 0.044, 0.084),
                (x, y + 0.044, 0.084),
                0.047,
                METAL,
                n=12,
                caps=True,
            )
        m.rod((0, y - 0.067, 0.47), (0, y + 0.067, 0.47), 0.054, GREEN, n=12, caps=True)
    m.box((0, 0.065, 0.74), (1.66, 0.53, 0.075), TEAL)
    m.box((0, 0.35, 0.692), (0.49, 0.041, 0.161), GREEN)
    m.box((-0.144, 0.374, 0.69), (0.081, 0.014, 0.081), WHITE)
    _cross(m, -0.144, 0.385, 0.69, 0.063, 1)


def _supply(m):
    # Storage, pull handles and the red resuscitation trolley.
    for x, w, y, tint in ((-2.39, 1.16, -1.05, TEAL), (1.87, 0.88, -0.57, _RED)):
        m.box((x, y - 0.27, 0.541), (w, 0.51, 0.80), GREEN)
        for i in range(4):
            z = 0.252 + 0.19 * i
            m.box((x, y, z), (w - 0.04, 0.045, 0.18), tint)
            m.box((x, y + 0.025, z + 0.031), (w * 0.47, 0.036, 0.026), METAL)
            m.box((x + 0.34 * w, y + 0.024, z), (0.107, 0.012, 0.06), IVORY)
        m.box((x, y - 0.25, 0.96), (w + 0.03, 0.625, 0.065), METAL)
        for side in (-1, 1):
            a = x + side * (w * 0.5 - 0.11)
            m.rod((a, y, 0.078), (a, y - 0.081, 0.078), 0.077, INK, n=14, caps=True)
        for i, c in enumerate((WHITE, TEAL, _BLUE, WHITE)):
            a = x - 0.22 + 0.14 * i
            h = 1.14 + 0.023 * (i % 3)
            m.rod((a, y - 0.25, 0.991), (a, y - 0.25, h), 0.054, c, n=12, caps=True)
            m.rod(
                (a, y - 0.25, h),
                (a, y - 0.25, h + 0.043),
                0.041,
                GREEN,
                n=10,
                caps=True,
            )
            m.box((a, y - 0.198, 1.08), (0.073, 0.012, 0.078), IVORY)
            m.box((a, y - 0.189, 1.092), (0.069, 0.007, 0.012), _RED)
    # Folded portable privacy screen.
    m.rod((1.55, -1.23, 2.32), (3.54, -1.23, 2.32), 0.023, METAL)
    for i in range(15):
        x = 1.58 + 0.13 * i
        m.rod((x, -1.23, 2.14), (x, -1.23, 2.32), 0.012, METAL)
        m.box((x, -1.23, 1.19), (0.136, 0.074, 2.00), 0x558C91)
        m.box((x, -1.185, 1.19), (0.086, 0.06, 2.00), 0x87BDBC)
        m.box((x, -1.154, 2.099), (0.09, 0.02, 0.04), _TILE)


@lru_cache(maxsize=1)
def _room():
    m = _Mesh()
    m.box((0, 0, -0.048), (8.0, 5.1, 0.09), 0x63848B)
    for i in range(-6, 7):
        for j in range(-2, 5):
            m.box((0.56 * i, 0.56 * j, -0.007), (0.555, 0.555, 0.014), 0xA6BEBB)
    m.box((0, -1.55, 1.6), (8, 0.10, 3.2), _TILE)
    for s in (-1, 1):
        m.box((s * 3.6, 0.1, 1.6), (0.10, 3.32, 3.2), _TILE)
    for i in range(-6, 7):
        m.box((0.56 * i, -1.497, 1.54), (0.009, 0.009, 3.07), 0x95AEA8)
    m.box((0, -1.478, 0.498), (7.2, 0.044, 0.996), 0x689797)
    for z, tint in ((0.09, GREEN), (0.978, TEAL), (1.049, WHITE), (1.126, GREEN)):
        m.box((0, -1.433, z), (7.19, 0.065, 0.068), tint)
    m.box((0, -1.416, 2.055), (3.0, 0.145, 0.42), GREEN)
    m.box((-1.272, -1.332, 2.055), (0.294, 0.032, 0.294), WHITE)
    _cross(m, -1.272, -1.31, 2.055, 0.226, 1)
    _label(m, "ADELAIDE", (-0.705, -1.333, 2.158), 0.653, 0.08, 0x9EF5CC)
    _label(m, "MEDICAL CENTRE", (0.16, -1.333, 2.008), 2.384, 0.157, WHITE)
    for s in (-1, 1):
        m.box((1.39 * s, -1.43, 2.49), (2.21, 0.121, 0.138), METAL)
        m.box((1.39 * s, -1.354, 2.49), (2.086, 0.034, 0.09), WHITE)
    # Wall rail for gas outlets, flow meters and coiled hoses.
    m.box((0.18, -1.414, 1.395), (2.21, 0.129, 0.188), WHITE)
    for x, c in ((-0.72, _YELLOW), (0.17, TEAL), (0.48, _BLUE), (1.01, _YELLOW)):
        m.box((x, -1.335, 1.391), (0.137, 0.05, 0.134), METAL)
        m.rod((x, -1.315, 1.392), (x, -1.24, 1.392), 0.05, c, n=12, caps=True)
        m.rod((x, -1.24, 1.392), (x, -1.24, 1.624), 0.021, METAL, n=10, caps=True)
        m.rod((x, -1.24, 1.565), (x, -1.24, 1.602), 0.027, c, n=10, caps=True)
        _tube(
            m,
            [
                (x, -1.24, 1.39),
                (x, -1.161, 1.27),
                (x + 0.02, -1.148, 0.941),
                (x + 0.105, -1.18, 0.881),
                (x + 0.14, -1.206, 1.29),
            ],
            0.012,
            c,
        )
    _supply(m)
    _trolley(m)
    return m.finish()


# The phosphor sweep and the pilot lamp below it run on the same beat.
_TRACE = (
    (0, 0),
    (0.13, 0),
    (0.19, 0.016),
    (0.25, 0),
    (0.35, 0),
    (0.39, -0.017),
    (0.45, 0.085),
    (0.50, -0.04),
    (0.56, 0),
    (0.7, 0.003),
    (0.77, 0.02),
    (0.85, 0.004),
    (1, 0),
)


@lru_cache(maxsize=1)
def _monitor():
    m = _Mesh()
    x = -1.19
    for s in (-1, 1):
        for y in (-0.395, -0.096):
            a = x + 0.191 * s
            m.rod((a, y, 0.071), (a, y, 0.173), 0.019, METAL, caps=True)
            m.rod(
                (a, y - 0.03, 0.074), (a, y + 0.03, 0.074), 0.074, INK, n=12, caps=True
            )
            m.rod(
                (a, y + 0.03, 0.074),
                (a, y + 0.036, 0.074),
                0.035,
                METAL,
                n=10,
                caps=True,
            )
    m.box((x, -0.252, 0.594), (0.515, 0.397, 0.882), GREEN)
    for z in (0.299, 0.575, 0.85):
        m.box((x, -0.04, z), (0.49, 0.038, 0.259), TEAL)
        m.box((x, -0.015, z + 0.067), (0.237, 0.032, 0.034), WHITE)
    m.box((x, -0.216, 1.015), (0.72, 0.601, 0.055), METAL)
    m.box((x, -0.29, 1.304), (0.691, 0.484, 0.525), 0xD9D8C9)
    m.box((x, -0.051, 1.378), (0.642, 0.04, 0.318), INK)
    m.box((x, -0.026, 1.378), (0.611, 0.011, 0.286), 0x082D2E)
    for i in range(-6, 7):
        m.box((x + 0.047 * i, -0.019, 1.376), (0.0018, 0.004, 0.265), 0x184F46)
    for i in range(-2, 3):
        m.box((x, -0.019, 1.376 + 0.05 * i), (0.58, 0.004, 0.0018), 0x184F46)
    for start in (-1.47, -1.268):
        points = [(start + 0.202 * u, -0.009, 1.366 + v) for u, v in _TRACE]
        for a, b in pairwise(points):
            m.rod(a, b, 0.004, _GLOW, n=5, caps=True)
    _type(m, "80", -0.977, -0.009, 1.427, 0.066, _GLOW)
    _type(m, "ECG", -1.406, -0.009, 1.475, 0.032, _GLOW)
    for i in range(4):
        m.box(
            (-1.30 + 0.073 * i, -0.036, 1.129),
            (0.056, 0.057, 0.041),
            (GREEN, TEAL, TEAL, _YELLOW)[i],
        )
    m.rod((-1.09, -0.045, 1.181), (-1.09, -0.032, 1.181), 0.015, GREEN, n=10, caps=True)
    m.rod((-1.421, -0.05, 1.182), _KNOB, 0.047, INK, caps=True, n=14)
    for i in range(8):
        m.box((-1.0 + 0.014 * i, -0.047, 1.126), (0.007, 0.011, 0.079), INK)
    return m.finish()


@lru_cache(maxsize=1)
def _beam():
    m = _Mesh()
    m.ball((0, 0, 0), (0.011, 0.009, 0.011), _GLOW, n=8)
    data = m.finish().copy()
    data[:, 6:9] *= 2.5
    data.setflags(write=False)
    return data


@lru_cache(maxsize=26)
def _tag(number):
    m = _Mesh()
    _type(m, f"CAR {number:02}", 0.038, 0.377, 0.696, 0.058)
    return m.finish()


def _insignia(m, doctor):
    # Name tab, pen pocket, enamel service badge and stethoscope.
    m.box((0, 0.148, 0.391), (0.176, 0.009, 0.059), GREEN)
    _label(m, "DOCTOR" if doctor else "NURSE", (0, 0.155, 0.391), 0.146, 0.032, WHITE)
    m.box((-0.079, 0.143, 0.263), (0.1, 0.017, 0.072), _TILE)
    for i, c in enumerate((_RED, _BLUE)):
        x = -0.112 + 0.023 * i
        m.rod((x, 0.146, 0.299), (x, 0.146, 0.335), 0.007, c, caps=True)
    m.box((0.071, 0.148, 0.292), (0.071, 0.012, 0.071), WHITE)
    _cross(m, 0.071, 0.158, 0.292, 0.06, 1)
    if doctor:
        _tube(
            m,
            [
                (-0.141, 0.166, 0.245),
                (-0.135, 0.174, 0.446),
                (-0.106, 0.072, 0.555),
                (-0.081, -0.09, 0.537),
                (0.087, -0.09, 0.537),
                (0.112, 0.079, 0.555),
                (0.147, 0.171, 0.429),
                (0.121, 0.169, 0.237),
            ],
            0.011,
            INK,
        )
        m.rod(
            (0.121, 0.174, 0.237), (0.121, 0.201, 0.237), 0.032, METAL, n=14, caps=True
        )
        for sign in (-1, 1):
            _tube(
                m,
                [
                    (-0.141, 0.166, 0.245),
                    (-0.141 + 0.035 * sign, 0.171, 0.208),
                    (-0.141 + 0.02 * sign, 0.171, 0.163),
                ],
                0.006,
                METAL,
            )


@lru_cache(maxsize=3)
def _kit(i):
    head = _HEADS[i]
    col = (WHITE, _SEA, 0x588CCD)[i]
    clothes = Uniform(
        col, (TEAL, IVORY, IVORY)[i], yoke=col, gloves=_SKY, long_sleeves=i == 0
    )
    shirt, face = _Mesh(), _Mesh()
    shirt.ball((0, 0, 0), (0.196, 0.144, 0.137), clothes.trousers)
    shirt.vertices.extend(
        human._shirt(clothes, head.skin, lambda m: _insignia(m, i == 0))
    )
    human._limb(
        shirt,
        (0, 0, 0.51),
        (0, 0.018, 0.669),
        [(0, 0.071, head.skin), (1, 0.058, head.skin)],
    )
    face.vertices.extend(head_mesh(head))
    if i:
        face.ball((0, -0.094, 0.095), (0.106, 0.057, 0.135), head.hair)
        face.ball((0, -0.152, 0.102), (0.072, 0.072, 0.064), head.hair)
    shoe, shin, thigh, arm, sleeve = (_Mesh() for _ in range(5))
    human._shoe(shoe, (0, 0), 0, 0, clothes.shoes)
    human._shin(shin, (0, crew_rig.SHIN, 0), (0, 0, 0), clothes, head.skin)
    human._thigh(thigh, (0, crew_rig.THIGH, 0), (0, 0, 0), clothes, head.skin)
    human._upper_arm(arm, np.zeros(3), (0, crew_rig.UPPER_ARM, 0), head.skin, clothes)
    human.forearm(
        sleeve, (0, 0, 0), (0, crew_rig.FOREARM - 0.018, 0), head.skin, clothes
    )
    return {
        "head": face.finish(),
        "torso": shirt.finish(),
        "upper_arm": arm.finish(),
        "forearm": sleeve.finish(),
        "shoe": shoe.finish(),
        "shin": shin.finish(),
        "thigh": thigh.finish(),
        "left_hand": crew_rig._glove("jack" if not i else "gun", -1, clothes),
        "right_hand": crew_rig._glove("jack" if not i else "gun", 1, clothes),
    }


@lru_cache(maxsize=1)
def _instruments():
    board, pen, dial = _Mesh(), _Mesh(), _Mesh()
    board.box((0, 0, 0), (0.286, 0.36, 0.023), 0x885B3B)
    # The service emblem and clip rivets face out when the chart is raised.
    board.box((0, 0, -0.013), (0.166, 0.166, 0.008), WHITE)
    _cross(board, 0, 0, -0.019, 0.121, 2)
    for sign in (-1, 1):
        board.rod(
            (0.045 * sign, 0.145, -0.017),
            (0.045 * sign, 0.145, 0),
            0.009,
            METAL,
            caps=True,
        )
    board.box((0, 0, 0.014), (0.262, 0.334, 0.009), IVORY)
    board.box((0, 0.145, 0.024), (0.122, 0.048, 0.016), METAL)
    board.box((0, 0.095, 0.02), (0.234, 0.018, 0.003), TEAL)
    for j in range(9):
        board.box((0, 0.063 - 0.023 * j, 0.02), (0.23, 0.003, 0.003), 0x557694)
    board.box((-0.065, 0.0, 0.02), (0.003, 0.231, 0.003), 0x557694)
    pen.rod((0, 0, 0), (0.011, -0.017, 0.035), 0.006, INK, caps=True)
    pen.rod((0.011, -0.017, 0.035), (0.055, -0.085, 0.175), 0.009, _BLUE, caps=True)
    pen.rod((0.05, -0.08, 0.168), (0.058, -0.09, 0.185), 0.009, METAL, caps=True)
    dial.rod((0, 0, 0), (0, 0.021, 0), 0.041, TEAL, n=14, caps=True)
    dial.box((0, 0.023, 0.023), (0.008, 0.005, 0.03), IVORY)
    return board.finish(), pen.finish(), dial.finish()


def _chart(t):
    # Solve the writing hand from the actual nib and the other hand from the clip.
    lift = ease(t, 5.55, 6.13) - ease(t, 6.59, 7.3)
    board = _at(0, 0.421, 1.223 + 0.082 * lift, pitch=0.73 + 0.16 * lift)
    x = -0.015 + 0.067 * sin(3.76 * t)
    y = 0.017 + 0.01 * sin(31 * t) - 0.036 * ease(t, 4.48, 4.85)
    pen = board @ _at(x, y, 0.021 + 0.066 * lift)
    return board, pen


def _knob(t):
    return 1.1 * (ease(t, 3.23, 3.91) - 0.32 * ease(t, 3.99, 4.23))


def _pose(i, t):
    feet = [_at(0.153 * s, 0.055 * s, yaw=-0.13 * s) for s in (-1, 1)]
    nod = 0.029 * sin(5.9 * t + i)
    wrists = None
    if i == 0:
        # The doctor looks across at the monitor, then turns to the nurse.
        look = ease(t, 2.4, 3.1) - ease(t, 4.45, 5.24)
        call = ease(t, 5.05, 5.69) - ease(t, 6.86, 7.63)
        lean = 0.36 - 0.18 * look - 0.236 * call + 0.026 * sin(2.33 * t)
        yaw = 0.142 + 0.9 * look - 1.19 * call
        pitch = -0.746 + 0.57 * look + 0.637 * call + nod
        hands = (
            (-0.118, 0.537, 1.268 + 0.012 * cos(3.3 * t)),
            (
                0.198 + 0.289 * call,
                0.414,
                1.199 + 0.206 * call + 0.041 * sin(7 * t) * call,
            ),
        )
        wrists = [rotation(x=-0.32), rotation(-0.85 * call, x=-0.37 + 0.699 * call)]
    elif i == 1:
        twist = ease(t, 2.55, 3.17) - ease(t, 4.22, 4.91)
        glance = ease(t, 4.34, 5.11) - ease(t, 6.76, 7.61)
        lean = 0.115 + 0.171 * twist + 0.018 * cos(2 * t)
        yaw = -0.499 - 0.241 * glance + 0.051 * sin(3 * t)
        pitch = -0.303 - 0.372 * twist + 0.209 * glance + nod
        target = _point(np.linalg.inv(_STATIONS[i]), np.asarray(_KNOB) + (0, 0.047, 0))
        rest = np.array((0.11, 0.384, 1.099))
        hand = rest + (target - rest) * twist
        hand[1] += 0.075 * sin(pi * twist)
        hands = ((-0.206, 0.32, 1.015 + 0.024 * sin(2 * t)), hand)
        wrists = [rotation(), rotation(0.98, y=_knob(t), x=-0.15)]
    else:
        answer = ease(t, 5.39, 5.91) - ease(t, 6.68, 7.22)
        lean = 0.131 + 0.025 * sin(1.8 * t) - 0.07 * answer
        yaw = 0.057 + 0.777 * answer + 0.059 * sin(2.15 * t)
        pitch = -0.789 + 0.682 * answer + nod + 0.053 * answer * sin(13 * t)
        board, pen = _chart(t)
        hands = (
            _point(board, (-0.138, -0.036, 0.009)),
            _point(pen, (0.025, -0.039, 0.082)),
        )
    return crew_rig.pose(
        "gun",
        (0, 0, 0.905),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        wrists=[w[:3, :3] for w in wrists] if wrists else None,
        tuck=1.0 if i == 1 else 0.52,
    )


def parts(t, number):
    """Meshes are immutable. All motion follows t, including the ECG scan."""
    yield "bay", _room(), rotation()
    yield "monitor", _monitor(), rotation()
    yield ("tag", number), _tag(number), rotation()
    yield "litter", _stretcher(), _BED
    suit, legs = _driver(number)
    hips = _BED @ _at(*_HIP)
    yield ("driver", number, "jacket"), suit, hips @ rotation(y=-pi / 2)
    yield ("driver", number, "legs"), legs, hips
    board, pen, dial = _instruments()
    chart, writing = _chart(t)
    yield "chart", board, _STATIONS[2] @ chart
    yield "pen", pen, _STATIONS[2] @ writing
    yield "dial", dial, _at(*_KNOB) @ rotation(y=_knob(t))
    phase = t / 0.75 % 2
    height = np.interp(phase % 1, *zip(*_TRACE, strict=True))
    yield "sweep", _beam(), _at(-1.47 + 0.202 * phase, -0.003, 1.366 + height)
    if 0.38 < phase % 1 < 0.57:
        yield "pulse", _beam(), _at(-1.09, -0.021, 1.181)
    for i, station in enumerate(_STATIONS):
        kit = _kit(i)
        for bone, pose in _pose(i, t).items():
            name = (
                bone
                if bone.endswith("hand")
                else bone.removeprefix("left_").removeprefix("right_")
            )
            yield ("staff", i, bone), kit[name], station @ pose
