"""Trackside intervention bays at Adelaide, in original survey metres."""

from math import cos, pi, sin

import numpy as np

from .adelaide_cranes import beam
from .goldstone import STEEL

# Each station is central between the four-metre fence uprights. The long
# stretch from the last right-hand post to the first spans the pit lane.
SITES = {
    42: -1,
    150: 1,
    326: -1,
    506: 1,
    690: -1,
    846: 1,
    994: -1,
    1134: 1,
    1282: -1,
    1462: 1,
    1606: -1,
    1762: 1,
    1918: -1,
    2070: 1,
    2250: -1,
    2398: 1,
    2546: -1,
    2686: 1,
    2842: -1,
    3018: 1,
    3170: -1,
    3330: 1,
    3482: 1,
    3522: -1,
}
SETBACK = 1.60
DECK = 0.24
_WIDTH, _DEPTH, _Y = 3.56, 1.68, -0.20
_RED, _WHITE, _INK = 0xCA1D1C, 0xFFF9E8, 0x192631
_DARK, _GOLD, _WOOD = 0x8C191A, 0xF9BD22, 0xCB9551


def floor(terrain, centre, front):
    """Height of the sill using the same four corners as the scenery mesh."""
    vx, vy = front
    corners = [
        (x, _Y + y)
        for x in (-_WIDTH / 2, _WIDTH / 2)
        for y in (-_DEPTH / 2, _DEPTH / 2)
    ]
    xy = np.asarray(centre + np.asarray(corners) @ ((vy, -vx), (vx, vy)), "f4")
    return DECK + max(terrain.sample(*centre), terrain.sample(*xy.T).max())


def _extinguisher(site, x, band):
    """Spare steel bottle, valve, squeeze lever and clipped black hose."""
    box = site.box

    def ring(z, r):
        return [
            site.p(x + r * cos(i * pi / 4), 0.12 + r * sin(i * pi / 4), z)
            for i in range(8)
        ]

    base = ring(0.62, 0.119)
    for z, r, paint in (
        (0.68, 0.119, _INK),
        (1.09, 0.119, _RED),
        (1.16, 0.119, band),
        (1.25, 0.119, _RED),
        (1.32, 0.058, _RED),
        (1.33, 0.036, _DARK),
    ):
        lip = ring(z, r)
        site.mesh.rings(base, lip, paint)
        base = lip
    box(x, 0.12, 1.32, 0.08, 0.064, 0.093, 0xB78135, 0.34)
    box(x - 0.052, 0.12, 1.39, 0.19, 0.047, 0.026, _INK)
    beam(site, (x + 0.02, 0.12, 1.42), (x - 0.132, 0.12, 1.47), 0.023, _RED)
    box(x, 0.235, 0.82, 0.105, 0.015, 0.197, _WHITE)
    box(x, 0.246, 0.95, 0.084, 0.012, 0.035, _INK)
    beam(site, (x + 0.03, 0.12, 1.36), (x + 0.139, 0.12, 1.299), 0.03, _INK)
    box(x + 0.145, 0.12, 0.96, 0.03, 0.03, 0.351, _INK)
    box(x + 0.145, 0.12, 0.8, 0.055, 0.047, 0.19, _INK)


def _equipment(site):
    box = site.box
    # Bottle cradle and two spare cylinders on the right of the access step.
    box(1.413, 0.12, DECK, 0.657, 0.4, 0.38, _INK)
    for x, band in ((1.245, _WHITE), (1.557, _GOLD)):
        _extinguisher(site, x, band)
    # A fire blanket dispenser with two pull tapes on the opposite upright.
    box(-1.427, -0.085, DECK, 0.51, 0.28, 1.36, _INK)
    box(-1.427, 0.127, 1.01, 0.45, 0.156, 0.54, _RED)
    box(-1.427, 0.21, 1.421, 0.434, 0.011, 0.082, _WHITE)
    for x in (-1.51, -1.344):
        box(x, 0.142, 0.84, 0.045, 0.021, 0.179, _WHITE)
        beam(site, (x, 0.219, 1.285), (x, 0.219, 1.145), 0.024, _WHITE)
        for d in (-1, 1):
            beam(site, (x, 0.219, 1.135), (x + 0.047 * d, 0.219, 1.204), 0.024, _WHITE)
    # Axe, long pry bar and retaining clips on the back of the bay.
    box(0, -0.788, 1.04, 0.96, 0.08, 1.01, 0x455357)
    beam(site, (-0.295, -0.697, 1.058), (-0.107, -0.697, 1.895), 0.045, _WOOD)
    beam(site, (-0.233, -0.697, 1.899), (0.015, -0.697, 1.85), 0.09, _RED)
    box(-0.234, -0.697, 1.845, 0.046, 0.09, 0.123, STEEL, 0.33)
    box(0.229, -0.696, 1.096, 0.038, 0.035, 0.829, STEEL, 0.28)
    beam(site, (0.229, -0.696, 1.92), (0.344, -0.696, 1.94), 0.035, STEEL)
    for z in (1.26, 1.674):
        box(0, -0.663, z, 0.73, 0.044, 0.055, _INK)


def _bay(site):
    box = site.box
    # The two personnel stand side by side with an unobstructed route out.
    box(0, _Y, 0, _WIDTH, _DEPTH, DECK, 0x6E797C)
    box(0, 0.625, DECK, 2.32, 0.19, 0.25, _INK)
    box(0, 0.687, DECK + 0.236, 2.33, 0.074, 0.017, _GOLD)
    box(0, -0.923, DECK, 3.36, 0.10, 1.02, _DARK)
    box(0, -0.923, 1.26, 3.36, 0.108, 0.077, STEEL)
    for x in (-1.647, 1.647):
        box(x, -0.915, DECK, 0.082, 0.082, 2.52, STEEL)
        beam(site, (x, -0.915, 1.946), (x, -0.194, 2.72), 0.058, _INK)
    # Shallow white sun hood with a red enamel fascia on its leading edge.
    box(0, -0.435, 2.732, 3.56, 1.183, 0.097, _WHITE)
    box(0, 0.106, 2.223, 3.48, 0.078, 0.522, _RED)
    site.lettering("FIRE", (0, 0.152, 2.485), 0.067, (0, -0.053), _WHITE)
    for sign in (-1, 1):
        for j in range(3):
            x = sign * (1.061 + j * 0.226)
            beam(
                site, (x, 0.147, 2.328), (x + 0.142 * sign, 0.147, 2.642), 0.059, _WHITE
            )
    _equipment(site)


def build_posts(grounds, site, wall):
    """Reserve the complete footprint before spectators are scattered."""
    for station, side in SITES.items():
        at = site(station, side * (wall(station, side) + SETBACK))
        first = len(grounds.mesh.faces)
        _bay(at)
        grounds.mesh.foundation(first, at.ox, at.oy)
        grounds.reserved.append((at.ox, at.oy, 2.1))
