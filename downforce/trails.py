"""Short-lived wheel effects and a bounded, session-local layer of rubber."""

from functools import lru_cache
from math import ceil, cos, degrees, floor, sin, sqrt

import numpy as np
import pygame as pg

from .marbles_1989 import Marbles, draw_loose
from .track import PX_PER_M, ROAD


class RubberAtlas:
    """Pack only road tiles. The first rows of the R8 texture map world tiles
    to pairs of byte coordinates without needing another material sampler.
    """

    def __init__(self, track):
        road = track.cells == ROAD
        h, w = road.shape
        self.metres = 4
        while True:
            step = self.metres * PX_PER_M
            rows = np.maximum.reduceat(road, np.arange(0, h, step), axis=0)
            paved = np.maximum.reduceat(rows, np.arange(0, w, step), axis=1)
            count = np.count_nonzero(paved)
            side = max(1, ceil(sqrt(count)))
            if side <= 255 and max(paved.shape) <= 4096:
                break
            self.metres *= 2
        ny, nx = paved.shape
        # Aim for 7-9 samples across a tyre. Leave a one-texel apron on
        # each side so bilinear filtering sees the same pixels at every join.
        self.pitch = min(32 * self.metres + 2, (8192 - ny) // side)
        self.ppm = (self.pitch - 2) / self.metres
        self.size = max(2 * nx, side * self.pitch), ny + side * self.pitch
        self.lookup = np.full((ny, nx, 2), 255, dtype="u1")
        y, x = np.divmod(np.arange(count), side)
        self.lookup[paved] = np.column_stack((x, y))

    def origin(self, col, row):
        x, y = self.lookup[row, col]
        if x != 255:
            return int(x) * self.pitch, int(y) * self.pitch + len(self.lookup)


@lru_cache(maxsize=1)
def _rubber():
    """A repeatable 128 m strip in tyre space. Each wheel starts at a different point."""
    rng = np.random.default_rng(1989)
    s = np.arange(4096)
    across = np.linspace(-1, 1, 65)

    def noise(spacing):
        knots = np.arange(0, len(s), spacing)
        return np.interp(s, knots, rng.uniform(-1, 1, len(knots)), period=len(s))[:, None]

    # Pressure shifts slowly, with quicker interruptions as the rubber grabs.
    density = 0.92 + 0.31 * noise(64) + 0.15 * noise(13) + 0.09 * noise(3)
    ink = density * (1 + 0.18 * across * noise(48))
    # Some parts of the contact patch scrub clean. The lighter streaks
    # wander and merge over metres, independently of the simulation ticks.
    for lane in (-0.53, 0.42, 0.77):
        centre = lane + 0.13 * noise(62) + 0.04 * noise(9)
        depth = 0.46 + 0.31 * noise(53) + 0.12 * noise(8)
        ink *= 1 - depth * np.exp(-(((across - centre) / 0.18) ** 2))
    return np.clip(ink, 0.12, 1)


def _stroke(a, b, radius, start, end, phase, ppm):
    """Sample parallel streaks along a round-ended stroke, in texel space."""
    edge = max(0.8, radius * 0.36)
    reach = radius + edge
    x = floor(min(a.x, b.x) - reach)
    y = floor(min(a.y, b.y) - reach)
    right = ceil(max(a.x, b.x) + reach)
    bottom = ceil(max(a.y, b.y) + reach)
    dx = np.arange(x, right) + (0.5 - a.x)
    dy = np.arange(y, bottom)[:, None] + (0.5 - a.y)
    v = b - a
    length = max(v.length(), 1e-6)
    along = (dx * v.x + dy * v.y) / length
    t = np.clip(along / length, 0, 1)
    distance = np.sqrt((dx - v.x * t) ** 2 + (dy - v.y * t) ** 2)
    f = np.clip((reach - distance) / (2 * edge), 0, 1)
    # Keep the streaks straight through the overlapping end caps. Measuring
    # across the rounded cap instead would leave a bead at every join.
    side = (dy * v.x - dx * v.y) / (length * radius)
    u = np.rint((phase + along / ppm) * 32).astype(int) % 4096
    lane = np.rint(np.clip(side, -1, 1) * 32 + 32).astype(int)
    ink = _rubber()[u, lane] * (start + (end - start) * t)
    return pg.Rect(x, y, right - x, bottom - y), (ink * f * f * (3 - 2 * f) + 0.5).astype("u1")


def _tyre_paths(track):
    """Old rubber on the racing line, with shorter lock-ups entering bends."""
    from .raceway_map import layout

    if layout(track):
        return
    # The centreline comes from a half-metre grid. Smooth its stair steps
    # before offsetting the wheels, including across the timing line.
    road = np.asarray(track.route)
    kernel = np.hanning(13)
    road = np.column_stack(
        [np.convolve(np.pad(axis, 6, "wrap"), kernel / kernel.sum(), "valid") for axis in road.T]
    )
    heading = np.roll(road, -1, axis=0) - np.roll(road, 1, axis=0)
    heading /= np.maximum(0.001, np.linalg.norm(heading, axis=1, keepdims=True))
    normal = heading[:, ::-1] * (-1, 1)
    turn = np.roll(heading, -9, axis=0) - np.roll(heading, 9, axis=0)
    bend = (normal * turn).sum(axis=1)
    load = np.minimum(1, abs(bend) * 1.7)
    line = road + normal * (1.8 * bend.clip(-0.85, 0.85))[:, None]
    # This mask belongs to the ground. A raised crossing must not leave
    # a second pair of wheel tracks across the road underneath.
    pavement = track.route_elevations <= 0.01 if track.decks else np.ones(len(road), bool)
    wear = (34 + 42 * load) * pavement
    for side in (-0.78, 0.78):
        path = line + normal * side
        yield np.vstack((path, path[0])), 0.34, np.r_[wear, wear[0]]

    # Choose the tightest part of each corner once. Some drivers lock only
    # the inside front, and they seldom brake at exactly the same station.
    rng = np.random.default_rng(1967)
    used = np.zeros(len(road), bool)
    for i in np.argsort(-abs(bend)):
        if abs(bend[i]) < 0.25:
            break
        if used[i]:
            continue
        used[(i + np.arange(-30, 31)) % len(road)] = True
        for _ in range(2):
            length = rng.integers(12, 30)
            station = (i - rng.integers(15, 31) + np.arange(length + 1)) % len(road)
            t = np.linspace(0, 1, length + 1)
            offset = rng.uniform(-1.1, 1.1) + rng.uniform(-0.8, 0.8) * t
            for side in (-0.74, 0.74):
                if side * bend[i] < 0 and rng.random() < 0.45:
                    continue
                path = line[station] + normal[station] * (offset + side)[:, None]
                pressure = rng.uniform(110, 168) * np.sin(np.pi * t) ** 0.6
                yield path, 0.24, pressure * pavement[station]


class Trails:
    """Allocate just the marked tiles. Send changed rectangles to the GPU."""

    def __init__(self, track):
        self.track = track
        self.atlas = RubberAtlas(track)
        self.tiles = {}
        self.axles = {}
        self.strokes = {}
        self.dirty = {}
        self.shifts = {}
        self.emissions = {}
        self.field_size = 1
        self.marbles = None
        self.gp_surface = None
        self.flight = None
        self.lockups = None
        self.clock = 0.0

    @classmethod
    def on_circuit(cls, track, slots=False):
        """Seed the same tiles used by live slides, software views and press photos."""
        trails = cls(track)
        trails.field_size = len(slots) if isinstance(slots, (list, tuple)) else 2 if slots else 1
        if track.adelaide:
            from .adelaide_paving import tyre_paths

            paths = tyre_paths(track, slots)
        else:
            paths = _tyre_paths(track)
        for i, (points, width, strengths) in enumerate(paths):
            phase = i * 37.19 % 128
            a = pg.Vector2(points[0])
            for j, point in enumerate(points[1:]):
                b = pg.Vector2(point)
                if (
                    (strengths[j] or strengths[j + 1])
                    and track.surface_at(*a) == ROAD
                    and track.surface_at(*b) == ROAD
                ):
                    trails._mark(a, b, width, strengths[j + 1], phase=phase, start=strengths[j])
                phase += a.distance_to(b)
                a = b
        return trails

    def restart(self):
        """Keep old rubber but never connect it to a new starting position."""
        self.axles.clear()
        self.strokes.clear()
        self.shifts.clear()
        self.emissions.clear()
        self.marbles = None
        self.gp_surface = None
        self.flight = None
        self.lockups = None

    def capture(self, index, car, now, braking, *, slip=None, stint=None, wind=(0., 0.)):
        if slip is None:
            slip = car.slip
        haze = slip
        wheel_marks = False
        if getattr(car.wing, "year", None) == 1989 or getattr(car.engine_spec, "voice_1989", False):
            self.clock = now
            if self.flight is None:
                from .lockup_1989 import Lockups
                from .rubber_flight import RubberFlight

                self.flight = RubberFlight()
                self.lockups = Lockups()
            wheel_marks = self.lockups.capture(
                index, car, now, self.track, self._mark, stint.water if stint else 0., wind
            )
            # Only driven-wheel slip should produce the old twin rear plumes.
            # Aggregate slip also spikes on turn-in and when a front locks.
            haze = 0.0
            if not wheel_marks and slip > 0.47:
                for speed, load, _, drive, _, _, grass, flat, _ in car._contacts[2:]:
                    if load > 0 and not grass and not flat:
                        spin = (drive if speed >= 0 else -drive) - 1
                        haze = max(haze, min(slip, spin * 1.7))
            if stint is None:
                # The solo, duel and full-grid sessions have no GP Surface.
                if self.marbles is None:
                    self.marbles = Marbles(self.track, self.field_size)
                self.marbles.capture(index, car)
                self.flight.capture(index, car, now, slip)
            else:
                self.flight.capture(index, car, now, slip, stint.water, wear=stint.tread.wear)
        gear, last = self.shifts.get(index, (car.gear, -10.0))
        # A momentary lift at a high-rev shift leaves unburnt fuel in the collector.
        if gear != car.gear and car.rpm > 6800 and gear > 0 and car.gear > 0:
            last = now
        self.shifts[index] = (car.gear, last)
        speed = abs(car.speed)
        off = 0
        if speed > 3:
            dx, dy = cos(car.heading), sin(car.heading)
            x, y = car.x - car.REAR * dx, car.y - car.REAR * dy
            for bit, side in ((1, -car.HALF_TRACK), (2, car.HALF_TRACK)):
                if self.track.surface_at(x - dy * side, y + dx * side) == 0:
                    off |= bit
        flash = max(0, 1 - (now - last) / 0.14)
        smoke = max(0, 1 - (now - last) / 0.51)
        self.emissions[index + 7] = (off, flash, smoke, haze if speed > 5 else 0.0)
        if wheel_marks or slip < 0.36 or speed < 5 or self.track.surface_at(car.x, car.y) != ROAD:
            self.axles.pop(index, None)
            self.strokes.pop(index, None)
            return
        axis = pg.Vector2(dx, dy)
        axle = pg.Vector2(car.x, car.y) + axis * (car.FRONT if braking else -car.REAR)
        offset = pg.Vector2(-dy, dx) * car.HALF_TRACK
        points = axle - offset, axle + offset
        previous = self.axles.get(index)
        self.axles[index] = points
        width = 0.21 if braking else 0.29
        strength = 110 + 140 * slip
        strokes = self.strokes.setdefault(index, [None, None])
        for wheel, b in enumerate(points):
            if self.track.surface_at(*b) != ROAD:
                strokes[wheel] = None
                continue
            if not previous or not strokes[wheel] or previous[wheel].distance_squared_to(b) > 2:
                phase = (b.x * 3.7 + b.y * 2.3 + wheel * 41 + index * 13) % 128
                strokes[wheel] = phase, 0.25 * strength
                continue
            phase, last = strokes[wheel]
            a = previous[wheel]
            self._mark(a, b, width, strength, phase=phase, start=last)
            strokes[wheel] = phase + a.distance_to(b), strength

    def _mark(self, a, b, width, strength, *, phase=0, start=None):
        atlas = self.atlas
        ppm, pitch = atlas.ppm, atlas.pitch
        rect, mask = _stroke(
            a * ppm, b * ppm, width * ppm / 2,
            strength if start is None else start, strength, phase, ppm,
        )
        size = pitch - 2
        ny, nx = atlas.lookup.shape[:2]
        # Include neighbouring aprons even if the stroke only touches a tile edge.
        for row in range(max(0, (rect.top - 1) // size), min(ny, rect.bottom // size + 1)):
            for col in range(max(0, (rect.left - 1) // size), min(nx, rect.right // size + 1)):
                key = col, row
                if key not in self.tiles:
                    if atlas.origin(col, row) is None:
                        continue
                    self.tiles[key] = np.zeros((pitch, pitch), "u1")
                tile = pg.Rect(col * size - 1, row * size - 1, pitch, pitch)
                patch = rect.clip(tile)
                x, y, w, h = patch.move(-rect.x, -rect.y)
                local = patch.move(-tile.x, -tile.y)
                dst = self.tiles[key][local.top : local.bottom, local.left : local.right]
                # Shared end caps and crossing passes must never erase older rubber.
                np.maximum(dst, mask[y : y + h, x : x + w], out=dst)
                self.dirty[key] = local.union(self.dirty.get(key, local))

    def fleet(self, run, active, now):
        wind = getattr(getattr(run, "climate", None), "wind", (0., 0.))
        for i in active:
            car = run.cars[i]
            self.capture(i, car, now, car._long_g < -0.45, stint=run.stints[i], wind=wind)
        if self.flight:
            self.clock = now
            self.gp_surface = run.surface

    def patches(self, restore=False):
        updates = []
        for key in self.tiles if restore else self.dirty:
            tile = self.tiles[key]
            region = pg.Rect((0, 0), tile.shape) if restore else self.dirty[key]
            data = tile[region.top : region.bottom, region.left : region.right]
            updates.append((tuple(region.move(self.atlas.origin(*key))), data.tobytes()))
        self.dirty.clear()
        return tuple(updates)

    def draw(self, target, cam):
        """Use the same smooth tyre mask over the lower-resolution software map."""
        if self.flight and (self.marbles or self.gp_surface):
            draw_loose(target, cam, self.marbles or self.gp_surface, self.flight.snapshot(self.clock))
        if self.tiles:
            self._draw_marks(target, cam)
        if self.lockups:
            from .lockup_art import draw_smoke

            draw_smoke(target, cam, self.lockups.snapshot(self.clock))

    def _draw_marks(self, target, cam):
        metres = self.atlas.metres
        margin = ceil(metres * cam.ppm)
        bounds = target.get_rect().inflate(2 * margin, 2 * margin)
        layer = None
        for (col, row), tile in self.tiles.items():
            centre = cam.screen(((col + 0.5) * metres, (row + 0.5) * metres))
            if not bounds.collidepoint(centre):
                continue
            if layer is None:
                layer = pg.Surface(target.get_size(), pg.SRCALPHA)
                stamp = pg.Surface(tile.shape, pg.SRCALPHA)
            pg.surfarray.pixels_alpha(stamp)[:] = tile.T // 2
            mark = pg.transform.rotozoom(stamp, -degrees(cam.angle), cam.ppm / self.atlas.ppm)
            # The aprons overlap. Use the stronger sample just once.
            layer.blit(mark, mark.get_rect(center=centre), special_flags=pg.BLEND_RGBA_MAX)
        if layer is not None:
            target.blit(layer, (0, 0))


def airborne(out, view, p, terrain, data):
    """Eject clods from the loaded rear wheels and let the heavier grit fall first."""
    grass, flash, smoke, slip = data
    if not (grass or flash or smoke or slip > 0.47):
        return
    c, s = cos(p.heading), sin(p.heading)
    speed = abs(p.speed)
    ca, sa = cos(view.angle), sin(view.angle)
    ct, st = cos(view.tilt), sin(view.tilt)

    def point(length, side):
        return p.x - c * length - s * side, p.y - s * length + c * side

    def puff(x, y, z, r, colour, alpha, seed):
        quad = [
            (
                x + r * (ca * u + sa * ct * v),
                y + r * (-sa * u + ca * ct * v),
                z - r * st * v,
                u,
                v,
                -seed,
                *colour,
                alpha,
            )
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        out.extend((quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]))

    for bit, side in ((1, -1), (2, 1)):
        if grass & bit:
            for i in range(35):
                seed = i * 7.31 + side
                t = (p.elapsed * (1.79 + 0.52 * sin(seed)) + 0.713 * i) % 1
                length = 1.1 + t * (0.21 + 0.11 * sin(seed)) * min(speed, 40)
                x, y = point(length, side * (0.71 + t * (0.64 + sin(seed * 2))))
                z = (
                    terrain.sample(x, y)
                    + 0.05
                    + t * (1 - t) * (1.8 + 1.45 * sin(seed * 4)) * min(1, speed / 12)
                )
                if i < 9:
                    puff(x, y, z + 0.07, 0.17 + t * 0.6, (0.65, 0.56, 0.38), 0.30 * (1 - t), i + t)
                else:
                    col = (0.30, 0.41, 0.10) if i % 3 else (0.53, 0.39, 0.21)
                    r = 0.024 + 0.017 * cos(seed)
                    out.extend(
                        (
                            (x - r, y - r, z, 0, 0, 1, *col, 1 - t),
                            (x + r, y + r, z, 0, 0, 1, *col, 1 - t),
                            (x + r * sin(seed), y - r, z + r * 2, 0, 0, 1, *col, 1 - t),
                        )
                    )
        elif slip > 0.47:
            for i in range(10):
                t = (p.elapsed * 2.8 + i * 0.1) % 1
                x, y = point(1.03 + t * min(9, speed * 0.34), side * (0.72 + 0.23 * sin(i * 4) * t))
                puff(
                    x,
                    y,
                    terrain.sample(x, y) + 0.14 + t * 0.32,
                    0.24 + t * 0.72,
                    (0.72, 0.74, 0.72),
                    0.34 * slip * (1 - t),
                    i + t,
                )
        if smoke:
            for i in range(9):
                t = (p.elapsed * 2.32 + i / 9) % 1
                x, y = point(
                    1.9 + t * (0.64 + min(5, speed * 0.14)), side * (0.33 + 0.1 * sin(i * 4) * t)
                )
                puff(
                    x,
                    y,
                    terrain.sample(x, y) + 0.39 + t * 0.7,
                    0.13 + t * 0.53,
                    (0.51, 0.57, 0.59),
                    0.42 * smoke * (1 - t),
                    i + t,
                )
        if flash:
            for i in range(9):
                t = i / 9
                x, y = point(
                    1.82 + t * (0.95 + 0.14 * sin(127 * p.elapsed + side)) * flash, side * 0.32
                )
                puff(
                    x,
                    y,
                    p.z + 0.37 - p.pitch * 1.82 + t * 0.08,
                    0.113 * (1 - 0.61 * t),
                    (1.0, 0.78 - 0.56 * t, 0.04),
                    flash**0.4,
                    i + p.elapsed,
                )
