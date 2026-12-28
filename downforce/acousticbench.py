"""Compare eight environments with the same pair of short V12 bursts."""

from dataclasses import replace
from math import pi, sin

import pygame as pg

from .circuit_audio import paths
from .circuit_data import Space, Surface
from .draw import GOLD, LINE, WHITE, rule, text

PRESETS = (
    "OPEN FIELD",
    "LEFT WALL",
    "GRANDSTAND",
    "PIT STRAIGHT",
    "ADELAIDE",
    "UNDERPASS",
    "TUNNEL",
    "HILLSIDE",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_BLUE = (112, 200, 235)
_GRID = pg.Rect(90, 193, 332, 183)


def environment(i, t):
    if i == 0:
        return Space()
    if i == 1:
        d = 15 - 11 * sin(pi * t / SPAN) ** 2
        return Space(left=Surface(d, 0.51 * (1 - d / 35) ** 1.5, -0.9))
    if i == 2:
        return Space(stand=Surface(29, 0.26, -0.79))
    if i == 3:
        return Space(
            Surface(13, 0.14, -0.85),
            Surface(9, 0.24, 0.8),
            Surface(31, 0.21, -0.78),
            Surface(19, 0.33, 0.85),
        )
    if i == 4:
        return Space(
            Surface(7.5, 0.36, -0.9),
            Surface(9, 0.32, 0.9),
            building=Surface(24, 0.31, -0.65),
        )
    if i == 5:
        cover = min(1, max(0, (t - 0.85) * 3), max(0, (2.45 - t) * 3))
        return Space(roof=Surface(4.8, 0.56 * cover))
    if i == 6:
        return Space(
            Surface(6, 0.39, -0.9), Surface(7.5, 0.36, 0.9), roof=Surface(5.5, 0.65)
        )
    return Space(hill=Surface(64, 0.26, 0.67))


def demo(car, elapsed):
    i = min(int(elapsed / SPAN), len(PRESETS) - 1)
    t = elapsed - i * SPAN
    pulse = t if t < 1.22 else t - 1.22
    gas = min(1, pulse * 6, max(0, (0.68 - pulse) * 8))
    gain = min(1, pulse * 12, max(0, (0.78 - pulse) * 12))
    car.gear = 0
    car.rpm = 2400 + 6700 * sin(pi * min(pulse / 0.9, 1)) ** 2
    return gas, replace(environment(i, t), excitation=gain)


def panel(dst):
    pg.draw.rect(dst, (6, 37, 34), _GRID)
    for i in range(11):
        x = 96 + 32 * i
        rule(dst, x, 196, x, 372, (34, 69, 58))
    for i in range(9):
        y = 204 + i * 20
        rule(dst, 91, y, 420, y, (34, 69, 58))
    rule(dst, 91, 284, 420, 284, (62, 110, 94))
    text(dst, "REFLECTIONS  /  ms", 91, 157, 17, "code", WHITE, spacing=1)
    text(dst, "LEFT", 306, 157, 16, "code", _MINT)
    text(dst, "RIGHT", 420, 157, 16, "code", GOLD, "right")
    for i in range(6):
        text(dst, str(i * 100), 96 + i * 64, 389, 14, "code", LINE, "center")
    for x, label in ((168, "FIRST RETURN"), (340, "STRONGEST"), (572, "V12 RPM")):
        text(dst, label, x, 419, 15, "code", LINE, "center", spacing=1)
    rule(dst, 254, 408, 254, 466, (48, 77, 76))


def draw(dst, car, space, elapsed, looping):
    t = elapsed or 0
    i = min(int(t / SPAN), len(PRESETS) - 1)
    returns = [(d, g, p) for d, g, p, _ in paths(space or Space()) if g > 0]
    for delay, gain, pan in returns:
        x = 96 + round(delay * 640)
        for side, colour in ((-1, _MINT), (1, GOLD)):
            height = min(85, round(130 * gain * (1 + side * 0.64 * pan)))
            rule(dst, x, 284, x, 284 + side * height, colour, 3)
    if not returns:
        label = "DIRECT ONLY" if space else "0 – 500 ms"
        text(dst, label, 256, 258, 17, "code", WHITE, "center", spacing=2)
    first = f"{min(returns)[0] * 1000:.0f} ms" if returns else "—"
    peak = f"{max(g for _, g, _ in returns):.0%}" if returns else "—"
    for x, value in ((168, first), (340, peak)):
        text(dst, value, x, 452, 24, "code", _MINT, "center", cache=False)
    rpm = f"{car.rpm:,.0f}" if space and space.excitation else "—"
    text(dst, rpm, 572, 452, 31, "code", WHITE, "center", cache=False)
    status = "SELECT A TEST"
    if space:
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = t % SPAN / SPAN if looping else t / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _BLUE, 5)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
