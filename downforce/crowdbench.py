"""Eight repeatable audience tests at the main stand of a vintage circuit."""

from functools import lru_cache
from math import exp, sin, tanh
from random import Random

import pygame as pg

from .crowd_data import CrowdState
from .draw import DARK, GOLD, INK, RED, TEAL, WHITE, rule, text
from .identity import current

PRESETS = (
    "BANK",
    "GRID",
    "LIGHTS OUT",
    "FLYBY",
    "OVERTAKE",
    "APPLAUSE",
    "CHEQUERED",
    "RAIN",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_WINDOW = pg.Rect(89, 178, 333, 205)
_START, _FLYBY, _PASS, _SALUTE, _FINISH = 0.56, 1.36, 1.12, 0.32, 1.04


def _stage(elapsed):
    elapsed = max(0.0, min(DURATION, elapsed))
    i = min(int(elapsed / SPAN), len(PRESETS) - 1)
    return i, elapsed - i * SPAN


def demo(car, elapsed):
    """Sample the display clock without touching the car or the race order."""
    i, t = _stage(elapsed)
    proximity, wind, pan, rain, occupancy = 1.0, 0.22, 0.0, 0.0, 1.0
    event, at = "", 0.0
    if i == 0:
        proximity, occupancy, wind = 0.5, 0.45, 0.73
        pan = -0.43 + 0.13 * t
        energy = 0.04
    elif i == 1:
        energy = 0.11 + 0.14 * t / SPAN
    elif i == 2:
        event, at = "start", _START
        energy = 0.25 if t < at else 0.24 + 0.7 * exp(-0.88 * (t - at))
    elif i in (3, 4):
        # Cue the approach just before the car crosses the centre of the stand.
        event, at = ("flyby", _FLYBY - 0.24) if i == 3 else ("pass", _PASS)
        middle = _FLYBY if i == 3 else _PASS
        pan = (0.88 if i == 3 else 0.54) * tanh(2.1 * (t - middle))
        energy = 0.15 + (0.54 if i == 3 else 0.77) * exp(
            -2.8 * (t - middle - 0.22) ** 2
        )
    elif i == 5:
        event, at = "applause", _SALUTE
        energy = 0.46 + 0.12 * sin(2 * t)
    elif i == 6:
        event, at = "finish", _FINISH
        energy = 0.4 + 0.28 * t if t < at else 1.0 - 0.1 * (t - at)
    else:
        rain, wind = 0.5 + 0.5 * t / SPAN, 0.82
        energy = 0.07
    trigger = event if at <= t < at + 0.2 else ""
    return 0.0, CrowdState(proximity, pan, energy, wind, rain, trigger, i, occupancy)


@lru_cache(maxsize=3)
def _backdrop(bank, wet):
    """A printed cutaway in two-times resolution with a canopy or open seats."""
    s = pg.Surface((_WINDOW.w * 2, _WINDOW.h * 2))
    s.fill((114, 148, 156) if wet else (151, 205, 196))
    if not wet:
        pg.draw.circle(s, WHITE, (93, 76), 56)
    for y, colour in ((87, (83, 145, 123)), (119, (41, 100, 86))):
        for x in range(0, 800, 220):
            pg.draw.circle(s, colour, (x - y, y + 124 + int(29 * sin(x))), 142)
    pg.draw.rect(s, (59, 94, 86), (0, 210, 666, 60))
    if not bank:
        pg.draw.rect(s, INK, (23, 64, 620, 160))
        pg.draw.rect(s, TEAL, (8, 58, 650, 37))
        text(s, "GOLDSTONE", 334, 76, 34, "code", WHITE, "center", spacing=6)
        for x in (24, 456):
            rule(s, x, 76, x + 184, 76, GOLD, 6)
        for x in (27, 178, 331, 487, 638):
            rule(s, x, 95, x, 225, (118, 142, 132), 6)
    for y in (155, 192, 229):
        rule(s, 0, y, 666, y, (145, 127, 91), 13)
    for x in range(-43, 666, 190):
        for j, colour in enumerate((TEAL, WHITE, RED)):
            pg.draw.rect(s, colour, (x + j * 63, 227, 63, 22))
    for y in (227, 249, 261):
        rule(s, 0, y, 666, y, DARK, 5)
        rule(s, 0, y - 2, 666, y - 2, WHITE, 3)
    pg.draw.rect(s, (68, 86, 90) if wet else (113, 118, 115), (0, 266, 666, 144))
    for y in (270, 395):
        rule(s, 0, y, 666, y, WHITE, 5)
    for x in range(0, 666, 80):
        rule(s, x, 404, x + 80, 404, WHITE if x % 160 else RED, 12)
    return s


def _seats():
    # Stable individual coats, hats and reaction delays, even when seeking.
    rng = Random(1967)
    for y in (133, 170, 207):
        for x in range(21, 658, 29):
            yield (
                x + rng.randrange(-3, 4),
                y + rng.randrange(-4, 4),
                rng.choice(
                    (WHITE, RED, GOLD, (55, 139, 138), (91, 144, 181), (221, 101, 59))
                ),
                rng.choice(((221, 159, 111), (238, 196, 148), (174, 113, 78))),
                rng.random(),
                rng.random(),
            )


_FANS = tuple(_seats())


def _spectators(s, state, t, applause):
    for x, y, coat, skin, delay, seat in _FANS:
        if seat > state.occupancy:
            continue
        wave = sin(10 * t + 38 * delay)
        cheering = delay < state.excitement
        y -= round(7 + 4 * wave if cheering else 2 * sin(t * 3 + delay * 19))
        pg.draw.rect(s, coat, (x - 10, y + 5, 21, 21), border_radius=6)
        pg.draw.circle(s, skin, (x, y), 8)
        rule(s, x - 6, y - 6, x + 6, y - 6, DARK, 5)
        if seat > 0.35:
            rule(s, x - 10, y - 5, x + 7, y - 5, coat, 5)
        if applause or cheering:
            for side in (-1, 1):
                if applause:
                    hand = (x + side * round(6 + 4 * sin(22 * t + delay * 8)), y + 11)
                else:
                    hand = (x + side * 14 + round(wave * 4), y - 11)
                pg.draw.line(s, coat, (x + side * 7, y + 10), hand, 6)
                pg.draw.circle(s, skin, hand, 4)
        if state.rain and seat < 0.19:
            rule(s, x + 10, y + 9, x + 10, y - 21, DARK, 3)
            pg.draw.polygon(
                s,
                coat,
                [
                    (x - 20, y - 14),
                    (x - 7, y - 26),
                    (x + 10, y - 30),
                    (x + 27, y - 26),
                    (x + 40, y - 14),
                ],
            )


def _flags(s, t, finish):
    for pole, colour in ((63, RED), (284, GOLD), (509, WHITE)):
        rule(s, pole, 7, pole, 58, DARK, 4)
        for col in range(6):
            y = 10 + round(4 * sin(11 * t - col + pole))
            for row in range(3):
                ink = colour
                if finish:
                    ink = DARK if (col + row) % 2 else WHITE
                pg.draw.rect(s, ink, (pole + 2 + 10 * col, y + 10 * row, 10, 10))


def _car(s, centre, y, number, salute=False):
    """Side elevation of the cigar-shaped single seater. y is the road surface."""
    x = round(centre)
    if x < -125 or x > 780:
        return
    paint = current().colours[(number - 7) // 2]
    pg.draw.ellipse(s, (50, 58, 56), (x - 82, y - 9, 176, 14))
    for i in range(6):
        rule(s, x - 56 + 7 * i, y - 16, x - 60 + 7 * i, y - 36, WHITE, 4)
    rule(s, x - 88, y - 19, x + 59, y - 19, INK, 8)
    pg.draw.circle(s, RED if number == 7 else WHITE, (x - 5, y - 40), 13)
    rule(s, x - 3, y - 42, x + 8, y - 42, DARK, 5)
    if salute:
        rule(s, x, y - 27, x + 21, y - 58, WHITE, 7)
        pg.draw.circle(s, DARK, (x + 21, y - 58), 5)
    outline = [(-77, -9), (-47, -27), (12, -36), (85, -24), (103, -16), (102, -10)]
    points = [(x + a, y + b) for a, b in outline]
    pg.draw.polygon(s, paint, points)
    pg.draw.lines(s, WHITE, False, points[:5], 3)
    pg.draw.circle(s, WHITE, (x + 15, y - 22), 14)
    text(s, number, x + 15, y - 22, 27, "title", INK, "center")
    for offset, radius in ((-54, 19), (61, 16)):
        for size, tint in ((radius, (23, 30, 34)), (10, WHITE), (8, DARK), (3, GOLD)):
            pg.draw.circle(s, tint, (x + offset, y - radius), size)


def _scene(dst, i, t, state):
    s = _backdrop(i == 0, i == 7).copy()
    _spectators(s, state, t, i == 5 and t >= _SALUTE)
    if i:
        _flags(s, t, i == 6 and t >= _FINISH)
    if i in (1, 2):
        travel = 265 * max(0, t - _START) ** 2 if i == 2 else 0
        for lane in (0, 1):
            for k in range(3):
                grid = 490 - k * 353 + lane * 118
                rule(
                    s,
                    grid + 109,
                    279 + 60 * lane,
                    grid + 109,
                    322 + 60 * lane,
                    WHITE,
                    5,
                )
                _car(s, grid + travel, 326 + 59 * lane, 7 + 2 * k + lane)
        for x in range(255, 420, 36):
            pg.draw.circle(s, DARK, (x, 238), 17)
            pg.draw.circle(
                s, (245, 54, 30) if not travel else (77, 90, 88), (x, 238), 12
            )
    elif i == 3:
        _car(s, 333 + 723 * (t - _FLYBY), 365, 7)
    elif i == 4:
        _car(s, 333 + 256 * (t - _PASS), 326, 9)
        _car(s, 333 + 482 * (t - _PASS), 386, 7)
    elif i == 5:
        _car(s, -58 + 271 * t, 368, 7, t >= _SALUTE)
    elif i == 6:
        for j in range(2):
            for k in range(10):
                pg.draw.rect(
                    s,
                    DARK if (k + j) % 2 else WHITE,
                    (333 + 12 * j, 273 + 12 * k, 12, 12),
                )
        _car(s, 230 + 430 * (t - _FINISH), 367, 7)
    if state.rain:
        for k in range(130):
            x, y = (97 * k - t * 170) % 665, (67 * k + t * 660) % 410
            rule(s, x, y, x - 4, y + 15, (203, 224, 224), 2)
    pg.transform.smoothscale(s, _WINDOW.size, dst.subsurface(_WINDOW))


def panel(dst):
    text(dst, "GRANDSTAND", 91, 154, 17, "code", WHITE, spacing=1)
    for x, label in ((163, "TEST TIME"), (338, "EXCITEMENT"), (572, "CROWD POSITION")):
        text(dst, label, x, 408, 15, "code", WHITE, "center", spacing=1)
    rule(dst, 250, 404, 250, 463, (48, 77, 76))
    rule(dst, 432, 404, 432, 463, (48, 77, 76))
    text(dst, "L", 462, 446, 17, "code", WHITE)
    text(dst, "R", 681, 446, 17, "code", WHITE)
    rule(dst, 482, 446, 668, 446, (64, 102, 93), 4)
    rule(dst, 575, 438, 575, 454, WHITE, 2)


def draw(dst, car, condition, elapsed, looping):
    i, t = _stage(elapsed or 0)
    _scene(dst, i if condition else 1, t, condition or demo(car, SPAN)[1])
    status, seats, energy = "SELECT A TEST", "STANDBY", "–"
    if condition is not None:
        seats = "FULL HOUSE" if condition.occupancy == 1 else "OPEN BANK"
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = t / SPAN if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
        energy = f"{condition.excitement:.0%}"
        pg.draw.circle(dst, _MINT, (575 + round(93 * condition.pan), 446), 7)
    text(dst, seats, 421, 154, 17, "code", GOLD, "right", spacing=1)
    time = t if looping else elapsed or 0
    text(dst, f"{time:.1f} s", 163, 447, 23, "code", _MINT, "center", cache=False)
    text(dst, energy, 338, 447, 23, "code", _MINT, "center")
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
