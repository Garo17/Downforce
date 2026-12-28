"""Adelaide air ambulance launching from the medical centre's rooftop pad.

Local +Y follows the nose. The pad is at z=0 and the aircraft origin sits
under the rotor mast. Everything, including both rotors, samples race time.
"""

from functools import lru_cache
from itertools import pairwise
from math import cos, sin, tau

import numpy as np

from . import crew_rig as rig
from . import helicopter_mesh as heli
from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .crew_motion import _at, ease
from .helicopter_audio import MAIN_RPM, TAIL_RPM
from .human_heads import Head, head_mesh
from .human_mesh import INK, METAL, Uniform
from .media_control import _type
from .medical_mesh import DARK, GLASS, GREEN, ORANGE, TEAL, WHITE, _cross, _text
from .scene3d import rotation

_GOLD = 0xFFB914
_SUIT = 0xE64515
_VEST = 0xFFE45A
_RED = 0xEC2515
_REST = 1.495
_SEAT = 0.43
_SEAT_Y = 0.89
_HEADS = (
    Head(
        0xB9754E,
        0x2B2218,
        70,
        moustache=True,
        cap=0,
        headset=True,
        microphone=True,
        earcup=INK,
    ),
    Head(
        0xEDB785,
        0x542C1B,
        58,
        part=-1,
        cap=0,
        headset=True,
        microphone=True,
        earcup=TEAL,
    ),
)


@lru_cache(maxsize=1)
def _pad():
    m = _Mesh()
    m.box((0, 0, -0.34), (66, 66, 0.56), 0x687174)
    for i in range(-32, 33, 4):
        m.box((i, 0, -0.06), (0.028, 66, 0.005), DARK)
        m.box((0, i, -0.06), (66, 0.028, 0.005), DARK)
    for r, z, colour in (
        (9.25, -0.041, DARK),
        (9.10, -0.035, WHITE),
        (8.93, -0.03, 0x3A5259),
        (7.44, -0.026, _GOLD),
        (7.25, -0.022, 0x227468),
        (4.12, -0.018, WHITE),
        (3.91, -0.014, 0x227468),
    ):
        m.face(colour, [(r * c, r * s, z) for c, s in _circle(72)], 0.08)
    for x in (-1.46, 1.46):
        m.box((x, 0, -0.008), (0.56, 4.35, 0.013), WHITE, 0.08)
    m.box((0, 0, -0.008), (2.4, 0.59, 0.013), WHITE, 0.08)
    marks = _Mesh()
    _text(marks, "ADELAIDE", (0, -5.52, -0.01), 5.2, 0.8, WHITE, (0, 0, 1))
    _text(marks, "MEDICAL", (0, 5.41, -0.01), 4.81, 0.82, WHITE, (0, 0, 1))
    m.vertices.extend(human.move(marks.finish(), (0, 0, 0), rotation(-2.59)[:3, :3]))
    for i, (c, s) in enumerate(_circle(32)):
        # Recessed edge lights and yellow sight marks.
        x, y = c * 8.31, s * 8.31
        m.rod((x, y, -0.04), (x, y, 0.067), 0.134, INK, caps=True, n=8)
        m.ball(
            (x, y, 0.063), (0.091, 0.091, 0.084), 0x88FFE6 if i % 4 else _GOLD, n=8, m=4
        )
        m.face(
            _GOLD,
            [
                (c * r - s * d, s * r + c * d, -0.013)
                for r, d in (
                    (7.51, -0.081),
                    (7.97, -0.081),
                    (7.97, 0.081),
                    (7.51, 0.081),
                )
            ],
        )
    # Low rail and slatted plant enclosures behind the flight line.
    for x in range(-14, 15, 2):
        m.rod((x, -11, -0.05), (x, -11, 1.05), 0.042, METAL)
    for z in (0.46, 1.05):
        m.rod((-14, -11, z), (14, -11, z), 0.042, _GOLD)
    for x in (-11, -7.8, 7.8, 11):
        m.box((x, -13, 0.80), (3, 2, 1.68), METAL)
        for i in range(9):
            m.box((x, -11.99, 0.19 + i * 0.15), (2.58, 0.08, 0.097), 0x46515A)
    return m.finish()


def _cabin(m):
    # The wraparound screen is clear at the front. Keep the instrument
    # coaming low enough to see the crew's hands as well as their faces.
    rings = []
    for z, w, aft, nose, colour in (
        (-0.765, 0.62, -1.08, 1.63, GREEN),
        (-0.65, 0.88, -1.41, 2.03, GREEN),
        (-0.57, 0.98, -1.58, 2.29, ORANGE),
        (-0.27, 1.044, -1.71, 2.46, WHITE),
        (-0.19, 1.053, -1.82, 2.48, TEAL),
        (-0.12, 1.053, -1.84, 2.48, _GOLD),
        (-0.082, 1.053, -1.85, 2.47, INK),
        (0.46, 1.023, -1.94, 2.03, GLASS),
        (0.58, 1.009, -1.91, 1.89, INK),
        (0.696, 0.952, -1.82, 1.69, WHITE),
        (0.8, 0.721, -1.57, 1.42, ORANGE),
    ):
        profile = (
            (0, aft),
            (0.66, aft * 0.93),
            (0.94, aft * 0.62),
            (1, -0.64),
            (1, 0.26),
            (1, 1.29),
            (0.86, 0.82 * nose),
            (0.514, 0.963 * nose),
            (0, nose),
        )
        ring = [
            (s * w * x, y, z)
            for s in (1, -1)
            for x, y in (profile if s > 0 else profile[-2:0:-1])
        ]
        if rings:
            prev = rings[-1]
            for i in range(16):
                j = (i + 1) % 16
                panel = min(i, 15 - i)
                if panel >= 4 and colour == GLASS:
                    continue
                paint = WHITE if panel < 4 and z < 0.58 and z > -0.19 else colour
                if panel == 2 and colour == GLASS:
                    paint = GLASS
                m.face(paint, (prev[i], prev[j], ring[j], ring[i]))
        rings.append(ring)
    m.face(GREEN, rings[0][::-1])
    m.face(WHITE, rings[-1])
    m.face(DARK, rings[8][::-1])
    for i in (-6, -4, 4, 6, 8):
        for a, b in pairwise(rings[5:9]):
            m.rod(a[i], b[i], 0.022 if i == 8 else 0.038, WHITE if abs(i) == 4 else INK)
    m.box((0, 0.159, 0.02), (1.96, 0.067, 1.21), DARK)
    m.box((0, 0.45, 0.336), (1.81, 0.66, 0.33), DARK)
    m.box((0, 1.926, -0.219), (1.50, 0.287, 0.304), INK)
    m.box((0, 2.473, -0.202), (0.82, 0.044, 0.147), 0x101F23)
    for s in (-1, 1):
        x = s * _SEAT
        m.box((x, 0.58, -0.064), (0.58, 0.122, 0.861), INK)
        m.box((x, 0.61, 0.297), (0.277, 0.138, 0.209), 0x39414C)
        m.box((x, 0.963, -0.605), (0.53, 0.61, 0.127), DARK)
        m.rod((x, 2.401, -0.424), (x, 2.468, -0.41), 0.081, INK, caps=True, n=12)
        m.rod((x, 2.464, -0.41), (x, 2.478, -0.409), 0.062, 0xFFF7C4, caps=True, n=12)
        m.box((1.047 * s, -0.171, 0.011), (0.045, 0.88, 1.07), WHITE)
        _cross(m, 1.075 * s, -0.168, 0.123, 0.54, 0)
        m.box((s * 1.071, 0.11, -0.241), (0.042, 0.182, 0.031), INK)
        _text(m, "RESCUE", (1.048 * s, 0.88, -0.405), 1.01, 0.186, GREEN, (s, 0, 0))
    # The pilot's cyclic and collective, and the flight medic's map case.
    m.rod((-0.37, 1.4, -0.61), (-0.37, 1.35, 0.027), 0.021, INK)
    m.rod((-0.704, 0.834, -0.56), (-0.704, 1.268, -0.165), 0.026, INK)
    m.box((0.429, 1.232, -0.249), (0.377, 0.3, 0.029), GREEN)
    m.box((0.429, 1.232, -0.232), (0.326, 0.27, 0.009), WHITE)


def _tail(m):
    prev = None
    for y, z, r, colour in (
        (-1.32, 0.17, 0.52, WHITE),
        (-2.13, 0.26, 0.373, WHITE),
        (-2.51, 0.299, 0.342, ORANGE),
        (-2.82, 0.328, 0.319, _GOLD),
        (-6.84, 0.63, 0.141, TEAL),
    ):
        ring = [(r * c, y, z + r * s) for c, s in _circle(12)]
        if prev:
            for i in range(12):
                m.face(colour, (prev[i - 1], prev[i], ring[i], ring[i - 1]))
        prev = ring
    m.rod((-0.13, -6.82, 0.63), heli.TAIL_HUB, 0.093, METAL, n=12, caps=True)
    m.rod((0, -6.3, 0.53), (0, -7.43, -0.62), 0.02, INK)
    m.rod((0, -6.84, -0.24), (0, -7.43, -0.62), 0.02, INK)
    for s in (-1, 1):
        m.box((0.702 * s, -5.21, 0.55), (1.45, 0.53, 0.076), WHITE)
        m.box((1.42 * s, -5.21, 0.55), (0.072, 0.56, 0.289), ORANGE)
        m.ball(
            (1.452 * s, -5.02, 0.634),
            (0.042, 0.071, 0.049),
            _RED if s > 0 else 0x42FFC2,
        )
        _cross(m, s * 0.077, -6.759, 1.175, 0.539, 0)
    rows = [
        (-0.36, -6.98, -6.46, TEAL),
        (0.672, -7.05, -6.03, TEAL),
        (1.57, -7.26, -6.48, WHITE),
        (1.854, -7.35, -6.65, ORANGE),
    ]
    for (a, y0, y1, _), (b, y2, y3, colour) in pairwise(rows):
        for sign in (-1, 1):
            x = sign * 0.071
            m.face(colour, [(x, y0, a), (x, y1, a), (x, y3, b), (x, y2, b)][::sign])
        m.face(
            WHITE, [(-0.071, y0, a), (0.071, y0, a), (0.071, y2, b), (-0.071, y2, b)]
        )
        m.face(
            WHITE, [(0.071, y1, a), (-0.071, y1, a), (-0.071, y3, b), (0.071, y3, b)]
        )
    m.box((0, -7, 1.854), (0.142, 0.7, 0.023), WHITE)
    m.ball((0, -7.17, 1.909), (0.076, 0.076, 0.059), _RED)


@lru_cache(maxsize=1)
def _airframe():
    m = _Mesh()
    _cabin(m)
    _tail(m)
    heli._skids(m)
    heli._turbine(m)
    return m.finish()


@lru_cache(maxsize=2)
def _kit(i):
    head = _HEADS[i]
    colour = TEAL if i else _SUIT
    dress = Uniform(colour, WHITE, trousers=colour, gloves=DARK, long_sleeves=True)
    torso, upper, lower, helmet = _Mesh(), _Mesh(), _Mesh(), _Mesh()
    torso.vertices.extend(human._shirt(dress, head.skin, None))
    human._limb(
        torso,
        (0, 0, 0.5),
        (0, 0.018, 0.67),
        [(0, 0.069, head.skin), (1, 0.056, head.skin)],
    )
    for s in (-1, 1):
        # Over-shoulder harness with adjuster and release tab.
        torso.rod((0.154 * s, 0.13, 0.531), (0.068 * s, 0.17, 0.153), 0.029, INK)
        torso.box((s * 0.122, 0.165, 0.38), (0.066, 0.031, 0.056), METAL)
        torso.box((s * 0.122, 0.183, 0.38), (0.056, 0.011, 0.029), DARK)
    _text(
        torso,
        "MEDIC" if i else "PILOT",
        (0, 0.159, 0.336),
        0.161,
        0.039,
        WHITE,
        (0, 1, 0),
    )
    human._upper_arm(upper, np.zeros(3), (0, rig.UPPER_ARM, 0), head.skin, dress)
    human.forearm(lower, (0, 0, 0), (0, rig.FOREARM - 0.023, 0), head.skin, dress)
    helmet.ball((0, -0.034, 0.189), (0.13, 0.14, 0.112), WHITE, n=16)
    helmet.ball((0, 0.056, 0.212), (0.119, 0.091, 0.076), INK, n=16)
    helmet.box((0, 0.147, 0.208), (0.114, 0.012, 0.029), _VEST if i else ORANGE)
    for s in (-1, 1):
        helmet.rod((s * 0.125, 0, 0.104), (s * 0.125, 0.012, 0.199), 0.018, WHITE)
    kit = {
        "torso": torso.finish(),
        "head": np.vstack((head_mesh(head), helmet.finish())),
    }
    up, low = upper.finish(), lower.finish()
    for s, side in ((-1, "left_"), (1, "right_")):
        kit[side + "upper_arm"] = up
        kit[side + "forearm"] = low
        kit[side + "hand"] = rig._glove("gun" if not i else "carrier", s, dress)
    return kit


def _pose(i, t):
    hip = np.array(((-1 if not i else 1) * _SEAT, _SEAT_Y, -0.46))
    check = ease(t, 0.44, 1.14) - ease(t, 1.77, 2.43)
    radio = ease(t, 1.96, 2.51) - ease(t, 3.24, 3.85)
    nod = ease(t, 2.56, 2.79) - ease(t, 2.79, 3.03)
    lean = 0.135 + 0.03 * sin(3.25 * t + i) + 0.055 * radio * i
    yaw = (2 * i - 1) * (0.61 * check - 0.26 * ease(t, 3.06, 3.81)) + 0.047 * sin(
        3 * t + i
    )
    pitch = -0.21 * (1 - ease(t, 0, 0.82)) - 0.24 * nod * i + 0.037 * cos(4.28 * t + i)
    wrists = [rotation(), rotation()]
    if i:
        chin = hip + rotation(x=-lean)[:3, :3] @ (0, 0.038, 0.612)
        ear = chin + rotation(yaw, x=pitch)[:3, :3] @ (0.168, -0.005, 0.11)
        palm = np.array((0.656, 1.261, -0.181))
        palm += (ear - palm) * radio
        palm[0] += 0.16 * sin(radio * 3.14159)
        hands = [(0.281, 1.283, -0.186), palm]
        wrists[1] = rotation(y=1.37 * radio)
    else:
        hands = [(-0.704, 1.268, -0.165), (-0.37, 1.35, -0.015)]
    feet = [_at(hip[0] + s * 0.123, 1.39, -0.94) for s in (-1, 1)]
    return rig.pose(
        "gun",
        hip,
        lean,
        yaw,
        pitch,
        feet,
        hands,
        tuck=0.85,
        wrists=[r[:3, :3] for r in wrists],
    )


@lru_cache(maxsize=1)
def _beacon():
    m = _Mesh()
    m.ball((0, -7.17, 1.909), (0.088, 0.088, 0.069), _RED)
    m.ball((0, 0.837, 0.866), (0.069, 0.069, 0.079), _RED)
    data = m.finish().copy()
    data[:, 6:9] *= 3.3
    return data


@lru_cache(maxsize=26)
def _dispatch(number):
    m = _Mesh()
    _type(m, f"CAR {number:02}", 0, 2.504, -0.194, 0.095, _VEST)
    return m.finish()


def _flight(t):
    age = max(0, t - 4.15)
    # Lift vertically before pitching forward and banking out of the hover.
    forward = max(0, age - 1.49)
    bank = ease(forward, 0, 2.39)
    frame = rotation(-0.26 * bank, 0.122 * bank, -0.116 * bank)
    frame[:3, 3] = (0.148 * forward**2, 0.88 * forward**2, _REST + 0.298 * age**2)
    return frame


def parts(t, number):
    """Yield cached local meshes and independent transforms for each joint."""
    yield "pad", _pad(), rotation()
    frame = _flight(t)
    yield "airframe", _airframe(), frame
    yield ("dispatch", number), _dispatch(number), frame
    main = rotation(t * tau * MAIN_RPM / 60)
    tail = rotation(x=t * tau * TAIL_RPM / 60)
    main[:3, 3], tail[:3, 3] = heli.MAIN_HUB, heli.TAIL_HUB
    yield "main", heli.main_rotor(), frame @ main
    yield "tail", heli.tail_rotor(), frame @ tail
    if (t % 1.14) < 0.15 or 0.25 < t % 1.14 < 0.36:
        yield "beacon", _beacon(), frame
    for i in range(2):
        pose = _pose(i, t)
        for joint, data in _kit(i).items():
            yield (i, joint), data, frame @ pose[joint]


def shot(t):
    if t < 2.25:
        return (0, 1.43, 1.505), (0.144, 3.89, 0.27), 2.63
    if t < 3.85:
        return (0.463, 1.02, 1.673), (0.203, 2.47, 0.14), 1.101
    x, y, z = _flight(t)[:3, 3]
    return (x, y - 1.66, z + 0.289), (16.8, 10.3, 12.3), 15.8
