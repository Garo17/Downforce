"""Local daylight and asphalt heat for practice, qualifying and the race.

World X points west, Y south. The clock is a gameplay approximation. The
GPU and the headless race share the direction of light and the cloud field.
"""

import math
import zlib

import numpy as np

from .contact_data import footprints
from .track import BARRIER, PX_PER_M
from .weather import road_cells

HOURS = (9, 13, 15, 17)
RACE_HOUR = 15
NOISE = np.random.default_rng(1967).integers(256, size=(256, 256), dtype="u1")


def _billow(x, y):
    """Smooth interpolation of the renderer's repeating 256 x 256 noise."""
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - ix, y - iy
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    x0, x1, y0, y1 = ix & 255, (ix + 1) & 255, iy & 255, (iy + 1) & 255
    a = (1 - u) * NOISE[y0, x0] + u * NOISE[y0, x1]
    b = (1 - u) * NOISE[y1, x0] + u * NOISE[y1, x1]
    return ((1 - v) * a + v * b) / 255


def _clouds(x, y, z, sun, wind, elapsed):
    sx, sy, sz = sun
    norm = math.sqrt(sx * sx + sy * sy + sz * sz)
    up = sz / norm
    distance = np.maximum(180, 520 - z) / (
        0.5 * (up + math.sqrt(up * up + 0.054)) * norm
    )
    a = (x - 11 * wind[0] * elapsed + sx * distance) / 395
    b = (y - 11 * wind[1] * elapsed + sy * distance) / 395
    cover = 0.54 * _billow(a, b)
    a, b = 1.72 * a - 1.26 * b, 1.26 * a + 1.72 * b
    cover += 0.29 * _billow(a + 13, b + 13)
    a, b = 1.72 * a - 1.26 * b, 1.26 * a + 1.72 * b
    cover += 0.17 * _billow(a - 9, b - 9)
    t = np.clip((cover - 0.43) / 0.23, 0, 1)
    return t * t * (3 - 2 * t)


class Climate:
    """One thermal value per road and shoulder cell, sampled by all cars."""

    def __init__(self, weather, start_hour=RACE_HOUR):
        if type(start_hour) is not int or start_hour not in HOURS:
            raise ValueError("Unknown session start time")
        self.start_hour = start_hour
        self.weather = weather
        track = weather.track
        forecast = weather.forecast
        self.wind = math.cos(forecast.bearing), math.sin(forecast.bearing)
        # Advance the sun during short exhibitions. Long races stay in daylight.
        self.rate = min(8.0, 3600 / (forecast.lap_seconds * forecast.laps))
        if weather.enabled:
            shape, self.scale = weather.grid.shape, weather.scale
            self.indices, self._route = weather.indices, weather.line_indices
        else:
            stride, shape, self._route, self.indices = road_cells(track)
            self.scale = PX_PER_M / stride
        self.ny, self.nx = shape
        self._grid = np.zeros(shape, dtype="f4")
        self._light = np.zeros_like(self._grid)
        self._temps = memoryview(self._grid)
        self._heat = np.zeros(len(self.indices[0]), dtype="f4")
        iy, ix = self.indices
        self._x, self._y = (ix + 0.5) / self.scale, (iy + 0.5) / self.scale
        self._z = self._height(self._x, self._y)
        # A small fixed difference between venues without consuming the driver's RNG.
        self._bias = (sum(map(ord, track.path.stem)) % 9) - 4
        self._bearing = None
        self.elapsed = 0.0
        self.update(0, initial=True)

    def _height(self, x, y):
        h = self.weather.track.layers.get("height")
        if h is None:
            return np.zeros_like(x)
        return h[
            (y * PX_PER_M).astype(int).clip(0, h.shape[0] - 1),
            (x * PX_PER_M).astype(int).clip(0, h.shape[1] - 1),
        ]

    def _terrain(self):
        """Approximate sunlight intercepted by barriers and rising ground."""
        sx, sy, _ = self.sun
        x, y, z = self._x, self._y, self._z
        cells = self.weather.track.cells
        shade = np.ones_like(x, dtype="f4")
        for h in (0.45, 0.95, 1.45):
            j = ((x + sx * h) * PX_PER_M).astype(int).clip(0, cells.shape[1] - 1)
            i = ((y + sy * h) * PX_PER_M).astype(int).clip(0, cells.shape[0] - 1)
            shade[cells[i, j] == BARRIER] = 0.12
        if "height" in self.weather.track.layers:
            dx = self._height(x + 1, y) - self._height(x - 1, y)
            dy = self._height(x, y + 1) - self._height(x, y - 1)
            shade *= np.clip(1 - (dx * sx + dy * sy) / 2, 0.15, 1.25)
            for h in (2, 5, 10, 20, 40):
                shade[self._height(x + sx * h, y + sy * h) > z + h] = 0.08
        return shade

    def _sky(self, seconds):
        self.elapsed = float(seconds)
        self.hour = min(18.5, self.start_hour + self.elapsed * self.rate / 3600)
        # Redraw the large static shadow map at two-minute solar intervals.
        bearing = int(self.hour * 30 + 1e-8)
        if bearing != self._bearing:
            angle = math.radians(15 * (bearing / 30 - 13))
            self.sun = (
                max(-1.8, min(1.8, math.tan(angle))),
                -0.55 / max(0.43, math.cos(angle)),
                1.0,
            )
            self.brightness = 0.35 + 0.65 * math.cos(angle)
            self._terrain_light = self._terrain()
            self._bearing = bearing
        w = self.weather
        cloud = _clouds(self._x, self._y, self._z, self.sun, self.wind, seconds)
        rain = 0.0
        if w.enabled:
            rain = np.interp(seconds - w.lag, w.forecast.times, w.forecast.levels)
        air = 19 + self._bias + 6 * math.cos(math.pi * (self.hour - 14.5) / 10)
        self.ambient = float(air - 4.6 * np.mean(rain) - 1.4 * cloud.mean())
        light = (
            self.brightness
            * self._terrain_light
            * (1 - 0.80 * cloud)
            * (1 - 0.94 * rain)
        )
        self._sunlight = np.clip(light, 0, 1).astype("f4")
        self._light[self.indices] = self._sunlight
        self.exposure = self._light[self._route]

    def _publish(self):
        self._grid[self.indices] = self._heat
        self.line = self._grid[self._route]
        self.road = float(self.line.mean())
        if self.weather.enabled:
            # Evaporation responds to stored energy even after the sun goes in.
            self.weather.evaporation = np.clip(
                0.84 + 0.014 * (self._heat - 24) + 0.34 * self._sunlight, 0.57, 1.55
            )

    def update(self, seconds, *, initial=False):
        dt = seconds - self.elapsed
        if dt <= 0 and not initial:
            return
        self._sky(seconds)
        water = self.weather.grid[self.indices] if self.weather.enabled else 0.0
        target = (
            self.ambient
            + (2.0 + 21.0 * self._sunlight) * (1 - 0.96 * water)
            - 3.0 * water
        )
        if initial:
            self._heat[:] = target
        else:
            # Thermal inertia smooths cloud passages. A water film pulls heat
            # out faster than still air and reduces absorbed solar energy.
            self._heat += (target - self._heat) * (
                1 - np.exp(-dt * (0.024 + 0.070 * water))
            )
        self._publish()

    def temperature_at(self, x, y):
        i, j = int(y * self.scale), int(x * self.scale)
        if x >= 0 and y >= 0 and i < self.ny and j < self.nx:
            return self._temps[i, j] or self.ambient
        return self.ambient

    def light_at(self, x, y):
        i, j = int(y * self.scale), int(x * self.scale)
        if x >= 0 and y >= 0 and i < self.ny and j < self.nx:
            return float(self._light[i, j])
        return 0.0

    def wheels(self, car):
        return tuple(self.temperature_at(x, y) for x, y in footprints(car))

    def to_dict(self):
        from .race_save import _encode

        # A power-of-two scale round-trips f32 readings without rounding.
        return {
            "start": self.start_hour,
            "elapsed": self.elapsed,
            "heat": _encode(self._heat / 64),
        }

    @classmethod
    def from_dict(cls, weather, data):
        from .race_save import _decode

        if type(data) is not dict or set(data) != {"start", "elapsed", "heat"}:
            raise ValueError("Missing track temperature record")
        seconds = data["elapsed"]
        if type(seconds) not in (int, float) or not 0 <= seconds <= 86400:
            raise ValueError("Invalid solar time")
        obj = cls(weather, data["start"])
        try:
            heat = _decode(data["heat"], obj._heat) * 64
        except (ValueError, TypeError, zlib.error) as exc:
            raise ValueError("Invalid track temperatures") from exc
        if not np.all((heat >= 1) & (heat <= 60)):
            raise ValueError("Implausible track temperature")
        obj._heat[:] = heat
        obj._sky(seconds)
        obj._publish()
        return obj
