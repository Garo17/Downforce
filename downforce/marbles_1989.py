"""Visual loose rubber for 1989 sessions without a GP track surface."""

from math import ceil, cos, hypot, sin
from typing import NamedTuple

import numpy as np
import pygame as pg

from .track import ROAD

_TILE = 32


class MarbleMap(NamedTuple):
    """One-channel updates for the road shader, in world metres."""

    size: tuple[int, int]
    scale: float
    clear: bool
    patches: tuple


class Marbles:
    """Lay down loose rubber next to the paths actually taken by the cars.

    Sample once per metre, independent of the physics and film sample rates.
    The gap between the trails is swept by the next car to take that line.
    Grand Prix weekends already have their own saved, rain-sensitive Surface.
    """

    def __init__(self, track, field_size=1):
        self.track = track
        self.scale = min(1.0, 2048 / max(track.width, track.height))
        self.size = ceil(track.width * self.scale), ceil(track.height * self.scale)
        self.density = np.zeros(self.size[::-1], dtype="u1")
        self.dirty = set()
        self.used = set()
        self.paths = {}
        # A single demonstration lap should leave a few flecks. Spread the
        # full grid's deposits over the race, even on a common braking line.
        self.rate = 1.0 / max(1, field_size) ** 0.55

    def _change(self, x, y, dose):
        col, row = int(x * self.scale), int(y * self.scale)
        if not (0 <= col < self.size[0] and 0 <= row < self.size[1]):
            return
        old = int(self.density[row, col])
        if dose:
            # Give each arriving piece a chance to find bare asphalt.
            new = old + round((255 - old) * min(1.0, dose))
        else:
            new = int(0.55 * old)
        if old != new:
            self.density[row, col] = new
            self.dirty.add((col // _TILE, row // _TILE))

    def capture(self, index, car):
        x, y = car.x, car.y
        if abs(car.speed) < 3 or not car._contacts:
            self.paths.pop(index, None)
            return
        previous = self.paths.get(index)
        if previous is None:
            self.paths[index] = x, y, 0.0, index * 37
            return
        old_x, old_y, carry, step = previous
        dx, dy = x - old_x, y - old_y
        distance = hypot(dx, dy)
        if distance > 4:
            # A reposition or a gap in observations is not a driven path.
            self.paths[index] = x, y, 0.0, step
            return
        total = carry + distance
        if total >= 1:
            c, s = cos(car.heading), sin(car.heading)
            while total >= 1:
                total -= 1
                step += 1
                f = total / distance
                self._pass(car, x - f * dx, y - f * dy, c, s, step)
        self.paths[index] = x, y, total, step

    def _pass(self, car, x, y, c, s, step):
        road = self.track.surface_at
        z = car.road_height
        if road(x, y, z) != ROAD:
            return
        # Sweep the tyre tracks and the narrow strip between them. Passing
        # through the dirty lane gradually opens another clean line.
        self._change(x, y, 0)
        for offset in (-car.HALF_TRACK, car.HALF_TRACK):
            self._change(x - s * offset, y + c * offset, 0)
        for i, (_, load, side, drive, _, _, grass, flat, _) in enumerate(car._contacts):
            if grass or flat or load <= 0:
                continue
            sign = 1 if i % 2 else -1
            axle = car.FRONT if i < 2 else -car.REAR
            tx = x + c * axle - s * sign * car.HALF_TRACK
            ty = y + s * axle + c * sign * car.HALF_TRACK
            if road(tx, ty, z) != ROAD:
                continue
            # Stagger the landing points of successive pieces. The loaded
            # outside wheels and the driven axle throw more, farther out.
            jitter = (step * 0.618034 + i * 0.381 + x * 0.027 + y * 0.043) % 1.0
            work = min(1.6, abs(side) + 0.7 * abs(drive))
            reach = (1.48 if i < 2 else 2.46) + 1.42 * jitter + 0.32 * work
            rx, ry = tx - s * sign * reach, ty + c * sign * reach
            if road(rx, ry, z) != ROAD:
                continue
            wear = car.tyre_scrub.wear[3 * i + 1] if car.tyre_scrub else 0.0
            force = min(1.6, load / (1550 if i < 2 else 1900))
            dose = self.rate * force * (0.035 + 0.065 * work) * (1 + 0.7 * wear)
            self._change(rx, ry, dose)

    def snapshot(self, restore=False):
        """Send only changed tiles. Rebuild the whole map on worker replacement."""
        self.used.update(self.dirty)
        patches = []
        for col, row in self.used if restore else self.dirty:
            x, y = col * _TILE, row * _TILE
            tile = self.density[y : y + _TILE, x : x + _TILE]
            patches.append(((x, y, tile.shape[1], tile.shape[0]), tile.tobytes()))
        self.dirty.clear()
        return MarbleMap(self.size, self.scale, restore, tuple(patches))


def draw_loose(target, cam, layer, fragments):
    """Classic camera. Sample just the visible neighbourhood of the same road map."""
    scale = layer.scale
    width, height = target.get_size()
    reach = ceil(hypot(width, height) * scale / cam.ppm)
    cx, cy = int(cam.origin.x * scale), int(cam.origin.y * scale)
    left, top = max(0, cx - reach), max(0, cy - reach)
    area = np.s_[top : cy + reach, left : cx + reach]
    if isinstance(layer, Marbles):
        levels = layer.density[area] / 255.0
    else:
        levels = layer.grid[area][:, :, 1]
    # Rank a fixed scatter in world coordinates. More pieces become visible
    # as the road gets dirty, without rerolling the pattern when panning.
    j, i = np.nonzero(levels)
    if i.size:
        counts = np.rint(12 * levels[j, i] ** 0.65).astype(int)
        cell, n = np.nonzero(counts[:, None] > np.arange(12))
        u, v = i[cell] + left, j[cell] + top
        seed = u * 137 + v * 407 + n * 79
        x = (u + (seed * 43 % 251) / 251.0) / scale - cam.origin.x
        y = (v + (seed * 97 % 257) / 257.0) / scale - cam.origin.y
        c, s = cam.ppm * cos(cam.angle), cam.ppm * sin(cam.angle)
        px = np.rint(cam.middle.x + c * x - s * y).astype(int)
        py = np.rint(cam.middle.y + s * x + c * y).astype(int)
        visible = (px >= 0) & (px < width) & (py >= 0) & (py < height)
        pg.surfarray.pixels3d(target)[px[visible], py[visible]] = (37, 36, 34)
    for piece in fragments:
        point = cam.screen((piece.x, piece.y))
        point.y -= piece.lift * cam.ppm
        pg.draw.circle(target, (24, 23, 22), point, max(1, round(piece.radius * cam.ppm)))
