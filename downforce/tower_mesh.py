"""A demountable observation room on the roof of the timing-line garage."""

from functools import lru_cache
from math import cos, sin, tau

import numpy as np

from .car_mesh import _Mesh
from .goldstone import _LETTERS
from .human_mesh import INK, METAL
from .livery_1989 import lettering

WHITE, BLUE, NAVY = 0xFFFDF0, 0x154195, 0x193153
GOLD, RED, GREEN = 0xFFBE29, 0xFC3525, 0x35EF80
_BEIGE, _GREY, _GLASS = 0xD4CEBA, 0x697987, 0x384E5B
_OAK, _BLACK = 0xA36B42, 0x101723
CLOCK = (0.71, -2.07, 1.88)
STATIONS = (0, -1.39, 1.39)
BOARD = {
    "racing": ("RACING", GREEN),
    "yellow": ("YELLOW", GOLD),
    "double": ("DOUBLE YELLOW", GOLD),
    "safety": ("SAFETY CAR", GOLD),
    "in": ("SC IN THIS LAP", GOLD),
    "red": ("RED FLAG", RED),
    "restart": ("RESTART", GREEN),
    "green": ("GREEN FLAG", GREEN),
}


def _label(m, name, xyz, width, height, colour=WHITE):
    x, y, z = xyz
    lettering(m, name, colour, lambda u, v: (x + width * u, y, z + height * v), (0, 1, 0))


def _checks(m, x, y, z, size):
    for row in range(3):
        for column in range(6):
            if (column + row) % 2:
                m.box(
                    (x + (column - 2.5) * size, y, z + (row - 1) * size), (size, 0.008, size), WHITE
                )


def _shell(m):
    # A ribbed demountable box with a deep sun visor over the open sash.
    m.box((0, -0.66, -0.13), (7.58, 3.7, 0.26), WHITE)
    m.box((0, -0.66, -0.06), (7.61, 3.73, 0.089), RED)
    m.box((0, -0.7, 0.006), (7.47, 3.5, 0.012), _GREY)
    m.box((0, -2.31, 1.25), (7.42, 0.14, 2.5), _BEIGE)
    m.box((0, -2.22, 0.55), (7.42, 0.08, 1.1), _GLASS)
    for x in range(-3, 4):
        m.box((x, -2.235, 1.74), (0.025, 0.016, 1.26), METAL)
    # Access from the flat roof behind the broadcast room.
    m.box((-2.94, -2.42, 1.05), (1.054, 0.117, 2.1), NAVY)
    m.box((-2.94, -2.484, 1.021), (0.942, 0.046, 2.042), WHITE)
    m.box((-2.94, -2.517, 1.48), (0.661, 0.022, 0.653), _GLASS)
    m.box((-2.611, -2.553, 0.967), (0.176, 0.077, 0.043), METAL)
    m.box((-2.94, -2.641, -0.188), (1.18, 0.457, 0.144), _GREY)
    for x in (-3.35, -2.53):
        for z in (0.32, 1.234, 1.794):
            m.box((x, -2.516, z), (0.051, 0.038, 0.125), METAL)
    for s in (-1, 1):
        x = s * 3.63
        m.box((x, -0.65, 0.41), (0.14, 3.36, 0.82), WHITE)
        m.box((x, -1.54, 1.56), (0.09, 1.52, 1.48), _GLASS, 0.57)
        for y in (-2.27, -1.5, -0.78, 0.97):
            m.box((x, y, 1.56), (0.14, 0.11, 1.58), WHITE)
        m.box((x, -0.65, 0.85), (0.21, 3.38, 0.1), NAVY)
        m.box((s * 3.05, 0.98, 0.41), (1.1, 0.12, 0.82), WHITE)
        m.box((s * 3.09, 0.98, 1.54), (0.92, 0.06, 1.45), _GLASS, 0.57)
        m.box((s * 2.61, 0.98, 1.54), (0.095, 0.115, 1.62), WHITE)
        m.box((s * 3.12, 1.062, 0.48), (1.02, 0.06, 0.48), NAVY)
        _checks(m, s * 3.12, 1.096, 0.48, 0.15)
        # Struts, fluorescent strip lights and perimeter rainwater trim.
        m.rod((x, 0.98, 1.8), (x, 1.42, 2.35), 0.038, METAL)
        m.box((s * 1.46, -0.28, 2.239), (2.09, 0.19, 0.065), METAL)
        m.box((s * 1.46, -0.28, 2.202), (1.97, 0.14, 0.018), WHITE)
    m.box((0, -0.52, 2.36), (7.84, 4.08, 0.18), WHITE)
    m.box((0, -0.52, 2.52), (7.86, 4.1, 0.21), BLUE)
    m.box((0, -0.52, 2.646), (7.91, 4.14, 0.092), WHITE)
    m.box((0, 1.51, 2.515), (7.89, 0.155, 0.505), NAVY)
    m.box((0, 1.566, 2.218), (7.89, 0.06, 0.084), GOLD)
    _label(m, "RACE", (-1.256, 1.594, 2.51), 1.334, 0.328)
    _label(m, "CONTROL", (0.843, 1.594, 2.51), 2.223, 0.328)
    for s in (-1, 1):
        _checks(m, 3.16 * s, 1.593, 2.51, 0.15)
        for y in (-1.5, -1.2):
            m.box((s * 1.95, y, 2.767), (1.5, 0.3, 0.15), METAL)
            for i in range(10):
                m.box((s * 1.95 + i * 0.135 - 0.613, y, 2.848), (0.06, 0.22, 0.02), INK)
    # VHF dipoles on separate brackets, steadying wires on the high mast.
    for s, h in ((-1, 5.53), (1, 4.52)):
        x = s * 3
        m.box((x, -1.25, 2.775), (0.36, 0.35, 0.175), NAVY)
        m.rod((x, -1.25, 2.8), (x, -1.25, h), 0.038, METAL, caps=True)
        for z in (h - 0.42, h - 0.93):
            m.rod((x, -1.25, z), (x + 0.34, -1.25, z), 0.026, METAL)
        m.rod((x + 0.34, -1.25, h - 1.33), (x + 0.34, -1.25, h), 0.023, INK, caps=True)
        for y in (-2.31, 0.62):
            m.rod((x - s * 0.79, y, 2.69), (x, -1.25, h - 1), 0.008, _GREY)


def _clock(m):
    x, y, z = CLOCK
    for radius, depth, colour in ((0.26, -0.051, INK), (0.235, -0.026, WHITE)):
        m.rod((x, y - 0.171, z), (x, y + depth, z), radius, colour, n=36, caps=True)
    for k in range(12):
        a = k * tau / 12
        points = [(x + r * sin(a), y - 0.02, z + r * cos(a)) for r in (0.172, 0.213)]
        m.rod(*points, 0.009, INK)
    m.rod((x, y - 0.04, z), (x, y + 0.03, z), 0.022, RED, n=10, caps=True)


def hand(length, radius, colour):
    m = _Mesh()
    m.rod((0, 0, -0.029), (0, 0, length), radius, colour, n=8, caps=True)
    return m.finish()


def _wall(m, road):
    # The circuit diagram follows the real survey in the same orientation
    # as the overhead camera, with three marshal sectors in enamel.
    m.box((-0.665, -2.19, 1.656), (1.35, 0.139, 1.11), NAVY)
    _label(m, "ADELAIDE", (-0.665, -2.116, 2.081), 0.788, 0.091)
    course = road[::24]
    route = (course - 0.5 * (course.max(0) + course.min(0))) * (0.76 / np.ptp(course, axis=0).max())
    for i, (a, b) in enumerate(zip(route, np.roll(route, -1, axis=0))):
        x, z = -0.66 + a[0], 1.59 - a[1]
        end = (-0.66 + b[0], -2.103, 1.59 - b[1])
        m.rod((x, -2.103, z), end, 0.012, (GOLD, WHITE, 0x77CFF6)[3 * i // len(route)], n=4)
    _clock(m)
    for side in (-1, 1):
        for row in range(2):
            for col in range(2):
                x, z = side * (1.88 + col * 0.758), 1.334 + row * 0.595
                m.box((x, -2.033, z), (0.731, 0.407, 0.557), _GREY)
                m.box((x, -1.815, z), (0.695, 0.05, 0.492), _BLACK)
                m.box((x, -1.782, z), (0.604, 0.023, 0.396), 0x112D30)
                for i in range(6):
                    w = 0.067 + 0.024 * ((4 * i + row + 3 * col) % 5)
                    for u, length in ((-0.221, 0.09), (-0.055, w), (0.17, w)):
                        m.box(
                            (x + u, -1.763, z + 0.139 - 0.054 * i),
                            (length, 0.009, 0.016),
                            0x97F3A1 if i else GOLD,
                        )
                m.box((x + 0.254, -1.785, z - 0.226), (0.024, 0.014, 0.017), GREEN)


def _station(m, index, x):
    level = 0.786 if index == 1 else 0.973
    m.box((x, 0.635, level - 0.039), (1.386, 0.714, 0.062), _OAK)
    m.box((x, 0.635, level - 0.004), (1.376, 0.704, 0.008), _BEIGE)
    m.box((x, 0.932, 0.5 * (level - 0.065)), (1.391, 0.09, level - 0.066), NAVY)
    if index == 1:
        # Seated timekeeper's clipboard, ruled lap chart and swivel chair.
        m.box((x, 0.518, level + 0.009), (0.329, 0.399, 0.018), _OAK)
        m.box((x, 0.518, level + 0.021), (0.277, 0.356, 0.006), WHITE)
        for i in range(11):
            m.box((x, 0.367 + 0.028 * i, level + 0.025), (0.247, 0.003, 0.001), _GREY)
        m.box((x, 0.68, level + 0.028), (0.114, 0.041, 0.01), METAL)
        m.box((x, -0.015, 0.424), (0.512, 0.459, 0.097), BLUE)
        m.box((x, -0.216, 0.737), (0.462, 0.074, 0.491), BLUE)
        m.rod((x, 0, 0.015), (x, 0, 0.397), 0.051, INK)
        m.rod((x, 0, 0.012), (x, 0, 0.042), 0.248, INK, n=14, caps=True)
    else:
        m.box((x, 0.483, level + 0.021), (0.654, 0.294, 0.042), _GREY)
        for j in range(3):
            for i in range(9):
                c = (RED, GOLD, GREEN)[i] if j == 2 and i < 3 else WHITE
                m.box(
                    (x + 0.071 * (i - 4), 0.407 + j * 0.08, level + 0.052), (0.052, 0.047, 0.022), c
                )
    # Desk CRT with a vented hood, swivel base, contrast knobs and wiring.
    px = x + (0.466 if index != 1 else -0.466)
    m.box((px, 0.671, level + 0.035), (0.287, 0.226, 0.067), INK)
    m.box((px, 0.644, level + 0.207), (0.355, 0.304, 0.294), _BEIGE)
    m.box((px, 0.484, level + 0.218), (0.286, 0.027, 0.202), _GLASS)
    m.box((px, 0.826, level + 0.208), (0.251, 0.088, 0.224), _BEIGE)
    for i in range(7):
        m.box((px - 0.089 + 0.03 * i, 0.871, level + 0.23), (0.009, 0.004, 0.072), INK)
    m.rod((px, 0.871, level + 0.136), (px + 0.058, 0.94, level), 0.009, INK)
    if index == 0:
        # A gooseneck broadcast microphone on the supervisor's console.
        m.box((x - 0.38, 0.577, level + 0.031), (0.114, 0.119, 0.062), INK)
        p = (x - 0.38, 0.577, level + 0.045)
        for q in ((x - 0.38, 0.564, 1.32), (x - 0.205, 0.386, 1.52)):
            m.rod(p, q, 0.011, INK)
            p = q
        m.ball(p, (0.035, 0.041, 0.039), INK)
    else:
        mug = x + (0.336 if index == 1 else -0.453)
        m.rod((mug, 0.5, level), (mug, 0.5, level + 0.126), 0.049, WHITE, n=12, caps=True)
        m.rod((mug, 0.5, level + 0.117), (mug, 0.5, level + 0.127), 0.044, _OAK, n=12, caps=True)
        m.rod((mug, 0.5, level + 0.031), (mug, 0.5, level + 0.059), 0.05, BLUE, n=12)


def room(road):
    m = _Mesh()
    _shell(m)
    _wall(m, road)
    for i, x in enumerate(STATIONS):
        _station(m, i, x)
    m.box((0, 1.013, 0.332), (5.238, 0.093, 0.662), WHITE)
    m.box((0, 1.074, 0.114), (5.244, 0.04, 0.063), BLUE)
    m.box((0, 1.08, 0.44), (3.058, 0.075, 0.531), METAL)
    m.box((0, 1.119, 0.44), (3.017, 0.036, 0.492), _BLACK)
    for s in (-1, 1):
        x = s * 2.07
        m.box((x, 1.084, 0.428), (0.936, 0.061, 0.371), NAVY)
        _label(m, "TIMING" if s < 0 else "RADIO", (x, 1.12, 0.423), 0.664, 0.124)
        for dx in (1.324, 1.027):
            m.rod((dx * s, 1.105, 0.44), (dx * s, 1.155, 0.44), 0.126, _GREY, n=16, caps=True)
    return m.finish()


@lru_cache(maxsize=2 * len(BOARD))
def message(phase, lit):
    """Seven-row matrix of individual bulbs, lit separately from the enclosure."""
    m = _Mesh()
    title, ink = BOARD[phase]
    pitch = min(0.034, 1.753 / (6 * len(title) - 1))
    for i, letter in enumerate(title):
        for row, mask in enumerate(_LETTERS.get(letter, ())):
            for col in range(5):
                if mask & (16 >> col):
                    x = pitch * (6 * i + col - 3 * len(title) + 1)
                    z = 0.44 + (3 - row) * 0.043
                    a, b = pitch * 0.437, 0.019
                    m.face(
                        ink,
                        [
                            (x - a, 1.143, z - b),
                            (x - a, 1.143, z + b),
                            (x + a, 1.143, z + b),
                            (x + a, 1.143, z - b),
                        ],
                    )
    for s in (-1, 1):
        for x in (1.324, 1.027):
            m.rod(
                (x * s, 1.153, 0.44),
                (x * s, 1.166, 0.44),
                0.094,
                ink if lit and (x > 1.1 or phase == "double") else _GLASS,
                n=16,
                caps=True,
            )
    # Counter the visor's shadow over the lamps, as on the start gantry.
    data = m.finish().copy()
    rgb = data[:, 6:9]
    rgb[rgb.max(axis=1) > 0.8] *= 1.45
    data.setflags(write=False)
    return data
