"""Pit signals on removable printed cards. Local +X faces approaching traffic."""

from functools import lru_cache

import numpy as np
import pygame as pg

from .car_mesh import _Mesh

HAND_SPACING = 0.36
ROWS = (0.548, 0.25, -0.02, -0.288)

_INK, _STEEL = 0x11161B, 0xC0C6BE
_PAPER = (255, 253, 227)
_YELLOW = (255, 223, 24)
_BLACK = (13, 17, 20)
_GLYPHS = ("0123456789ML-↑↓P", "0123456789LAPS  ")
CARD_LAYERS = len(_GLYPHS)
_CENTRE = 1.055  # distance from handle to centre of frame


def card_sheets():
    """Two 8 × 2 sheets appended to the circuit's mipmapped sign texture."""
    from .adelaide_ads import SIZE
    from .draw import font

    face = font("title", 160)
    for layer, glyphs in enumerate(_GLYPHS):
        sheet = pg.Surface(SIZE)
        for i, glyph in enumerate(glyphs):
            cell = sheet.subsurface((128 * (i % 8), 128 * (i // 8), 128, 128))
            plate = layer and glyph.isdigit()
            cell.fill(_YELLOW if plate else _BLACK)
            if glyph == " ":
                continue
            if glyph in "↑↓":
                arrow = [
                    (64, 10),
                    (116, 61),
                    (81, 61),
                    (81, 116),
                    (47, 116),
                    (47, 61),
                    (12, 61),
                ]
                if glyph == "↓":
                    arrow = [(x, 128 - y) for x, y in arrow]
                pg.draw.polygon(
                    cell, _YELLOW if glyph == "↑" else (100, 248, 195), arrow
                )
                continue
            ink = _BLACK if plate else _YELLOW if layer else _PAPER
            mark = face.render(glyph, True, ink)
            mark = mark.subsurface(mark.get_bounding_rect())
            width = 78 if glyph == "1" else 105
            height = 20 if glyph == "-" else 108
            cell.blit(
                pg.transform.smoothscale(mark, (width, height)),
                ((128 - width) // 2, (128 - height) // 2),
            )
        yield sheet


@lru_cache(maxsize=32)
def frame(colour, trim):
    """A tubular handle, two extension bars, aluminium rails and four card trays."""
    m = _Mesh()
    m.rod((0, 0, -0.315), (0, 0, 0.315), 0.019, _STEEL, n=8, caps=True)
    for side in (-1, 1):
        z = side * HAND_SPACING / 2
        m.rod((0, 0, z - 0.073), (0, 0, z + 0.073), 0.022, _INK, n=8, caps=True)
        z = side * 0.285
        m.box((0, 0.268, z), (0.041, 0.562, 0.037), _STEEL, 0.57)
        m.box((0, 0.47, z), (0.052, 0.12, 0.052), _INK)
        m.rod((-0.03, 0.48, z), (0.03, 0.48, z), 0.011, _STEEL, caps=True)
    m.box((0, _CENTRE, 0.15), (0.042, 1.072, 1.162), _INK, 0.055)
    for side in (-1, 1):
        y = _CENTRE + side * 0.535
        m.box((0, y, 0.15), (0.067, 0.033, 1.162), _STEEL, 0.46)
        for z in (0.707, -0.407):
            m.rod((-0.036, y, z), (0.036, y, z), 0.009, _INK, caps=True)
    for z in (0.716, -0.416):
        m.box((0, _CENTRE, z), (0.063, 1.03, 0.033), colour)
    for z in (0.387, 0.115, -0.155):
        m.box((0, _CENTRE, z), (0.057, 1.032, 0.012), 0x707876, 0.38)
    m.box((0, _CENTRE, 0.683), (0.05, 1.03, 0.019), trim)
    return m.finish()


def cards(number, position, ahead, behind, remaining, approach=1):
    """One quad per tile. Only these vertices change with the classification."""
    from .adelaide_ads import ART

    tiles = []

    def row(value, z, start, width, height, layer=0):
        # At +X the driver's screen runs from +Y to -Y. Use the other side
        # of the frame when the track runs in reverse.
        for i, char in enumerate(value):
            index = _GLYPHS[layer].index(char)
            u, v = index % 8, index // 8
            corners = []
            for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1)):
                y = _CENTRE - approach * (start + (i + dx) * width)
                corners.append(
                    (
                        approach * 0.023,
                        y,
                        z + (0.5 - dy) * height,
                        approach,
                        0,
                        0,
                        (u + 0.015 + 0.97 * dx) / 8,
                        (v + 0.015 + 0.97 * dy) / 2,
                        -1 - len(ART) - layer,
                        0.035,
                    )
                )
            tiles.extend(corners[j] for j in (0, 1, 2, 0, 2, 3))

    row(f"{number:02}", ROWS[0], -0.51, 0.206, 0.25, 1)
    row(f"P{position:02}", ROWS[0], -0.067, 0.19, 0.25)
    for z, arrow, gap in zip(ROWS[1:3], ("↑", "↓"), (ahead, behind), strict=True):
        row(arrow, z, -0.51, 0.185, 0.24)
        width = min(0.19, 0.79 / len(gap))
        row(gap, z, 0.5 - len(gap) * width, width, 0.25)
    row("LAPS", ROWS[3], -0.5, 0.116, 0.16, 1)
    laps = str(remaining)
    width = min(0.20, 0.52 / len(laps))
    row(laps, ROWS[3], 0.5 - len(laps) * width, width, 0.235)
    return np.array(tiles, dtype="f4")


@lru_cache(maxsize=1)
def step():
    """Narrow two-level timber rostrum on the pit side of the divider."""
    m = _Mesh()
    for x in (-0.396, 0.396):
        for y in (-0.286, 0.278):
            m.box((x, y, -0.335), (0.056, 0.056, 0.623), 0x525961)
        m.box((x, 0, -0.075), (0.064, 0.654, 0.085), _STEEL)
    for i in range(4):
        m.box((0, -0.248 + 0.163 * i, -0.024), (0.926, 0.156, 0.048), 0x9A7250)
    m.box((0, -0.426, -0.324), (0.926, 0.225, 0.048), 0x9A7250)
    return m.finish()
