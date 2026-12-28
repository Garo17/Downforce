"""Procedural inspection drawings of a single tyre, viewed across its tread."""

from functools import lru_cache
from random import Random

import pygame as pg

COLD = (135, 204, 241)
HEAT = (255, 132, 82)
SCUFF = (247, 199, 95)
CUT = (255, 99, 82)


@lru_cache(maxsize=8)
def _base(wet, flat):
    img = pg.Surface((160, 206), pg.SRCALPHA)
    shade = (9, 20, 25)
    pg.draw.rect(img, shade, (3, 3, 154, 201), border_radius=32)
    for x in range(8, 152):
        f = min(1.0, (x - 8) / 20, (151 - x) / 20)
        for y in range(8, 199):
            c = int(
                (39 + 28 * (1 - abs(x - 66) / 96))
                * (0.38 + 0.62 * f)
                * min(1.0, 0.35 + (y - 8) / 25, 0.26 + (199 - y) / 44)
            )
            img.set_at((x, y), (c, c + 10, c + 13))
    rng = Random(718)
    for _ in range(600):
        x, y = rng.randrange(14, 145), rng.randrange(16, 177)
        c = img.get_at((x, y))[0] + rng.randrange(-9, 10)
        pg.draw.line(img, (c, c + 10, c + 13), (x, y), (x + 1, y + 2))
    for x in (14, 19, 140, 145):
        pg.draw.line(img, (88, 109, 110), (x, 27), (x, 176), 1)
    if wet:
        for y in range(15, 178, 22):
            for side in (-1, 1):
                pg.draw.lines(
                    img,
                    shade,
                    False,
                    [
                        (80 + side * 6, y),
                        (80 + side * 31, y + 12),
                        (80 + side * 64, y + 16),
                    ],
                    6,
                )
    for x in (58, 102):
        for y in range(12, 192, 13):
            pg.draw.line(img, (148, 160, 150), (x, y), (x, y + 5), 2)
    if flat:
        img.fill((0, 0, 0, 0), (0, 166, 160, 40))
        pg.draw.rect(img, shade, (0, 145, 160, 37), border_radius=13)
        pg.draw.rect(img, (60, 69, 68), (9, 154, 142, 13), border_radius=4)
    return img


@lru_cache(maxsize=256)
def _surface(wet, punctured, grain, blister, spot):
    img = _base(wet, punctured).copy()
    for col in range(3):
        x = 36 + col * 44
        rng = Random(42 + col)
        for _ in range(grain[col] * 3):
            px, py = (
                x + rng.randrange(-15, 13),
                rng.randrange(24, 148 if punctured else 173),
            )
            pg.draw.line(img, (10, 27, 31), (px - 4, py + 3), (px + 5, py), 5)
            pg.draw.line(img, COLD, (px - 5, py + 1), (px + 4, py - 2), 3)
        for _ in range(blister[col]):
            px, py = (
                x + rng.randrange(-11, 12),
                rng.randrange(27, 137 if punctured else 165),
            )
            r = rng.randrange(4, 11)
            pg.draw.circle(img, HEAT, (px, py), r)
            pg.draw.circle(img, (30, 26, 25), (px + 1, py + 1), r - 2)
    if spot:
        size = 8 + 3 * spot
        for offset in range(size):
            c = SCUFF if offset % 5 == 0 else (150, 128, 87)
            pg.draw.line(img, c, (15, 97 + offset), (144, 87 + offset), 1)
    if punctured:
        cut = [(114, 57), (67, 90), (91, 89), (51, 130)]
        pg.draw.lines(img, (9, 16, 22), False, cut, 15)
        pg.draw.lines(img, CUT, False, cut, 6)
    return pg.transform.smoothscale(img, (80, 103))


def tyre(dst, pos, stint, k, punctured):
    r = stint.rubber
    order = (0, 1, 2) if k % 2 else (2, 1, 0)

    def levels(values):
        return tuple(round(values[3 * k + i] * 14) for i in order)

    img = _surface(
        stint.compound == 3,
        punctured,
        levels(r.grain),
        levels(r.blister),
        round(r.spots[k] * 14),
    )
    dst.blit(img, pos)
