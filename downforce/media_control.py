"""Adelaide's television gallery. Car numbers and the flag state come from timing.

The picture tubes show miniature racing illustrations in the current team colours.
The mixer, camera tallies and hand signals all sample the same production clock.
"""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

import numpy as np

from . import crew_rig
from . import human_mesh as human
from .car_mesh import _Mesh
from .constructors_1989 import team_for
from .crew_motion import _at, ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL
from .livery_1989 import lettering
from .race_officials import _palm
from .scene3d import rotation
from .tower_mesh import GOLD, GREEN, RED, WHITE, _label
from .wall_desk import _readout

SHOTS = (
    ((0.40, -0.95, 1.51), (0.16, 3.48, 0.87), 5.95),
    ((1.84, -0.36, 1.43), (-1.84, 1.43, 0.35), 2.09),
    ((0.48, -0.99, 1.02), (-0.87, 1.192, 0.91), 1.64),
)

_NAVY, _STEEL, _WOOD, _BLACK = 0x16284A, 0x556775, 0x955630, 0x0A111B
_CYAN, _MINT, _CHERRY = 0x69D7FB, 0x5CF3AA, 0xDD152E
_STATIONS = (-1.10, 0.58)
_SEAT = -0.29
_FADER = 0.17
_SCREEN = -1.797
_HEIGHT = 1.981
_X = (0, -1.42, 1.42)


def _type(m, words, x, y, z, height, tint=WHITE):
    """Reuse the timing terminal's scanlines as forward-facing captions."""
    step = height / 7.0
    start = x - 0.5 * step * (6 * len(words) - 1)
    for word in words.split():
        data = _readout(word, 0, 0, step, tint).copy()
        data[:, 0] = start + (3 * len(word) - 0.5) * step - data[:, 0]
        data[:, 1] = y
        data[:, 2] = z + data[:, 2] * (step / 0.0104)
        data[:, 4] = 1
        m.vertices.extend(data)
        start += step * (6 * len(word) + 6)


def _panel(m, x, y, z, width, height, colour):
    x0, x1 = x - width / 2, x + width / 2
    z0, z1 = z - height / 2, z + height / 2
    m.face(colour, ((x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)), 0.04)


def _tube(m, x, z, w, h):
    """Rack-mounted tube with recessed glass, push switches and vents."""
    m.box((x, -2.135, z), (w, 0.55, h), _STEEL)
    m.box((x, -1.84, z), (w - 0.054, 0.055, h - 0.054), INK)
    m.box((x, -1.807, z + 0.015), (w - 0.13, 0.016, h - 0.188), _BLACK)
    for i in range(9):
        m.box(
            (x - 0.34 * w + i * 0.028, -1.811, z - h / 2 + 0.059),
            (0.013, 0.009, 0.031),
            _BLACK,
        )
    for i, c in enumerate((GREEN, _STEEL, METAL, METAL)):
        m.rod(
            (x + w / 2 - 0.11 - i * 0.06, -1.822, z - h / 2 + 0.062),
            (x + w / 2 - 0.11 - i * 0.06, -1.786, z - h / 2 + 0.062),
            0.018,
            c,
            caps=True,
        )


def _screens(m):
    for i, x in enumerate(_X):
        _tube(m, x, _HEIGHT, 1.40, 1.05)
        _type(m, f"P{i + 1}", x, _SCREEN, _HEIGHT - 0.456, 0.071, _CYAN)
        # Video tape recorder with a cassette door and transport keys.
        for z in (1.289, 0.98):
            m.box((x, -2.042, z), (1.397, 0.42, 0.286), 0x333C49)
            m.box((x - 0.262, -1.831, z + 0.008), (0.603, 0.026, 0.118), INK)
            m.box((x - 0.262, -1.813, z + 0.025), (0.521, 0.012, 0.024), _BLACK)
            m.rod(
                (x + 0.476, -1.844, z),
                (x + 0.476, -1.788, z),
                0.106,
                _BLACK,
                n=24,
                caps=True,
            )
            m.rod(
                (x + 0.473, -1.787, z),
                (x + 0.473, -1.78, z),
                0.075,
                METAL,
                n=22,
                caps=True,
            )
            for j, c in enumerate((IVORY, IVORY, RED, _MINT, GOLD)):
                m.box(
                    (x + 0.125 + j * 0.05, -1.821, z - 0.044), (0.041, 0.04, 0.055), c
                )
    for side in (-1, 1):
        x = 2.64 * side
        _tube(m, x, 2.111, 0.982, 0.784)
        for j, c in enumerate((IVORY, GOLD, _CYAN, GREEN, 0xE154D6, RED, 0x2248D0)):
            _panel(m, x + 0.112 * (j - 3), _SCREEN, 2.17, 0.112, 0.416, c)
            _panel(
                m,
                x + 0.112 * (j - 3),
                _SCREEN,
                1.929,
                0.112,
                0.058,
                IVORY if j % 2 else 0x345BAF,
            )
        _tube(m, x, 1.287, 0.982, 0.82)
        for j in range(-4, 5):
            _panel(m, x + j * 0.092, _SCREEN, 1.31, 0.003, 0.55, 0x355057)
            _panel(m, x, _SCREEN, 1.31 + j * 0.065, 0.78, 0.003, 0x355057)
        points = [
            (
                x - 0.37 + 0.012 * k,
                _SCREEN + 0.008,
                1.31 + 0.18 * sin(k * 0.43) * cos(k * 0.246 + side),
            )
            for k in range(63)
        ]
        for a, b in pairwise(points):
            m.rod(a, b, 0.006, _MINT, n=4)


def _console(m, index, x):
    """Vision switcher and audio desk. Fader slots align with the animated caps."""
    m.box((x, -0.975, 0.732), (1.613, 0.855, 0.102), _STEEL)
    for s in (-1, 1):
        m.box((x + s * 0.818, -0.975, 0.765), (0.038, 0.866, 0.155), _WOOD)
    m.box((x, -1.31, 0.918), (1.594, 0.17, 0.288), INK)
    _type(m, "SOUND" if not index else "VISION", x, -1.221, 0.914, 0.077, IVORY)
    for i in range(8):
        cx = x + (i - 3.5) * 0.057 - 0.1985
        m.box((cx, -0.80, 0.784), (0.012, 0.343, 0.005), INK)
        for j in range(7):
            m.box((cx + 0.018, -0.659 - 0.046 * j, 0.785), (0.016, 0.003, 0.003), METAL)
        if i != 4:
            m.box(
                (cx, -0.822 + 0.10 * sin(i * 5.2), 0.803), (0.045, 0.057, 0.035), IVORY
            )
        for j in range(3):
            y = -1.025 - j * 0.063
            m.rod(
                (cx, y, 0.78), (cx, y, 0.819), 0.019, (RED, IVORY, _CYAN)[j], caps=True
            )
    for j in range(6):
        for i in range(8):
            c = (0xCBD0C7, _CYAN, GOLD, 0xAEBABE, IVORY, GREEN)[j]
            m.box(
                (x + 0.108 + 0.071 * i, -0.673 - 0.081 * j, 0.80),
                (0.058, 0.063, 0.031),
                c,
            )
    for side in (-1, 1):
        for col in range(6):
            for bar in range(4 + ((col * 7 + side) % 4)):
                lamp = (_MINT, GOLD, RED)[int(bar >= 4) + int(bar >= 6)]
                _panel(
                    m,
                    x + side * (0.316 + 0.066 * col),
                    -1.217,
                    0.838 + 0.026 * bar,
                    0.049,
                    0.019,
                    lamp,
                )
    # Low-backed swivel chair.
    m.rod((x, _SEAT, 0.019), (x, _SEAT, 0.449), 0.05, INK)
    m.rod((x, _SEAT, 0.01), (x, _SEAT, 0.046), 0.261, _BLACK, n=12, caps=True)
    m.box((x, _SEAT, 0.462), (0.535, 0.448, 0.099), _NAVY)
    m.box((x, _SEAT + 0.196, 0.684), (0.485, 0.112, 0.413), _NAVY)
    m.box((x, _SEAT + 0.255, 0.67), (0.106, 0.045, 0.42), INK)


@lru_cache(maxsize=1)
def _room():
    m = _Mesh()
    m.box((0, 0, -0.08), (8.54, 5.26, 0.16), 0x394758)
    m.box((0, -2.56, 1.48), (8.54, 0.16, 2.96), _NAVY)
    m.box((0, 0, 2.959), (8.54, 5.26, 0.12), 0x697584)
    for s in (-1, 1):
        m.box((4.17 * s, 0, 1.459), (0.16, 5.18, 2.918), _NAVY)
        for i in range(19):
            m.box((s * 4.074, -2.28 + i * 0.25, 1.45), (0.074, 0.082, 2.67), 0x36445D)
        m.box((1.92 * s, -0.16, 2.887), (2.76, 0.36, 0.069), WHITE)
        for j in range(4):
            m.box(
                (s * (3.202 + 0.209 * j), -2.341, 1.33), (0.112, 0.131, 2.631), _STEEL
            )
    m.box((0, -2.157, 1.319), (6.36, 0.532, 2.651), _BLACK)
    m.box((0, -2.06, 2.658), (6.36, 0.495, 0.269), _NAVY)
    m.box((0, -1.801, 2.80), (6.35, 0.036, 0.026), _CYAN)
    m.box((0, -1.80, 2.661), (1.32, 0.04, 0.234), _CHERRY)
    _type(m, "ON AIR", 0, -1.77, 2.666, 0.15)
    _type(m, "GP1 TV", -1.44, -1.80, 2.662, 0.138, _CYAN)
    _screens(m)
    m.box((-0.26, -1.037, 0.65), (3.47, 1.0, 0.064), _WOOD)
    for x in (-1.933, -0.26, 1.402):
        m.box((x, -1.05, 0.31), (0.061, 0.92, 0.62), _STEEL)
    for index, x in enumerate(_STATIONS):
        _console(m, index, x)
    return m.finish()


@lru_cache(maxsize=8)
def _status(phase):
    m = _Mesh()
    tint = {"RACE": _MINT, "RED FLAG": RED, "FINISH": WHITE}.get(phase, GOLD)
    _type(m, phase, 1.46, -1.80, 2.662, 0.133, tint)
    return m.finish()


@lru_cache(maxsize=27)
def _feed(number):
    m = _Mesh()
    if number is None:
        _type(m, "NO SIGNAL", 0, 0, 0, 0.085, METAL)
        return m.finish()
    _panel(m, 0, 0, 0.245, 1.218, 0.33, 0x79BCDD)
    _panel(m, 0, 0.001, 0.105, 1.218, 0.105, 0x325455)
    for i in range(20):
        x = (i - 9.5) * 0.059
        roof = 0.18 + 0.04 * sin(0.68 * i + number)
        _panel(m, x, 0.003, roof, 0.057, 0.093, 0x3C6441)
        _panel(m, x, 0.004, 0.03, 0.059, 0.05, IVORY if i % 2 else RED)
    _panel(m, 0, 0, -0.128, 1.218, 0.27, 0x72818B)
    _panel(m, 0, 0.004, -0.236, 1.218, 0.019, IVORY)
    _type(m, f"CAR {number:02}", 0, 0.004, -0.321, 0.092)
    return m.finish()


@lru_cache(maxsize=26)
def _car(number):
    """A side elevation in the current constructor's colours on a CRT."""
    team = team_for(number)
    m = _Mesh()
    _panel(m, -0.33, 0, 0.062, 0.064, 0.139, team.base)
    _panel(m, -0.325, 0.003, 0.131, 0.084, 0.019, team.trim)
    _panel(m, 0, 0, -0.034, 0.668, 0.062, team.base)
    _panel(m, 0.346, 0.003, -0.062, 0.086, 0.023, team.trim)
    m.face(
        team.base,
        [
            (-0.264, 0.005, -0.031),
            (-0.102, 0.005, 0.111),
            (-0.033, 0.005, 0.111),
            (-0.026, 0.005, 0.028),
            (0.115, 0.005, 0.028),
            (0.26, 0.005, -0.031),
        ],
    )
    _panel(m, -0.01, 0.009, -0.019, 0.361, 0.022, team.trim)
    m.rod((0.035, 0, 0.046), (0.035, 0.007, 0.046), 0.033, GOLD, n=12, caps=True)
    _panel(m, 0.051, 0.008, 0.05, 0.039, 0.016, _BLACK)
    for x, r in ((-0.233, 0.079), (0.231, 0.070)):
        for depth, scale, colour in (
            (0.013, 1.0, _BLACK),
            (0.016, 0.54, METAL),
            (0.019, 0.41, INK),
        ):
            m.rod(
                (x, depth - 0.001, r - 0.101),
                (x, depth, r - 0.101),
                r * scale,
                colour,
                n=16,
                caps=True,
            )
    return m.finish()


_CREW = (
    Head(0x9A5738, 0x251F1E, cap=0, headset=True, trim=GOLD, microphone=True),
    Head(
        0xEAB084,
        0x84442A,
        63,
        cap=0,
        headset=True,
        trim=_CYAN,
        part=-1,
        microphone=True,
    ),
    Head(
        0xD49264,
        0x534D47,
        70,
        cap=0,
        headset=True,
        trim=RED,
        moustache=True,
        microphone=True,
    ),
)


def _badge(m, index):
    _label(m, "TV", (-0.089, 0.151, 0.4), 0.101, 0.039, _NAVY)
    # Sewn lettering on the yoke, an access pass and a belt radio.
    lettering(
        m,
        ("SOUND", "VISION", "TV")[index],
        _NAVY,
        lambda u, v: (-0.25 * u, -0.146, 0.405 + v * 0.064),
        (0, -1, 0),
    )
    m.box((-0.108, 0.149, 0.26), (0.109, 0.014, 0.138), IVORY)
    m.box((-0.108, 0.159, 0.305), (0.11, 0.006, 0.036), _CHERRY)
    m.box((-0.109, 0.159, 0.251), (0.067, 0.006, 0.045), _STEEL)
    m.box((0.138, 0.158, 0.146), (0.086, 0.047, 0.162), INK)
    m.rod((0.123, 0.169, 0.225), (0.123, 0.169, 0.363), 0.005, INK)


@lru_cache(maxsize=3)
def _kit(index):
    face = _CREW[index]
    uniform = human.Uniform((0x2D819B, 0x2361AD, 0xA7213A)[index], GOLD)
    shirt, upper, lower, shoe, shin, thigh = (_Mesh() for _ in range(6))
    shirt.vertices.extend(human._shirt(uniform, face.skin, lambda m: _badge(m, index)))
    shirt.ball((0, 0, 0), (0.191, 0.142, 0.129), uniform.trousers)
    human._limb(
        shirt,
        (0, 0, 0.51),
        (0, 0.018, 0.669),
        [(0, 0.073, face.skin), (1, 0.058, face.skin)],
    )
    zero = (0, 0, 0)
    human._upper_arm(upper, np.zeros(3), (0, crew_rig.UPPER_ARM, 0), face.skin, uniform)
    human._limb(
        lower,
        zero,
        (0, crew_rig.FOREARM, 0),
        [
            (t, radius, face.skin)
            for t, radius in (
                (0, 0.053),
                (0.24, 0.062),
                (0.57, 0.046),
                (0.85, 0.036),
                (1, 0.028),
            )
        ],
    )
    lower.rod((0, 0.272, 0), (0, 0.3, 0), 0.043, INK, n=10)
    lower.rod((0, 0.286, 0.036), (0, 0.286, 0.046), 0.017, METAL, n=10, caps=True)
    human._shoe(shoe, (0, 0), 0, 0, uniform.shoes)
    human._shin(shin, (0, crew_rig.SHIN, 0), zero, uniform)
    human._thigh(thigh, (0, crew_rig.THIGH, 0), zero, uniform)
    kit = {
        "torso": shirt.finish(),
        "head": head_mesh(face),
        "upper_arm": upper.finish(),
        "forearm": lower.finish(),
        "shoe": shoe.finish(),
        "shin": shin.finish(),
        "thigh": thigh.finish(),
    }
    if index == 2:
        pointing = _palm(0, 1, face.skin).copy()
        pointing[:, (0, 3)] *= -1
        pointing = pointing.reshape((-1, 3, 10))[:, ::-1].reshape((-1, 10))
        pointing.setflags(write=False)
        kit["left_hand"] = pointing
    else:
        kit["left_hand"] = _palm(2, -1, face.skin)
    kit["right_hand"] = _palm(2, 1, face.skin)
    return kit


def _fader(index, now):
    return -0.8 + 0.107 * sin(1.96 * now + index * 3.1)


def _pose(index, now, sources=3):
    """Time a camera cue just before each cut and ride two physical faders."""
    t = now % 4
    cue = ease(t, 2.61, 3.16) - ease(t, 3.55, 4.0)
    gaze = sin(0.89 * now + index * 2.67)
    if index == 2:
        base = _at(2.013, -0.104, 0, 1.712)
        hips = (0, 0, 0.903)
        feet = [_at(0.163 * s, -0.081 * s, 0, -s * 0.12) for s in (-1, 1)]
        lean = 0.123 + 0.072 * cue + 0.018 * gaze
        yaw = 0.23 + 0.54 * gaze + 0.23 * cue
        pitch = -0.105 + 0.055 * sin(now * 3.65) + 0.34 * cue
        head = hips + rotation(x=-lean)[:3, :3] @ (0, 0.038, 0.612)
        palm = head + rotation(yaw, x=pitch)[:3, :3] @ (0.163, -0.019, 0.104)
        hands = ((-0.314 - 0.234 * cue, 0.343 + 0.205 * cue, 1.036 + 0.673 * cue), palm)
        wrists = (
            rotation(0.72 * cue, x=-0.704 + 1.04 * cue),
            rotation(y=1.35, x=0.094),
        )
    else:
        base = _at(_STATIONS[index], _SEAT, 0, pi)
        hips = (0, 0, 0.568)
        feet = [_at(0.158 * s, 0.441, 0, -s * 0.1) for s in (-1, 1)]
        lean = 0.2 + 0.026 * gaze + 0.04 * cue
        yaw = 0.18 * gaze + 0.406 * cue
        pitch = 0.294 - 0.749 * cue + 0.054 * sin(now * 3 + index)
        # Hit a new source on the vision desk as the red tally changes.
        source = int(now // 4) % sources
        source += ((source + 1) % sources - source) * ease(t, 3.0, 3.63)
        key = -0.108 - 0.071 * source
        tap = ease(t, 0, 0.21) - ease(t, 3.76, 4.0)
        hands = (
            (key, 0.835 + _SEAT, 0.837 + 0.049 * tap),
            (_FADER, _SEAT - _fader(index, now) - 0.042, 0.844),
        )
        wrists = (rotation(x=-0.061), rotation(x=-0.068))
    pose = crew_rig.pose(
        "gun", hips, lean, yaw, pitch, feet, hands, wrists=[r[:3, :3] for r in wrists]
    )
    return base, pose


@lru_cache(maxsize=1)
def _indicators():
    lamp, fader, button = _Mesh(), _Mesh(), _Mesh()
    lamp.box((0, 0, 0), (0.318, 0.043, 0.054), RED)
    fader.box((0, 0, 0), (0.048, 0.056, 0.033), GOLD)
    fader.box((0, 0, 0.017), (0.046, 0.008, 0.003), INK)
    button.box((0, 0, 0), (0.056, 0.062, 0.012), RED)
    return lamp.finish(), fader.finish(), button.finish()


def parts(now, numbers, phase):
    """Local cutaway. Mesh keys are independent of frame and screen location."""
    yield ("gallery", "room"), _room(), rotation()
    yield ("gallery", "status", phase), _status(phase), rotation()
    lamp, slider, button = _indicators()
    for i, x in enumerate(_X):
        number = numbers[i] if i < len(numbers) else None
        yield ("gallery", "feed", number), _feed(number), _at(x, _SCREEN, _HEIGHT)
        if number is not None:
            drift = 0.175 * sin(1.57 * now + 2 * i)
            yield (
                ("gallery", "car", number),
                _car(number),
                _at(x + drift, _SCREEN + 0.012, _HEIGHT - 0.093),
            )
    sources = max(1, min(3, len(numbers)))
    source = int(now // 4) % sources
    if numbers:
        yield ("gallery", "tally"), lamp, _at(_X[source], -1.781, 2.466)
        yield (
            ("gallery", "button"),
            button,
            _at(_STATIONS[1] + 0.108 + source * 0.071, -0.835, 0.82),
        )
    for index in range(3):
        if index != 2:
            yield (
                ("gallery", "slider"),
                slider,
                _at(_STATIONS[index] - _FADER, _fader(index, now), 0.803),
            )
        kit = _kit(index)
        base, pose = _pose(index, now, sources)
        for name, local in pose.items():
            key = (
                name
                if name.endswith("hand")
                else name.removeprefix("left_").removeprefix("right_")
            )
            yield ("gallery", index, key), kit[key], base @ local
