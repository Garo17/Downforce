"""Rebuild the included three-colour tracks using only pygame-ce."""

import os
from math import dist
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame as pg

TRACKS = Path(__file__).resolve().parents[1] / "circuits"


def spline(knots):
    # Catmull-Rom produces tangent-continuous joins, including the closing one.
    points = []
    v = [pg.Vector2(p) for p in knots]
    for i in range(len(v)):
        a, b, c, d = (v[j % len(v)] for j in range(i - 1, i + 3))
        count = int(dist(b, c) * 1.5)
        for j in range(count):
            u = j / count
            p = (
                2 * b
                + (-a + c) * u
                + (2 * a - 5 * b + 4 * c - d) * (u * u)
                + (-a + 3 * b - 3 * c + d) * (u**3)
            ) / 2
            points.append((round(p.x), round(p.y)))
    return points


def build(name, size, knots, radius, verge):
    img = pg.Surface(size)
    img.fill("#599446")
    pts = spline(knots)
    for colour, r in [
        ("#000000", radius + verge + 3),
        ("#599446", radius + verge),
        ("#ffffff", radius),
    ]:
        for p in pts:
            pg.draw.circle(img, colour, p, r)
    pg.image.save(img, str(TRACKS / (name + ".png")))


if __name__ == "__main__":
    TRACKS.mkdir(parents=True, exist_ok=True)
    build(
        "Goldstone",
        (1000, 640),
        [
            (290, 100),
            (540, 100),
            (741, 102),
            (836, 138),
            (898, 219),
            (889, 326),
            (796, 393),
            (639, 423),
            (488, 518),
            (333, 540),
            (196, 497),
            (105, 403),
            (91, 260),
            (161, 147),
        ],
        19,
        29,
    )
    build(
        "Mizuki",
        (1320, 850),
        [
            (280, 105),
            (560, 105),
            (865, 105),
            (1130, 99),
            (1225, 172),
            (1192, 277),
            (1032, 294),
            (937, 363),
            (932, 456),
            (1048, 544),
            (1080, 646),
            (979, 723),
            (778, 710),
            (658, 630),
            (655, 469),
            (586, 377),
            (482, 423),
            (434, 585),
            (366, 691),
            (210, 742),
            (92, 661),
            (122, 528),
            (240, 386),
            (175, 248),
            (181, 154),
        ],
        14,
        23,
    )
