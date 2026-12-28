"""East End six-wheel recovery unit. Local +X faces the direction of tow."""

from functools import lru_cache
from math import cos, pi, sin, tau

from . import crew_rig
from .car_mesh import _Mesh
from .crew_motion import _at, _point, ease
from .human_mesh import INK, IVORY, METAL
from .medical_mesh import _text, wheel
from .recovery_crew import _meshes
from .scene3d import rotation

_NAVY, _GOLD, _RED = 0x14324D, 0xFFB013, 0xC2211B
_AXLES = (-1.84, -1.02, 1.65)


def _seat(m, x, y, z, front):
    m.box((x, y, z + 0.328), (0.38, 0.39, 0.33), INK)
    m.box((x + 0.061 * front, y, z + 0.457), (0.442, 0.474, 0.084), 0x3D4D5C)
    m.box((x - 0.188 * front, y, z + 0.734), (0.077, 0.448, 0.532), INK)
    m.box((x - 0.19 * front, y, z + 1.064), (0.111, 0.263, 0.15), 0x354A5A)


@lru_cache(maxsize=2)
def _chassis(side):
    m = _Mesh()
    # Three axles, steel box frame and low, sprung recovery hitch.
    m.box((0, 0, 0.438), (5.12, 1.353, 0.361), INK)
    m.box((0, 0, 0.72), (5.09, 1.994, 0.119), _NAVY)
    m.box((-2.4, 0, 0.32), (0.57, 0.214, 0.168), METAL)
    m.rod((-2.654, 0, 0.225), (-2.654, 0, 0.441), 0.055, _GOLD, caps=True)
    for x in _AXLES:
        m.rod((x, -0.88, 0.346), (x, 0.88, 0.346), 0.088, METAL, n=12)
    # Cab with clear window openings. The outer seat faces the circuit.
    m.box((1.636, 0, 0.971), (1.817, 1.988, 0.434), _GOLD)
    m.box((1.596, 0, 1.248), (1.753, 1.996, 0.175), _NAVY)
    m.box((0.783, 0, 1.855), (0.116, 1.951, 1.09), _NAVY)
    m.box((1.582, 0, 2.455), (1.797, 2.05, 0.121), _GOLD)
    m.box((1.582, 0, 2.387), (1.816, 2.048, 0.042), INK)
    m.box((2.535, 0, 1.014), (0.064, 1.248, 0.417), INK)
    for j in range(6):
        m.box((2.571, 0, 0.871 + 0.058 * j), (0.035, 1.206, 0.019), METAL)
    m.box((2.534, 0, 0.517), (0.22, 2.05, 0.23), _NAVY)
    _text(m, "RECOVERY", (2.482, 0, 1.251), 1.122, 0.118, IVORY, (1, 0, 0))
    _seat(m, 1.491, side * 0.48, 0.83, 1)
    _seat(m, 1.491, -side * 0.48, 0.83, 1)
    # Independently staffed rear-facing winch and hydraulic valve block.
    _seat(m, -1.21, side * 0.584, 0.823, -1)
    m.box((-1.927, 0.584 * side, 1.13), (0.102, 0.559, 0.69), _NAVY)
    m.box((-1.758, 0.584 * side, 1.485), (0.425, 0.583, 0.056), _GOLD)
    for i in range(4):
        x = -1.72 + i * 0.041
        m.box(
            (x, 0.584 * side, 1.519), (0.03, 0.068, 0.018), (_RED, IVORY, _RED, INK)[i]
        )
    for s in (-1, 1):
        y = s * 0.947
        m.rod((2.418, y, 1.25), (2.229, y, 2.42), 0.058, _GOLD)
        m.box((0.855, y, 1.85), (0.128, 0.111, 1.166), _GOLD)
        m.box((1.595, s * 0.992, 1.12), (1.36, 0.018, 0.063), IVORY)
        _text(m, "RECOVERY", (1.621, 1.003 * s, 1.253), 1.277, 0.128, IVORY, (0, s, 0))
        m.box((1.086, 1.011 * s, 1.09), (0.183, 0.042, 0.041), INK)
        m.box((1.006, s * 0.885, 0.515), (0.472, 0.281, 0.131), METAL)
        m.box((1.006, s * 0.885, 0.323), (0.472, 0.281, 0.087), _NAVY)
        m.rod((2.28, y, 1.53), (2.214, s * 1.135, 1.708), 0.018, METAL)
        m.box((2.196, s * 1.135, 1.73), (0.084, 0.15, 0.261), INK)
        m.box((2.149, s * 1.135, 1.73), (0.018, 0.134, 0.243), METAL)
        m.box((2.556, 0.801 * s, 0.971), (0.058, 0.296, 0.212), IVORY)
        m.box((2.558, 0.801 * s, 0.789), (0.059, 0.294, 0.084), 0xFF7013)
        m.box((-1.014, y, 0.844), (2.955, 0.097, 0.246), _GOLD)
        _text(
            m,
            "HEAVY RECOVERY",
            (-1.014, 1.001 * s, 0.842),
            2.473,
            0.154,
            _NAVY,
            (0, s, 0),
        )
        m.box((-2.538, 0.76 * s, 0.618), (0.068, 0.358, 0.143), _RED)
        m.box((-2.539, 0.49 * s, 0.618), (0.068, 0.151, 0.143), IVORY)
        m.box((0.083, 0.864 * s, 0.49), (1.054, 0.226, 0.396), _NAVY)
        for i in range(4):
            m.box((0.084, 0.979 * s, 0.372 + i * 0.066), (0.951, 0.025, 0.024), METAL)
        # Paired rams elevate the towing boom about its transverse pivot.
        m.box((0.184, s * 0.28, 1.051), (0.339, 0.111, 0.56), _GOLD)
        m.rod((-0.42, s * 0.22, 0.85), (-0.93, s * 0.089, 1.327), 0.061, _RED)
        m.rod((-0.93, s * 0.089, 1.327), (-1.14, s * 0.068, 1.56), 0.037, METAL)
        m.rod(
            (1.281, 0.624 * s, 2.514), (1.281, 0.624 * s, 2.59), 0.125, INK, caps=True
        )
        m.rod(
            (1.281, 0.624 * s, 2.59),
            (1.281, 0.624 * s, 2.753),
            0.109,
            0xFF670C,
            caps=True,
        )
    m.rod((0.206, 0, 1.197), (-2.225, 0, 1.916), 0.168, _GOLD, n=8, caps=True)
    m.rod((-2.02, 0, 1.857), (-2.646, 0, 2.041), 0.097, _NAVY, n=8, caps=True)
    m.rod((-2.64, -0.122, 2.035), (-2.64, 0.122, 2.035), 0.119, METAL, n=14, caps=True)
    m.rod((-2.744, 0, 2.033), (-2.692, 0, 0.42), 0.018, INK, n=8)
    m.rod((-2.692, 0, 0.43), (-2.658, 0, 0.336), 0.037, _GOLD, n=8)
    for i in range(12):
        x = -2.298 + i * 0.392
        m.box((x, 0, 0.777), (0.206, 1.954, 0.012), 0x53626A)
    return m.finish()


@lru_cache(maxsize=1)
def _hardware():
    helm, lever, glow = _Mesh(), _Mesh(), _Mesh()
    for i in range(24):
        p, q = i * tau / 24, (i + 1) * tau / 24
        helm.rod(
            (0.19 * cos(p), 0, 0.19 * sin(p)),
            (0.19 * cos(q), 0, 0.19 * sin(q)),
            0.017,
            INK,
            n=7,
        )
    helm.rod((-0.19, 0, 0), (0.19, 0, 0), 0.02, INK)
    helm.rod((0, 0, 0), (0, 0.406, 0), 0.034, INK)
    helm.rod((0, -0.032, 0), (0, 0.065, 0), 0.067, _NAVY, caps=True)
    lever.rod((0, 0, 0), (0, 0, 0.251), 0.017, METAL)
    lever.ball((0, 0, 0.248), (0.039, 0.039, 0.047), _RED)
    glow.ball((0.081, 0, 0), (0.052, 0.071, 0.061), 0xFFDE58)
    light = glow.finish().copy()
    light[:, 6:9] *= 3.5
    return helm.finish(), lever.finish(), light, wheel(True)


def _worker(i, seat, hands, t, side):
    kit = _meshes()
    check = ease(t, -4, -1.5) - ease(t, 0.5, 2.5)
    yaw = (0.65 * side * check if not i else -0.45 * side) + 0.1 * sin(2.72 * t)
    pitch = -0.071 - (0.39 if i else 0.08) * check + 0.042 * cos(2.87 * t)
    pose = crew_rig.pose(
        "gun",
        (0, 0, 0.557),
        0.126 + 0.035 * sin(t * 3),
        yaw,
        pitch,
        [_at(s * 0.179, 0.431, 0.014) for s in (-1, 1)],
        hands,
        tuck=0.44,
    )
    for name, model in pose.items():
        if name in ("torso", "head"):
            key = name, 1 + i
        elif name.endswith("_hand"):
            key = name
        else:
            key = name.split("_", 1)[1]
        yield key, kit[key], seat @ model


def parts(t, travel, side):
    """The rear operator works the levers as the drawbar engages."""
    helm, lever, glow, tyre = _hardware()
    yield ("chassis", side), _chassis(side), rotation()
    for s in (-1, 1):
        yield "flash", glow, _at(1.281, 0.624 * s, 2.665, 14 * t + s * 1.4)
        for x in _AXLES:
            yield "wheel", tyre, _at(x, 0.864 * s, 0.346) @ rotation(y=travel / 0.346)
    seat = _at(1.491, side * 0.48, 0.83, -pi / 2)
    steering = _at(0, 0.429, 0.916, pitch=-0.55) @ rotation(y=0.21 * sin(t * 2.1))
    yield "helm", helm, seat @ steering
    yield from _worker(
        0, seat, [_point(steering, (s * 0.19, 0, 0)) for s in (-1, 1)], t, side
    )
    seat = _at(-1.21, side * 0.584, 0.823, pi / 2)
    hands = []
    for s in (-1, 1):
        pull = ease(t, -2.81 + 0.33 * s, -1.47 + 0.31 * s) - ease(
            t, -0.43 + s * 0.12, 0.28 + s * 0.12
        )
        pivot = _at(
            s * 0.179,
            0.473,
            0.684,
            pitch=0.626 * pull - 0.121 + 0.072 * sin(2.8 * t + s),
        )
        yield "lever", lever, seat @ pivot
        hands.append(_point(pivot, (0, 0, 0.248)))
    yield from _worker(1, seat, hands, t, side)
