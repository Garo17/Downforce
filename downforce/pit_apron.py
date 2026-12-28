"""The 1989 pit lane, with the working stall at the origin and traffic along +X."""

from itertools import pairwise
from math import cos, sin, tau
from random import Random

from . import pit_lines, pit_surface
from .car_1989_mesh import NAVY, _number
from .car_mesh import _circle, _Mesh
from .livery_1989 import lettering
from .vehicle import Car

_CREAM, _GOLD, _RED = 0xF9EDCA, 0xF3AE30, 0xC2452B
_INK, _STEEL, _ALLOY = 0x212831, 0x85929B, 0xBFC5C4
_GARAGES = (
    ("SCALA", 0x1C5673),
    ("FALCO", 0xB02035),
    ("DELTA", 0x315A3F),
    ("RIVIERA", 0x237A8B),
    ("CASH", 0x23344C),
    ("CURVA", 0x9C2940),
    ("FOSSIL", 0xD6482C),
    ("TORO", 0x087253),
    ("WREN", NAVY),
    ("VELA", 0xBB251E),
    ("SOTTO", 0x165097),
    ("CRUDE", 0x59315E),
    ("PMS", 0x303575),
    ("RIVIERA", 0x106E84),
    ("ALTA", 0x32416E),
    ("STRADA", 0xAE243E),
    ("SERRA", 0x1B7461),
)


def garage(index, livery):
    if index:
        return _GARAGES[index + 8]
    return ("WREN" if livery == NAVY else "PITS"), livery


def _paint(m, x, y, width, depth, colour, z=0.003, skew=0, *, finish=pit_surface.PAINT):
    """A flat marking, optionally raked in the direction of travel."""
    m.face(
        colour,
        [
            (x + i * width / 2 + j * skew / 2, y + j * depth / 2, z)
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ],
        finish,
    )


def _concrete(m):
    # A continuous backing shows through the saw cuts, even in a low shot.
    _paint(m, 0, 0, 204, 32, 0x666A6B, -0.008, finish=0.07)
    for x in range(-100, 101, 4):
        for y in (-3, -1, 1, 3):
            shade = (x // 4 * 17 + y * 5) % 7
            # A lighter garage slab meets the darker lane under the car.
            slab = 0xB3B3AE if y < 0 else 0x9C9FA2
            _paint(m, x, y, 3.986, 1.987, slab + shade * 0x010101, -0.001, finish=pit_surface.CONCRETE)
    for side in (-1, 1):
        for x in range(-100, 101, 2):
            _paint(m, x, side * 2.40, 1.13, 0.096, 0xE9B74F)
    _paint(m, 0, -4.10, 204, 0.19, 0x464D50, -0.002)
    # A tarred, rubbered-in fast lane with double white separation lines.
    _paint(m, 0, 5.55, 204, 3.92, 0x4F555B, 0, finish=pit_surface.TARMAC)
    for y in (3.65, 3.91, 6.96):
        _paint(m, 0, y, 204, 0.10, _CREAM)
    for x in range(-99, 102, 6):
        _paint(m, x, 7.22, 2.4, 0.21, 0xDFA648)
    _paint(m, 0, -7.5, 204, 6.96, 0x817E75, -0.003, finish=pit_surface.CONCRETE)


def _wheel_station(m, axle, side):
    """Painted wheel target and a shallow, ribbed pad under the gunner's right knee."""
    hub = side * Car.HALF_TRACK
    for width, ink, z in ((0.092, _INK, 0.002), (0.037, 0xF6F6EE, 0.003)):
        for sign in (-1, 1):
            _paint(m, axle + sign * 0.38, hub, width, 0.55 + width, ink, z)
            _paint(m, axle, hub + sign * 0.275, 0.76, width, ink, z)
    _paint(m, axle, hub, 0.064, 0.44, _GOLD)
    # Left and right crews face each other. Rear slicks are wider, so
    # those two gun operators kneel further from the centreline.
    x = axle - side * 0.16
    y = side * (1.49 if axle > 0 else 1.54)
    m.box((x, y, 0.002), (0.32, 0.37, 0.006), _INK, 0.04)
    for i in range(-4, 5):
        _paint(m, x, y + 0.036 * i, 0.27, 0.017, 0x3A3E42, 0.006, finish=0.07)


def _stall(m, x, colour, delivery=False):
    # Neighbouring boxes are set back from the through lane.
    centre = -1.08 if x else 0
    for side in (-1, 1):
        if x:
            _paint(m, x + 0.04, centre + side * 1.1, 4.48, 0.062, _CREAM)
            for end in (-2.2, 2.28):
                _paint(m, x + end, centre + side * 0.946, 0.066, 0.34, _CREAM, 0.004)
        for axle in (-Car.REAR, Car.FRONT):
            if x:
                _paint(m, x + axle, centre + side * Car.HALF_TRACK, 0.075, 0.50, _GOLD)
            else:
                _wheel_station(m, axle, side)
    if x:
        # Direction arrows and paired edge ticks are spaced one stall apart.
        _paint(m, x - 0.15, 1, 1.56, 0.16, 0xDFDAC5)
        for side in (-1, 1):
            _paint(m, x + 0.47, 1 + side * 0.205, 0.30, 0.41, 0xDFDAC5, 0.004, -side * 0.58)
        for dx in (-0.23, 0.23):
            _paint(m, x + 5.50 + dx, 2.24, 0.13, 0.51, _CREAM, skew=-0.26)

    # Painted concrete barrier behind the equipment. Keep the near side open
    # for the reverse angles and leave a clear passage behind the gun crews.
    width = 5.78 if delivery else 12
    m.box((x, -4.48, 0.36), (width - 0.01, 0.34, 0.72), colour, 0.1)
    m.box((x, -4.48, 0.755), (width, 0.39, 0.07), _CREAM, 0.12)
    m.box((x, -4.30, 0.60), (width - 0.01, 0.023, 0.065), _GOLD)
    for dx, paint in ((-0.23, _CREAM), (0.11, _GOLD)):
        u = x + dx
        m.face(
            paint,
            [(u + i, -4.305, z) for i, z in ((0, 0.06), (0.26, 0.06), (0.55, 0.55), (0.29, 0.55))],
            0.12,
            [(0, 1, 0)] * 4,
        )


def _chest(m, x, paint):
    """Roll cabinet with contrasting drawer fronts, runners and push handle."""
    for dx in (-0.46, 0.46):
        m.box((x + dx, -3.93, 0.075), (0.14, 0.37, 0.15), _INK)
    m.box((x, -3.93, 0.48), (1.20, 0.58, 0.70), _INK)
    for z in (0.24, 0.41, 0.58, 0.75):
        m.box((x, -3.63, z), (1.14, 0.04, 0.15), paint)
        m.box((x, -3.60, z + 0.032), (0.92, 0.03, 0.027), _ALLOY)
    m.box((x, -3.93, 0.85), (1.24, 0.61, 0.06), _STEEL)
    m.box((x + 0.65, -3.93, 0.76), (0.14, 0.43, 0.04), _ALLOY)


def _tyres(m, x, y=-3.91):
    """Stacked spares with the top wheel face visible from the grandstand."""
    for low, high, radius, colour in (
        (0, 0.295, 0.34, _INK),
        (0.295, 0.311, 0.316, 0x11181D),
        (0.311, 0.606, 0.34, _INK),
        (0.606, 0.620, 0.188, _ALLOY),
        (0.620, 0.624, 0.163, _INK),
        (0.624, 0.645, 0.053, _STEEL),
    ):
        m.rod((x, y, low), (x, y, high), radius, colour, n=12, caps=True, shine=0.14)
    for c, s in _circle(5):
        m.rod((x, y, 0.625), (x + c * 0.164, y + s * 0.164, 0.625), 0.014, _STEEL, n=4)
    for dz in (0.11, 0.42):
        m.box((x, y + 0.338, dz), (0.062, 0.009, 0.021), _GOLD)


def _bottles(m, x):
    """A pair of air bottles strapped to a small trolley."""
    m.box((x, -3.93, 0.06), (0.75, 0.45, 0.12), _INK)
    for dx in (-0.17, 0.17):
        p = x + dx
        m.rod((p, -3.93, 0.12), (p, -3.93, 0.91), 0.14, _STEEL, n=10, caps=True)
        m.rod((p, -3.93, 0.91), (p, -3.93, 1.00), 0.09, _CREAM, n=8, caps=True)
        m.box((p, -3.93, 1.04), (0.13, 0.08, 0.08), _RED)
    m.box((x, -3.79, 0.62), (0.64, 0.04, 0.082), _INK)


def _sign(m, x, y, z, size, name, colour, side=1):
    lettering(
        m,
        name,
        colour,
        lambda u, v: (x + side * u * size * len(name) * 0.93, y, z + v * size),
        (0, side, 0),
    )


def _garage(m, i, x, name, colour, *, tool_wall=True):
    """Recessed pairs of roller doors under a common stepped fascia."""
    for dx in (-3, 3):
        h = (0.36, 0.88, 0.48, 1.69)[(i + dx // 3) % 4]
        m.box((x + dx, -10.14, 1.4), (5.9, 0.18, 2.8), 0x222933)
        m.box((x + dx, -8.48, 2.73 - h / 2), (5.76, 0.08, h), 0x899194)
        for n in range(int(h / 0.18)):
            m.box((x + dx, -8.427, 2.64 - 0.18 * n), (5.73, 0.03, 0.034), 0x59636C)
        m.box((x + dx, -9.48, 0.57), (2.55, 0.79, 1.14), 0x364453)
        m.box((x + dx, -9.48, 1.16), (2.6, 0.81, 0.075), _STEEL)
    for dx in (-5.88, 0):
        m.box((x + dx, -9.28, 1.4), (0.24, 2.16, 2.8), 0xBAC2BE)
        m.box((x + dx, -8.18, 0.43), (0.25, 0.08, 0.86), colour)
    m.box((x, -9.29, 3.05), (11.99, 2.93, 0.72), colour)
    m.box((x, -9.27, 3.46), (12, 3.08, 0.10), 0xD9DAD1)
    m.box((x, -7.82, 2.74), (11.99, 0.02, 0.065), _GOLD)
    for dx in (-3, 3):
        _sign(m, x + dx, -7.81, 3.08, 0.41, name, _CREAM)
    number = (i + 6) % len(_GARAGES) + 1
    _number(m, number, lambda u, v: (x + u * 0.69, -7.81, 3.08 + v * 0.50), _CREAM, (0, 1, 0))
    # Smaller graphics on the tool wall remain in frame during a stop.
    if not tool_wall:
        return
    _sign(m, x + 1.56, -4.29, 0.303, 0.235, name, _CREAM)
    _number(
        m, number, lambda u, v: (x - 0.94 + u * 0.47, -4.29, 0.30 + v * 0.35), _CREAM, (0, 1, 0)
    )


def _rail(m, x, name, colour):
    """Trackside pit counter and spectators looking across the outer straight."""
    m.box((x, 7.59, 0.39), (11.99, 0.32, 0.78), 0xD3D3C5)
    m.box((x, 7.59, 0.81), (12, 0.48, 0.065), 0x36404A)
    m.box((x, 7.42, 0.15), (11.99, 0.04, 0.17), colour)
    for dx in (-3, 3):
        _sign(m, x + dx, 7.405, 0.48, 0.328, name, colour, -1)
    m.box((x, 9.18, 0.48), (12, 0.19, 0.96), 0x757F87)
    _paint(m, x, 10.75, 12, 2.81, 0x454B4F, -0.002, finish=0.07)
    rng = Random(int(x) + 88)
    for row in range(3):
        y, z = 12.74 + row * 0.93, 0.66 + row * 0.41
        m.box((x, y, z * 0.5), (12, 0.95, z), 0x858889)
        for j in range(13):
            p = x - 5.43 + j * 0.89 + rng.uniform(-0.05, 0.05)
            top = z + rng.uniform(0.56, 0.8)
            shirt = rng.choice((_CREAM, _RED, 0x488498, 0xEBAC36, colour, 0xEBEDE6))
            m.face(
                shirt,
                [
                    (p - 0.21, y, z),
                    (p + 0.21, y, z),
                    (p + 0.25, y - 0.16, top),
                    (p - 0.25, y - 0.16, top),
                ],
            )
            m.face(
                0xC5936F,
                [
                    (p - 0.10, y - 0.16, top),
                    (p + 0.10, y - 0.16, top),
                    (p + 0.11, y - 0.16, top + 0.23),
                    (p - 0.11, y - 0.16, top + 0.23),
                ],
            )
    for h in (0.82, 1.31):
        m.box((x, 12.15, h), (12, 0.044, 0.044), _STEEL)
    for dx in (-5, -1, 3):
        m.box((x + dx, 12.15, 0.68), (0.046, 0.046, 1.36), _STEEL)


def _supply(m, x):
    """Two horizontal air bottles, chocks, regulator and line up to the reel."""
    brass = 0xB58942
    for y in (-4.02, -3.71):
        for dx in (-0.49, 0.49):
            m.box((x + dx, y, 0.054), (0.083, 0.30, 0.108), _INK)
        m.rod((x - 0.69, y, 0.188), (x + 0.64, y, 0.188), 0.135, 0xD6DFD6, n=16, caps=True)
        for dx in (-0.48, 0.45):
            m.rod((x + dx, y, 0.188), (x + dx + 0.04, y, 0.188), 0.139, _STEEL, n=16)
        m.rod((x + 0.64, y, 0.188), (x + 0.71, y, 0.188), 0.068, _ALLOY, caps=True)
        m.rod((x + 0.71, y, 0.188), (x + 0.79, y, 0.188), 0.026, brass, n=6, caps=True)
    m.rod((x + 0.77, -4.02, 0.188), (x + 0.77, -3.71, 0.188), 0.015, brass)
    m.rod((x + 0.77, -3.71, 0.188), (x + 0.77, -3.71, 0.33), 0.016, brass)
    m.rod((x + 0.77, -3.74, 0.33), (x + 0.77, -3.68, 0.33), 0.067, _INK, caps=True)
    m.rod((x + 0.77, -3.68, 0.33), (x + 0.77, -3.674, 0.33), 0.057, _CREAM, caps=True)
    m.rod((x + 0.77, -3.67, 0.33), (x + 0.74, -3.67, 0.36), 0.005, _RED)
    feed = [
        (x + 0.77, -4.02, 0.188),
        (x + 0.72, -4.06, 0.41),
        (x + 0.54, -4.10, 0.52),
        (x + 0.14, -4.14, 0.57),
        (x + 0.04, -4.14, 0.72),
        (x + 0.04, -4.14, 1.82),
        (x + 0.04, -3.88, 2.10),
    ]
    for a, b in pairwise(feed):
        m.rod(a, b, 0.016, _INK, n=6)


def _air(m, x, side=None):
    """Air reel with either a working boom or a parked hose and coupling."""
    m.box((x, -4.19, 1.16), (0.058, 0.068, 2.32), _STEEL)
    m.box((x, -3.96, 2.30), (0.069, 0.54, 0.074), _ALLOY)
    m.rod((x, -4.15, 1.84), (x, -3.89, 2.27), 0.022, _STEEL)
    m.rod((x - 0.088, -3.80, 2.11), (x + 0.088, -3.80, 2.11), 0.17, _INK, n=12, caps=True)
    for s in (-1, 1):
        m.rod(
            (x + 0.084 * s, -3.80, 2.11), (x + 0.103 * s, -3.80, 2.11), 0.19, _GOLD, n=12, caps=True
        )
    if side is None:
        _supply(m, x)
        pit_lines.boom(m, x)
        return
    path = [(x, -3.64, 2.11), (x + 0.02 * side, -3.63, 1.74)]
    for i in range(25):
        a = i * tau / 12
        path.append((x + 0.061 * cos(a), -3.73 + 0.067 * sin(a), 1.63 - 0.026 * i))
    path += [
        (x + 0.08 * side, -3.66, 0.36),
        (x + 0.12 * side, -3.67, 0.104),
        (x + 0.24 * side, -3.69, 0.019),
    ]
    for i in range(18):
        a = -tau * 0.25 + i * tau / 15
        path.append(
            (
                x + side * (0.73 + 0.30 * cos(a)),
                -3.82 + 0.14 * sin(a),
                0.016 + max(0, 0.04 - 0.012 * abs(i - 15)),
            )
        )
    path.append((x + 1.47 * side, -3.63, 0.024))
    for a, b in pairwise(path):
        m.rod(a, b, 0.016, _INK, n=5, shine=0.15)
    m.rod(path[-1], (x + 1.57 * side, -3.615, 0.024), 0.023, _ALLOY, caps=True)


def _cart(m, x, y, colour):
    for side in (-1, 1):
        for sign in (-1, 1):
            k = x + sign * 0.51
            t = y + side * 0.246
            m.rod((k, t - 0.042, 0.087), (k, t + 0.042, 0.087), 0.087, _INK, n=8, caps=True)
            m.box((k, t, 0.48), (0.04, 0.04, 0.71), _STEEL)
    for z in (0.20, 0.82):
        m.box((x, y, z), (1.20, 0.62, 0.067), colour)
    m.box((x, y, 0.385), (0.83, 0.53, 0.30), 0x343E49)
    m.box((x + 0.15, y, 0.97), (0.52, 0.33, 0.23), _RED)
    m.box((x + 0.15, y, 1.095), (0.55, 0.35, 0.033), _ALLOY)
    m.rod((x - 0.46, y - 0.10, 0.89), (x - 0.26, y + 0.12, 0.89), 0.036, _INK, caps=True)


def apron89(livery, *, adelaide=False, parody=False, delivery=False):
    """One static batch extending beyond the approach and exit camera frusta."""
    m = _Mesh()
    _concrete(m)
    for reel in pit_lines.BOOMS:
        _air(m, reel)
    if adelaide:
        from .adelaide_ads import EDS
        from .adelaide_parody import PMS

        sponsor = PMS if parody else EDS
    for i in range(-8, 9):
        x = 12 * i
        name, colour = garage(i, livery)
        if adelaide:
            name, sign_colour = sponsor.heading, int(sponsor.paper, 16)
        else:
            sign_colour = colour
        _garage(m, i, x, name, sign_colour)
        _rail(m, x, name, sign_colour)
        _stall(m, x, colour, delivery and not i)
        if delivery and not i:
            # Leave both doorways clear for the two cars' tyre trolleys.
            _chest(m, -2.14, _RED)
            continue
        offset = (3.71, -2.52, 3.49)[i % 3]
        _chest(m, x + offset, _RED if i % 2 == 0 else colour)
        if i % 3 == 1:
            _bottles(m, x + 3.56)
        else:
            _tyres(m, x - 3.46)
        if i:
            _tyres(m, x + (1.32 if i % 2 else -1.32), -1.91)
            _cart(m, x - 4.60, -2.30, colour)
        else:
            _cart(m, -2.5, -3.94, _RED)
        if i and i % 2 == 0:
            _air(m, x + 2.78, -1)
            _air(m, x - 1.64, 1)
    return m.finish()
