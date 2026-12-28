"""The Adelaide fire station responding to an engine fire on the race clock."""

from dataclasses import replace
from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin, tau

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from . import rescue_mesh
from .car_mesh import _Mesh
from .crew_motion import _at, _point, ease
from .human_mesh import INK, IVORY, METAL
from .media_control import _type
from .medical_mesh import _text, wheel
from .race_officials import _palm
from .scene3d import rotation

_RED, _RUBY, _GOLD = 0xDB211F, 0x97191E, 0xFFCF24
_NAVY, _STEEL, _RUBBER = 0x25374D, 0x67788A, 0x21242D
_BRASS, _HOSE, _BLUE = 0xCE8D36, 0xECAF4B, 0x135BB8
_WHITE = 0xFFFDF4
_PUMP = (-0.69, 1.30, 1.28)
_SOCKET = (-1.42, 1.31, 0.92)
_JET = _at(-2.99, 2.00, yaw=0.54)
_VALVE = _at(-1.065, 1.775, yaw=pi + 0.55)
_CHIEF = _at(1.74, 2.04, yaw=0.10)
_CAB = _at(2.45, 0.69, 1.02, -pi / 2)

_SHOTS = (
    ((0.27, 0.48, 1.94), (6.1, 12.9, 1.54), 10.50),
    ((-1.72, 1.48, 1.30), (1.90, 5.1, 0.83), 4.73),
    ((1.86, 2.13, 1.33), (0.54, 3.05, 0.34), 2.10),
)


def shot(t):
    """Establish the appliance, follow the pump crew, then take the radio call."""
    return _SHOTS[0 if t < 2 else 1 if t < 4 else 2]


def _ring(m, centre, radius, thickness, colour):
    x, y, z = centre
    points = [
        (x + radius * cos(a), y, z + radius * sin(a)) for a in np.linspace(0, tau, 25)
    ]
    for a, b in pairwise(points):
        m.rod(a, b, thickness, colour, n=8, shine=0.2)


def _gauge(m, x, z, r):
    for y, f, c in ((1.13, 1.0, INK), (1.144, 0.93, METAL), (1.151, 0.83, _WHITE)):
        m.rod((x, 1.075, z), (x, y, z), r * f, c, caps=True, n=24)
    for j in range(17):
        a = pi * (1.25 - 1.5 * j / 16)
        mark = [
            (x + f * r * cos(a), 1.154, z + f * r * sin(a))
            for f in (0.55 if j % 4 == 0 else 0.65, 0.78)
        ]
        m.rod(*mark, 0.004, INK if j < 13 else _RED)
    m.rod((x, 1.156, z), (x, 1.18, z), 0.011, INK, caps=True)


@lru_cache(maxsize=1)
def _bay():
    m = _Mesh()
    m.box((0, 0, -0.065), (30, 28, 0.13), 0x747981, 0.09)
    m.box((0, -3.81, 3.5), (32, 0.22, 7), _NAVY)
    for i in range(-3, 4):
        x = i * 4.6
        m.box((x, -3.64, 2.19), (4.25, 0.14, 4.38), 0x485363)
        for j in range(20):
            m.box((x, -3.56, 0.11 + j * 0.219), (4.23, 0.03, 0.024), _STEEL)
        m.box((x, -3.53, 1.18), (4.21, 0.03, 0.28), _RED)
        x += 2.3
        m.box((x, -3.46, 2.98), (0.34, 0.68, 5.96), METAL)
        for j in range(6):
            m.box(
                (x, -3.10, 0.13 + 0.25 * j),
                (0.34, 0.045, 0.25),
                _GOLD if j % 2 else INK,
            )
    for side in (-1, 1):
        m.box((side * 4.66, 0, 0.004), (0.11, 7.92, 0.008), _GOLD)
        m.box((side * 6.93, 2.77, 0.34), (3.52, 0.43, 0.68), IVORY)
        for i in (-1, 0, 1):
            m.box((side * 6.93 + 1.32 * i, 2.77, 0.34), (0.72, 0.44, 0.685), _RED)
        for j in range(6):
            m.box((side * (5.1 + 0.53 * j), 4.3, 0.004), (0.32, 0.08, 0.008), IVORY)
    m.box((0, 4.0, 0.004), (9.44, 0.085, 0.008), _GOLD)
    m.box((0, -3.06, 4.83), (29, 0.30, 0.89), _RUBY)
    _text(
        m,
        "ADELAIDE   FIRE   RESCUE",
        (-1.9, -2.896, 4.83),
        8.2,
        0.49,
        _WHITE,
        (0, 1, 0),
    )
    for z in (4.39, 5.28):
        m.box((0, -2.87, z), (29, 0.12, 0.046), IVORY)
    # Soft concentric contact shadows under the stationary chassis.
    for i in range(4):
        m.ball(
            (0, 0, 0.004),
            (4.27 - 0.18 * i, 1.54 - 0.09 * i, 0.006 + i * 0.003),
            (0x62676F, 0x535965, 0x424650, 0x343945)[i],
            0.01,
            n=30,
            m=4,
        )
    for base in (_VALVE, _JET, _CHIEF):
        x, y = base[:2, 3]
        m.ball((x, y, 0.001), (0.38, 0.21, 0.008), 0x50545E, 0.01, m=4)
    return m.finish()


@lru_cache(maxsize=1)
def _appliance():
    m = _Mesh()
    # Short cab with open side window and two-tone front valance.
    m.box((0, 0, 0.65), (7.67, 1.64, 0.40), INK)
    m.box((2.65, 0, 1.46), (2.21, 2.22, 0.71), _RED)
    m.box((1.60, 0, 2.25), (0.18, 2.2, 1.04), _RUBY)
    m.box((2.65, 0, 2.787), (2.31, 2.31, 0.17), _WHITE)
    m.box((2.66, 0, 2.674), (2.19, 2.21, 0.064), _RED)
    m.box((3.73, 0, 1.14), (0.10, 2.24, 1.29), _RED)
    m.box((3.82, 0, 0.547), (0.26, 2.38, 0.23), IVORY)
    m.box((3.785, 0, 1.105), (0.055, 1.33, 0.81), INK)
    for j in range(9):
        m.box((3.817, 0, 0.75 + 0.084 * j), (0.02, 1.31, 0.021), METAL)
    _text(m, "FIRE", (3.80, 0, 1.65), 1.0, 0.211, IVORY, (1, 0, 0))
    m.box((2.22, 0.69, 1.916), (0.16, 0.45, 0.65), _NAVY)
    m.box((3.19, 0, 1.80), (0.86, 2.02, 0.18), INK)
    m.box((2.87, 0.70, 1.93), (0.14, 0.37, 0.15), INK)
    m.box((2.53, -1.086, 2.24), (2.01, 0.04, 0.88), 0x314859)
    m.box((2.65, 0, 2.89), (0.45, 1.97, 0.08), INK)
    m.box((2.65, 0, 2.97), (0.36, 1.20, 0.12), _STEEL)
    for s in (-1, 1):
        m.box((3.75, 0.89 * s, 1.066), (0.14, 0.38, 0.25), _WHITE)
        m.box((3.76, 0.89 * s, 1.281), (0.134, 0.39, 0.101), 0xFF9C17)
        m.box((3.66, 1.048 * s, 2.21), (0.125, 0.13, 0.91), _RED)
        m.box((2.03, 1.048 * s, 2.21), (0.11, 0.13, 0.91), _RED)
        m.box((2.65, 1.113 * s, 1.56), (2.20, 0.025, 0.326), IVORY)
        _text(m, "FIRE", (2.75, s * 1.131, 1.565), 1.03, 0.201, _RED, (0, s, 0))
        m.box((2.22, 1.122 * s, 1.319), (0.19, 0.047, 0.038), INK)
        m.rod((3.53, s * 1.07, 2.50), (3.65, s * 1.329, 2.50), 0.023, INK)
        m.box((3.65, s * 1.33, 2.348), (0.091, 0.162, 0.318), INK)
        m.box((3.595, s * 1.33, 2.348), (0.02, 0.14, 0.294), METAL)
        m.rod(
            (2.65, s * 0.813, 2.91),
            (2.65, s * 0.813, 3.133),
            0.17,
            _RED if s > 0 else _BLUE,
            n=16,
            caps=True,
        )
        for z in (0.50, 0.72, 0.94):
            m.box((1.66, s * 0.97, z), (0.63, 0.33, 0.05), METAL)
        m.box((-3.18, 0.93 * s, 0.72), (0.98, 0.40, 0.8), _RED)
        for x in (-2.106, 2.582):
            tire = wheel(True).copy()
            tire[:, :3] *= 1.5
            m.vertices.extend(human.move(tire, (x, 0.982 * s, 0.519)))
            m.box((x, 1.065 * s, 1.107), (1.30, 0.267, 0.127), _RUBY)
            m.box((x - 0.62, s * 0.989, 0.72), (0.083, 0.38, 0.74), INK)
    # Water tank with hose lockers, rolled attack line and extension ladder.
    m.box((-1.135, 0, 1.814), (5.25, 2.163, 1.44), _RED)
    m.box((-0.07, 0, 0.873), (2.69, 2.15, 0.56), _RED)
    m.box((-1.135, 0, 2.512), (5.31, 2.204, 0.094), IVORY)
    for x in (-2.96, -1.72, 0.91):
        m.box((x, 1.088, 1.772), (1.085, 0.064, 1.025), _STEEL)
        for k in range(9):
            m.box((x, 1.12, 1.322 + 0.112 * k), (1.02, 0.031, 0.099), METAL)
        m.box((x, 1.15, 1.35), (0.31, 0.035, 0.048), INK)
    for x in (-3.47, -1.58, 1.20):
        m.box((x, 0.5, 2.606), (0.12, 1.12, 0.15), INK)
    for y in (0.19, 0.78):
        m.box((-0.64, y, 2.744), (6.10, 0.067, 0.107), METAL)
    for j in range(20):
        m.box((-3.52 + j * 0.30, 0.48, 2.744), (0.041, 0.615, 0.049), IVORY)
    # The hose is wound around a spool between cheek plates on the roof.
    m.rod((-2.31, -0.84, 2.902), (-2.31, -0.18, 2.902), 0.237, _HOSE, n=22, caps=True)
    for y in (-0.84, -0.18):
        m.rod(
            (-2.31, y - 0.019, 2.902),
            (-2.31, y + 0.019, 2.902),
            0.322,
            _RUBY,
            n=22,
            caps=True,
        )
        m.box((-2.31, y, 2.739), (0.112, 0.08, 0.355), INK)
    for i in range(8):
        _ring(m, (-2.31, -0.789 + i * 0.080, 2.902), 0.242, 0.039, _HOSE)
    m.rod((-2.31, -0.93, 2.902), (-2.31, -0.084, 2.902), 0.068, METAL, n=10, caps=True)
    # Black enamel pump panel with two large pressure dials and a live call board.
    m.box((-0.416, 1.107, 1.49), (1.458, 0.072, 1.604), INK)
    m.box((-0.416, 1.149, 2.064), (1.32, 0.023, 0.309), 0x162F36)
    for x in (-0.77, -0.08):
        _gauge(m, x, 1.73, 0.152)
    for z, c in ((1.41, _RED), (1.077, _BLUE), (0.843, _GOLD)):
        m.box((-0.046, 1.156, z), (0.383, 0.033, 0.053), c)
        m.rod((-0.05, 1.17, z), (-0.05, 1.268, z), 0.074, METAL, n=16, caps=True)
        m.rod((-0.05, 1.268, z), (-0.05, 1.28, z), 0.054, INK, n=16, caps=True)
    for x in (-0.836, -0.642, -0.448):
        m.rod((x, 1.14, 0.88), (x, 1.263, 0.88), 0.066, _BRASS, n=12, caps=True)
    x, y, z = _PUMP
    m.rod((x, 1.121, z), (x, y, z), 0.068, _STEEL, caps=True)
    m.rod((-1.42, 1.06, 0.92), _SOCKET, 0.08, _BRASS, n=12, caps=True)
    return m.finish()


@lru_cache(maxsize=26)
def _call(number):
    m = _Mesh()
    _type(m, f"CAR {number:02}", -0.416, 1.169, 2.064, 0.195, 0xFFEB5B)
    return m.finish()


@lru_cache(maxsize=1)
def _tools():
    wheel, gauge, nozzle, hose, steering, radio = (_Mesh() for _ in range(6))
    _ring(wheel, (0, 0, 0), 0.186, 0.019, _RED)
    for angle in (0, tau / 3, 2 * tau / 3):
        wheel.rod((0, 0, 0), (0.186 * cos(angle), 0, 0.186 * sin(angle)), 0.016, _RED)
    wheel.rod((0, -0.04, 0), (0, 0.041, 0), 0.045, _BRASS, caps=True)
    gauge.box((0.047, 0, 0), (0.123, 0.007, 0.009), _RED)
    # Hose coupling, steel branch, padded grips and a hinged bale.
    for start, end, r, c in (
        (-0.185, -0.13, 0.058, _BRASS),
        (-0.13, 0.06, 0.043, INK),
        (0.06, 0.255, 0.035, METAL),
        (0.255, 0.397, 0.043, _RUBBER),
        (0.397, 0.451, 0.053, _BRASS),
        (0.451, 0.536, 0.033, METAL),
        (0.536, 0.583, 0.044, _RUBBER),
    ):
        nozzle.rod((0, start, 0), (0, end, 0), r, c, n=12, caps=True)
    for y in (0.094, 0.215):
        nozzle.rod((0, y, 0), (0, y, 0.098), 0.012, INK)
    nozzle.rod((0, 0.094, 0.098), (0, 0.215, 0.098), 0.015, _RED)
    hose.rod((0, 0, 0), (0, 1, 0), 0.039, _HOSE, n=9)
    hose.ball((0, 0, 0), (0.039, 0.015, 0.039), _HOSE, n=8, m=4)
    _ring(steering, (0, 0, 0), 0.184, 0.016, INK)
    steering.box((0, 0, 0), (0.364, 0.055, 0.04), INK)
    steering.rod((0, 0, 0), (0, 0.18, 0), 0.032, _RUBBER)
    radio.box((0, 0.021, 0.026), (0.061, 0.054, 0.183), INK)
    radio.box((0, 0.052, 0.071), (0.044, 0.011, 0.05), _STEEL)
    for k in range(4):
        radio.box((0, 0.061, 0.054 + k * 0.011), (0.037, 0.005, 0.005), INK)
    radio.rod((-0.019, 0.023, 0.111), (-0.019, 0.023, 0.29), 0.006, INK, caps=True)
    radio.rod((0.014, 0.018, 0.116), (0.014, 0.018, 0.133), 0.008, _RUBBER, caps=True)
    radio.box((0.019, 0.048, 0.111), (0.01, 0.008, 0.011), _GOLD)
    return tuple(
        tool.finish() for tool in (wheel, gauge, nozzle, hose, steering, radio)
    )


@lru_cache(maxsize=2)
def _beacon(side):
    m = _Mesh()
    m.ball(
        (0, 0, 0), (0.076, 0.058, 0.083), 0xFF6B4D if side > 0 else 0x61CFFF, n=10, m=5
    )
    data = m.finish().copy()
    data[:, 6:9] *= 2.5
    return data


def _command_coat(m):
    for s in (-1, 1):
        m.box((0, s * 0.146, 0.403), (0.365, 0.018, 0.104), INK)
        _text(m, "COMMAND", (0, s * 0.158, 0.402), 0.306, 0.047, IVORY, (0, s, 0))
        m.box((s * 0.085, 0.148, 0.264), (0.115, 0.023, 0.115), _GOLD)
        m.box((s * 0.085, 0.162, 0.307), (0.119, 0.011, 0.039), IVORY)
        m.rod(
            (s * 0.085, 0.164, 0.298), (s * 0.085, 0.176, 0.298), 0.006, INK, caps=True
        )
        m.box((s * 0.147, 0.114, 0.065), (0.077, 0.068, 0.145), INK)
        m.box((0, s * 0.147, 0.184), (0.293, 0.016, 0.044), IVORY)
    m.box((0, 0.149, 0.27), (0.014, 0.01, 0.139), _NAVY)


@lru_cache(maxsize=4)
def _kit(role):
    chief = role == "command"
    index = {"command": 4, "driver": 2, "pump": 3, "hose": 1}[role]
    skin = rescue_mesh._FACES[index].skin
    style = rescue_mesh._GEAR
    if chief:
        style = replace(
            style, shirt=_GOLD, yoke=_GOLD, trim=_NAVY, trousers=_NAVY, gloves=skin
        )
    torso, arm, sleeve, thigh, shin, shoe = (_Mesh() for _ in range(6))
    torso.vertices.extend(
        human._shirt(style, skin, _command_coat if chief else rescue_mesh._badge)
    )
    torso.ball((0, 0, 0), (0.192, 0.142, 0.127), style.trousers)
    human._limb(
        torso, (0, 0, 0.51), (0, 0.018, 0.66), [(0, 0.07, skin), (1, 0.058, skin)]
    )
    origin = np.zeros(3)
    human._upper_arm(arm, origin, (0, rig.UPPER_ARM, 0), skin, style)
    human.forearm(sleeve, origin, (0, rig.FOREARM - 0.026, 0), skin, style)
    sleeve.rod((0, 0.224, 0), (0, 0.274, 0), 0.051, IVORY, n=10)
    human._thigh(thigh, (0, rig.THIGH, 0), origin, style, skin)
    human._shin(shin, (0, rig.SHIN, 0), origin, style, skin)
    human._shoe(shoe, (0, 0), 0, 0, style.shoes)
    bones = {"torso": torso.finish(), "head": rescue_mesh.head(index)}
    for part, mesh in (
        ("upper_arm", arm),
        ("forearm", sleeve),
        ("thigh", thigh),
        ("shin", shin),
        ("shoe", shoe),
    ):
        bones["left_" + part] = bones["right_" + part] = mesh.finish()
    bones["left_hand"] = rig._glove("gun", -1, style)
    bones["right_hand"] = _palm(0, 1, skin) if chief else rig._glove("gun", 1, style)
    return bones


def _person(role, base, t, lean, yaw, pitch, palms, wrists=(None, None), twist=0):
    seated = role == "driver"
    feet = [
        _at(s * 0.169, 0.494 if seated else -0.071 * s, yaw=-s * 0.118) for s in (-1, 1)
    ]
    hips = (0.012 * sin(2.76 * t), 0, 0.602 if seated else 0.898)
    pose = rig.pose(
        "gun", hips, lean, yaw, pitch, feet, palms, twist=twist, wrists=wrists
    )
    for name, mesh in _kit(role).items():
        yield (role, name), mesh, base @ pose[name]


def _inverse(base, world):
    return base[:3, :3].T @ (world - base[:3, 3])


def _pump(t, valve, needle):
    pressure = ease(t, 0.60, 3.64)
    turn = (
        -0.44
        + 1.00 * ease(t, 0.24, 1.65)
        - 0.80 * ease(t, 1.85, 2.37)
        + 1.34 * ease(t, 2.42, 3.78)
        - 0.52 * ease(t, 4, 4.44)
    )
    hub = _at(*_PUMP) @ rotation(y=turn)
    yield "valve", valve, hub
    for i, x in enumerate((-0.77, -0.08)):
        rise = pressure if not i else ease(t, 2.05, 4.0)
        yield (
            "needle",
            needle,
            _at(x, 1.168, 1.73)
            @ rotation(y=-3.5 + (2.24 + i * 0.62) * rise + 0.06 * sin(t * 22)),
        )
    palms = [_inverse(_VALVE, _point(hub, (s * 0.186, 0, 0))) for s in (1, -1)]
    yield from _person(
        "pump",
        _VALVE,
        t,
        0.20 + 0.036 * sin(4 * t),
        -0.11 + 0.22 * sin(2 * t),
        -0.38 + 0.52 * pressure,
        palms,
    )


def _handline(t, nozzle, hose):
    brace = ease(t, 0.12, 1.6)
    lift = ease(t, 1.96, 3.52) - 0.28 * ease(t, 4.32, 5.42)
    local = _at(
        0.20,
        0.298 + 0.048 * brace,
        0.973 + 0.13 * brace + 0.08 * lift,
        0.972,
        0.42 * lift - 0.16,
    )
    branch = _JET @ local
    yield "nozzle", nozzle, branch
    palms = (_point(local, (0, 0.34, 0)), _point(local, (0, 0, 0)))
    yield from _person(
        "hose",
        _JET,
        t,
        0.14 + 0.069 * lift,
        -0.69 + 0.91 * brace + 0.32 * sin(t * 2),
        -0.17 + 0.21 * lift,
        palms,
    )
    # Keep both ends of the flexible hose connected as the nozzle is raised.
    end = _point(branch, (0, -0.185, 0))
    points = [
        _SOCKET,
        (-1.47, 1.44, 0.88),
        (-1.59, 1.51, 0.701),
        (-1.65, 1.542, 0.285),
        (-1.79, 1.59, 0.102),
        (-2.02, 1.69, 0.043),
        (-2.27, 1.93, 0.043),
        (-2.34, 2.23, 0.062),
    ]
    root = np.array(points[-1])
    for f in np.linspace(0.11, 1, 9):
        points.append(
            (1 - f) ** 2 * root
            + 2 * f * (1 - f) * (end + (0.37, -0.02, -0.41))
            + f * f * end
        )
    for start, finish in pairwise(points):
        yield "hose", hose, rig._bone(start, finish, 1)


def _commander(t, radio):
    call = (
        ease(t, 0.13, 0.78)
        - 0.80 * ease(t, 1.88, 2.48)
        + 0.80 * ease(t, 3.66, 4.38)
        - ease(t, 5.47, 6)
    )
    signal = (
        ease(t, 1.03, 1.57)
        - ease(t, 2.09, 2.66)
        + ease(t, 4.52, 5.02)
        - ease(t, 5.65, 6.18)
    )
    sweep = signal * (0.035 + 0.099 * sin(t * 5.29))
    handset = _at(
        -0.205 + 0.115 * call,
        0.282 + 0.036 * call,
        1.064 + 0.375 * call,
        0.13,
        0.19 * call,
    )
    yield "radio", radio, _CHIEF @ handset
    point = (
        0.295 + 0.384 * signal,
        0.145 + 0.246 * signal,
        1.014 + 0.483 * signal + sweep,
    )
    wrists = (
        handset[:3, :3],
        rotation(-0.89 * signal, x=-0.6 + 0.72 * signal + sweep)[:3, :3],
    )
    yield from _person(
        "command",
        _CHIEF,
        t,
        0.088 + 0.029 * signal,
        0.40 - 0.974 * signal + 0.112 * sin(4 * t),
        -0.11 + 0.086 * sin(t * 6),
        (handset[:3, 3], point),
        wrists,
        -0.21 * signal,
    )


def parts(t, number):
    """Unchanging vertex data with all motion expressed as sampled transforms."""
    yield "bay", _bay(), rotation()
    yield "engine", _appliance(), rotation()
    yield ("call", number), _call(number), rotation()
    for side in (-1, 1):
        spin = 12.7 * t + side * pi / 2
        yield (
            ("beacon", side),
            _beacon(side),
            _at(2.65 + 0.144 * cos(spin), side * 0.813 + 0.144 * sin(spin), 3.038),
        )
    valve, needle, nozzle, hose, steering, radio = _tools()
    yield from _pump(t, valve, needle)
    yield from _handline(t, nozzle, hose)
    yield from _commander(t, radio)
    helm = _at(0, 0.419, 1.021, pitch=-0.46) @ rotation(y=0.23 * sin(t * 3.2))
    yield "steering", steering, _CAB @ helm
    palms = [_point(helm, (s * 0.184, 0, 0)) for s in (-1, 1)]
    yield from _person(
        "driver",
        _CAB,
        t,
        0.116,
        0.63 + 0.46 * sin(t * 2.43),
        -0.083 + 0.095 * sin(4.25 * t),
        palms,
    )
