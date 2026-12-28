"""Pit lane set for SIGMA's arrival. World origin is the parked #07."""

from math import cos, sin
from random import Random

import numpy as np

from downforce.car_1989_mesh import _number
from downforce.car_mesh import _Mesh, wheel_mesh
from downforce.constructors_1989 import GOLD, NAVY, WHITE, team_for
from downforce.livery_1989 import _LABELS, lettering
from downforce.pit_apron import _air, _bottles, _cart, _chest, _paint, _tyres
from downforce.vehicle import Car

INK, STEEL, ALLOY = 0x222830, 0x5E717B, 0xB3BBBA
CONCRETE, PAINT, YELLOW = 0xBABAB1, 0xEAE7D9, 0xE4AD41
RED, GLASS, STRIP = 0xBF3926, 0x364956, 0xF0FFFF
BAY = 6.4


def _word(m, text, x, y, z, w, h, colour, side=1):
    lettering(
        m, text, colour, lambda u, v: (x + side * u * w, y, z + v * h), (0, side, 0)
    )


def _plate(m, number, x, y, z, h):
    m.box((x, y, z), (1.59 * h, 0.055, 1.36 * h), WHITE)
    _number(
        m,
        number,
        lambda u, v: (x + u * 1.17 * h, y + 0.034, z + v * h),
        NAVY,
        (0, 1, 0),
    )


def _concrete(m, rng):
    """Sawn joints, steel drains, merge markings and the dry tyre lanes."""
    _paint(m, 0, 0, 250, 68, 0x545A60, -0.008)
    for i in range(-24, 25):
        x = 3.2 * i
        for row in range(-3, 2):
            tone = 0xA6A49F if row >= -2 else 0x92938F
            _paint(
                m,
                x,
                2.11 * row,
                3.189,
                2.099,
                tone + rng.randrange(6) * 0x010101,
                -0.001,
            )
        _paint(m, x, -5.19, 3.184, 0.11, 0x4A5153, 0.0002)
        if abs(i) < 5:
            for j in range(49):
                _paint(m, x + (j - 24) * 0.065, -5.19, 0.028, 0.098, STEEL, 0.002)
        _paint(m, x, 2.62, 1.73, 0.10, YELLOW)
        _paint(m, x, -2.58, 2.03, 0.067, PAINT)
    _paint(m, 0, 5.54, 158, 4.75, 0x606469, -0.001)
    for y in (3.22, 3.48, 6.95):
        _paint(m, 0, y, 158, 0.084, PAINT)
    for i in range(-11, 12):
        x = 6.4 * i
        _paint(m, x, 7.18, 4.45, 0.14, YELLOW)
        for sign in (-1, 1):
            for lane in range(3):
                shade = 0x585C61 + abs(lane - 1) * 0x040404
                _paint(
                    m, x, 5.19 + sign * 0.736 + (lane - 1) * 0.12, 6.4, 0.12, shade, 0.0
                )
    # The box is open at both ends. Small wheel targets leave the livery unobstructed.
    for x in range(-60, 61, 12):
        for sign in (-1, 1):
            y = sign * 1.19
            _paint(m, x + 0.19, y, 4.96, 0.073, PAINT)
            for corner in (-2.25, 2.63):
                _paint(m, x + corner, y - sign * 0.21, 0.08, 0.49, PAINT)
            for axle in (-Car.REAR, Car.FRONT):
                _paint(m, x + axle, y - sign * 0.30, 0.084, 0.79, YELLOW, 0.004)
                _paint(m, x + axle, y - sign * 0.48, 0.54, 0.05, YELLOW, 0.004)
    _number(
        m, 7, lambda u, v: (-2.94 + u * 0.91, 0.54 - v * 0.69, 0.003), PAINT, (0, 0, 1)
    )
    # Tapered brush marks from previous sets of slicks.
    for j in range(42):
        side = rng.choice((-1, 1))
        x, y = rng.uniform(-8, -0.45), 0.72 * side + rng.uniform(-0.18, 0.18)
        length = rng.uniform(0.25, 2.8)
        shade = 0x949391 + rng.randrange(10) * 0x010101
        width = rng.uniform(0.006, 0.036)
        pts = (
            (x, y),
            (x + length, y - 0.035),
            (x + length, y - 0.035 + width),
            (x, y + width),
        )
        m.face(shade, [(a, b, -0.0002 + 0.00004 * j) for a, b in pts], 0.06)


def _workshop(m, x, number, name, colour, rng):
    """Dark wall panels, work lights, shelving, spare parts and timing screens."""
    m.box((x, -10.2, 1.4), (BAY, 0.2, 2.8), 0x272E39)
    m.box((x, -8.15, 0.0), (BAY, 4.37, 0.024), 0x686E70)
    m.box((x, -8.1, 2.81), (BAY, 4.5, 0.15), 0x59656D)
    m.box((x - 3.13, -8.1, 1.42), (0.12, 4.5, 2.84), 0x424D59)
    m.box((x, -10.07, 1.67), (6.2, 0.07, 0.84), colour)
    _word(m, name, x, -10.027, 1.69, 1.88, 0.366, WHITE)
    for y in (-9.23, -7.02):
        for dx in (-1.47, 1.47):
            m.box((x + dx, y, 2.61), (1.85, 0.22, 0.087), ALLOY)
            for dy in (-0.061, 0.061):
                m.rod(
                    (x + dx - 0.87, y + dy, 2.54),
                    (x + dx + 0.87, y + dy, 2.54),
                    0.031,
                    STRIP,
                    shine=1,
                    caps=True,
                )
    m.box((x, -9.54, 0.47), (5.78, 0.85, 0.92), 0x313941)
    m.box((x, -9.53, 0.95), (5.90, 0.90, 0.067), ALLOY)
    for n in range(8):
        p = x + (n - 3.5) * 0.718
        m.box((p, -9.09, 0.48), (0.68, 0.042, 0.806), colour if n % 2 else STEEL)
        m.box((p, -9.05, 0.78), (0.37, 0.043, 0.022), ALLOY)
    if number in (7, 8, 11, 12):
        for dx in (-2.23, -1.59):
            p = x + dx
            m.box((p, -9.48, 1.21), (0.55, 0.60, 0.45), ALLOY)
            m.box((p, -9.165, 1.24), (0.48, 0.044, 0.33), INK)
            m.box((p, -9.138, 1.24), (0.426, 0.018, 0.29), 0x335057)
            for i in range(8):
                length = rng.uniform(0.12, 0.35)
                m.box(
                    (p - 0.18 + length / 2, -9.126, 1.34 - i * 0.028),
                    (length, 0.008, 0.009),
                    0x87BB9A,
                )
        for p in (x + 1.14, x + 2.76):
            m.box((p, -9.49, 1.63), (0.036, 0.52, 1.34), STEEL)
        for h in (0.99, 1.43, 1.87, 2.33):
            m.box((x + 1.95, -9.49, h), (1.63, 0.58, 0.04), ALLOY)
            if h < 2:
                for n in range(6):
                    k = rng.choice((0x775D44, RED, 0x82909B, INK, WHITE))
                    size = rng.uniform(0.10, 0.36)
                    m.box(
                        (x + 1.31 + n * 0.25, -9.51, h + size / 2),
                        (0.21, 0.46, size),
                        k,
                    )


def _garage(m, x, number, rng):
    team = team_for(number)
    name = _LABELS[team.code][0]
    colour = team.base if team.base != WHITE else 0x293D59
    trim = team.trim if colour != team.trim else GOLD
    _workshop(m, x, number, name, colour, rng)
    # Front returns and wear plates on the painted concrete piers.
    m.box((x - 3.1, -5.89, 1.38), (0.35, 0.57, 2.76), CONCRETE)
    m.box((x - 3.1, -5.588, 0.53), (0.35, 0.037, 1.06), colour)
    m.box((x - 3.1, -5.58, 1.1), (0.35, 0.046, 0.08), trim)
    _plate(m, number, x - 3.1, -5.55, 2.07, 0.28)
    height = 0.13 if number == 7 else rng.choice((0.29, 0.50, 0.77, 1.82))
    m.box((x + 0.1, -5.96, 2.78 - height / 2), (6.07, 0.075, height), 0x909A9A)
    for j in range(int(height / 0.081)):
        m.box((x + 0.1, -5.915, 2.72 - j * 0.081), (6, 0.018, 0.014), STEEL)
    m.box((x + 0.1, -5.91, 2.78 - height), (6, 0.078, 0.052), INK)
    # Cantilevered sign band, in the same inks and lettering as the nose.
    m.box((x, -5.33, 3.14), (BAY, 1.55, 0.86), colour)
    m.box((x, -4.54, 2.78), (BAY, 0.06, 0.084), trim)
    m.box((x, -4.535, 3.53), (BAY, 0.073, 0.061), ALLOY)
    _plate(m, number, x - 2.56, -4.54, 3.16, 0.44)
    _word(m, name, x - 0.46, -4.54, 3.16, 2.54, 0.44, WHITE)
    for j, col in enumerate((WHITE, trim, trim)):
        p = x + 1.68 + 0.36 * j
        m.face(
            col,
            [
                (p + u, -4.542, 3.16 + v)
                for u, v in ((0, -0.28), (0.25, -0.28), (0.58, 0.28), (0.33, 0.28))
            ],
            0.29,
            [(0, 1, 0)] * 4,
        )
    # Shaded upper gallery, mullions, and the building's sawtooth sunshades.
    m.box((x, -8.37, 3.65), (BAY, 7.86, 0.17), PAINT)
    m.box((x, -7.4, 4.55), (BAY, 3.14, 1.84), GLASS, 0.83)
    for j in range(8):
        p = x - 2.8 + j * 0.8
        m.box((p - 0.4, -5.79, 4.55), (0.056, 0.105, 1.82), ALLOY)
        m.box(
            (p, -5.81, 4.31),
            (0.75, 0.05, 1.16),
            rng.choice((0x435767, GLASS, 0x4B6171)),
            0.81,
        )
    m.box((x, -5.76, 4.91), (BAY, 0.11, 0.06), PAINT)
    m.box((x, -7.02, 5.51), (BAY, 5.26, 0.19), CONCRETE)
    m.box((x, -4.4, 5.51), (BAY, 0.15, 0.20), STEEL)
    for z in (4.17, 4.64):
        m.rod((x - 3.2, -4.63, z), (x + 3.2, -4.63, z), 0.027, ALLOY)
    for dx in (-3.2, -1.6, 0, 1.6):
        m.box((x + dx, -4.63, 4.17), (0.042, 0.042, 0.98), STEEL)


def _spare(m, x, y, angle, height=0.344):
    """A loose rear slick, complete with the Wren casting and sidewall paint."""
    v = wheel_mesh(False, vintage=True, number=7, servicing=True).copy()
    rotation = np.array(((cos(angle), -sin(angle)), (sin(angle), cos(angle))))
    for offset in (0, 3):
        v[:, offset : offset + 2] = v[:, offset : offset + 2] @ rotation.T
    v[:, :3] += (x, y, height)
    m.vertices.extend(v)


def _equipment(m):
    _chest(m, -4.66, RED)
    _air(m, -5.56, 1)
    _tyres(m, -3.55, -4.43)
    _spare(m, -3.76, -3.67, -0.29)
    _spare(m, -2.92, -3.53, -0.74)
    _cart(m, 0.18, -4.62, NAVY)
    _chest(m, 2.86, NAVY)
    _air(m, 2.03, -1)
    _bottles(m, 4.02)
    _tyres(m, 4.87, -4.32)
    for i, x in enumerate((-11.25, -16.6, -22.58, 10.91)):
        _tyres(m, x, -3.64)
        if i % 2:
            _bottles(m, x + 1.9)
            _air(m, x - 2.78, 1)
        else:
            _cart(m, x - 1.57, -4.82, RED)
            _chest(m, x + 2.45, STEEL)
    for x in (-0.79, 1.61):
        m.rod((x, -4.68, 0.01), (x, -4.68, 0.57), 0.103, RED, n=16, caps=True)
        m.ball((x, -4.68, 0.57), (0.103, 0.103, 0.068), RED)
        m.box((x, -4.68, 0.68), (0.19, 0.056, 0.068), INK)
        m.box((x, -4.58, 0.39), (0.11, 0.014, 0.16), WHITE)


def _pit_wall(m, rng):
    """The wall, timing rail, and a distant tree line across the main straight."""
    for x in range(-72, 73, 6):
        m.box((x, 7.65, 0.46), (5.99, 0.39, 0.92), CONCRETE)
        m.box((x, 7.65, 0.95), (6, 0.57, 0.074), INK)
        m.box((x, 7.43, 0.16), (6, 0.05, 0.22), NAVY)
        _word(
            m, "WREN" if abs(x) < 7 else "SONITEC", x, 7.444, 0.59, 1.9, 0.31, NAVY, -1
        )
        m.box((x, 9.6, 0.67), (6, 0.27, 1.34), 0x80878C)
        for dx in (-3, 0):
            m.box((x + dx, 9.6, 2.0), (0.052, 0.06, 1.48), STEEL)
        for z in (1.51, 2.06, 2.67):
            m.rod((x - 3, 9.6, z), (x + 3, 9.6, z), 0.017, STEEL)
    for i in range(41):
        x, y, z = (i - 20) * 3.7, rng.uniform(23, 32), rng.uniform(4, 8)
        m.rod((x, y, 0), (x, y, z), 0.23, 0x574D45)
        for j in range(6):
            p = (
                x + rng.uniform(-1.7, 1.7),
                y + rng.uniform(-1.8, 1.8),
                z + rng.uniform(-1, 1),
            )
            m.ball(
                p,
                (2.47, 2.37, 2.0),
                rng.choice((0x405741, 0x566545, 0x65754C)),
                0.03,
                7,
                4,
            )


def _approach(m, rng):
    """Footbridge and trees beyond the entry bend, visible looking down the lane."""
    for i in range(19):
        y = -22 + 3.1 * i
        x, h = rng.uniform(-98, -80), rng.uniform(5.0, 11.0)
        m.rod((x, y, -0.02), (x, y, h), 0.38, 0x564E49)
        m.ball((x, y, 1.36), (5, 4, 1.85), 0x536545, 0.06, 9, 5)
        for j in range(10):
            p = (x + rng.uniform(-2, 2), y + rng.uniform(-2, 2), h + rng.uniform(-2, 1))
            m.ball(
                p,
                (3.27, 2.94, 2.96),
                rng.choice((0x435C50, 0x65794E, 0x546F4A)),
                0.07,
                8,
                5,
            )
    # The service lane joins the straight around the end of this Armco.
    for i in range(7):
        x, y = -45.2 - i * 3, -2.81 + i * 1.82
        m.box((x, y, 0.51), (0.15, 0.15, 1.02), STEEL)
        if i:
            for z in (0.22, 0.50, 0.78):
                m.rod((x, y, z), (x + 3, y - 1.82, z), 0.138, ALLOY)
    for y in (-3.49, 8.7):
        m.box((-37, y, 2.48), (1.09, 0.54, 4.96), CONCRETE)
        m.box((-37, y, 0.48), (1.40, 0.86, 0.96), STEEL)
        for dy in (-1.21, 1.21):
            m.rod((-36.86, y, 3.08), (-36.86, y + dy, 4.72), 0.13, STEEL)
    m.box((-37, 2.55, 4.84), (2.42, 13.17, 0.31), STEEL)
    m.box((-35.84, 2.55, 5.72), (0.17, 13.17, 1.67), NAVY)
    m.box((-35.72, 2.55, 4.96), (0.11, 13.17, 0.10), GOLD)
    lettering(
        m,
        "ADELAIDE",
        WHITE,
        lambda u, v: (-35.72, 2.55 - 8.31 * u, 5.76 + 1.01 * v),
        (1, 0, 0),
    )
    for j in range(9):
        m.box((-36.1, -3.85 + 1.60 * j, 6.58), (0.071, 0.071, 1.29), STEEL)
    for z in (6.76, 7.21):
        m.box((-36.1, 2.55, z), (0.055, 12.85, 0.056), STEEL)


def paddock():
    """One metre-scale, non-indexed xyz/normal/sRGB/gloss triangle buffer."""
    m = _Mesh()
    rng = Random(1989)
    _concrete(m, rng)
    for i, number in enumerate(
        (24, 25, 26, 17, 18, 15, 16, 13, 14, 11, 12, 7, 8, 9, 10, 19, 20)
    ):
        _garage(m, (i - 11) * BAY - 2.46, number, rng)
    _equipment(m)
    _pit_wall(m, rng)
    _approach(m, rng)
    return m.finish()
