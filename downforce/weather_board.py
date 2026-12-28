"""Pit-wall weather readings, staff forecast and circuit condition chart."""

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
    rule,
    text,
)
from .identity import current
from .stint import TYRES, WET
from .sun_board import clock
from .weather import WET_POINT

BLUE = (24, 95, 155)
MIST = (170, 220, 237)
WATER = (83, 179, 222)


def sky_symbol(dst, x, y, rain, damp=False):
    """Small screen-printed sun / cloud / shower glyph."""
    if rain < 0.06 and not damp:
        for n in range(8):
            theta = n * math.pi / 4
            dx, dy = math.cos(theta), math.sin(theta)
            rule(dst, x + 10 * dx, y + 10 * dy, x + 14 * dx, y + 14 * dy, GOLD, 2)
        pg.draw.circle(dst, GOLD, (x, y), 7)
        return
    for a, b, r in ((-9, -3, 6), (0, -6, 9), (10, -3, 6)):
        pg.draw.circle(dst, MIST, (x + a, y + b), r)
    pg.draw.rect(dst, MIST, (x - 10, y - 5, 20, 9))
    if rain >= 0.06:
        for a in (-9, -3, 3, 9) if rain > 0.55 else (-5, 5):
            rule(dst, x + a, y + 7, x + a - 2, y + 13, WATER, 2)


def description(w):
    if w.rain >= 0.65:
        return "HEAVY RAIN"
    if w.rain >= 0.3:
        return "RAIN"
    if w.rain >= 0.06:
        return "LIGHT RAIN"
    return "DRYING" if w.water >= 0.03 else "CLEAR"


def water_colour(fraction):
    return (
        (82, 183, 233)
        if fraction >= 0.65
        else MIST
        if fraction >= WET_POINT
        else (179, 201, 181)
        if fraction >= 0.1
        else GOLD
    )


def strip(dst, gp, help_text):
    """Compact live measurements, with hover help for the car controls."""
    w = gp.weather
    pg.draw.rect(dst, DARK, (14, 716, 849, 45))
    climate = gp.climate
    sky_symbol(dst, 38, 739, w.rain, w.water >= 0.03)
    text(dst, description(w), 61, 729, 15, "code", WHITE, max_w=93)
    text(dst, f"{clock(climate.hour)} LOCAL", 61, 748, 14, "code", MIST)
    for x in (163, 280, 381):
        rule(dst, x, 724, x, 753, (72, 95, 97))
    for y, label, temp in ((729, "AIR", climate.ambient), (748, "TRACK", climate.road)):
        text(dst, label, 174, y, 14, "code", MIST)
        text(dst, f"{temp:.0f}°C", 269, y, 15, "code", WHITE, "right")
    dry = w.water < 0.02 and w.rain < 0.06
    if dry:
        line = gp.surface.profile()[0]
        sectors = [line[i * len(line) // 3 : (i + 1) * len(line) // 3].mean() for i in range(3)]
        text(dst, "RUBBER", 331, 729, 14, "code", WHITE, "center")
        text(dst, f"{line.mean():.0%}", 331, 748, 16, "code", GOLD, "center")
    else:
        sectors = w.sectors
        text(dst, "WATER", 331, 729, 14, "code", WHITE, "center")
        text(dst, f"{w.water:.0%}", 331, 748, 16, "code", water_colour(w.water), "center")
    for i, v in enumerate(sectors):
        x = 397 + 72 * i
        text(dst, f"S{i + 1} {v:3.0%}", x, 733, 14, "code", WHITE)
        pg.draw.rect(dst, (70, 86, 88), (x, 747, 56, 4))
        pg.draw.rect(dst, GOLD if dry else water_colour(v), (x, 747, max(2, round(56 * v)), 4))
    msg = w.forecast.outlook(gp.race.elapsed)
    if w.water >= 0.02 or w.rain >= 0.06:
        msg = ("WETS" if w.wet else "SLICKS") + "  /  " + msg
    text(dst, msg, 847, 739, 15, "code", MIST, "right", 237)
    if help_text:
        pg.draw.rect(dst, DARK, (14, 716, 849, 45))
        text(dst, help_text, 28, 739, 16, "code", WHITE, max_w=821)


def road_overlay(dst, track, line, origin, scale, width=4):
    """Trace the actual course in segments coloured by local water."""
    step = max(1, len(line) // 260)
    route = track.route
    p = origin + pg.Vector2(route[0]) * scale
    for i in range(0, len(line), step):
        q = origin + pg.Vector2(route[(i + step) % len(route)]) * scale
        ink = water_colour(line[i])
        pg.draw.line(dst, ink, p, q, width)
        pg.draw.circle(dst, ink, p, width // 2)
        p = q


def _chart(dst, w, now):
    """A short-range estimate anchored at the measured road state."""
    sky = w.forecast
    horizon = min(300, max(60, round(sky.lap_seconds * 5 / 30) * 30))
    text(
        dst,
        "NEXT FIVE MINUTES" if horizon == 300 else "SHORT-RANGE FORECAST",
        54,
        482,
        25,
        "title",
        INK,
    )
    text(dst, "RAIN", 642, 482, 15, "code", BLUE, spacing=1)
    text(dst, "EST. WATER", 790, 482, 15, "code", TEAL, spacing=1)
    pg.draw.rect(dst, BLUE, (607, 475, 24, 13))
    rule(dst, 749, 482, 779, 482, TEAL, 4)
    text(dst, "TYRE CHANGE RANGE", 1013, 482, 15, "code", DIM, spacing=1)
    pg.draw.rect(dst, (186, 204, 181), (978, 475, 24, 13))
    x0, x1, y, h = 116, 1202, 637, 118
    pg.draw.rect(dst, (188, 208, 184), (x0, y - 0.36 * h, x1 - x0, 0.14 * h))
    for v in (0, 0.5, 1):
        rule(dst, x0, y - h * v, x1, y - h * v, LINE)
        text(dst, f"{v:.0%}", 98, y - h * v, 15, "code", DIM, "right")
    level = w.water
    evaporation = float(np.mean(w.evaporation))
    points = [(x0, y - level * h)]
    for j in range(1, 61):
        t = now + horizon * j / 60
        rain = sky.intensity(t)
        dt = sky.rate * horizon / 60
        level = max(
            0,
            min(
                1,
                level + dt * (
                    0.045 * rain * (1 - 0.68 * level)
                    - 0.016 * level
                    - 0.0036 * evaporation * (1 - rain)
                ),
            ),
        )
        x = x0 + round((x1 - x0) * j / 60)
        if rain > 0:
            pg.draw.rect(dst, BLUE, (x - 14, y - h * rain, 11, h * rain))
        points.append((x, y - level * h))
    pg.draw.lines(dst, PAPER, False, points, 7)
    pg.draw.lines(dst, TEAL, False, points, 4)
    for i in range(6):
        t = horizon * i // 5
        x = x0 + (x1 - x0) * i // 5
        text(dst, f"+{t // 60}:{t % 60:02}" if t else "NOW", x, 661, 15, "code", INK, "center")


def station(gp, name):
    """Render once when the manager freezes the clock to study conditions."""
    w = gp.weather
    dst = pg.Surface((1280, 768))
    drawing_board(dst, "PAUSED", "CIRCUIT WEATHER    /    PIT WALL")
    text(dst, name, 51, 125, 41, "title", INK, max_w=439)
    text(dst, f"LAP {gp.lap:02} / {gp.laps:02}", 631, 126, 18, "code", DIM, "right")
    pg.draw.rect(dst, DARK, (51, 165, 582, 276))
    points = gp.track.route
    xs, ys = zip(*points)
    scale = min(505 / max(1, max(xs) - min(xs)), 184 / max(1, max(ys) - min(ys)))
    origin = pg.Vector2(342, 284) - pg.Vector2(min(xs) + max(xs), min(ys) + max(ys)) * scale / 2
    road_overlay(dst, gp.track, w.line, origin, scale, 10)
    for j in range(3):
        i = j * len(points) // 3
        p = origin + pg.Vector2(points[i]) * scale
        pg.draw.circle(dst, WHITE, p, 15)
        pg.draw.circle(dst, DARK, p, 13)
        text(dst, f"S{j + 1}", p.x, p.y, 13, "code", WHITE, "center")
    for j, (level, word) in enumerate(
        ((0, "DRY"), (0.2, "DAMP"), (0.5, "WET"), (0.9, "STANDING WATER"))
    ):
        x = 77 + 118 * j
        pg.draw.circle(dst, water_colour(level), (x, 415), 6)
        text(dst, word, x + 15, 415, 14, "code", WHITE)
    rule(dst, 660, 79, 660, 458, LINE)
    pg.draw.rect(dst, DARK, (687, 102, 533, 63))
    sky_symbol(dst, 719, 134, w.rain, w.water >= 0.03)
    text(dst, description(w), 749, 134, 25, "title", WHITE)
    text(dst, w.forecast.outlook(gp.race.elapsed).upper(), 1200, 134, 16, "code", MIST, "right", 222)
    text(dst, "SURFACE WATER", 687, 199, 17, "code", DIM, spacing=1)
    text(
        dst,
        f"{w.water:.0%}  /  " + ("WETS ADVISED" if w.wet else "SLICKS ADVISED"),
        1220,
        199,
        19,
        "code",
        BLUE if w.wet else TEAL,
        "right",
    )
    for j, v in enumerate(w.sectors):
        y = 241 + j * 37
        text(dst, f"SECTOR {j + 1}", 687, y, 16, "code", INK)
        pg.draw.rect(dst, (209, 214, 202), (793, y - 7, 346, 14))
        pg.draw.rect(dst, BLUE if v >= WET_POINT else TEAL, (793, y - 7, round(346 * v), 14))
        text(dst, f"{v:.0%}", 1218, y, 18, "code", INK, "right")
    rule(dst, 687, 343, 1220, 343, LINE)
    for i, s in enumerate(gp.stints[:2]):
        y = 373 + i * 43
        text(dst, f"0{i + 7}  {current().field[i].short}", 687, y, 17, "code", INK, max_w=151)
        text(dst, TYRES[s.compound].upper(), 852, y, 16, "code", BLUE if s.compound == WET else TEAL)
        inactive = i not in gp.race.active or gp.pits.visits[i]
        if inactive:
            status = "IN PITS" if gp.pits.visits[i] else "OFF TRACK"
        elif s.aquaplaning:
            status = "AQUAPLANING"
        elif w.wet != (s.compound == WET):
            status = "REVIEW TYRES"
        else:
            status = f"LOCAL WATER {s.water:.0%}"
        text(
            dst,
            status,
            1220,
            y,
            16,
            "code",
            RED if status in ("AQUAPLANING", "REVIEW TYRES") else DIM,
            "right",
        )
    rule(dst, 52, 458, 1220, 458, INK)
    _chart(dst, w, gp.race.elapsed)
    rule(dst, 23, 691, 1255, 691, INK)
    text(
        dst,
        f"AIR {gp.climate.ambient:.1f}°C    TRACK {gp.climate.road:.1f}°C",
        51,
        721,
        16,
        "code",
        DIM,
        max_w=267,
    )
    return dst
