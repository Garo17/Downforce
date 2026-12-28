"""Rymill Park's island garden, tea kiosk and boat landing in circuit metres."""

import math
import random

import numpy as np
import pygame as pg

from .adelaide_pits import _panel
from .adelaide_streets import _roof
from .adelaide_trees import crown
from .goldstone import IVORY, _Site

_GREEN = 0x235843
_WOOD = 0x805939
_TILE = 0xA45339
_BED = (253, 202)


def paint_lakeside(plan, lake, island, border):
    """Blend the shallows into deeper pools around both banks, under the bridges."""
    origin = np.floor(lake.min(axis=0)).astype(int) - 12
    size = np.ceil(lake.max(axis=0)).astype(int) - origin + 12
    basin = pg.Surface(tuple(size))
    for shore, ink in ((lake, "white"), (island, "black")):
        pg.draw.polygon(basin, ink, np.rint(shore - origin).tolist())
    depth = pg.surfarray.array3d(pg.transform.gaussian_blur(basin, 7))[:, :, 0] / 255
    # Wind streaks run along the water, with shorter flecks on the crests.
    x, y = np.indices(size)
    ripple = np.sin(1.85 * y + 0.24 * x + 3 * np.sin(x * 0.14 + y * 0.31))
    glint = 17 * np.maximum(0, ripple) ** 5 * np.random.default_rng(1913).random(size)
    shallow = np.clip(2 * (1 - depth), 0, 1)
    water = (45, 97, 113) + shallow[..., None] * (40, 47, 23) + glint[..., None]
    patch = plan.ground.subsurface((*map(int, origin + border), *map(int, size)))
    pixels = pg.surfarray.pixels3d(patch)
    # Keep the stone edging, paths, bridge decks and adjoining creek untouched.
    wet = (pg.surfarray.array2d(basin) != 0) & (pixels[:, :, 2] > pixels[:, :, 1])
    pixels[wet] = water[wet]
    del pixels

    # A gravel loop off the bridge path, with two benches looking over the beds.
    centre = tuple(u + border for u in _BED)
    plan.line(((262, 191), (259, 196), (257, 198)), 3, (194, 176, 136))
    plan.line(((267, 200), (260, 202)), 3, (194, 176, 136))
    for radius, ink in ((8, (197, 176, 134)), (5, (78, 97, 45)), (3, (113, 137, 61))):
        pg.draw.circle(plan.ground, ink, centre, radius)


def _garden(mesh):
    rng = random.Random(1913)
    site = _Site(mesh, _BED, (0, 1))
    # Clipped outer hedge, alternating beds of flowers and a taller centre.
    for count, r, width, h, colours in (
        (26, 4.5, 0.78, 0.64, (0x315033, 0x53713B, 0x819947)),
        (18, 3.25, 0.82, 0.81, (0x83393C, 0xDB4744, 0xFFB28E)),
        (12, 2.05, 0.83, 0.77, (0x917125, 0xEEAF33, 0xFFE9AA)),
        (4, 0.63, 0.98, 1.72, (0x305B43, 0x579352, 0xB9CE6C)),
    ):
        for i in range(count):
            angle = math.tau * i / count
            x, y, _ = site.p(r * math.cos(angle), r * math.sin(angle), 0)
            crown(mesh, rng, x, y, width, -0.08, h, colours, distant=True)
    for dx, dy in ((-1, 0), (0, 1)):
        centre = site.p(8.1 * dx, 8.1 * dy, 0)[:2]
        seat = _Site(mesh, centre, (-dx, -dy))
        first = len(mesh.faces)
        for x in (-0.89, 0.89):
            seat.box(x, 0, 0, 0.12, 0.41, 0.45, _GREEN)
            seat.box(x, -0.21, 0.45, 0.1, 0.1, 0.54, _GREEN)
        seat.box(0, 0, 0.45, 2.32, 0.5, 0.08, _WOOD)
        for z in (0.68, 0.86):
            seat.box(0, -0.14, z, 2.32, 0.06, 0.14, _WOOD)
        mesh.foundation(first, *centre)


def _kiosk(site):
    box, mesh = site.box, site.mesh
    first = len(mesh.faces)
    box(0, -1, 0, 16, 8, 3.1, 0xC99D77)
    box(0, 3.1, 1, 12, 0.1, 1.6, 0x384D50)
    box(0, 3.33, 0.92, 12.4, 0.78, 0.11, _GREEN)
    for x in range(-6, 7, 2):
        box(x, 3.16, 1, 0.1, 0.09, 1.6, IVORY)
    for x in range(-8, 9, 4):
        box(x, 5.5, 0, 0.21, 0.21, 3.1, IVORY)
    _roof(site, 17, 12, 3.1, 2.8, _TILE)
    box(0, 0, 5.89, 9, 0.43, 0.17, 0xD58663)
    box(0, 6.34, 2.76, 17.6, 0.13, 0.34, _GREEN)
    for i in range(32):
        _panel(site, (i - 15.5) * 0.55, 6.42, 2.49, 0.55, 0.35, _GREEN if i % 2 else IVORY)
    box(0, 6.45, 2.37, 7.4, 0.14, 0.92, _GREEN)
    site.lettering("BOAT HIRE", (0, 6.54, 2.83), 0.122, (0, -0.091), IVORY)
    mesh.foundation(first, site.ox, site.oy)


def _table(site, x, y, colour):
    """Painted picnic tables shaded by striped canvas parasols."""
    mesh = site.mesh
    first = len(mesh.faces)
    site.box(x, y, 0, 0.1, 0.1, 2.57, IVORY)
    site.box(x, y, 0.74, 1.86, 0.85, 0.09, _GREEN)
    for side in (-1, 1):
        site.box(x + side * 0.61, y, 0, 0.13, 1.72, 0.46, _WOOD)
        site.box(x, y + side * 0.74, 0.46, 1.86, 0.32, 0.08, _WOOD)

    def point(i, r, z):
        a = i * math.tau / 10
        return site.p(x + r * math.cos(a), y + r * math.sin(a), z)

    for i in range(10):
        a, b = point(i, 1.55, 2.06), point(i + 1, 1.55, 2.06)
        ink = IVORY if i % 2 else colour
        mesh.quad(a, b, point(i + 1, 0.04, 2.55), point(i, 0.04, 2.55), ink)
        mesh.quad(a, b, point(i + 1, 1.55, 1.91), point(i, 1.55, 1.91), ink)
    mesh.foundation(first, *site.p(x, y, 0)[:2])


def _landing(site):
    """The jetty follows the bank. Deck posts double as mooring bollards."""
    box = site.box
    box(0, 34, 0.27, 18, 3, 0.25, 0xAC895D)
    for step in range(3):
        box(0, 8.5 + step * 0.4, 0, 3, 0.4, 0.13 * (step + 1), _WOOD)
    # Sample the sloping shore at the same stations for deck, posts and rails.
    for i in range(4):
        y = 9.5 + (i + 0.5) * 5.75
        box(0, y, 0.27, 3, 5.75, 0.25, 0x9B7B56 if i % 2 else 0xA48259)
        for x in (-1.46, 1.46):
            box(x, y, 1.46, 0.17, 5.75, 0.1, IVORY)
            box(x, y, 0.99, 0.1, 5.75, 0.09, _WOOD)
    for side in (-1, 1):
        for i in range(5):
            box(side * 1.46, 9.5 + i * 5.75, 0, 0.18, 0.18, 1.52, _WOOD)
        for u in (0.4, 5, 8.8):
            box(side * u, 35.4, 0, 0.27, 0.27, 0.91, _WOOD)
            box(side * u, 35.4, 0.91, 0.29, 0.29, 0.11, IVORY)
    hull = ((-0.8, -2), (0.8, -2), (0.78, 1), (0.07, 2.3), (-0.07, 2.3), (-0.78, 1))
    for x, ink in zip((-7, -2, 3, 7), (0xEEE3CA, 0x9C3828, 0xDBC08B, 0x3B5B7B), strict=True):
        base = [site.p(x + u, 38 + v, 0) for u, v in hull]
        rim = [(a, b, 0.41) for a, b, _ in base]
        site.mesh.rings(base, rim, ink)
        site.mesh.rings(rim, [site.p(x + 0.89 * u, 38 + 0.96 * v, 0.42) for u, v in hull], IVORY)
        box(x, 37.5, 0.05, 1.44, 2.84, 0.17, 0x725139)
        for v in (36.7, 38):
            box(x, v, 0.31, 1.55, 0.32, 0.1, ink)


def build_lakeside(mesh):
    _garden(mesh)
    site = _Site(mesh, (340, 250), (-1, 0))
    _kiosk(site)
    _landing(site)
    for side in (-1, 1):
        for x, y, colour in ((11, 3.4, 0xC93828), (14.4, 1.4, _GREEN), (10.6, -1.1, _GREEN)):
            _table(site, side * x, y, colour)
