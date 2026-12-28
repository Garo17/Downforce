"""DF-89 lock-up and wheelspin smoke, sampled at each sliding contact patch."""

from collections import deque
from math import cos, exp, sin, sqrt
from typing import NamedTuple

from pygame import Vector2

from .track import ROAD
from .tyre_1989 import lock_amount

_LIFE = 1.32
_SPACING = 0.38  # metres of slide between emissions
_CAPACITY = 1024
_EXIT_TIME = 0.85  # seconds after the driver unwinds the steering
_MAX_GAP = 0.05  # maximum time between samples of a continuous slide


class _Slide(NamedTuple):
    point: Vector2
    time: float
    started: float
    distance: float
    strength: float
    powered: bool


class Puff(NamedTuple):
    x: float
    y: float
    road_height: float
    lift: float
    radius: float
    alpha: float
    seed: int
    age: float


class _Source(NamedTuple):
    born: float
    x: float
    y: float
    road_height: float
    vx: float
    vy: float
    drift_x: float
    drift_y: float
    strength: float
    seed: int

    def sample(self, age):
        # The wake initially carries hot rubber forward. The entrained air
        # slows quickly, leaving the plume over the actual line of the slide.
        wake = 0.085 * (1 - exp(-6 * age))
        spread = sqrt(age)
        swirl = sin(self.seed * 3.17 + age * 4.7)
        radius = (0.255 + 0.48 * spread + 0.72 * age) * (1 + 0.14 * swirl)
        lift = 0.076 + (0.55 + 0.14 * sin(self.seed * 2.9)) * age + 0.10 * spread
        return Puff(
            self.x + self.vx * wake + self.drift_x * age,
            self.y + self.vy * wake + self.drift_y * age,
            self.road_height,
            lift,
            radius,
            self.strength * 0.40 * (1 - age / _LIFE) ** 1.55,
            self.seed,
            age,
        )


class Lockups:
    """Keep only live, world-space sources. Rendering never advances a slide."""

    def __init__(self):
        self._slides = {}
        self._sources = deque(maxlen=_CAPACITY)
        self._launching = set()
        self._exit_until = {}

    def _corner_exit(self, index, car, now, speed):
        # A fast sweeper may involve very little steering. Follow the lateral
        # load as well as the yaw rate, including through a gear change.
        if speed < 5 or car.gear < 0:
            self._exit_until.pop(index, None)
            return False
        if abs(car.yaw_rate) > 0.16 or abs(car.steering) > 0.04 or abs(car._lat_g) > 0.5:
            self._exit_until[index] = now + _EXIT_TIME
        return car.gear > 0 and now <= self._exit_until.get(index, -1.0)

    def capture(self, index, car, now, track, mark, water=0.0, wind=(0.0, 0.0)):
        """Return whether per-wheel tracks replace the generic axle effects."""
        while self._sources and now - self._sources[0].born >= _LIFE:
            self._sources.popleft()
        previous = self._slides.pop(index, None)
        # Arm at walking pace. A staggered start, a delayed clutch release and
        # a restart can all happen well after the race clock begins.
        speed = car.speed
        if car.gear != 1 or not -0.5 <= speed < car.REDLINE_SPEED[1]:
            self._launching.discard(index)
        elif speed < 5:
            self._launching.add(index)
        exiting = self._corner_exit(index, car, now, speed)
        powered = not any(row[4] > 0.02 for row in car._contacts)
        exit_spin = powered and index not in self._launching
        if exit_spin:
            # Preserve normal lateral skid marks until drive exceeds rear grip.
            if not exiting or not any(row[3] > 1 for row in car._contacts[2:]):
                return False
            # Don't revert to the generic paired plumes mid-slide.
            self._exit_until[index] = max(self._exit_until[index], now + _MAX_GAP)
        # The road model also stops depositing dry rubber at this depth.
        dry = max(0.0, 1 - 3 * water)
        if not dry:
            return True
        c, s = cos(car.heading), sin(car.heading)
        for i, contact in enumerate(car._contacts):
            speed, load, _, drive, _, _, grass, flat, _ = contact
            if powered:
                # Positive rear thrust is measured before the solver clips
                # it to the grip limit. The opposite tyre can still grip.
                if i < 2 or drive <= 1 or load <= 0 or grass or flat:
                    continue
                if exit_spin:
                    # A lightly loaded inside slick can skim the grip limit for
                    # much of a bend. Reserve a dense plume for sustained spin.
                    amount = min(1.0, (drive - 1) / 0.75) ** 2
                else:
                    amount = min(1.0, (drive - 1) / 0.36)
                work = min(1.0, load / 1600.0)
            else:
                amount = lock_amount(contact, car.brakes is None)
                if not amount:
                    continue
                work = min(1.0, load / 1300.0) * min(1.0, (abs(speed) - 10.0) / 19.0)
            side = 1 if i % 2 else -1
            axle = car.FRONT if i < 2 else -car.REAR
            x = car.x + c * axle - s * side * car.HALF_TRACK
            y = car.y + s * axle + c * side * car.HALF_TRACK
            if track.surface_at(x, y, car.road_height) != ROAD:
                continue
            strength = dry * sqrt(amount * work)
            point = Vector2(x, y)
            slides = self._slides.setdefault(index, {})
            last = previous.get(i) if previous else None
            if (
                last is None
                or last.powered != powered
                or not 0 < now - last.time <= _MAX_GAP
                or point.distance_to(last.point) > 3.0
            ):
                slides[i] = _Slide(point, now, now, 0.0, strength, powered)
                continue
            distance = point.distance_to(last.point)
            # A spinning tread can smoke before the chassis has moved a tyre
            # width. Keep sampling at low speed, but draw only real travel.
            advance = max(distance, 6.3 * (now - last.time)) if powered else distance
            total = last.distance + advance
            slides[i] = _Slide(point, now, last.started, total, strength, powered)
            if distance > 1e-6:
                mark(
                    last.point,
                    point,
                    0.21 if i < 2 else 0.29,
                    234 * strength,
                    phase=last.distance + 13 * index + 41 * i,
                    start=234 * last.strength,
                )
            # Sample by distance so the same slide looks continuous at both
            # 60 and 120 Hz, even when several metres elapse between frames.
            for step in range(
                int(last.distance / _SPACING) + 1, int(total / _SPACING) + 1
            ):
                f = min(1.0, (step * _SPACING - last.distance) / advance)
                born = last.time + f * (now - last.time)
                # A momentary chirp can leave a mark without boiling the tread.
                ramp = min(1.0, (born - last.started - 0.026) / 0.105)
                weight = (last.strength + f * (strength - last.strength)) * ramp
                if weight < 0.035:
                    continue
                seed = (
                    step * 103 + 173 * i + 271 * index + int(last.started * 120)
                ) % 4093
                drift = side * (0.34 + 0.72 * sin(seed * 1.19))
                out = side * (0.035 + 0.085 * sin(seed * 2.23))
                back = 0.11 if powered or speed > 0 else -0.11
                # A spinning slick throws smoke backwards into the wake.
                kick = 8.0 * weight if powered else 0.0
                px, py = last.point.lerp(point, f)
                self._sources.append(
                    _Source(
                        born,
                        px - c * back - s * out,
                        py - s * back + c * out,
                        car.road_height,
                        car.vx - c * kick,
                        car.vy - s * kick,
                        wind[0] - s * drift,
                        wind[1] + c * drift,
                        weight,
                        seed,
                    )
                )
        return True

    def snapshot(self, now):
        return tuple(
            source.sample(now - source.born)
            for source in self._sources
            if 0 <= now - source.born < _LIFE
        )


def plume(out, view, terrain, puffs, conditions):
    """Build the visible wisps for the existing translucent effects pass."""
    ca, sa = cos(view.angle), sin(view.angle)
    ct, st = cos(view.tilt), sin(view.tilt)
    width, height = view.size
    matrix = view.matrix.tolist()
    light = 1.0 if conditions is None else 0.58 + 0.42 * conditions.brightness
    visible = []
    for puff in puffs:
        x, y, r = puff.x, puff.y, puff.radius
        z = terrain.road_sample(x, y, puff.road_height) + puff.lift
        a, b, c, d = matrix[3]
        depth = a * x + b * y + c * z + d
        if depth <= 0:
            continue
        diameter = 2.0 * view.ppm * r / depth
        if diameter < 0.8:
            continue
        a, b, c, d = matrix[0]
        if abs(a * x + b * y + c * z + d) > depth * (1 + diameter / width):
            continue
        a, b, c, d = matrix[1]
        if abs(a * x + b * y + c * z + d) > depth * (1 + diameter / height):
            continue
        # Thin out a wisp as a chasing lens passes through it.
        alpha = puff.alpha * min(1.0, (0.66 * height / diameter) ** 2)
        if alpha > 0.006:
            visible.append((depth, puff, z, alpha))
    visible.sort(key=lambda row: row[0], reverse=True)
    for _, puff, z, alpha in visible:
        r = puff.radius
        seed = 4.0 + puff.seed % 251 + 0.54 * puff.age
        quad = [
            (
                puff.x + r * (ca * u + sa * ct * v),
                puff.y + r * (-sa * u + ca * ct * v),
                z - r * st * v,
                u,
                v,
                seed,
                # The shader interpolates ground clearance across the quad.
                light,
                puff.lift - r * st * v,
                r,
                alpha,
            )
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        out.extend((quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]))
