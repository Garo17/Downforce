"""Wet tarmac, rain and tyre spray in the Grand Prix follow camera.

The road reflection samples the same water field as the tyre model. All
animation comes from race time so switching views or pausing is repeatable.
"""

from functools import lru_cache
from math import ceil, cos, sin
from random import Random

import numpy as np
import pygame as pg

from .neural import DT
from .track import PX_PER_M, ROAD
from .weather import tyre_water

Vec = pg.Vector2


@lru_cache(maxsize=1)
def _reflections():
    """A repeatable 128 metre patch of cloud reflections across rippled water."""
    rng = np.random.default_rng(105)
    patch = np.zeros((512, 512), dtype=np.float32)
    for dx, dy, strength in ((10, 20, 0.37), (24, 66, 0.26), (49, 138, 0.15), (122, 305, 0.08)):
        # Wrap interpolated noise across both seams of the patch.
        noise = rng.standard_normal((dx, dy))
        x = np.arange(512) * dx / 512
        y = np.arange(512) * dy / 512
        i, j = x.astype(int), y.astype(int)
        row = noise[i] + (noise[(i + 1) % dx] - noise[i]) * (x - i)[:, None]
        patch += strength * (row[:, j] + (row[:, (j + 1) % dy] - row[:, j]) * (y - j))
    return patch


@lru_cache(maxsize=80)
def _mist(radius):
    """A soft cloud of atomised water for the trail behind a wheel."""
    size = 2 * radius + 1
    stamp = pg.Surface((size, size), pg.SRCALPHA)
    stamp.fill((221, 239, 250))
    x, y = np.ogrid[-1 : 1 : complex(size), -1 : 1 : complex(size)]
    noise = np.random.default_rng(radius).uniform(0.28, 1.5, size=(size, size))
    pg.surfarray.pixels_alpha(stamp)[:] = 146 * noise * np.maximum(0, 1 - x * x - y * y) ** 2
    return stamp


class RainArt:
    def __init__(self, track):
        self.cells = track.cells
        self.sheet = None
        rng = Random(1967)
        self.drops = [
            (
                rng.random(),
                rng.random(),
                rng.uniform(370, 920),
                rng.uniform(0.35, 0.5),
                rng.randint(74, 149),
            )
            for _ in range(320)
        ]

    def _resize(self, size):
        """Shade at the coarser scale of the water grid, then add fine spray."""
        self.sheet = pg.Surface(size, pg.SRCALPHA)
        w, h = size
        nx, ny = ceil(w / 5), ceil(h / 5)
        self.tile = pg.Surface((nx, ny), pg.SRCALPHA)
        self.u = np.linspace(0, w - 1, nx, dtype=np.float32)[:, None]
        self.v = np.linspace(0, h - 1, ny, dtype=np.float32)[None, :]

    def _surface(self, cam, weather, rain):
        # Reverse the camera projection. Puddles stay on the same pieces of road
        # when the follow camera turns, zooms, or moves to another driver.
        cs, sn = cos(cam.angle) / cam.ppm, sin(cam.angle) / cam.ppm
        u, v = self.u - cam.middle.x, self.v - cam.middle.y
        x = cam.origin.x + (u * cs + v * sn)
        y = cam.origin.y + (v * cs - u * sn)
        h, w = self.cells.shape
        ix = np.clip((x * PX_PER_M).astype(np.int32), 0, w - 1)
        iy = np.clip((y * PX_PER_M).astype(np.int32), 0, h - 1)
        pavement = self.cells[iy, ix] == ROAD
        water = weather.water_at_many(x, y)
        # Soften the visible boundaries between adjacent drainage tiles.
        radius = max(1, round(cam.ppm / 12))
        for axis in (0, 1):
            edges = np.moveaxis(water, axis, 0)
            blurred = edges.copy()
            delta = 0.25 * (edges[radius:] - edges[:-radius])
            blurred[:-radius] += delta
            blurred[radius:] -= delta
            water = np.moveaxis(blurred, 0, axis)
        wet = water * pavement
        # Dark asphalt under a thin film, broken reflections of the pale sky
        # where water accumulates. The irregular highlights are in world space.
        ripple = _reflections()[(x * 4).astype(np.int32) & 511, (y * 4).astype(np.int32) & 511]
        glint = np.clip((wet - 0.55) * 1.28 + ripple, 0, 1) ** 2 * pavement
        cloud = rain * 0.8 + weather.rain * 0.2
        rgb = pg.surfarray.pixels3d(self.tile)
        rgb[:, :, 0] = 15 + glint * 96
        rgb[:, :, 1] = 37 + glint * 93
        rgb[:, :, 2] = 58 + glint * 90
        del rgb
        pg.surfarray.pixels_alpha(self.tile)[:] = cloud * 83 + wet * 100
        pg.transform.smoothscale(self.tile, self.sheet.get_size(), self.sheet)

    def _rain(self, t, rain):
        w, h = self.sheet.get_size()
        wind = 0.07 * sin(0.7 * t)
        # Different heights and fall speeds keep the sheet from moving as a tile.
        for i in range(round(len(self.drops) * rain)):
            u, v, speed, slope, brightness = self.drops[i]
            x = (u * w - t * speed * slope) % (w + 40) - 20
            y = (v * h + t * speed) % (h + 40) - 20
            length = speed * 0.021 - 2
            pg.draw.aaline(
                self.sheet,
                (208, 233, 250, brightness),
                (x, y),
                (x + length * (slope + wind), y - length),
            )

    def _spray(self, dst, cam, gp, active, t):
        bounds = dst.get_rect().inflate(40 * cam.ppm, 40 * cam.ppm)
        for i in active:
            car = gp.cars[i]
            speed = car.speed
            point = cam.screen((car.x, car.y))
            if speed <= 3 or not bounds.collidepoint(point):
                continue
            intensity = float(min(1, (speed - 3) / 30) * tyre_water(gp.weather, car))
            if intensity < 0.04:
                continue
            heading = car.heading + cam.angle
            forward = Vec(cos(heading), sin(heading)) * cam.ppm
            across = Vec(-forward.y, forward.x)
            rear = point - forward * car.REAR
            # Spray separates into two fans leaving the rear contact patches.
            # Approximate the short wake as a circular arc at the current yaw.
            length = min(21, speed * 0.46) * (0.5 + 0.5 * intensity)
            for side in (-1, 1):
                wheel = rear + across * (car.HALF_TRACK * side)
                flow = (t * 34 + i * 0.13 + side * 0.2) % 1
                for j in range(17):
                    phase = (j + flow) / 17
                    d = phase**1.22 * length
                    drift = d * (0.1 + 0.045 * sin(t * 11 - phase * 15 + side + i)) * side
                    bend = d * d * car.yaw_rate / (2 * speed)
                    p = wheel - forward * d + across * (drift + bend)
                    r = max(2, round(cam.ppm * (0.38 + d * 0.158)))
                    mist = _mist(r)
                    mist.set_alpha(round(250 * intensity * (1 - phase) ** 1.5))
                    dst.blit(mist, (p.x - r, p.y - r))

    def draw(self, dst, cam, gp, active, focus, elapsed=None):
        """Draw after the camera's landscape and before painting cars or tags."""
        weather = gp.weather
        if not weather.enabled or not (weather.rain or weather.water or np.any(weather.grid)):
            return
        car = gp.cars[focus]
        rain = weather.rain_at(car.x, car.y)
        if self.sheet is None or dst.get_size() != self.sheet.get_size():
            self._resize(dst.get_size())
        t = gp.race.elapsed - gp.countdown * DT if elapsed is None else elapsed
        self._surface(cam, weather, rain)
        self._rain(t, rain)
        dst.blit(self.sheet, (0, 0))
        self._spray(dst, cam, gp, active, t)
