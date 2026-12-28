"""Paint the GP seating plan onto Adelaide's classic overhead map."""

import random

import pygame as pg

from .adelaide_grandstands import (
    FRONT,
    PETUNIA,
    PLANTER_FRONT,
    STAIR_RUN,
    TREAD,
    gallery_colour,
    plan,
    seat_colour,
    seats_per_block,
)
from .adelaide_park import _CLARET, _CREAM, _FRONT, _IRON, STANDS
from .adelaide_pits import _CAPS, _SHIRTS
from .goldstone import _Site

_SHIRTS_RGB = tuple(pg.Color(c << 8 | 255) for c in _SHIRTS)
_CAPS_RGB = tuple(pg.Color(c << 8 | 255) for c in _CAPS)


def _paint_bank(image, ppm, bank):
    site = _Site(None, (bank.x, bank.y), (bank.vx, bank.vy))
    half = bank.width / 2
    rear = bank.rear
    back = rear - 3.0 if bank.style == "pit" else rear
    depth = FRONT - back + STAIR_RUN
    # Sample the thin rails and individual hats above map resolution. Only
    # enlarge the part of this bank that falls inside the survey boundary.
    w = abs(bank.vy) * bank.width + abs(bank.vx) * depth
    h = abs(bank.vx) * bank.width + abs(bank.vy) * depth
    bounds = pg.Rect(0, 0, (w + 3) * ppm, (h + 3) * ppm)
    cx, cy, _ = site.p(0, back + depth / 2, 0)
    bounds.center = round(cx * ppm), round(cy * ppm)
    bounds = bounds.clip(image.get_rect())
    if not bounds:
        return
    patch = image.subsurface(bounds)
    sample = 2 if ppm >= 4 else 4
    detail = pg.transform.scale_by(patch, sample)
    scale = sample * ppm

    def p(x, y):
        u, v, _ = site.p(x, y, 0)
        return u * scale - sample * bounds.x, v * scale - sample * bounds.y

    def panel(a, b, back, front, colour):
        pg.draw.polygon(detail, colour, (p(a, back), p(b, back), p(b, front), p(a, front)))

    # As on the rest of the map, cast shadows to the south-east.
    dx = 0.6 * bank.vy - 0.9 * bank.vx
    dy = 0.6 * bank.vx + 0.9 * bank.vy
    panel(-half + dx, half + dx, rear + dy, FRONT + dy, (62, 68, 55))
    panel(-half, half, rear, FRONT, (51, 63, 75))
    if bank.style == "pit":
        panel(-4, 4, back, rear, (113, 122, 124))
        panel(-3.15, 3.15, back + 1.32, back + 1.55, (67, 77, 80))
    blocks = len(bank.bays) - 1
    span = bank.width / blocks
    seats = seats_per_block(span)
    rng = random.Random(bank.code)
    eave = bank.eave
    for row in range(bank.rows):
        y = FRONT - TREAD * row
        if y <= eave:
            break
        panel(-half, half, y - TREAD + 0.14, y, (144, 151, 151))
        for i in range(blocks):
            bench = pg.Color(seat_colour(bank, i, row) << 8 | 255)
            mid = (i + 0.5) * span - half
            edge = (span - 1.3) / 2
            panel(mid - edge, mid + edge, y - 0.88, y - 0.24, bench)
            for seat in range(seats):
                if rng.random() < 0.04:
                    continue
                x = mid + (seat - (seats - 1) / 2) * 0.76 + rng.uniform(-0.07, 0.07)
                v = y - 0.61 + rng.uniform(-0.09, 0.09)
                pg.draw.circle(detail, rng.choice(_SHIRTS_RGB), p(x, v), 0.29 * scale)
                pg.draw.circle(detail, rng.choice(_CAPS_RGB), p(x, v + 0.08), 0.15 * scale)
    for x in bank.bays:
        panel(x - 0.065, x + 0.065, rear, FRONT, (242, 240, 226))
    panel(-half, half, FRONT - 0.11, FRONT + 0.05, (208, 210, 199))
    if bank.style == "corporate":
        for i in range(blocks):
            mid = (i + 0.5) * span - half
            edge = (span - 1.3) / 2
            panel(mid - edge, mid + edge, PLANTER_FRONT - 0.17, PLANTER_FRONT + 0.17, (113, 100, 96))
            panel(mid - edge, mid + edge, PLANTER_FRONT - 0.11, PLANTER_FRONT + 0.11, pg.Color(PETUNIA[1] << 8 | 255))
    for x in bank.bays[1:-1]:
        panel(x - 0.6, x + 0.6, FRONT, FRONT + STAIR_RUN, (228, 226, 208))
        for j in range(9):
            y = FRONT + j * STAIR_RUN / 9
            panel(x - 0.5, x + 0.5, y, y + 0.14, (75, 87, 96))

    if bank.roof and bank.style == "pit":
        # Match the green and gold gallery to the corresponding seating bays.
        ridge = (rear + eave) / 2
        for i in range(blocks):
            a = i * span - half
            b = a + span
            canopy = pg.Color(gallery_colour(bank, i) << 8 | 255)
            panel(a, b, rear, ridge, canopy)
            panel(a, b, ridge, eave, canopy.lerp((62, 68, 55), 0.15))
            panel(a, b, ridge - 0.07, ridge + 0.07, canopy.lerp((245, 243, 230), 0.18))
            for j in range(1, 8):
                x = a + j * span / 8
                panel(x, x + 0.06, rear, eave, canopy.lerp((62, 68, 55), 0.18))
        panel(-half, half, eave - 0.06, eave + 0.08, (222, 221, 210))
    elif bank.style == "corporate":
        # Four slopes meet at the brass cap of each canvas peak.
        back = bank.back_eave
        slopes = ((250, 248, 235), (212, 217, 216), (234, 234, 225), (255, 253, 246))
        for a, b in bank.awnings:
            peak = p((a + b) / 2, (back + eave) / 2)
            corners = (p(a, back), p(b, back), p(b, eave), p(a, eave))
            for j, shade in enumerate(slopes):
                pg.draw.polygon(detail, shade, (corners[j], corners[(j + 1) % 4], peak))
            panel(a, a + 0.10, back, eave, (164, 176, 177))
            pg.draw.circle(detail, (232, 182, 84), peak, 0.14 * scale)
        panel(-half, half, eave - 0.10, eave + 0.08, pg.Color(bank.trim << 8 | 255))
    pg.transform.smoothscale(detail, patch.get_size(), patch)


def _racecourse(image, ppm):
    """The west end of the old stand and its steps reach into the map."""
    site = _Site(None, STANDS[0], _FRONT)

    def panel(a, b, back, front, colour):
        points = ((a, back), (b, back), (b, front), (a, front))
        path = [(u * ppm, v * ppm) for u, v, _ in (site.p(x, y, 0) for x, y in points)]
        pg.draw.polygon(image, pg.Color(colour << 8 | 255), path)

    for x in (-27, -9, 9, 27):
        panel(x - 1.8, x + 1.8, 7.7, 13.46, _CLARET)
        for i in range(9):
            y = 7.7 + i * 0.64
            panel(x - 1.6, x + 1.6, y, y + 0.32, 0xBA9371)
    panel(-36, 36, -8, 0, _IRON)
    panel(-36, 36, 0, 8, 0xA8A89D)
    for x in range(-35, 36, 2):
        panel(x, x + 0.1, -8, 8, 0x939388)
    panel(-36, 36, -0.17, 0.17, _CREAM)
    panel(-36, 36, 7.78, 8, _CLARET)


def paint_stands(image, track, ppm, grandstands=None):
    """Include the banks on the terrain apron in the crowd audio positions."""
    for bank in plan(track):
        if grandstands is not None:
            grandstands.append((bank.x, bank.y))
        _paint_bank(image, ppm, bank)
    _racecourse(image, ppm)
    if grandstands is not None:
        grandstands.extend(STANDS)
