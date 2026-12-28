"""Team rostrum, wired intercoms and the DF-89 pit wall timing terminals.

The origin is on the raised deck. +Y is towards the circuit. The CRTs
are read from the pit lane, so their scan lines run from +X to -X.
"""

from functools import lru_cache
from itertools import pairwise
from math import cos, hypot, sin, tau

import numpy as np

from .car_1989_mesh import _number
from .car_mesh import _Mesh
from .goldstone import _LETTERS
from .human_mesh import INK, IVORY, METAL
from .livery_1989 import _LABELS, lettering

_STEEL, _DARK, _GLASS = 0x667478, 0x121621, 0x0C2224
_PUTTY, _WOOD, _PAPER = 0xD2CCB9, 0xA3734B, 0xFFFBEC
_RED = 0xD93028
_MINT, _AMBER, _CYAN = 0x7AFFA7, 0xFFCA47, 0x64E3FF
_PHOSPHOR = {
    "GRID": _CYAN,
    "RACE": _MINT,
    "PASS": _AMBER,
    "WIN": _AMBER,
    "FIN": _CYAN,
    "BOX": _AMBER,
    "RED": 0xFF5241,
    "OUT": 0xFF5241,
    "SC": _AMBER,
    "YEL": _AMBER,
}
_FONT = {
    **_LETTERS,
    "0": (14, 17, 19, 21, 25, 17, 14),  # Slashed zero on the timing terminal.
    "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "6": (14, 16, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 6, 6),
    ":": (0, 6, 6, 0, 6, 6, 0),
}
# Each glyph has at most three horizontal strips per row. Leave room
# in the same buffer for the scorekeeper's matching ballpoint strokes.
VERTICES = 3072


@lru_cache(maxsize=192)
def _readout(value, x, z, pitch, ink):
    """Cache contiguous strokes instead of uploading a quad per bright dot."""
    m = _Mesh()
    for i, ch in enumerate(value):
        start = x + (3 * len(value) - 0.5 - 6 * i) * pitch
        for row, mask in enumerate(_FONT[ch]):
            top = z + (3.5 - row) * 0.0104
            bottom = top - 0.0098
            first = None
            for bit in range(6):
                if mask & (16 >> bit):
                    if first is None:
                        first = bit
                elif first is not None:
                    left = start - first * pitch
                    right = start - bit * pitch
                    m.face(
                        ink,
                        [
                            (left, 0.311, top),
                            (right, 0.311, top),
                            (right, 0.311, bottom),
                            (left, 0.311, bottom),
                        ],
                        0.015,
                        [(0, -1, 0)] * 4,
                    )
                    first = None
    data = m.finish().copy()
    data[:, 6:9] *= 1.47  # The phosphor stays bright in the shade of the bezel.
    data.setflags(write=False)
    return data


# Continuous pen paths in a 4 x 6 cell. Start '0' just below its join.
_PEN = {
    "0": (
        (2, 5.6),
        (1, 5.2),
        (0, 3),
        (0, 1),
        (1, 0),
        (3, 0.4),
        (4, 3),
        (3.5, 5.5),
        (2, 6),
        (1, 5.6),
    ),
    "1": ((0, 4), (2, 6), (2, 0)),
    "2": ((0, 4), (1, 6), (3, 6), (4, 5), (3, 3), (0, 0), (4, 0.4)),
    "3": ((0, 5.5), (3, 6), (4, 5), (1, 3), (3, 3), (4, 1.5), (3, 0), (0, 0)),
    "4": ((2, 6), (0, 2), (4, 2), (3, 2), (3, 4), (3, 0)),
    "5": ((4, 6), (1, 6), (0, 3), (2, 3.4), (4, 2), (3, 0), (0, 0)),
    "6": ((4, 6), (2, 5), (0, 2), (1, 0), (3, 0), (4, 2), (3, 3), (0, 2)),
    "7": ((0, 6), (4, 6), (1, 0)),
    "8": (
        (2, 3),
        (0, 5),
        (1, 6),
        (3, 6),
        (4, 5),
        (0, 1),
        (1, 0),
        (3, 0),
        (4, 1),
        (2, 3),
    ),
    "9": ((4, 4), (3, 6), (1, 6), (0, 4), (1, 3), (4, 4), (3, 1), (1, 0)),
    "-": ((0.5, 3), (3.5, 3)),
    ".": ((2, 0), (2.2, 0.7)),
}


def _write(m, text, centre, y, pitch, ink):
    for i, digit in enumerate(text):
        x = centre + (0.5 * (len(text) - 1) - i) * pitch
        baseline = y - 0.009 + 0.0008 * cos(x * 250)
        if digit == ":":
            for h in (0.004, 0.012):
                m.box((x, baseline + h, 1.011), (0.002, 0.0025, 0.0002), ink)
            continue
        path = [
            (x - (u - 2 + v * 0.19) * pitch / 6, baseline + v * 0.003)
            for u, v in _PEN[digit]
        ]
        for (a, b), (c, d) in pairwise(path):
            r = 0.00084 / hypot(c - a, d - b)
            dx, dy = r * (d - b), r * (a - c)
            m.face(
                ink,
                [
                    (a + dx, b + dy, 1.011),
                    (c + dx, d + dy, 1.011),
                    (c - dx, d - dy, 1.011),
                    (a - dx, b - dy, 1.011),
                ],
                0.02,
                [(0, 0, 1)] * 4,
            )


@lru_cache(maxsize=96)
def _line(number, position, laps, clock):
    """Offset from each CRT back to its row on the timekeeper's sheet."""
    m = _Mesh()
    x, y = (2.5, 0.420) if number % 2 else (1.25, 0.356)
    _write(m, f"{number:02}", x + 0.117, y, 0.015, _RED)
    _write(m, f"{position:02}" if position else "--", x + 0.066, y, 0.015, INK)
    _write(m, str(laps), x + 0.019, y, 0.014, INK)
    _write(m, clock, x - 0.075, y, 0.126 / len(clock), 0x254D87)
    return m.finish()


@lru_cache(maxsize=128)
def screen(number, position, laps, lap_ms, status):
    """One terminal and chart row, both translated by the engineer's station X."""
    if lap_ms is None:
        clock = "-:--.---"
    else:
        minutes, rest = divmod(lap_ms, 60000)
        clock = f"{minutes}:{rest // 1000:02}.{rest % 1000:03}"
    place = f"P{position:02}" if position else "P--"
    data = np.concatenate(
        (
            _readout(f"{number:02}", 0.182, 1.350, 0.011, _AMBER),
            _readout(status, -0.12, 1.350, 0.0103, _PHOSPHOR[status]),
            _readout(place, 0.145, 1.25, 0.011, _MINT),
            _readout(f"L{laps:02}", -0.145, 1.25, 0.009 if laps > 99 else 0.011, _CYAN),
            _readout(clock, 0.0, 1.150, 0.495 / (6 * len(clock) - 1), IVORY),
            _line(number, position, laps, clock),
        )
    )
    data.setflags(write=False)
    return data


def _emblem(m, team, x, y, z, width, height, side):
    name = _LABELS[team.code][0]
    lettering(
        m,
        name,
        INK,
        lambda u, v: (x + side * u * width, y, z + v * height),
        (0, side, 0),
    )


def _deck(m, team):
    # Bolted trestles, weathered floorboards and painted edge rails.
    for x in (-2.54, -1.25, 0, 1.25, 2.54):
        for y in (-0.65, 0.72):
            m.box((x, y, -0.29), (0.074, 0.074, 0.529), _STEEL)
            m.box((x, y, -0.524), (0.14, 0.155, 0.035), INK)
        m.box((x, 0.03, -0.079), (0.081, 1.561, 0.076), METAL)
        m.rod((x, -0.65, -0.48), (x, 0.72, -0.068), 0.026, _STEEL)
        m.box((x, 0.735, 0.477), (0.06, 0.072, 0.954), _STEEL)
        m.box((x, 0.101, 0.477), (0.06, 0.048, 0.954), METAL)
        m.rod((x, 0.108, 0.636), (x, 0.42, 0.964), 0.022, _STEEL)
    for i in range(9):
        m.box(
            (0, -0.67 + 0.176 * i, -0.023),
            (5.29, 0.173, 0.046),
            0x836247 if i % 2 else 0x926D50,
        )
    m.box((0, -0.733, -0.08), (5.30, 0.053, 0.17), team.base)
    m.box((0, -0.739, -0.018), (5.30, 0.042, 0.04), team.trim)
    for s in (-1, 1):
        x = s * 2.59
        for y in (-0.696, 0.70):
            m.rod((x, y, 0), (x, y, 0.913), 0.028, METAL)
        for z in (0.476, 0.906):
            m.rod((x, -0.726, z), (x, 0.76, z), 0.030, team.base, caps=True)
        # Intercom power packs slung below the deck.
        m.box((s * 1.25, -0.30, -0.266), (0.818, 0.817, 0.294), _STEEL)
        m.box((s * 1.25, -0.30, -0.452), (0.84, 0.855, 0.078), INK)
    # Laminate worktop. Keep the trackside fascia visible over the wall.
    m.box((0, 0.43, 0.96), (5.27, 0.78, 0.074), _STEEL)
    m.box((0, 0.43, 0.995), (5.27, 0.78, 0.010), _PUTTY)
    m.box((0, 0.044, 0.973), (5.27, 0.013, 0.043), team.base)
    m.box((0, 0.814, 0.816), (5.27, 0.032, 0.37), team.base)
    m.box((0, 0.83, 0.963), (5.27, 0.01, 0.036), team.trim)
    for s in (-1, 1):
        x = s * 1.883
        m.box((x, 0.832, 0.852), (1.28, 0.015, 0.167), IVORY)
        _emblem(m, team, x, 0.842, 0.852, 0.902, 0.112, 1)


def _wire(m, points):
    for start, end in pairwise(points):
        m.rod(start, end, 0.006, _DARK, n=5)


def _monitor(m, x, team, number):
    # Tilt pedestal and vented tube enclosure. The viewing glass is inset
    # behind a small sun hood and has clipped corners on both shoulders.
    m.box((x, 0.55, 1.019), (0.49, 0.355, 0.038), INK)
    m.box((x, 0.56, 1.229), (0.609, 0.466, 0.357), _STEEL)
    m.box((x, 0.513, 1.244), (0.677, 0.348, 0.423), _PUTTY)
    m.box((x, 0.337, 1.246), (0.69, 0.029, 0.423), INK)
    m.box((x, 0.32, 1.25), (0.561, 0.012, 0.353), _DARK)
    m.box((x, 0.438, 1.462), (0.689, 0.366, 0.016), _STEEL)
    face = [
        (-0.25, -0.16),
        (0.25, -0.16),
        (0.266, -0.14),
        (0.266, 0.14),
        (0.25, 0.16),
        (-0.25, 0.16),
        (-0.266, 0.14),
        (-0.266, -0.14),
    ]
    m.face(_GLASS, [(x + u, 0.312, 1.25 + v) for u, v in face], 0.045)
    for z in (1.200, 1.300):
        m.box((x, 0.311, z), (0.486, 0.001, 0.003), 0x2B735D)
    for sign in (-1, 1):
        m.box((x + sign * 0.335, 0.30, 1.298), (0.017, 0.091, 0.323), _STEEL)
        for i in range(6):
            m.box(
                (x + sign * 0.339, 0.484 + 0.029 * i, 1.31), (0.004, 0.011, 0.162), INK
            )
    for z in (1.177, 1.236):
        m.rod(
            (x - 0.304, 0.324, z), (x - 0.304, 0.286, z), 0.018, METAL, n=8, caps=True
        )
    m.box((x - 0.304, 0.32, 1.11), (0.023, 0.008, 0.013), _MINT)
    for j in range(9):
        m.box((x, 0.792, 1.113 + 0.027 * j), (0.538, 0.006, 0.01), _DARK)
    # Enamel team number on the track-facing case.
    m.box((x, 0.8, 1.248), (0.386, 0.022, 0.292), team.base)
    m.box((x, 0.813, 1.249), (0.322, 0.011, 0.252), IVORY)
    _number(
        m, number, lambda u, v: (x + 0.25 * u, 0.820, 1.25 + 0.198 * v), INK, (0, 1, 0)
    )
    # Push-to-talk button under the radio operator's fingertip.
    bx = x + 0.40
    m.box((bx, 0.215, 1.014), (0.121, 0.137, 0.028), _DARK)
    m.rod((bx, 0.215, 1.027), (bx, 0.215, 1.034), 0.042, METAL, n=10, caps=True)
    m.rod((bx, 0.215, 1.033), (bx, 0.215, 1.044), 0.033, _RED, n=12, caps=True)
    _wire(
        m,
        [
            (bx, 0.28, 1.014),
            (bx, 0.33, 1.018),
            (bx + 0.06, 0.371, 1.018),
            (bx + 0.08, 0.47, 1.03),
        ],
    )


def _intercom(m, x, height):
    # Duplex transceiver with two channel knobs, speaker grille, coiled
    # handset lead and whip aerial. The cable returns to the desk edge.
    m.box((x, 0.525, 1 + height / 2), (0.237, 0.256, height), _STEEL)
    m.box((x, 0.392, 1 + height / 2), (0.241, 0.027, height), _DARK)
    for i in range(4):
        m.box((x + 0.024, 0.376, 1.024 + i * 0.013), (0.128, 0.006, 0.005), METAL)
    for i in (-1, 1):
        m.rod(
            (x + i * 0.078, 0.376, 1.093),
            (x + i * 0.078, 0.349, 1.093),
            0.022,
            INK,
            n=8,
            caps=True,
        )
    m.box((x, 0.375, 1.093), (0.08, 0.012, 0.022), _AMBER)
    p = (x - 0.07, 0.593, 1 + height)
    m.rod(p, (x - 0.07, 0.593, 1.46), 0.007, _DARK)
    m.rod(p, (x - 0.07, 0.593, 1.18), 0.019, INK, caps=True)
    _wire(m, [(x, 0.634, 1.077), (x, 0.765, 1.018), (x + 0.077, 0.784, 1.012)])
    cable = [(x + 0.11, 0.53, 1.053)]
    for j in range(25):
        a = tau * j / 4
        cable.append(
            (x + 0.156 + 0.013 * cos(a), 0.49 - 0.01 * j, 1.021 + 0.013 * sin(a))
        )
    _wire(m, [*cable, (x + 0.136, 0.177, 1.019), (x + 0.159, 0.137, 1.004)])
    m.rod((x + 0.159, 0.137, 1.0), (x + 0.159, 0.137, 1.007), 0.014, INK, caps=True)


def _notes(m, x, y, team, first_number, lap_sheet):
    # Polished clip, ruled paper and carbon copy. Keep the current lap
    # rows clear for the two live readings appended by screen().
    m.box((x, y, 1.003), (0.343, 0.437, 0.006), _WOOD)
    m.box((x + 0.007, y - 0.002, 1.007), (0.313, 0.399, 0.002), 0xCCD5DA)
    m.box((x, y, 1.009), (0.308, 0.39, 0.002), _PAPER)
    m.box((x, y + 0.185, 1.019), (0.148, 0.03, 0.018), METAL)
    m.box((x, y + 0.19, 1.029), (0.098, 0.012, 0.007), INK)

    def title(words, dx, dy, width, h):
        lettering(
            m,
            words,
            INK,
            lambda u, v: (x + dx - u * width, y + dy + v * h, 1.011),
            (0, 0, 1),
        )

    title(_LABELS[team.code][0], 0.078, 0.144, 0.11, 0.019)
    title("TIMING" if lap_sheet else "DRIVERS", -0.072, 0.144, 0.104, 0.017)
    for i in range(10):
        m.box((x, y + 0.118 - 0.032 * i, 1.0104), (0.29, 0.0016, 0.0004), 0x819ABC)
    for dx in (-0.004, 0.042, 0.09):
        m.box((x + dx, y - 0.026, 1.0104), (0.0014, 0.29, 0.0004), 0xBD8170)
    title("CAR", 0.117, 0.101, 0.032, 0.014)
    title("POS", 0.066, 0.101, 0.032, 0.014)
    title("LAP", 0.019, 0.101, 0.032, 0.014)
    title("TIME", -0.075, 0.101, 0.049, 0.014)
    if not lap_sheet:
        for i in range(2):
            _write(
                m,
                f"{first_number + i:02}",
                x + 0.117,
                y + 0.07 - i * 0.064,
                0.015,
                _RED,
            )


def station(team, first_number):
    """One fixed team installation. Each car updates its screen and chart separately."""
    m = _Mesh()
    _deck(m, team)
    for i, x in enumerate((-0.625, 0.625)):
        _monitor(m, x, team, first_number + i)
        _intercom(m, x + 0.479, 0.133)
    _intercom(m, -2.291, 0.153)
    _intercom(m, 2.314, 0.137)
    m.box((-1.875, 0.39, 1.003), (0.502, 0.49, 0.006), team.base)
    _notes(m, -1.875, 0.39, team, first_number, False)
    _notes(m, 1.875, 0.35, team, first_number, True)
    return m.finish()
