"""Period circuit medical fleet. Metres in chassis space, nose along +X."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin, tau

import numpy as np

from .car_mesh import _Mesh
from .goldstone import _LETTERS
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL, Side, Stance, Uniform, move, person
from .scene3d import rotation

WHITE, DARK, GLASS = 0xFCFAF0, 0x222835, 0x2B4856
GREEN, TEAL, ORANGE = 0x09545B, 0x0B7874, 0xFF601B
RED, BLUE, LAMP = 0xCA2725, 0x124CAB, 0xFFF8C4
REAR = -2.59
FRONT = 0.73
RADIUS = (0.306, 0.346)
TRACK = (0.78, 0.87)
AXLES = ((-1.39, 1.36), (-1.61, 1.66))
BAR = ((0.05, 0, 1.56), (1.08, 0, 2.08))


def _text(m, word, centre, width, height, colour, normal):
    """Signwriter's square enamel capitals on the sides, tail or bonnet."""
    x, y, z = centre
    nx, ny, nz = normal
    cells = len(word) * 6 - 1

    def point(i, j):
        u = (i / cells - 0.5) * width
        v = (0.5 - j / 7) * height
        return x + ny * u + nz * v, y + (nz - nx) * u, z + (1 - nz) * v

    for i, letter in enumerate(word):
        for j, row in enumerate(_LETTERS.get(letter, ())):
            start = None
            for k in range(6):
                if k < 5 and row & (16 >> k):
                    if start is None:
                        start = 6 * i + k
                elif start is not None:
                    end = 6 * i + k
                    pts = (
                        point(start, j),
                        point(end, j),
                        point(end, j + 1),
                        point(start, j + 1),
                    )
                    m.face(colour, pts, 0.13, [normal] * 4)
                    start = None


def _cross(m, x, y, z, size, axis):
    for w, h in ((1.0, 0.33), (0.33, 1.0)):
        extent = [size * w, size * h]
        extent.insert(axis, 0.008)
        m.box((x, y, z), extent, TEAL)


def _roof(m, x0, x1, width, z):
    """Rolled rain channels and a lightly crowned sheet metal roof."""
    rings = []
    for height, inset in ((-0.052, 0), (0.018, 0), (0.054, 0.052), (0.077, 0.24)):
        a, b, w = x0 + inset, x1 - inset, width - inset
        ring = [(x, y, z + height) for x, y in ((a, -w), (b, -w), (b, w), (a, w))]
        if rings:
            for i in range(4):
                m.face(WHITE, (rings[i - 1], rings[i], ring[i], ring[i - 1]))
        else:
            m.face(DARK, ring[::-1])
        rings = ring
    m.face(WHITE, rings)


@lru_cache(maxsize=2)
def wheel(van):
    m = _Mesh()
    r = RADIUS[van]
    m.rod((0, -0.097, 0), (0, 0.097, 0), r, 0x1F2126, n=28, caps=True, shine=0.13)
    for side in (-1, 1):

        def axis(depth, side=side):
            return 0, side * depth, 0

        m.rod(axis(0.096), axis(0.102), 0.91 * r, DARK, n=28, caps=True, shine=0.1)
        m.rod(axis(0.101), axis(0.112), 0.63 * r, METAL, n=24, caps=True)
        m.rod(axis(0.111), axis(0.116), 0.55 * r, INK, n=24, caps=True)
        m.rod(axis(0.114), axis(0.132), 0.32 * r, METAL, n=14, caps=True)
        m.rod(axis(0.131), axis(0.14), 0.17 * r, GREEN, n=10, caps=True)
        for j in range(12):
            a = tau * j / 12
            m.rod(
                (0.30 * r * cos(a), side * 0.122, 0.30 * r * sin(a)),
                (0.60 * r * cos(a), side * 0.112, 0.60 * r * sin(a)),
                0.012,
                METAL,
            )
    return m.finish()


def _chassis(m, van):
    """Folded sills interrupted by the four wheel arches."""
    rear, front = AXLES[van]
    width = 1.00 if van else 0.91
    tail, nose = (-2.57, 2.51) if van else (-2.29, 2.29)
    r = RADIUS[van]
    arch = r + 0.058
    top = 2 * r + 0.085
    m.box((0, 0, 0.38), (nose - tail - 0.1, 2 * width - 0.57, 0.32), INK)
    for side in (-1, 1):
        for a, b in ((tail, rear - arch), (rear + arch, front - arch), (front + arch, nose)):
            m.box(
                ((a + b) / 2, side * (width - 0.16), (top + 0.21) / 2),
                (b - a, 0.32, top - 0.21),
                WHITE,
            )
            m.box(((a + b) / 2, side * width, 0.245), (b - a, 0.012, 0.064), DARK)
        for ax in (rear, front):
            points = []
            for j in range(15):
                t = pi * j / 14
                x = ax + arch * cos(t)
                z = r + arch * sin(t)
                points.append((x, side * width, z))
            for a, b in pairwise(points):
                m.face(WHITE, (a, b, (*b[:2], top), (*a[:2], top)), normals=[(0, side, 0)] * 4)
                m.rod(a, b, 0.019, DARK, shine=0.12)
            m.box((ax - arch, side * (width - 0.12), 0.20), (0.03, 0.235, 0.22), DARK)
    m.box((nose - 0.06, 0, 0.38), (0.28, 2 * width + 0.06, 0.155), DARK)
    m.box((nose + 0.082, 0, 0.398), (0.018, 2 * width - 0.03, 0.025), METAL)
    m.box((nose - 0.11, 0, 0.58), (0.24, 2 * width, 0.29), WHITE)
    m.box((nose + 0.021, 0, 0.596), (0.038, 0.87, 0.217), INK)
    for i in range(4):
        m.box((nose + 0.044, 0, 0.52 + 0.049 * i), (0.017, 0.84, 0.012), METAL)
    m.box((nose + 0.052, 0, 0.6), (0.027, 0.15, 0.10), GREEN)
    for side in (-1, 1):
        m.box((nose + 0.028, side * 0.662, 0.595), (0.038, 0.42, 0.192), DARK)
        for y in (0.573, 0.747):
            m.box((nose + 0.056, side * y, 0.595), (0.024, 0.157, 0.158), LAMP, 0.95)
        m.box((nose + 0.057, side * 0.855, 0.595), (0.025, 0.055, 0.168), ORANGE, 0.8)
    for sign, end in ((1, nose + 0.098), (-1, tail - 0.112)):
        m.box((end, 0, 0.369), (0.034, 0.42, 0.123), IVORY)
        _text(
            m,
            "SA  1" if not van else "SA  5",
            (end + sign * 0.02, 0, 0.37),
            0.34,
            0.084,
            INK,
            (sign, 0, 0),
        )


def _cockpit(m, van):
    x, y = (1.1, 0.427) if van else (0, 0.40)
    z = 0.47 if van else 0.14
    m.box((x + 0.69, 0, z + 0.72), (0.29, 1.66, 0.17), DARK)
    for side in (-1, 1):
        seat = z - (0.05 if van else 0.205)
        m.box((x, side * y, seat + 0.37), (0.45, 0.52, 0.13), DARK)
        m.box((x - 0.19, side * y, seat + 0.65), (0.14, 0.54, 0.55), DARK)
        m.box((x - 0.21, side * y, seat + 1.04), (0.105, 0.305, 0.17), DARK)
        m.box((x + 0.549, side * (1.04 if van else 0.944), z + 0.883), (0.12, 0.20, 0.096), INK)
        m.box(
            (x + 0.482, side * (1.04 if van else 0.944), z + 0.888),
            (0.011, 0.171, 0.075),
            METAL,
        )
        m.rod(
            (x + 0.52, side * 0.80, z + 0.791), (x + 0.548, side * 0.95, z + 0.89), 0.024, DARK
        )
    m.box((x + 0.28, 0, z + 0.425), (0.58, 0.24, 0.1), DARK)
    m.rod((x + 0.41, 0, z + 0.46), (x + 0.37, 0, z + 0.63), 0.017, METAL)
    m.ball((x + 0.37, 0, z + 0.63), (0.03, 0.03, 0.036), INK)


@lru_cache(maxsize=5)
def occupant(van, side, doctor=False):
    """The doctor has the same clothes and features on foot and in the car."""
    x, y = (1.1, 0.427) if van else (0, 0.40)
    z = 0.42 if van else 0.205
    drop = 0 if van else 0.173
    m = _Mesh()
    if doctor:
        head = Head(0xD89A70, 0x5A4537, 69, cap=1, cap_colour=IVORY, peak=GREEN, moustache=True)
        suit = Uniform(
            IVORY, GREEN, yoke=IVORY, trousers=0x1D3C4A, gloves=0x89D9EA, long_sleeves=True
        )
        m.box((0, 0.32, 0.642 - drop), (0.344, 0.216, 0.076), TEAL)
        m.box((0, 0.32, 0.688 - drop), (0.32, 0.19, 0.016), WHITE)
    else:
        head = Head(
            0xB27551 if van else 0xE2A071,
            0x302422,
            cap_colour=TEAL,
            headset=True,
            microphone=True,
            sunglasses=not van,
        )
        suit = Uniform(TEAL, IVORY, trousers=INK, long_sleeves=True)
        m.rod((0, 0.61, 0.62 - drop), (0, 0.405, 0.805 - drop), 0.038, DARK)
        ring = [
            (0.175 * cos(a), 0.405 + 0.083 * sin(a), 0.805 - drop + 0.154 * sin(a))
            for a in np.linspace(0, tau, 21)
        ]
        for a, b in pairwise(ring):
            m.rod(a, b, 0.018, INK, shine=0.2)
        m.box((0, 0.405, 0.805 - drop), (0.334, 0.045, 0.055), DARK)

    def arm(s):
        hand = (s * 0.14, 0.318, 0.701 - drop) if doctor else (s * 0.164, 0.424, 0.857 - drop)
        return Side(
            (s * 0.15, 0.37, 0.54 - drop),
            ((s * 0.142, 0.57), -0.09 * s, 0),
            (s * 0.266, 0.106, 0.746 - drop),
            hand,
        )

    pose = Stance(
        0.535 if van else 0.265,
        -0.04,
        0.19 * side if doctor else 0,
        -0.13 if doctor else 0,
        arm(-1),
        arm(1),
    )
    return move(
        np.vstack((*person(pose, head, suit), m.finish())),
        (x, side * y, z),
        rotation(-pi / 2)[:3, :3],
    )


def _lights(m, van):
    x, _, z = BAR[van]
    m.box((x, 0, z + 0.047), (0.31, 1.39, 0.065), INK)
    m.box((x, 0, z + 0.137), (0.256, 0.66, 0.132), WHITE)
    m.box((x + 0.136, 0, z + 0.139), (0.036, 0.28, 0.12), INK)
    for y in (-0.08, -0.04, 0, 0.04, 0.08):
        m.box((x + 0.16, y, z + 0.139), (0.014, 0.014, 0.087), METAL)
    for s in (-1, 1):
        m.box((x, s * 0.49, z), (0.195, 0.08, 0.072), DARK)
        m.box((x, s * 0.495, z + 0.146), (0.286, 0.327, 0.142), RED if s < 0 else BLUE, 0.92)
        for dy in (-0.142, 0.142):
            m.box((x, s * 0.495 + dy, z + 0.147), (0.291, 0.013, 0.142), INK)
    m.rod((x - 0.37, 0.42, z - 0.04), (x - 0.54, 0.42, z + 0.55), 0.009, INK)


@lru_cache(maxsize=2)
def flash(side):
    """A spinning, bright reflector set against the darker coloured lens."""
    m = _Mesh()
    colour = 0xFF2E22 if side < 0 else 0x246FFF
    m.box((0.144, 0, 0), (0.034, 0.173, 0.107), colour)
    m.ball((0.163, 0, 0), (0.025, 0.038, 0.038), 0xFF9B83 if side < 0 else 0x86C1FF, n=8, m=5)
    a = m.finish().copy()
    a[:, 6:9] *= 2.75
    return a


@lru_cache(maxsize=1)
def response():
    """Low four-door saloon with a separate front side door on each side."""
    m = _Mesh()
    _chassis(m, False)
    _cockpit(m, False)
    m.box((0, 0, 0.329), (4.48, 1.24, 0.16), INK)
    m.box((1.51, 0, 0.772), (1.56, 1.82, 0.151), WHITE)
    m.box((-1.371, 0, 0.801), (1.838, 1.82, 0.21), WHITE)
    m.box((-2.28, 0, 0.587), (0.063, 1.80, 0.23), INK)
    m.box((-2.27, 0, 0.37), (0.22, 1.844, 0.155), DARK)
    _cross(m, 1.61, 0, 0.852, 0.75, 2)
    _text(m, "MEDICAL", (1.091, 0, 0.852), 1.25, 0.159, GREEN, (0, 0, 1))
    for s in (-1, 1):
        m.box((-2.32, s * 0.578, 0.59), (0.037, 0.52, 0.185), RED, 0.9)
        m.box((-2.34, s * 0.778, 0.59), (0.024, 0.113, 0.18), ORANGE)
        m.box((-0.892, s * 0.917, 0.785), (0.872, 0.011, 0.169), TEAL)
        m.box((1.508, s * 0.917, 0.79), (1.55, 0.013, 0.081), TEAL)
        m.box((-0.458, s * 0.851, 1.142), (0.093, 0.079, 0.677), DARK)
        m.box((-1.131, s * 0.924, 0.795), (0.156, 0.034, 0.029), INK)
        # Raked windscreen pillars, quarterlights and rubber weather strips.
        m.rod((1.067, s * 0.845, 0.851), (0.395, s * 0.733, 1.455), 0.052, WHITE, n=8)
        m.rod((-1.756, s * 0.859, 0.899), (-1.156, s * 0.737, 1.473), 0.085, WHITE, n=8)
        m.rod((-1.65, s * 0.859, 0.929), (-0.453, s * 0.888, 0.937), 0.031, INK)
        m.rod((-0.45, s * 0.86, 1.434), (-1.22, s * 0.735, 1.434), 0.029, INK)
        m.box((-1.019, s * 0.407, 0.742), (0.49, 0.587, 0.315), DARK)
        m.rod((1.117, s * 0.3, 0.858), (0.984, s * 0.46, 0.932), 0.011, INK)
        m.rod((0.985, s * 0.679, 0.932), (0.985, s * 0.22, 0.932), 0.015, INK)
    m.face(
        GLASS,
        (
            (-1.756, -0.859, 0.899),
            (-1.756, 0.859, 0.899),
            (-1.156, 0.737, 1.473),
            (-1.156, -0.737, 1.473),
        ),
        0.66,
    )
    _roof(m, -1.19, 0.432, 0.779, 1.472)
    _lights(m, False)
    return m.finish()


@lru_cache(maxsize=2)
def front_door(s):
    m = _Mesh()
    m.box((0.152, s * 0.899, 0.677), (1.155, 0.047, 0.504), WHITE)
    m.box((0.152, s * 0.925, 0.752), (1.154, 0.022, 0.161), TEAL)
    m.box((0.152, s * 0.925, 0.625), (1.154, 0.021, 0.041), ORANGE)
    m.box((0.152, s * 0.933, 0.883), (1.154, 0.026, 0.038), DARK)
    m.box((-0.277, s * 0.949, 0.868), (0.161, 0.026, 0.036), METAL)
    _text(m, "DOCTOR", (0.152, s * 0.941, 0.752), 0.846, 0.122, WHITE, (0, s, 0))
    m.box((0.152, s * 0.867, 0.684), (1.101, 0.038, 0.432), DARK)
    m.box((-0.104, s * 0.84, 0.708), (0.302, 0.065, 0.043), METAL)
    m.rod((-0.412, s * 0.90, 0.892), (-0.412, s * 0.766, 1.415), 0.024, INK)
    m.rod((0.399, s * 0.75, 1.415), (-0.412, s * 0.766, 1.415), 0.02, INK)
    return move(m.finish(), (-FRONT, -s * 0.91, 0))


def _interior(m):
    # Non-slip floor and parallel guides for the stretcher trolley.
    m.box((-1.05, 0, 0.59), (3.04, 1.90, 0.20), 0x596B72)
    for s in (-1, 1):
        m.box((-1.16, s * 0.31, 0.711), (2.8, 0.023, 0.042), METAL)
        m.box((-1.44, s * 0.745, 0.879), (2.16, 0.202, 0.367), 0xADBCC2)
        m.box((-1.45, s * 0.729, 1.084), (2.19, 0.251, 0.091), GREEN)
        m.box((-1.36, s * 0.812, 1.99), (2.22, 0.188, 0.363), IVORY)
        for x in (-2.14, -1.63, -1.12, -0.61):
            m.box((x, s * 0.709, 1.99), (0.455, 0.017, 0.291), 0xD0D7CE)
            m.box((x, s * 0.687, 1.911), (0.13, 0.026, 0.03), INK)
        m.rod((-0.22, s * 0.571, 0.75), (-0.22, s * 0.571, 1.38), 0.102, TEAL, n=12, caps=True)
        m.ball((-0.22, s * 0.571, 1.38), (0.102, 0.102, 0.086), IVORY, n=12, m=5)
        m.rod((-0.22, s * 0.571, 1.44), (-0.22, s * 0.571, 1.516), 0.022, 0xE4B632, caps=True)
    m.box((0.213, 0, 1.46), (0.087, 1.84, 1.60), IVORY)
    m.box((0.154, 0, 1.61), (0.042, 0.714, 0.451), GLASS)
    m.box((-1.23, 0, 2.218), (1.31, 0.19, 0.041), LAMP)


@lru_cache(maxsize=1)
def ambulance():
    m = _Mesh()
    _chassis(m, True)
    _cockpit(m, True)
    _interior(m)
    # Raised patient compartment with a recessed step and separate hinged doors.
    m.box((-2.619, 0, 0.443), (0.288, 1.954, 0.126), DARK)
    m.box((-2.653, 0, 0.517), (0.195, 1.394, 0.025), METAL)
    m.box((-1.087, 0, 2.314), (2.965, 1.99, 0.153), WHITE)
    m.box((-1.108, 0, 2.414), (2.885, 1.863, 0.083), WHITE)
    m.box((-0.472, 0, 2.517), (0.677, 0.815, 0.119), METAL)
    for x in np.arange(-0.721, -0.24, 0.064):
        m.box((x, 0, 2.579), (0.034, 0.679, 0.012), DARK)
    _cross(m, -1.658, 0, 2.46, 0.887, 2)
    for s in (-1, 1):
        m.box((-1.083, s * 0.934, 1.536), (2.97, 0.131, 1.608), WHITE)
        m.box((-2.478, s * 0.893, 1.467), (0.161, 0.21, 1.586), WHITE)
        m.box((-1.08, s * 1.003, 1.18), (2.97, 0.021, 0.183), ORANGE)
        m.box((-1.08, s * 1.003, 1.034), (2.97, 0.021, 0.054), GREEN)
        m.box((-1.08, s * 1.003, 2.19), (2.97, 0.023, 0.075), GREEN)
        _text(m, "AMBULANCE", (-1.087, s * 1.011, 1.894), 2.535, 0.297, GREEN, (0, s, 0))
        _text(m, "ADELAIDE", (-1.676, s * 1.011, 1.479), 1.272, 0.142, INK, (0, s, 0))
        _cross(m, -0.346, s * 1.014, 1.514, 0.373, 1)
        m.box((-2.57, s * 0.90, 0.89), (0.03, 0.157, 0.31), INK)
        m.box((-2.589, s * 0.90, 0.865), (0.02, 0.128, 0.148), RED)
        m.box((-2.589, s * 0.90, 0.989), (0.02, 0.128, 0.07), ORANGE)
        m.box((-2.56, s * 0.796, 2.328), (0.035, 0.26, 0.104), RED if s < 0 else BLUE)
        # Cab doors, gutters, vent windows, roof pillars and a wide cowl.
        m.box((1.433, s * 0.958, 0.969), (2.156, 0.076, 0.394), WHITE)
        m.box((1.44, s * 0.999, 0.951), (2.133, 0.025, 0.112), ORANGE)
        m.box((1.139, s * 1.0, 0.849), (1.477, 0.021, 0.039), GREEN)
        m.box((0.72, s * 1.011, 1.09), (0.149, 0.03, 0.032), DARK)
        m.box((0.546, s * 0.905, 1.49), (0.271, 0.152, 0.97), WHITE)
        m.rod((2.042, s * 0.93, 1.111), (1.693, s * 0.828, 1.924), 0.066, WHITE)
        m.rod((1.747, s * 0.93, 1.111), (1.603, s * 0.833, 1.912), 0.021, INK)
        m.rod((0.56, s * 0.97, 1.165), (2.05, s * 0.97, 1.165), 0.024, INK)
        m.box((0.697, s * 0.97, 0.72), (0.013, 0.051, 0.845), DARK)
        m.box((1.915, s * 0.99, 0.959), (0.013, 0.034, 0.398), DARK)
    m.box((2.232, 0, 0.911), (0.554, 1.988, 0.407), WHITE)
    m.box((2.521, 0, 0.859), (0.029, 0.977, 0.133), DARK)
    for z in (0.823, 0.862, 0.901):
        m.box((2.542, 0, z), (0.019, 0.954, 0.01), METAL)
    _text(m, "AMBULANCE", (2.514, 0, 1.028), 1.508, 0.124, GREEN, (1, 0, 0))
    _roof(m, 0.296, 1.75, 0.901, 1.99)
    _lights(m, True)
    return m.finish()


@lru_cache(maxsize=2)
def rear_door(s):
    m = _Mesh()
    y = s * 0.395
    m.box((REAR, y, 1.465), (0.074, 0.786, 1.556), WHITE)
    m.box((REAR - 0.044, y, 1.814), (0.028, 0.654, 0.543), INK)
    m.box((REAR - 0.06, y, 1.814), (0.014, 0.601, 0.486), GLASS, 0.67)
    m.box((REAR - 0.04, y, 1.18), (0.018, 0.784, 0.183), ORANGE)
    m.box((REAR - 0.04, y, 1.034), (0.018, 0.784, 0.054), GREEN)
    m.box((REAR - 0.057, s * 0.11, 1.37), (0.045, 0.153, 0.06), INK)
    m.box((REAR + 0.039, y, 1.176), (0.019, 0.701, 0.798), 0xCFD8D6)
    m.rod((REAR + 0.072, s * 0.196, 0.96), (REAR + 0.072, s * 0.196, 1.41), 0.021, DARK)
    _cross(m, REAR - 0.074, y, 1.815, 0.304, 0)
    for z in (0.885, 2.03):
        m.box((REAR, s * 0.851, z), (0.066, 0.238, 0.065), METAL)
        m.rod((REAR, s * 0.94, z - 0.088), (REAR, s * 0.94, z + 0.088), 0.043, INK, caps=True)
    return move(m.finish(), (-REAR, -s * 0.94, 0))
