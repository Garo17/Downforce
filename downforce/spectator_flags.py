"""Two-sided spectator flags, with the top of the hoist at UV (0, 0)."""

from math import cos, pi, sin, sqrt
from pathlib import Path

import numpy as np
import pygame as pg

_NATIONS = ("AU", "GB", "BR", "JP", "IT", "FR", "DE", "FI", "AT", "NL", "BE", "CA")
_ARTWORK = {
    "CAT": "champagne-cat.png",
    "CHAD": "chad.png",
    "VICTORY": "sigma-victory.png",
}
FLAGS = (*_NATIONS, *_ARTWORK)
_SIZE = (256, 128)
_WHITE, _BLUE, _RED = 0xFFFFFF, 0x012169, 0xC8102E
_STRIPES = {
    "IT": (0x009246, _WHITE, 0xCE2B37),
    "FR": (0x002F6C, _WHITE, 0xEF3340),
    "DE": (0x080808, 0xDD0000, 0xFFCC00),
    "AT": (0xED2939, _WHITE, 0xED2939),
    "NL": (0xAE1C28, _WHITE, 0x21468B),
    "BE": (0x080808, 0xFDDA24, 0xEF3340),
}


def aspect(code):
    """Width over height of the actual cloth, independent of texture dimensions."""
    if code in _ARTWORK:
        return 5 / 3
    if code in ("AU", "GB", "CA"):
        return 2.0
    return {"BR": 10 / 7, "DE": 5 / 3, "FI": 18 / 11, "BE": 15 / 13}.get(code, 1.5)


def _union(image):
    h = image.get_height()
    image.fill(_BLUE)
    # Counterchanged saltires. The broad white band sits above the red at
    # the hoist and below at the fly. Measure widths normal to each diagonal.
    for colour, start, end, offset in (
        (_WHITE, 0, 2, sqrt(5) / 20),
        (_RED, 0, 1, sqrt(5) / 30),
        (_RED, 1, 2, -sqrt(5) / 30),
    ):
        for slope in (-0.5, 0.5):
            lo = -offset if colour == _WHITE else 0
            corners = ((start, lo), (end, lo), (end, offset), (start, offset))
            points = [(h * x, h * (0.5 + slope * (x - 1) + y)) for x, y in corners]
            pg.draw.polygon(image, colour, points)
    for colour, size in ((_WHITE, h / 3), (_RED, h / 5)):
        image.fill(colour, (0, (h - size) / 2, 2 * h, size))
        image.fill(colour, (h - size / 2, 0, size, h))


def _australia(image, h):
    image.fill(_BLUE)
    _union(image.subsurface((0, 0, h, h // 2)))
    # Commonwealth Star and the Southern Cross, in units of flag height.
    for x, y, radius, tips in (
        (0.5, 0.75, 0.15, 7),
        (1.5, 5 / 6, 1 / 14, 7),
        (1.25, 7 / 16, 1 / 14, 7),
        (1.5, 1 / 6, 1 / 14, 7),
        (1.5 + 2 / 9, 7 / 16 - 1 / 15, 1 / 14, 7),
        (1.6, 13 / 24, 1 / 24, 5),
    ):
        star = []
        for i in range(2 * tips):
            angle = i * pi / tips
            r = radius if i % 2 == 0 else radius * 4 / 9
            star.append((h * (x + r * sin(angle)), h * (y - r * cos(angle))))
        pg.draw.polygon(image, _WHITE, star)


def _brazil(image, h):
    from .goldstone import _LETTERS

    image.fill(0x009C3B)
    unit = h / 14
    diamond = ((1.7, 7), (10, 1.7), (18.3, 7), (10, 12.3))
    pg.draw.polygon(image, 0xFFDF00, [(x * unit, y * unit) for x, y in diamond])
    pg.draw.circle(image, 0x002776, (10 * unit, 7 * unit), 3.5 * unit)
    # The globe is only 64 texels across. Keep the arched sash and simplify
    # the star field to bright points that survive the first mip levels.
    arc = []
    for radius, direction in ((8.5, 1), (8, -1)):
        for j in range(-24, 25):
            x = j * direction / 7
            y = 7 - sqrt(radius**2 - (x + 2) ** 2)
            if x * x + y * y <= 3.5**2:
                arc.append(((10 + x) * unit, (7 + y) * unit))
    pg.draw.polygon(image, _WHITE, arc)
    # Set the grandstand lettering along the centreline of the white sash
    # before downsampling. At race distances this reads as a fine green line.
    motto = "ORDEM E PROGRESSO"
    for index, letter in enumerate(motto):
        for row, bits in enumerate(_LETTERS.get(letter, ())):
            radius = 8.25 + (3 - row) * 0.047
            for column in range(5):
                if bits & (16 >> column):
                    angle = 0.235 + (6 * index + column - 50) * 0.0072
                    px = unit * (8 + radius * sin(angle))
                    py = unit * (14 - radius * cos(angle))
                    image.fill(0x009C3B, (round(px) - 1, round(py) - 1, 2, 2))
    # fmt: off
    stars = (
        (11.1, 5.7), (7.1, 6.5), (7.4, 7.6), (7.9, 7.4), (8.4, 7.9),
        (8.6, 8.8), (7.9, 8.3), (8.2, 8.6), (9, 7.1), (9.2, 9.3),
        (10, 7.3), (9.5, 7.9), (10.4, 7.9), (9.8, 8.2), (10, 8.6),
        (10, 9.8), (11.1, 7.3), (11.3, 8.8), (11.8, 8.5), (12.2, 8.7),
        (12.8, 8.2), (11.6, 9.3), (12.5, 8.5), (11.4, 8.2), (10.9, 9),
        (12.2, 9.1), (10.8, 8.6),
    )
    # fmt: on
    for x, y in stars:
        pg.draw.circle(image, _WHITE, (x * unit, y * unit), 0.105 * unit)


def _canada(image, h):
    red = 0xE21B22
    image.fill(red)
    image.fill(_WHITE, (h / 2, 0, h, h))
    # fmt: off
    half = (
        (0, 1), (2, 5), (4, 4), (3, 10), (6, 7), (6.5, 8.5), (10, 8),
        (9, 11), (10.5, 11.5), (5, 16), (5.5, 18), (0.4, 17.2), (0.5, 23),
    )
    # fmt: on
    points = [((1 + s * x / 24) * h, y * h / 24) for s in (1, -1) for x, y in half[::s]]
    pg.draw.polygon(image, red, points)


def _layer(code):
    if code in _ARTWORK:
        path = Path(__file__).parent / "data" / "spectator_flags" / _ARTWORK[code]
        return pg.transform.smoothscale(pg.image.load(path), _SIZE)

    h = 512
    w = round(h * aspect(code))
    image = pg.Surface((w, h))
    if code in _STRIPES:
        for i, colour in enumerate(_STRIPES[code]):
            if code in ("DE", "AT", "NL"):
                image.fill(colour, (0, h * i // 3, w, h))
            else:
                image.fill(colour, (w * i // 3, 0, w, h))
    elif code == "JP":
        image.fill(_WHITE)
        pg.draw.circle(image, 0xBC002D, (w / 2, h / 2), h * 0.3)
    elif code == "FI":
        image.fill(_WHITE)
        image.fill(0x003580, (w * 5 / 18, 0, w * 3 / 18, h))
        image.fill(0x003580, (0, h * 4 / 11, w, h * 3 / 11))
    elif code == "GB":
        _union(image)
    elif code == "AU":
        _australia(image, h)
    elif code == "BR":
        _brazil(image, h)
    elif code == "CA":
        _canada(image, h)
    return pg.transform.smoothscale(image, _SIZE)


def atlas():
    """Return RGB texture layers in FLAGS order, packed for one GL upload."""
    layers = np.empty((len(FLAGS), *_SIZE[::-1], 3), dtype="u1")
    for layer, code in zip(layers, FLAGS, strict=True):
        layer[:] = pg.surfarray.pixels3d(_layer(code)).transpose(1, 0, 2)
    return layers
