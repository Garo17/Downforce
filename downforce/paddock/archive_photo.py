"""Individual film plates from the last recorded pose of each Grand Prix car."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, isfinite, sin, tau

import numpy as np
import pygame as pg

from ..aerodynamics import Wing
from ..car_art import draw_car
from ..scenery import _grid_paint
from ..track import PX_PER_M
from .records import label, require

COLS, ROWS, METRES = 60, 32, .45
SIZE = (576, 300)


@dataclass(frozen=True)
class Exposure:
    x: int
    y: int
    heading: int
    paint: list[int]
    wing: list[int]
    panels: list[str]
    terrain: str

    def validate(self):
        require(abs(self.x) < 10**8 and abs(self.y) < 10**8 and 0 <= self.heading <= 6283)
        require(len(self.paint) == 3 and all(0 <= n < 256 for n in self.paint))
        require(len(self.wing) == 3)
        Wing(*self.wing)
        require(len(self.panels) in (0, 3) and all(not p or label(p, 72) for p in self.panels))
        require(len(self.terrain) == COLS * ROWS // 2 and all(ch in "0123456789abcdef" for ch in self.terrain))

    def key(self):
        return self.x, self.y, self.heading, tuple(self.paint), tuple(self.wing), tuple(self.panels), self.terrain


def _terrain(cells, x, y, angle, markings):
    u, v = np.meshgrid((np.arange(COLS) - (COLS-1)/2) * METRES, (np.arange(ROWS) - (ROWS-1)/2) * METRES)
    cols = np.floor((x + u*cos(angle) - v*sin(angle)) * PX_PER_M).astype(int)
    rows = np.floor((y + u*sin(angle) + v*cos(angle)) * PX_PER_M).astype(int)
    h, w = cells.shape
    mask = (0 <= rows) & (rows < h) & (0 <= cols) & (cols < w)
    land = np.full((ROWS, COLS), 2, np.uint8)
    land[mask] = cells[rows[mask], cols[mask]] & 3
    if markings:
        paint = pg.Surface((COLS, ROWS), depth=8)
        for corners in markings:
            points = [((COLS-1)/2 + ((u-x)*cos(angle) + (v-y)*sin(angle))/METRES,
                       (ROWS-1)/2 + (-(u-x)*sin(angle) + (v-y)*cos(angle))/METRES) for u, v in corners]
            pg.draw.polygon(paint, 1, points)
        land[(pg.surfarray.array2d(paint).T == 1) & (land == 1)] = 3
    four = land.reshape((-1, 4))
    return bytes(four[:, 0] | four[:, 1] << 2 | four[:, 2] << 4 | four[:, 3] << 6).hex()


def capture(gp, colours):
    """Synthetic classifications and older saves may have no physical frame."""
    cars = getattr(gp, "cars", None) or ()
    cells = getattr(getattr(gp, "track", None), "cells", None)
    if len(cars) != 6 or cells is None:
        return []
    markings = []
    if getattr(gp.track, "gates", ()):
        markings = [points for colour, points, filled in _grid_paint(gp.track, False) if filled and colour[0] > 100]
    exposures = []
    for car, colour in zip(cars, colours, strict=True):
        xyz = tuple(getattr(car, key, None) for key in ("x", "y", "heading"))
        if not all(v is not None and isfinite(v) for v in xyz):
            return []
        x, y, angle = xyz
        wing = getattr(car, "wing", None) or Wing()
        exposures.append(Exposure(round(x*10), round(y*10), round(angle % tau * 1000),
                                  list(getattr(car, "pigment", None) or colour),
                                  [wing.stage, wing.front, wing.rear], list(getattr(car, "sponsors", ()) or ()),
                                  _terrain(cells, x, y, angle, markings)))
    return exposures


@lru_cache(maxsize=30)
def _print(focus, key, wet, year, seed):
    width, height = SIZE
    _, _, heading, paint, wing, panels, terrain = key
    packed = np.frombuffer(bytes.fromhex(terrain), np.uint8)
    cells = (packed[:, None] >> np.array([0, 2, 4, 6], np.uint8) & 3).reshape(ROWS, COLS)
    grass, road, walls = ((81, 99, 60), (86, 87, 80), (45, 49, 41)) if not wet else (
        (57, 78, 62), (70, 78, 83), (38, 48, 49))
    palette = np.array([grass, road, walls, (184, 179, 154)], np.uint8)
    # Each car stops updating at its own timing line crossing or retirement.
    # These six exposures need not even have been taken on the same lap.
    # Frame the chosen car and its original patch of track together.
    ppm = 76
    angle = -.18 + .13 * sin(heading / 1000)
    centre = (width * .455, height * .5)
    x, y = np.ogrid[:width*2, :height*2]
    u = (x / 2 - centre[0]) / (ppm * METRES)
    v = (y / 2 - centre[1]) / (ppm * METRES)
    col = (COLS / 2 + u * cos(angle) + v * sin(angle)).astype(int)
    row = (ROWS / 2 - u * sin(angle) + v * cos(angle)).astype(int)
    ground = pg.transform.smoothscale(pg.surfarray.make_surface(palette[cells[row, col]]), SIZE)
    draw_car(ground, centre, ppm, angle, number=7+focus, wing=Wing(*wing), pigment=paint, sponsors=panels)
    rng = np.random.default_rng((seed, focus))
    grain = rng.normal(0, 6 if year < 1978 else 3, SIZE).astype(np.float32)
    gx, gy = np.ogrid[-1:1:width*1j, -1:1:height*1j]
    exposure = (1 - .19 * (gx**2 + gy**2))[:, :, None]
    pixels = pg.surfarray.pixels3d(ground)
    pixels[:] = np.clip(pixels.astype(np.float32) * exposure + grain[:, :, None], 0, 255)
    del pixels
    if year < 1978:
        # Silver print with a warm paper base. Retain some dye in later film.
        pixels = pg.surfarray.pixels3d(ground)
        values = pixels.astype(np.float32)
        luma = (values @ np.array([.27, .56, .17]))[:, :, None]
        silver = luma * np.array([1.12, 1.07, .92]) + np.array([10, 5, 2])
        blend = .82 if year < 1970 else .31
        pixels[:] = np.clip(values * (1-blend) + silver * blend, 0, 255)
        del pixels
    return ground


def photo(exposures, seat, result, year):
    return _print(seat, exposures[seat].key(), result.weather != "DRY", year, result.seed)
