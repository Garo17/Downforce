"""Printed circuit report with the racing line, sector readings and wheel pickup."""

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

MINT = (103, 214, 172)
RUST = (184, 72, 36)
AMBER = (231, 160, 60)
GRID = (39, 61, 62)


def _colour(amount):
    return tuple(round(a + (b - a) * amount) for a, b in zip((138, 157, 155), GOLD))


def _map(dst, gp, rubber):
    pg.draw.rect(dst, DARK, (51, 154, 566, 336))
    for x in range(76, 617, 32):
        for y in range(176, 441, 32):
            rule(dst, x - 2, y, x + 2, y, GRID)
            rule(dst, x, y - 2, x, y + 2, GRID)
    points = np.asarray(gp.track.route)
    span = np.ptp(points, axis=0)
    scale = min(470 / max(1, span[0]), 218 / max(1, span[1]))
    xy = (points - points.min(axis=0) - span * 0.5) * scale + (334, 303)
    xy = xy.round().astype(int).tolist()
    n = len(xy)
    pg.draw.lines(dst, GRID, True, xy, 17)
    step = max(1, n // 480)
    for j in range(0, n, step):
        ink = _colour(rubber[j])
        pg.draw.line(dst, ink, xy[j], xy[min(j + step, n) % n], 8)
        pg.draw.circle(dst, ink, xy[j], 4)
    for i in range(3):
        p = xy[i * n // 3]
        pg.draw.circle(dst, WHITE, p, 16)
        pg.draw.circle(dst, INK, p, 14)
        text(dst, f"S{i + 1}", *p, 15, "code", WHITE, "center")
    text(dst, "RUBBER ON THE LINE", 73, 461, 15, "code", WHITE, spacing=1)
    for i in range(32):
        pg.draw.rect(dst, _colour(i / 31), (344 + i * 6, 456, 6, 10))
    text(dst, "0%", 332, 461, 15, "code", WHITE, "right")
    text(dst, "100%", 548, 461, 15, "code", GOLD)


def _traces(dst, rubber, loose):
    text(dst, "TRACK PROFILE", 51, 527, 22, "title")
    for x, col, label in ((758, TEAL, "BONDED RUBBER"), (996, RUST, "LOOSE MARBLES")):
        rule(dst, x, 527, x + 31, 527, col, 4)
        text(dst, label, x + 44, 527, 15, "code", col, spacing=1)
    x0, y0, width, height = 110, 653, 1110, 97
    for j in range(3):
        y = y0 - round(j * height / 2)
        text(dst, f"{j * 50}%", 97, y, 14, "code", DIM, "right")
        rule(dst, x0, y, x0 + width, y, LINE)
    for j in range(3):
        x = x0 + j * (width // 3)
        rule(dst, x, y0 - height, x, y0, DIM)
        text(
            dst,
            f"SECTOR 0{j + 1}",
            x + width // 6,
            674,
            14,
            "code",
            DIM,
            "center",
            spacing=2,
        )
    for levels, col in ((loose, RUST), (rubber, TEAL)):
        # Smooth over a few metres so individual tyre tracks remain legible.
        smoothed = sum(np.roll(levels, i) for i in range(-4, 5)) / 9
        line = [
            (x0 + round(i * width / len(levels)), y0 - round(v * height))
            for i, v in enumerate(smoothed)
        ]
        pg.draw.lines(dst, PAPER, False, line, 5)
        pg.draw.lines(dst, col, False, line, 2)


def surface_report(gp, name):
    dst = pg.Surface((1280, 768))
    drawing_board(dst, "PAUSED", "TRACK EVOLUTION    /    PIT WALL")
    text(dst, name, 51, 118, 39, "title", INK, max_w=387)
    text(dst, f"LAP {gp.lap:02} / {gp.laps:02}", 617, 119, 18, "code", DIM, "right")
    text(dst, "RACING LINE", 658, 117, 24, "title")
    text(
        dst,
        gp.surface.summary().upper(),
        1220,
        118,
        18,
        "code",
        TEAL,
        "right",
        spacing=1,
    )
    rubber, loose = gp.surface.profile()
    _map(dst, gp, rubber)
    # Estimate the rubber contribution in isolation using the local water
    # film. Tyre-specific grip, pickup and setup are separate from this figure.
    change = rubber * (0.048 - 0.13 * np.minimum(1.0, gp.weather.line * 2.5))
    rule(dst, 658, 152, 1220, 152, INK)
    for x, label in (
        (658, "SECTOR"),
        (787, "RUBBER"),
        (906, "MARBLES"),
        (1038, "WATER"),
        (1150, "GRIP"),
    ):
        text(dst, label, x, 172, 15, "code", DIM, spacing=1)
    for i, row in enumerate(
        np.array_split(np.array([rubber, loose, gp.weather.line, change]), 3, axis=1)
    ):
        y = 208 + i * 34
        text(dst, f"0{i + 1}", 658, y, 19, "code", INK)
        r, m, water, grip = row.mean(axis=1)
        for x, v in ((787, r), (906, m), (1038, water)):
            text(dst, f"{v:.0%}", x, y, 19, "code", INK)
        text(
            dst,
            f"{grip:+.1%}",
            1220,
            y,
            20,
            "code",
            TEAL if grip >= 0 else RED,
            "right",
        )
    rule(dst, 658, 302, 1220, 302, LINE)
    text(
        dst,
        "Grip shows the estimated effect of bonded rubber alone.",
        658,
        324,
        16,
        "body",
        DIM,
    )
    pg.draw.rect(dst, INK, (658, 352, 562, 138))
    text(dst, "TYRE PICKUP", 678, 379, 16, "code", GOLD, spacing=2)
    for j, corner in enumerate(("FL", "FR", "RL", "RR")):
        text(dst, corner, 902 + j * 91, 379, 15, "code", WHITE, "center")
    for i in (0, 1):
        y = 417 + 39 * i
        text(
            dst, f"0{i + 7}  {gp.field[i].short}", 678, y, 17, "code", WHITE, max_w=163
        )
        for j, pickup in enumerate(gp.cars[i].pickup):
            x = 902 + j * 91
            ink = AMBER if pickup > 0.15 else MINT
            text(dst, f"{pickup:.0%}", x, y - 4, 16, "code", ink, "center")
            pg.draw.rect(dst, DIM, (x - 31, y + 10, 62, 4))
            pg.draw.rect(dst, ink, (x - 31, y + 10, round(62 * pickup), 4))
    _traces(dst, rubber, loose)
    rule(dst, 23, 691, 1255, 691, INK)
    tip = (
        "Wet rubber can cost grip. Watch the drying line."
        if gp.weather.wet
        else ("Clean laps shed pickup. Avoid the marbles.")
    )
    text(dst, tip, 51, 721, 16, "code", DIM, max_w=440)
    return dst
