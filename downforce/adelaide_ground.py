"""Leaf litter, contact shade and unmown grass beneath Adelaide's trees."""

import math
import random
from itertools import chain

import numpy as np
import pygame as pg

from .adelaide_surrounds import BORDER, district
from .adelaide_tussocks import CLIPPED, add_tussock
from .track import PX_PER_M


def _sites(plan, park_trees):
    return chain(((x, y, r) for x, y, r, _ in plan.trees), park_trees)


def _turf(r, g, b):
    # The November turf is yellow-green. Leave the blue-green sports fields,
    # banks, paths, buildings and paved shoulders in the district plan alone.
    green = ((r > g - 14) & (r < g + 31)) | (g - b > 75)  # Rymill Park island
    return (g - b > 42) & green & (g > 100) & (g < 170)


def _clear(track, plan, x, y):
    i, j = round(x * 2), round(y * 2)
    if not (3 <= i < track.cells.shape[1] - 3 and 3 <= j < track.cells.shape[0] - 3):
        return False
    if track.cells[j - 3 : j + 4, i - 3 : i + 4].any():
        return False
    # Check the spread of the blades against the one-metre plan.
    px, py = round(x) + BORDER, round(y) + BORDER
    return all(
        _turf(*plan.ground.get_at((px + dx, py + dy))[:3])
        for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))
    )


def _fallen_leaves(grounds, plan, rng, x, y, radius):
    """Small, curling eucalyptus leaves visible in close trackside shots."""
    for _ in range(3):
        angle = rng.random() * math.tau
        d = rng.uniform(0.9, radius * 0.53)
        a, b = x + d * math.cos(angle), y + d * math.sin(angle)
        if not _clear(grounds.track, plan, a, b):
            continue
        for _ in range(rng.randint(3, 7)):
            u, v = a + rng.uniform(-0.52, 0.52), b + rng.uniform(-0.52, 0.52)
            t = rng.random() * math.tau
            length = rng.uniform(0.085, 0.18)
            dx, dy = length * math.cos(t), length * math.sin(t)
            grounds.mesh.quad(
                (u - dx, v - dy, 0.022),
                (u + dy * 0.32, v - dx * 0.32, 0.016),
                (u + dx, v + dy, 0.046),
                (u - dy * 0.18, v + dx * 0.18, 0.025),
                rng.choice((0xAB743E, 0xDBB365, 0x977348, 0xC49B54, 0x86623C)),
            )


def _verge_grass(grounds):
    """Thin unmown fringes at the wall and scattered tufts on the cut verge."""
    from .adelaide import cross_sections, half_widths

    track = grounds.track
    road, normal, gaps = cross_sections(track)
    half = half_widths()
    rng = random.Random(1953)
    # Grass runs either side of the Victoria Park circuit. Leave breaks
    # at the pit lane, gravel traps, kerbs, painted islands and street joins.
    for side, gap, runs in (
        (
            -1,
            gaps[0],
            ((-268, 177), (260, 301), (2978, 3055), (3111, 3227), (3350, 3409)),
        ),
        (1, gaps[1], ((244, 301), (3000, 3098), (3129, 3241), (3337, 3421))),
    ):
        for start, end in runs:
            for i in range(start, end):
                if gap[i] < 1.55:
                    continue
                nx, ny = normal[i] * side
                for j in range(rng.randint(2, 5)):
                    fringe = j < 2
                    d = (
                        gap[i] - rng.uniform(0.48, 0.76)
                        if fringe
                        else rng.uniform(0.77, gap[i] - 0.78)
                    )
                    along = rng.uniform(-0.5, 0.5)
                    x = road[i, 0] + nx * (half[i] + d) + ny * along
                    y = road[i, 1] + ny * (half[i] + d) - nx * along
                    angle = rng.uniform(-1.1, 1.1)
                    width = (
                        rng.uniform(0.12, 0.29) if fringe else rng.uniform(0.07, 0.17)
                    )
                    u = width * (ny * math.cos(angle) + nx * math.sin(angle))
                    v = width * (ny * math.sin(angle) - nx * math.cos(angle))
                    height = (
                        rng.uniform(0.066, 0.14)
                        if fringe
                        else rng.uniform(0.035, 0.078)
                    )
                    ink = rng.choice((0x88924D, 0x8E984C, 0xADA354, 0x677C36, 0x93944D))
                    # A diagonal can cross the corner of a wall cell even
                    # with both ends on grass. Include room for wind sway.
                    w, h = abs(u) + 0.02, abs(v) + 0.02
                    x0, x1 = int((x - w) * PX_PER_M), int((x + w) * PX_PER_M)
                    y0, y1 = int((y - h) * PX_PER_M), int((y + h) * PX_PER_M)
                    if track.cells[y0 : y1 + 1, x0 : x1 + 1].any():
                        continue
                    grounds.mesh.spray(
                        (x - u, y - v, -0.012),
                        (x + u, y + v, -0.012),
                        (x + u, y + v, height),
                        (x - u, y - v, height * 0.86),
                        ink,
                        CLIPPED,
                    )


def add_grass(grounds, park_trees):
    """Plant loose colonies with gaps between them, on the actual terrain."""
    track, mesh = grounds.track, grounds.mesh
    _verge_grass(grounds)
    plan = district(track)
    rng = random.Random(1976)
    leaves = random.Random(1991)
    for x, y, radius in _sites(plan, park_trees):
        if not (0 < x < track.width and 0 < y < track.height):
            continue
        _fallen_leaves(grounds, plan, leaves, x, y, radius)
        for _ in range(rng.randint(1, 4)):
            angle = rng.random() * math.tau
            d = rng.uniform(1.1, radius * 1.15)
            a, b = x + d * math.cos(angle), y + d * math.sin(angle)
            dry = rng.random() < 0.42
            size = rng.uniform(0.69, 1.43)
            for _ in range(rng.randint(2, 5)):
                u, v = rng.gauss(a, 0.48), rng.gauss(b, 0.48)
                if (u - x) ** 2 + (v - y) ** 2 < 0.65**2:
                    continue
                if _clear(track, plan, u, v):
                    add_tussock(mesh, rng, u, v, size * rng.uniform(0.68, 1.18), dry)


def _litter(ppm, radius, rng):
    """Bake a small irregular patch of soil, bark and scattered dry leaves."""
    n = math.ceil(radius * ppm)
    x, y = np.mgrid[-n : n + 1, -n : n + 1].astype("f4") / ppm
    d = np.hypot(x, y)
    phase = rng.uniform(0, math.tau, 4)
    drift = (
        np.sin(x * 1.7 + phase[0]) * np.cos(y * 1.3 + phase[1])
        + 0.5 * np.sin(x * 3.1 + y * 2.3 + phase[2])
        + 0.35 * np.cos(y * 4.7 + phase[3])
    )
    scatter = rng.random(d.shape, dtype="f4")
    falloff = np.clip(1 - d / radius, 0, 1)
    edge = d / radius + drift * 0.13 + (scatter - 0.5) * 0.27
    soil = np.clip((rng.uniform(0.34, 0.57) - edge) * 3.4, 0, 1)
    # A soft occlusion footprint extends past the exposed earth. Close to
    # the bole the shade is much deeper, including on overcast days.
    shade = 1 - 0.28 * falloff**1.6 - 0.58 * np.maximum(0, 1 - d / 1.05) ** 2
    earth = np.array((123, 94, 60), dtype="f4") + (scatter[..., None] - 0.5) * 39
    flecks = rng.random(d.shape, dtype="f4")
    leaves = flecks < falloff * (0.18 + 0.12 * drift)
    earth[leaves] = np.where((scatter[leaves] > 0.44)[:, None], (204, 161, 81), (83, 62, 39))
    coverage = np.maximum(soil, leaves * 0.87).astype("f4")
    return ((1 - coverage) * shade)[..., None], earth * (shade * coverage)[..., None]


def paint_ground(image, ppm, track, park_trees=()):
    """Stamp the working landscape, keeping the cached district pristine."""
    rng = np.random.default_rng(1937)
    patches = [_litter(ppm, radius, rng) for radius in (3.5, 4.75, 6.0) for _ in range(12)]
    pixels = pg.surfarray.pixels3d(image)
    bounds = image.get_rect()
    for x, y, r in _sites(district(track), park_trees):
        group = int(r > 4.8) + int(r > 7.1)
        light, debris = patches[12 * group + rng.integers(12)]
        rect = pg.Rect(0, 0, *light.shape[:2])
        rect.center = round(x * ppm), round(y * ppm)
        area = rect.clip(bounds)
        if not area:
            continue
        patch = pixels[area.left : area.right, area.top : area.bottom]
        turf = _turf(*patch.astype("i2").transpose(2, 0, 1))
        if not turf.any():
            continue
        part = area.move(-rect.x, -rect.y)
        src = np.s_[part.left : part.right, part.top : part.bottom]
        np.copyto(patch, patch * light[src] + debris[src], where=turf[..., None], casting="unsafe")
    del pixels
