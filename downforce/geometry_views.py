"""Animated wheel alignment projections in the chassis drawing-board style."""

from functools import lru_cache
from math import cos, degrees, radians, sin

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, WHITE, rule, text

MINT = (134, 232, 190)
STEEL = (157, 190, 183)
GRID = (32, 57, 59)
SHADE = (67, 113, 110)
RUBBER = (17, 44, 48)
ACCENT = (60, 142, 130)


@lru_cache(maxsize=2)
def _tread(small):
    w, h = (49, 115) if small else (105, 232)
    tyre = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.rect(tyre, RUBBER, tyre.get_rect(), border_radius=w // 5)
    pg.draw.rect(tyre, WHITE, tyre.get_rect(), 3, border_radius=w // 5)
    for k in range(1, 6):
        x = round(w * k / 6)
        rule(tyre, x, 5, x, h - 6, SHADE if k % 2 else STEEL, 2)
    for y in range(18, h - 9, 24):
        for a, b in ((5, w // 3), (w - 6, 2 * w // 3)):
            rule(tyre, a, y, b, y - 10, SHADE, 2)
    return tyre


def _wheel(plate, x, y, tilt, small=False):
    """Tilt is positive clockwise as seen on the page."""
    img = pg.transform.rotozoom(_tread(small), -tilt, 1.0)
    plate.blit(img, img.get_rect(center=(x, y)))
    r = radians(tilt)
    length = 68 if small else 133
    dx, dy = length * sin(r), length * cos(r)
    rule(plate, x - dx, y + dy, x + dx, y - dy, MINT, 4)
    pg.draw.circle(plate, INK, (x, y), 9 if small else 14)
    pg.draw.circle(plate, MINT, (x, y), 8 if small else 12, 3)
    for z in range(-length, length, 15):
        rule(plate, x, y + z, x, y + z + 7, GOLD, 2)


def _elevation(dst, readings, rear, car):
    """Front projection has the driver's left on the right of the drawing."""
    p = pg.Surface((992, 268), pg.SRCALPHA)
    for sign in (-1, 1):
        left = (sign < 0) == rear
        a = readings[int(not left)]
        x = 496 + sign * 340
        angle = max(-19.0, min(19.0, sign * degrees(a.camber) * 3))
        y = 243 - round(116 * cos(radians(angle)) + 33 * abs(sin(radians(angle))))
        # Independent upper and lower arms, pushrod, upright and track rod.
        for v, dy in ((78, -48), (186, 51)):
            tip = (x - sign * 54, y + dy)
            pivot = (496 + sign * 104, v)
            rule(p, *pivot, *tip, STEEL, 8)
            rule(p, *pivot, *tip, DARK, 3)
            pg.draw.circle(p, WHITE, pivot, 6)
        rule(p, 496 + sign * 98, 72, x - sign * 61, y + 48, ACCENT, 7)
        rule(p, 496 + sign * 106, 145, x - sign * 61, y + 10, STEEL, 4)
        rule(p, x - sign * 60, y - 51, x - sign * 60, y + 54, WHITE, 7)
        for yy in (y - 48, y + 47):
            pg.draw.circle(p, WHITE, (x - sign * 61, yy), 8)
        _wheel(p, x, y, angle)
        # A small calibrated visual pointer against the vertical datum.
        side = x - sign * 92
        rule(p, side, y - 64, side, y + 64, SHADE, 2)
        rule(p, side - 9, y, side + 9, y, GOLD, 3)
    # Cockpit, helmet, and front bulkhead or rear wing in elevation.
    pg.draw.circle(p, STEEL, (496, 65), 49, 4)
    pg.draw.circle(p, WHITE, (496, 71), 36)
    pg.draw.rect(p, DARK, (460, 59, 72, 23), border_radius=10)
    pg.draw.rect(p, GOLD, (460, 54, 72, 6))
    shape = [(378, 88), (418, 67), (574, 67), (614, 88), (579, 206), (413, 206)]
    pg.draw.polygon(p, (29, 85, 83), shape)
    pg.draw.lines(p, STEEL, True, shape, 4)
    for edge in (429, 555):
        rule(p, edge, 85, edge + (14 if edge < 496 else -14), 188, MINT, 4)
    if rear:
        for x in (431, 561):
            pg.draw.circle(p, DARK, (x, 142), 24)
            pg.draw.circle(p, STEEL, (x, 142), 24, 4)
        pg.draw.rect(p, DARK, (277, 24, 438, 56))
        pg.draw.rect(p, STEEL, (277, 24, 438, 56), 4)
        rule(p, 279, 46, 711, 46, GOLD, 4)
    else:
        pg.draw.rect(p, DARK, (246, 187, 500, 27))
        pg.draw.rect(p, STEEL, (246, 187, 500, 27), 3)
        rule(p, 250, 198, 742, 198, GOLD, 3)
    pg.draw.circle(p, WHITE, (496, 143), 36)
    text(p, str(7 + car), 496, 143, 50, "title", DARK, "center")
    rule(p, 32, 243, 960, 243, STEEL, 3)
    for x in range(50, 960, 23):
        rule(p, x, 245, x - 11, 257, SHADE, 2)
    dst.blit(pg.transform.smoothscale(p, (496, 134)), (57, 213))


def _details(dst, caster, toe):
    p = pg.Surface((992, 173), pg.SRCALPHA)
    # Side elevation with the nose pointing left.
    x, y = 241, 87
    pg.draw.circle(p, RUBBER, (x, y), 71)
    for r, col, w in ((71, WHITE, 3), (51, SHADE, 3), (43, STEEL, 4), (11, STEEL, 4)):
        pg.draw.circle(p, col, (x, y), r, w)
    for i in range(8):
        a = radians(45 * i)
        rule(
            p,
            x + 14 * cos(a),
            y + 14 * sin(a),
            x + 39 * cos(a),
            y + 39 * sin(a),
            SHADE,
            5,
        )
    rule(p, 71, 158, 409, 158, STEEL, 3)
    for yy in range(4, 158, 15):
        rule(p, x, yy, x, yy + 7, GOLD, 2)
    a = radians(caster * 2)
    dx, dy = sin(a) * 81, cos(a) * 81
    rule(p, x - dx, y + dy, x + dx, y - dy, MINT, 5)
    for t in (-0.66, 0.66):
        pg.draw.circle(p, MINT, (x + t * dx, y - t * dy), 7)
        rule(p, x + t * dx, y - t * dy, x + 123, y - t * dy + 3, STEEL, 3)
    pg.draw.polygon(p, GOLD, [(54, 83), (76, 72), (76, 94)])
    rule(p, 76, 83, 127, 83, GOLD, 4)
    # Plan view. Straight-ahead toe is per wheel, mirrored across the chassis.
    for yy in range(0, 170, 12):
        rule(p, 751, yy, 751, yy + 5, SHADE, 2)
    for s in (-1, 1):
        centre = 751 + s * 129
        rule(p, 751, 64, centre, 83, STEEL, 4)
        rule(p, 751, 106, centre, 83, STEEL, 4)
        _wheel(p, centre, 83, -s * toe * 15, small=True)
    pg.draw.rect(p, RUBBER, (714, 38, 74, 111), border_radius=17)
    pg.draw.rect(p, STEEL, (714, 38, 74, 111), 3, border_radius=17)
    pg.draw.polygon(p, GOLD, [(751, 11), (737, 32), (765, 32)])
    rule(p, 751, 31, 751, 90, GOLD, 4)
    dst.blit(pg.transform.smoothscale(p, (496, 86)), (57, 404))


def drawing(dst, spec, readings, row, car):
    pg.draw.rect(dst, DARK, (52, 169, 506, 388))
    for x in range(65, 554, 20):
        rule(dst, x, 170, x, 556, GRID)
    for y in range(184, 552, 20):
        rule(dst, 53, y, 557, y, GRID)
    rear = row in (1, 4)
    pair = readings[2:] if rear else readings[:2]
    caption = "REAR" if rear else "FRONT"
    text(dst, caption + " CAMBER", 74, 192, 16, "code", MINT, spacing=1)
    text(dst, "ANGLES MAGNIFIED", 536, 192, 13, "code", STEEL, "right", spacing=1)
    _elevation(dst, pair, rear, car)
    for i in range(2):
        left = (i == 0) == rear
        value = degrees(pair[int(not left)].camber)
        label = ("L" if left else "R") + f"  {value:+.2f}°"
        text(dst, label, 135 + 340 * i, 357, 16, "code", WHITE, "center", cache=False)
    rule(dst, 73, 374, 537, 374, DIM)
    rule(dst, 305, 375, 305, 494, DIM)
    toe = (spec.rear_toe if rear else spec.front_toe) / 100
    text(
        dst,
        f"CASTER   {spec.caster / 100:.2f}°",
        178,
        392,
        15,
        "code",
        GOLD,
        "center",
        spacing=1,
    )
    text(
        dst,
        f"{caption} TOE  {toe:+.2f}°",
        431,
        392,
        15,
        "code",
        GOLD,
        "center",
        spacing=1,
    )
    _details(dst, spec.caster / 100, toe)
    rule(dst, 73, 497, 537, 497, DIM)
