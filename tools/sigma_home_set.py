"""Homecoming set. The front of Wren's box is shared with the earlier films.

The working bay behind that facade extends nine metres and has a clear
turn-in from the fast lane. All coordinates are in the driver's world.
"""

from math import pi
from random import Random

import numpy as np

from downforce.car_1989_mesh import _number
from downforce.car_mesh import _Mesh
from downforce.livery_1989 import lettering
from downforce.pit_apron import _air, _bottles, _cart, _chest, _paint, _tyres
from downforce.vehicle import Car
from tools import sigma_paddock as pad
from tools.sigma_exit import _gallery
from tools.sigma_paddock import (
    ALLOY,
    BAY,
    GOLD,
    INK,
    NAVY,
    PAINT,
    RED,
    STEEL,
    STRIP,
    WHITE,
)

X, STOP = -2.46, -9.36
TUBES = (-6.90, -9.10, -11.30, -13.50)
AQUA = 0x57DEDA
RUBBER = 0x29313B
PANEL = 0xAEB9BD


def _checks(m, origin, across, cell, columns, rows):
    x, y, z = origin
    dx, dy = across
    for i in range(columns):
        for j in range(rows):
            m.face(
                WHITE if (i + j) % 2 else 0x121822,
                [
                    (
                        x + cell * dx * (i + u - columns / 2),
                        y + cell * dy * (i + u - columns / 2),
                        z + cell * (j + v - rows / 2),
                    )
                    for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))
                ],
                0.14,
            )


def _front(m, rng):
    # Reuse the exact facade and balcony mesh. The old interior is scenery
    # just four metres deep and ends halfway through the parked car.
    room, building = _Mesh(), _Mesh()
    clone = Random()
    clone.setstate(rng.getstate())
    pad._workshop(room, X, 7, "WREN", NAVY, clone)
    pad._garage(building, X, 7, rng)
    m.vertices.extend(building.vertices[len(room.vertices) :])
    # Clip-on enamel nameboard. The chequer on its end matches the timing bridge.
    for sx in (-0.96, 0.96):
        m.rod((X + sx, -4.81, 2.65), (X + sx, -4.81, 2.81), 0.015, ALLOY)
    m.box((X, -4.81, 2.50), (2.45, 0.080, 0.392), INK)
    m.box((X, -4.76, 2.50), (2.407, 0.028, 0.362), WHITE)
    pad._word(m, "SIGMA", X + 0.186, -4.739, 2.5, 1.36, 0.236, NAVY)
    _checks(m, (X - 0.91, -4.737, 2.50), (1, 0), 0.075, 6, 4)
    m.box((X + 1.089, -4.741, 2.50), (0.20, 0.01, 0.36), GOLD)


def _floor(m, rng):
    # The playing surface is coplanar with the physical contact patch at z=0.
    _paint(m, X, -10.47, BAY, 9.07, 0x777F85, 0.0)
    for i in range(5):
        for j in range(8):
            _paint(
                m,
                X + (i - 2) * 1.25,
                -6.54 - 1.125 * j,
                1.244,
                1.119,
                0x899297 + rng.randrange(6) * 0x010101,
                0.00035,
            )
    _paint(m, X, -9.58, 2.86, 6.02, 0x48535C, 0.0007)
    for side in (-1, 1):
        for dx, w, c in ((1.46, 0.05, WHITE), (1.54, 0.093, GOLD)):
            _paint(m, X + side * dx, -9.58, w, 6.02, c, 0.001)
        for j in range(5):
            _paint(
                m,
                X + side * 0.72 + (j - 2) * 0.078,
                -9.48,
                0.076,
                5.80,
                0x394249 + abs(j - 2) * 0x070707,
                0.00125,
            )
        for axle in (STOP - Car.FRONT, STOP + Car.REAR):
            p = X + side * Car.HALF_TRACK
            for sign in (-1, 1):
                # L-shaped corners hand-painted just beyond the tyre.
                _paint(
                    m, p + side * 0.32, axle + sign * 0.37, 0.07, 0.193, PAINT, 0.0016
                )
                _paint(
                    m, p + side * 0.248, axle + sign * 0.432, 0.21, 0.07, PAINT, 0.0016
                )
            _paint(m, p + side * 0.29, axle, 0.86, 0.062, GOLD, 0.002)
            _paint(m, p, axle, 0.056, 0.49, GOLD, 0.002)
        for i in range(72):
            d = rng.uniform(-0.21, 0.21)
            _paint(
                m,
                X + side * Car.HALF_TRACK + d,
                rng.uniform(-11.65, -6.18),
                rng.uniform(0.004, 0.023),
                rng.uniform(0.048, 0.67),
                rng.choice((0x454C53, 0x434B52, 0x3B4146)),
                0.00142 + i * 0.000001,
                d * 0.06,
            )
    _paint(m, X, -12.55, 2.94, 0.082, WHITE, 0.002)
    _paint(m, X, -6.10, 5.89, 0.19, STEEL, 0.0015)
    for j in range(97):
        _paint(m, X + (j - 48) * 0.06, -6.10, 0.028, 0.159, RUBBER, 0.0021)
    for side in (-1, 1):
        for i in range(8):
            _paint(
                m,
                X + side * (1.54 + 0.18 * i),
                -6.42,
                0.094,
                0.20,
                GOLD,
                0.002,
                side * 0.108,
            )


def _building(m):
    m.box((X, -10.48, 2.865), (BAY, 9.09, 0.17), 0x647281)
    # White reflectors and warm zinc conduits above the car.
    for j in (-1, 0, 1):
        m.box((X + 2.48 * j, -10.46, 2.751), (0.090, 8.98, 0.058), STEEL)
    for y in TUBES:
        m.box((X, y, 2.723), (5.92, 0.045, 0.054), ALLOY)
        for p in (X - 1.36, X + 1.36):
            m.box((p, y, 2.657), (2.253, 0.254, 0.087), ALLOY)
            m.box((p, y, 2.611), (2.18, 0.217, 0.018), WHITE, 0.94)
            for dy in (-0.065, 0.065):
                m.rod(
                    (p - 1.08, y + dy, 2.58),
                    (p + 1.08, y + dy, 2.58),
                    0.026,
                    STRIP,
                    n=8,
                    caps=True,
                    shine=1.0,
                )
            for dx in (-1.095, 1.095):
                m.box((p + dx, y, 2.60), (0.038, 0.241, 0.104), STEEL)
    for s in (-1, 1):
        x = X + s * 3.06
        m.box((x + s * 0.04, -10.49, 1.39), (0.08, 9.06, 2.78), 0x626F7A)
        for i in range(6):
            yy = -6.75 - 1.5 * i
            m.box(
                (x - s * 0.016, yy, 1.39),
                (0.032, 1.492, 2.77),
                PANEL if i % 2 else 0xB4BEC3,
            )
        for z, h, c in (
            (0.50, 0.99, 0x304259),
            (1.06, 0.090, GOLD),
            (1.62, 0.96, NAVY),
            (2.148, 0.059, AQUA),
            (0.083, 0.154, RUBBER),
        ):
            m.box((x - s * 0.05, -10.49, z), (0.036, 8.95, h), c)
        for z in (2.25, 2.326):
            m.rod(
                (x - s * 0.11, -14.92, z), (x - s * 0.11, -6.13, z), 0.023, ALLOY, n=8
            )
        # Viewed from the work area, right on the wall is in the s*y direction.
        for text, y, w in (("WREN", -11.67, 2.42), ("SIGMA", -8.28, 1.93)):
            lettering(
                m,
                text,
                WHITE,
                lambda u, v, x=x, s=s, y=y, w=w: (
                    x - s * 0.076,
                    y + s * u * w,
                    1.64 + v * 0.385,
                ),
                (-s, 0, 0),
            )
        _number(
            m,
            7,
            lambda u, v, x=x, s=s: (
                x - s * 0.076,
                -10.0 + u * 0.67 * s,
                1.64 + v * 0.53,
            ),
            GOLD,
            (-s, 0, 0),
        )
        for y in (-6.16, -13.56):
            m.box((x - s * 0.11, y, 1.34), (0.12, 0.11, 2.68), ALLOY)
            m.box((x - s * 0.122, y, 0.48), (0.13, 0.17, 0.96), RUBBER)
            for z in (0.12, 0.33, 0.54, 0.75):
                m.box((x - s * 0.126, y, z), (0.14, 0.17, 0.096), GOLD)


def _bench(m, rng):
    m.box((X, -15.03, 1.39), (6.38, 0.16, 2.78), 0x424D58)
    m.box((X, -14.93, 1.95), (6.07, 0.12, 1.49), NAVY)
    for z, c in ((1.23, AQUA), (2.49, GOLD)):
        m.box((X, -14.857, z), (6.04, 0.037, 0.068), c)
    pad._plate(m, 7, X - 2.30, -14.833, 1.952, 0.54)
    pad._word(m, "WREN", X - 0.16, -14.852, 1.952, 2.916, 0.563, WHITE)
    _checks(m, (X + 2.274, -14.85, 1.95), (1, 0), 0.151, 7, 4)
    m.box((X, -14.257, 0.479), (5.91, 0.912, 0.938), INK)
    m.box((X, -14.25, 0.965), (6.04, 0.94, 0.065), ALLOY, 0.67)
    for i in range(8):
        x = X + (i - 3.5) * 0.728
        for j in range(3):
            z = 0.226 + j * 0.28
            m.box((x, -13.773, z), (0.70, 0.047, 0.263), NAVY if i > 1 else RED)
            m.box((x, -13.735, z + 0.073), (0.61, 0.033, 0.031), ALLOY, 0.72)
            m.box((x - 0.206, -13.742, z - 0.011), (0.127, 0.024, 0.052), WHITE)
    # A pair of period green-screen timing monitors and their keyboards.
    for j in range(2):
        x = X - 2.53 + 0.754 * j
        m.box((x, -14.32, 1.275), (0.684, 0.633, 0.529), 0xB5B7AA)
        m.box((x, -13.998, 1.311), (0.584, 0.029, 0.401), INK)
        m.box((x, -13.975, 1.311), (0.555, 0.031, 0.384), 0x1A3537)
        for k in range(9):
            length = rng.uniform(0.134, 0.341)
            z = 1.462 - k * 0.036
            m.box((x - 0.202, -13.953, z), (0.057, 0.009, 0.016), 0x78DFA1)
            m.box(
                (x - 0.119 + length * 0.5, -13.953, z),
                (length, 0.009, 0.014),
                0x81E3A4 if k != 2 else GOLD,
            )
        m.box((x, -13.933, 1.022), (0.555, 0.204, 0.046), STEEL)
        for a in range(11):
            for b in range(3):
                m.box(
                    (x + (a - 5) * 0.044, -13.938 + 0.05 * (b - 1), 1.055),
                    (0.039, 0.043, 0.020),
                    ALLOY,
                )
    for x in (X + 1.32, X + 2.82):
        m.box((x, -14.37, 1.66), (0.044, 0.49, 1.32), STEEL)
    for k in range(4):
        z = 1.02 + k * 0.405
        m.box((X + 2.07, -14.37, z), (1.52, 0.49, 0.042), ALLOY)
        if k < 3:
            for i in range(6):
                h = rng.uniform(0.155, 0.302)
                x = X + 1.49 + i * 0.228
                m.box(
                    (x, -14.35, z + 0.022 + h / 2),
                    (0.194, 0.245, h),
                    rng.choice((RED, INK, 0x6E9A9C, 0xA48455, STEEL)),
                )
                m.box((x, -14.223, z + 0.022 + h / 2), (0.123, 0.012, 0.058), PAINT)
    for x in (X - 1.09, X + 1.03):
        m.rod((x, -14.10, 1.0), (x, -14.10, 1.28), 0.055, RED, n=12, caps=True)
        m.rod((x, -14.10, 1.28), (x, -14.10, 1.33), 0.037, INK, n=12, caps=True)


def _equipment(m):
    for side in (-1, 1):
        # Inset cabinets flanking the bay. Their drawer fronts face inward.
        shelf = _Mesh()
        _chest(shelf, 0, RED if side < 0 else NAVY)
        _bottles(shelf, 1.28)
        _air(shelf, -1.20, -1)
        v = shelf.finish().copy()
        v[:, 1] += 3.93
        for col in (0, 3):
            v[:, [col, col + 1]] = v[:, [col + 1, col]] * (-side, side)
        v[:, :2] += (X + side * 2.58, -8.15 if side < 0 else -11.69)
        m.vertices.extend(v)
    for x, y, s in ((X - 2.64, -12.49, 1), (X + 2.57, -7.23, -1)):
        _tyres(m, x, y)
        pad._spare(m, x + s * 0.181, y - 0.763, s * pi * 0.47)
    _cart(m, 1.45, -4.66, NAVY)
    _air(m, 2.64, 1)
    _bottles(m, 4.10)
    _chest(m, 5.31, NAVY)
    for x in (-16.87, -23.52, -30.11, -42.41, 9.48):
        _tyres(m, x, -3.72)
        _cart(m, x + 0.14, -4.76, RED)
        _air(m, x - 1.05, -1)
        _chest(m, x - 2.52, STEEL)
        _bottles(m, x + 1.46)


def _finish(m):
    for y in (-2.73, 7.83):
        _checks(m, (-35.704, y, 5.74), (0, -1), 0.318, 6, 4)
    # A double-supported amber indicator board angled towards the pit straight.
    panel = _Mesh()
    panel.box((0, 0, 0), (2.72, 0.13, 0.895), INK)
    panel.box((0, 0.073, 0), (2.60, 0.032, 0.749), 0x191B23)
    for z in (-0.409, 0.409):
        panel.box((0, 0.071, z), (2.694, 0.034, 0.06), ALLOY)
    first = len(panel.vertices)
    lettering(
        panel,
        "FINISH",
        0xFFB936,
        lambda u, v: (u * 2.33, 0.098, v * 0.501),
        (0, 1, 0),
        slant=0,
    )
    p = panel.finish().copy()
    p[first:, 9] = 1.6
    c, s = 0.28, 0.96
    for col in (0, 3):
        p[:, col : col + 2] = p[:, col : col + 2] @ np.array(((-c, -s), (s, -c)))
    p[:, :3] += (-22, 7.90, 2.65)
    m.vertices.extend(p)
    for pos in (-0.26, 0.26):
        m.box((-22 - pos * c, 7.90 - pos * s, 1.58), (0.086, 0.104, 1.35), STEEL)
        m.rod(
            (-22 - pos * c, 7.90 - pos * s, 1.51),
            (-22 - pos * c * 3.54, 7.90 - pos * s * 3.54, 2.23),
            0.045,
            STEEL,
        )


def garage():
    """Non-indexed triangles, xyz / normal / sRGB / gloss."""
    m = _Mesh()
    rng = Random(1989)
    pad._concrete(m, rng)
    for i, n in enumerate(
        (24, 25, 26, 17, 18, 15, 16, 13, 14, 11, 12, 7, 8, 9, 10, 19, 20)
    ):
        if n == 7:
            _front(m, rng)
        else:
            pad._garage(m, X + (i - 11) * BAY, n, rng)
    pad._pit_wall(m, rng)
    pad._approach(m, rng)
    # A second line of undergrowth in the distance closes the bright
    # gaps below the canopies in the low, long-lens arrival shot.
    grove = Random(1907)
    m.box((-99, 2.28, 2.70), (1.8, 82, 5.6), 0x394938, 0.045)
    for j in range(27):
        m.ball(
            (grove.uniform(-96, -90), -34 + j * 2.93, grove.uniform(2.4, 4.7)),
            (4.8, 4.1, grove.uniform(2.2, 4.0)),
            grove.choice((0x4D654C, 0x657647, 0x3D523E)),
            0.04,
            8,
            5,
        )
    _finish(m)
    _building(m)
    _floor(m, rng)
    _bench(m, rng)
    _equipment(m)
    fans = _Mesh()
    _gallery(fans, rng, 1)
    grandstand = fans.finish().copy()
    grandstand[:, :2] -= (61.0, 2.15)
    return np.concatenate((m.finish(), grandstand))
