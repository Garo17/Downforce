"""Team sponsor transfers, shared by the software and mesh renderers."""

from functools import lru_cache
from math import ceil

import pygame as pg


def panels(names):
    """Keep empty positions in the nose, flank, tail order."""
    return (tuple(names) + ("", "", ""))[:3]


def nose(u, v):
    return 1.387 - 0.143 * v, 0.384 * u


def flank(side, u, v):
    return 0.705 + side * 0.421 * u, side * (1.14 + 0.59 * v)


def tail(u, v):
    return -1.487 - 0.100 * v, 0.232 * u


def foil(side, u, v):
    """Span and chord coordinates on one half of the rear foil."""
    return 0.37 + side * 0.53 * u, 0.526 - 0.334 * v


@lru_cache(maxsize=64)
def _lettering(name, limit):
    words = name.upper().split()
    label = " ".join(words)
    if len(label) > limit:
        label = "".join(word[0] for word in words[:limit]) if len(words) > 1 else label[:limit]
    if not pg.font.get_init():
        pg.font.init()
    text = pg.font.Font(None, 18).render(label, False, "white")
    bounds = text.get_bounding_rect()
    mask = pg.mask.from_surface(text)
    spans = []
    for y in range(bounds.top, bounds.bottom):
        x = bounds.left
        while x < bounds.right:
            if not mask.get_at((x, y)):
                x += 1
                continue
            start = x
            while x < bounds.right and mask.get_at((x, y)):
                x += 1
            spans.append((
                (start - bounds.centerx) / bounds.width, (y - bounds.top) / bounds.height,
                (x - bounds.centerx) / bounds.width, (y + 1 - bounds.top) / bounds.height,
            ))
    return spans, bounds.size


@lru_cache(maxsize=32)
def _colours(name):
    from .billboards import PRINTS

    design = next((p for p in PRINTS.values() if p.name.casefold() == name.casefold()), None)
    if design is None:
        return 0x1A282A, 0xFFF0CA, 0xB88942
    return tuple(int(colour[1:], 16) for colour in (design.paper, design.ink, design.rule))


def transfer(name, face, *, limit, curvature=(1, 1)):
    """Draw an enamel-coloured transfer on a parameterised body surface.

    face takes an ink colour, four local (u, v) corners and a film layer.
    Long background strips are subdivided to stay against a curved panel.
    """
    if not name.strip():
        return

    def panel(colour, x0, y0, x1, y1, layer):
        columns = max(1, ceil((x1 - x0) * curvature[0]))
        rows = max(1, ceil((y1 - y0) * curvature[1]))
        dx, dy = (x1 - x0) / columns, (y1 - y0) / rows
        for column in range(columns):
            x = x0 + column * dx
            for row in range(rows):
                y = y0 + row * dy
                face(colour, ((x, y), (x + dx, y), (x + dx, y + dy), (x, y + dy)), layer)

    paper, ink, rule = _colours(name)
    panel(paper, -0.5, -0.5, 0.5, 0.5, 0)
    panel(rule, -0.5, 0.31, 0.5, 0.50, 1)
    forms, (w, h) = _lettering(name, limit)
    if forms:
        width = min(0.87, 0.24 * w / h)
        for a, b, c, d in forms:
            panel(ink, a * width, b * 0.59 - 0.39, c * width, d * 0.59 - 0.39, 1)
