"""Pit-wall measurements of light, asphalt and tyre temperatures."""

import math

import numpy as np
import pygame as pg

from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    lap_time,
    rule,
    text,
)

COOL = (102, 198, 237)
HOT = (255, 112, 64)
MINT = (147, 226, 187)
GRID = (49, 78, 78)
LIGHT = (239, 199, 109)


def clock(hour):
    """Circuit time is independent of the timing stand's stopwatch."""
    minutes = int(hour * 60) % (24 * 60)
    return f"{minutes // 60:02}:{minutes % 60:02}"


def _heat(t):
    a, b = (COOL, GOLD) if t < 0.5 else (GOLD, HOT)
    f = 2 * t if t < 0.5 else 2 * t - 1
    return tuple(round(x + f * (y - x)) for x, y in zip(a, b))


def _dial(dst, sun):
    """Place the sun on the same bearing as the circuit map."""
    x, y, z = sun
    bearing = math.atan2(y, x)
    elevation = math.degrees(math.atan2(z, math.hypot(x, y)))
    origin = pg.Vector2(574, 187)
    axis = pg.Vector2(math.cos(bearing), math.sin(bearing))
    pg.draw.circle(dst, GRID, origin, 18, 1)
    pg.draw.line(dst, DIM, origin - axis * 17, origin, 3)
    pg.draw.line(dst, GOLD, origin, origin + axis * 18, 2)
    pg.draw.circle(dst, WHITE, origin, 3)
    pg.draw.circle(dst, GOLD, origin + axis * 18, 5)
    text(dst, f"SUN HEIGHT  {elevation:.0f}°", 534, 187, 15, "code", GOLD, "right")


def _map(dst, gp, low, high):
    """Antialias the colour-coded road before drawing sector gate labels."""
    climate = gp.climate
    pg.draw.rect(dst, DARK, (51, 154, 566, 336))
    for x in range(76, 617, 32):
        for y in range(225, 446, 32):
            rule(dst, x - 2, y, x + 2, y, GRID)
            rule(dst, x, y - 2, x, y + 2, GRID)
    text(dst, "TRACK TEMPERATURE", 74, 187, 16, "code", WHITE, spacing=2)
    _dial(dst, climate.sun)
    route = np.asarray(gp.track.route)
    span = np.ptp(route, axis=0)
    scale = min(484 / max(1, span[0]), 199 / max(1, span[1]))
    xy = (route - route.min(axis=0) - span * 0.5) * scale + (260, 113)
    layer = pg.Surface((1560, 678), pg.SRCALPHA)
    points = (xy * 3).round().astype(int).tolist()
    pg.draw.lines(layer, GRID, True, points, 50)
    for j, value in enumerate((climate.line - low) / (high - low)):
        ink = _heat(float(value))
        pg.draw.line(layer, ink, points[j - 1], points[j], 29)
        pg.draw.circle(layer, ink, points[j], 14)
    dst.blit(pg.transform.smoothscale(layer, (520, 226)), (74, 210))
    for i in range(3):
        p = pg.Vector2(xy[i * len(xy) // 3]) + (74, 210)
        pg.draw.circle(dst, WHITE, p, 15)
        pg.draw.circle(dst, DARK, p, 13)
        text(dst, f"S{i + 1}", p.x, p.y, 14, "code", WHITE, "center")
    text(dst, f"{low:.0f}°C", 177, 461, 17, "code", COOL, "right")
    for i in range(68):
        pg.draw.rect(dst, _heat(i / 67), (198 + 4 * i, 456, 4, 10))
    text(dst, f"{high:.0f}°C", 491, 461, 17, "code", HOT)


def _readings(dst, gp):
    climate = gp.climate
    pg.draw.rect(dst, INK, (646, 154, 574, 80))
    for j, (label, value, col) in enumerate(
        (
            ("AIR", f"{climate.ambient:.1f}°C", WHITE),
            ("MEAN TRACK", f"{climate.road:.1f}°C", MINT),
            ("SUNLIGHT", f"{climate.exposure.mean():.0%}", GOLD),
        )
    ):
        x = 742 + j * 191
        if j:
            rule(dst, x - 96, 168, x - 96, 220, DIM)
        text(dst, label, x, 176, 15, "code", WHITE, "center", spacing=2)
        text(dst, value, x, 208, 30, "code", col, "center")
    text(dst, "SECTOR", 648, 257, 15, "code", DIM, spacing=1)
    for j, label in enumerate(("COOLEST", "MEAN", "HOTTEST", "SUNLIGHT")):
        text(dst, label, 813 + j * 117, 257, 15, "code", DIM, "center", spacing=1)
    rule(dst, 646, 272, 1220, 272, LINE)
    sections = np.stack((climate.line, climate.exposure))
    for i, (temps, light) in enumerate(np.array_split(sections, 3, axis=1)):
        y = 290 + 28 * i
        text(dst, f"0{i + 1}", 648, y, 17, "code")
        for j, value in enumerate((temps.min(), temps.mean(), temps.max())):
            text(
                dst,
                f"{value:.1f}°",
                813 + j * 117,
                y,
                17,
                "code",
                TEAL if j == 1 else INK,
                "center",
            )
        text(dst, f"{light.mean():.0%}", 1164, y, 17, "code", INK, "center")


def _wheels(dst, gp):
    pg.draw.rect(dst, INK, (646, 370, 574, 120))
    text(dst, "ASPHALT AT TYRES", 663, 391, 15, "code", WHITE)
    for j, label in enumerate(("FL", "FR", "RL", "RR")):
        text(dst, label, 850 + 76 * j, 391, 15, "code", MINT, "center")
    rule(dst, 1117, 381, 1117, 478, DIM)
    text(dst, "TREAD", 1169, 391, 15, "code", GOLD, "center")
    for i in (0, 1):
        y = 427 + i * 36
        text(
            dst, f"0{7 + i}  {gp.field[i].short}", 663, y, 16, "code", WHITE, max_w=144
        )
        if i not in gp.race.active or gp.pits.visits[i]:
            text(
                dst,
                "IN PITS" if gp.pits.visits[i] else "OFF TRACK",
                964,
                y,
                15,
                "code",
                WHITE,
                "center",
            )
        else:
            for j, temp in enumerate(gp.climate.wheels(gp.cars[i])):
                text(dst, f"{temp:.1f}°", 850 + 76 * j, y, 17, "code", MINT, "center")
        text(dst, f"{gp.stints[i].temp:.1f}°", 1169, y, 17, "code", GOLD, "center")


def _profile(dst, climate, low, high):
    """Compare present exposure with the heat retained around the lap."""
    text(dst, "LAP PROFILE", 51, 526, 23, "title")
    rule(dst, 781, 526, 815, 526, TEAL, 4)
    text(dst, "ASPHALT  °C", 828, 526, 15, "code", TEAL, spacing=1)
    pg.draw.rect(dst, LIGHT, (1019, 519, 33, 14))
    text(dst, "SUNLIGHT  %", 1066, 526, 15, "code", INK, spacing=1)
    x0, y0, width, height = 112, 651, 1056, 95
    n = len(climate.line)
    # Sample each screen pixel along the lap, including the return to S1.
    pos = np.linspace(0, n, width + 1)
    for x, sun in enumerate(np.interp(pos, np.arange(n), climate.exposure, period=n)):
        if sun > 0:
            rule(dst, x0 + x, y0, x0 + x, y0 - round(height * sun), LIGHT)
    for i in range(3):
        y = y0 - round(height * i / 2)
        rule(dst, x0, y, x0 + width, y, LINE)
        text(
            dst, f"{low + (high - low) * i / 2:.0f}°", 96, y, 15, "code", TEAL, "right"
        )
        text(dst, f"{i * 50}%", 1183, y, 15, "code", DIM)
        x = x0 + i * width // 3
        rule(dst, x, y0, x, y0 - height, DIM)
        text(
            dst,
            f"SECTOR 0{i + 1}",
            x + width // 6,
            673,
            14,
            "code",
            DIM,
            "center",
            spacing=2,
        )
    curve = (climate.line - low) / (high - low)
    points = [
        (x0 + x, y0 - round(height * t))
        for x, t in enumerate(np.interp(pos, np.arange(n), curve, period=n))
    ]
    pg.draw.lines(dst, PAPER, False, points, 5)
    pg.draw.lines(dst, TEAL, False, points, 2)


def report(gp, name):
    """Draw the frozen measurements for the race desk without advancing time."""
    climate = gp.climate
    dst = pg.Surface((1280, 768))
    drawing_board(dst, "PAUSED", "SUNLIGHT & TEMPERATURE    /    PIT WALL")
    text(dst, name, 51, 118, 39, "title", INK, max_w=380)
    text(dst, f"LAP {gp.lap:02} / {gp.laps:02}", 617, 119, 18, "code", DIM, "right")
    text(dst, f"{clock(climate.hour)}  LOCAL", 646, 119, 23, "code", RED)
    text(
        dst,
        f"RACE CLOCK   {lap_time(gp.race.elapsed)}",
        1220,
        119,
        18,
        "code",
        DIM,
        "right",
    )
    # Keep an even span and a minimum of four degrees on a uniform wet circuit.
    low = math.floor(min(climate.line.min(), climate.road - 2))
    high = low + 2 * math.ceil((max(climate.line.max(), climate.road + 2) - low) / 2)
    _map(dst, gp, low, high)
    _readings(dst, gp)
    _wheels(dst, gp)
    _profile(dst, climate, low, high)
    rule(dst, 23, 691, 1255, 691, INK)
    delta = climate.road - climate.ambient
    text(
        dst,
        f"Mean track temperature is {abs(delta):.1f}°C {'above' if delta >= 0 else 'below'} air.",
        51,
        721,
        16,
        "code",
        DIM,
        max_w=430,
    )
    return dst
