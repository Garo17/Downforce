"""Race-clock weather. A rain front crosses the map in world coordinates.

The water level is a game scale from bare asphalt to standing water. The sky
is reproducible from the grid seed. The water also depends on who drove where.
"""

import math
import random
from bisect import bisect_right

import numpy as np

from .contact_data import footprints
from .track import PX_PER_M, ROAD

MODES = ("dry", "showers", "rain", "random")
WET_POINT = 0.32
DRY_POINT = 0.22


def tyre_water(weather, car):
    """Mean water under the four tyres for spray and live telemetry."""
    return 0.25 * sum(weather.water_at(x, y) for x, y in footprints(car))


class Forecast:
    """Independent of the driver RNG. Lap numbers are estimates for the pit wall."""

    def __init__(self, mode, seed, laps, lap_seconds):
        if mode not in MODES:
            raise ValueError("Unknown weather preset")
        self.mode = mode
        self.laps = laps
        self.lap_seconds = max(5.0, lap_seconds)
        duration = self.lap_seconds * laps
        rng = random.Random(seed ^ 0xDF1967)
        self.bearing = rng.uniform(0, 2 * math.pi)
        self.span = min(43, duration * 0.128)
        # Short exhibition distances use a shorter rain and drying cycle.
        self.rate = max(1.0, 250 / duration)
        self.bands = []
        self.wet_start = mode == "rain"
        if mode == "showers":
            self.bands = [(0.15, 0.58, 0.96)]
        elif mode == "rain":
            self.bands = [(-1, None, 0.78)]
        elif mode == "random":
            style = rng.randrange(6)
            if style in (1, 2):
                start = rng.uniform(0.1, 0.42)
                self.bands = [(start, start + rng.uniform(0.22, 0.47), rng.uniform(0.6, 1))]
            elif style == 3:
                self.bands = [(0.08, 0.32, 0.75), (0.62, None, 1.0)]
            elif style == 4:
                self.bands = [(-1, rng.uniform(0.25, 0.69), 0.9)]
            elif style == 5:
                self.bands = [(rng.uniform(0.33, 0.7), None, rng.uniform(0.65, 1))]
            self.wet_start = style == 4
        # Use one set of knots for point sampling, map integration and forecasts.
        ramp = min(duration * 0.057, 24)
        self.events = []
        knots = [(-2 * duration, 0)]
        for start, end, strength in self.bands:
            t = start * duration
            knots.extend([(t - ramp / 2, 0), (t + ramp / 2, strength)])
            if start > 0:
                self.events.append((t, True))
            if end is not None:
                t = end * duration
                knots.extend([(t - ramp / 2, strength), (t + ramp / 2, 0)])
                self.events.append((t, False))
        self.times, self.levels = zip(*knots)

    def intensity(self, seconds):
        j = bisect_right(self.times, seconds)
        if j == 0:
            return 0.0
        if j == len(self.times):
            return self.levels[-1]
        a, b = self.times[j - 1], self.times[j]
        return self.levels[j - 1] + (self.levels[j] - self.levels[j - 1]) * (seconds - a) / (b - a)

    def outlook(self, elapsed=None):
        for when, arriving in self.events:
            if elapsed is None:
                continue
            if when > elapsed:
                seconds = math.ceil(when - elapsed)
                return ("Rain" if arriving else "Easing") + f" in ~{seconds // 60}:{seconds % 60:02}"
        if elapsed is not None:
            return "Rain continuing" if self.levels[-1] else "Clearing" if self.bands else "Staying dry"
        if not self.bands:
            return "Dry throughout"
        if not self.events:
            return "Wet start  /  steady rain"
        parts = ["Wet start"] if self.wet_start else []
        for t, on in self.events:
            lap = min(self.laps, 1 + int(t / self.lap_seconds))
            parts.append(("Rain" if on else "Easing") + f" ~L{lap}")
        return "  /  ".join(parts)

    def expected_water(self, seconds):
        """Rough planning estimate. Drainage and traffic make the real line vary."""
        level = 0.0
        for start, end, peak in self.bands:
            age = (seconds - start * self.lap_seconds * self.laps) * self.rate
            if age < 0:
                continue
            since_end = (
                0 if end is None else max(0, (seconds - end * self.lap_seconds * self.laps) * self.rate)
            )
            level = max(
                level, peak * (1 - math.exp(-0.053 * (age - since_end))) * math.exp(-0.023 * since_end)
            )
        return level


def make_forecast(mode, seed, laps, practice):
    if isinstance(mode, Forecast):
        return mode
    lap = (
        practice.best.lap
        if practice.done.is_set() and practice.best
        else practice.road.track.length / 30
    )
    return Forecast(mode, seed, laps, lap)


def road_cells(track):
    """Shared coordinates for drainage, sun exposure and heat storage."""
    rows, cols = track.cells.shape
    stride = max(3, math.ceil(max(rows, cols) / 800))
    scale = PX_PER_M / stride
    road = np.zeros((math.ceil(rows / stride), math.ceil(cols / stride)), dtype=bool)
    x, y = np.asarray(track.route).T
    line = ((y * scale).astype(int), (x * scale).astype(int))
    sample = track.cells[stride // 2 :: stride, stride // 2 :: stride]
    road[: sample.shape[0], : sample.shape[1]] = sample == ROAD
    road[line] = True
    for axis in (0, 1):
        road |= np.roll(road, -1, axis) | np.roll(road, 1, axis)
    return stride, road.shape, line, np.nonzero(road)


class Weather:
    """Integrate rainfall, evaporation and local drainage at four Hz."""

    def __init__(self, track, forecast):
        self.forecast = forecast
        self.mode = forecast.mode
        self.track = track
        self.elapsed = 0.0
        self.rain = self.water = 0.0
        self.sectors = (0.0,) * 3
        self.wet = forecast.wet_start
        self.enabled = bool(forecast.bands)
        self.peak = 0.0
        self.evaporation = 1.0
        self.line = np.zeros(len(track.route), np.float32)
        if not self.enabled:
            return
        # Near 1.5 metre cells on ordinary Paint circuits. Bound memory on large PNGs.
        rows, cols = track.cells.shape
        stride, shape, self.line_indices, self.indices = road_cells(track)
        self.scale = PX_PER_M / stride
        self.grid = np.zeros(shape, np.float32)
        self.ny, self.nx = self.grid.shape
        self.depth = memoryview(self.grid)
        iy, ix = self.indices
        x, y = (ix + 0.5) / self.scale, (iy + 0.5) / self.scale
        self.dx, self.dy = math.cos(forecast.bearing), math.sin(forecast.bearing)
        dist = x * self.dx + y * self.dy
        self.mid = float((dist.max() + dist.min()) / 2)
        self.sweep = forecast.span / max(1, float(np.ptp(dist)))
        self.lag = (dist - self.mid) * self.sweep
        if "drainage" in track.layers:
            d = track.layers["drainage"][
                np.minimum(rows - 1, iy * stride + stride // 2),
                np.minimum(cols - 1, ix * stride + stride // 2),
            ]
        else:
            # Small variations over the defaults leave shallow pools in low spots.
            d = 0.5 + 0.15 * np.sin(x * 0.076 + y * 0.045) + 0.10 * np.cos(y * 0.091 - x * 0.035)
        self.drain = (0.002 + 0.020 * d).astype(np.float32)
        if self.wet:
            self.grid[self.indices] = np.clip(0.92 - 0.34 * d, 0, 1)
        self.update(0)

    def rain_at(self, x, y):
        if not self.enabled:
            return 0.0
        return self.forecast.intensity(
            self.elapsed - (x * self.dx + y * self.dy - self.mid) * self.sweep
        )

    def water_at(self, x, y):
        if not self.enabled or x < 0 or y < 0:
            return 0.0
        i, j = int(y * self.scale), int(x * self.scale)
        return self.depth[i, j] if i < self.ny and j < self.nx else 0.0

    def water_at_many(self, x, y):
        if not self.enabled:
            return np.zeros(np.broadcast(x, y).shape, np.float32)
        i, j = (y * self.scale).astype(np.int32), (x * self.scale).astype(np.int32)
        return np.where(
            (x >= 0) & (y >= 0) & (i < self.ny) & (j < self.nx),
            self.grid[i.clip(0, self.ny - 1), j.clip(0, self.nx - 1)],
            0.0,
        )

    def pass_car(self, car):
        """Displace water along the actual driven path, once per physics tick."""
        if not self.enabled or car.x < 0 or car.y < 0:
            return
        # Split the displaced water between tyre tracks. At low resolution
        # the paths overlap. A point probe still represents a whole vehicle.
        paths = footprints(car) if hasattr(car, "HALF_TRACK") else ((car.x, car.y),)
        removal = min(0.15, 0.058 * abs(car.speed) * self.scale / 120) / len(paths)
        for x, y in paths:
            i, j = int(y * self.scale), int(x * self.scale)
            if x >= 0 and y >= 0 and i < self.ny and j < self.nx:
                depth = self.depth[i, j]
                if depth:
                    self.depth[i, j] = depth * (1 - removal)

    def update(self, seconds):
        dt = (seconds - self.elapsed) * self.forecast.rate
        self.elapsed = seconds
        if not self.enabled:
            return
        rain = np.interp(seconds - self.lag, self.forecast.times, self.forecast.levels).astype(
            np.float32
        )
        self.rain = float(rain.mean())
        water = self.grid[self.indices]
        # Evaporation continues on a dry sky. Drainage scales with film depth.
        water += dt * (
            0.045 * rain * (1 - 0.68 * water)
            - self.drain * water
            - 0.0036 * self.evaporation * (1 - rain)
        )
        self.grid[self.indices] = np.clip(water, 0.0, 1.0)
        self.line = self.grid[self.line_indices]
        self.sectors = tuple(float(part.mean()) for part in np.array_split(self.line, 3))
        self.water = float(self.line.mean())
        self.peak = max(self.peak, self.water)
        # Two thresholds keep borderline water levels from flipping the pit board.
        self.wet = self.water >= (DRY_POINT if self.wet else WET_POINT)
