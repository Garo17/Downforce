"""Short-lived pieces of tread shed by the 1989 cars."""

from collections import deque
from math import copysign, cos, hypot, sin, tau
from random import Random
from typing import NamedTuple

_CAPACITY = 192
_BOUNCE = 0.17
_ROLL = 0.13
_REBOUND = 0.57
_GRAVITY = 9.81
_LIFT = 0.09


class _Chip(NamedTuple):
    born: float
    x: float
    y: float
    vx: float
    vy: float
    road_height: float
    hop: float
    radius: float
    phase: float
    spin: float
    shape: int


class _Fragment(NamedTuple):
    x: float
    y: float
    lift: float
    road_height: float
    radius: float
    heading: float
    tumble: float
    shape: int
    alpha: float


class RubberFlight:
    """Integrate shedding on the race clock and keep each piece in world space."""

    def __init__(self):
        self._cars = {}
        self._chips = deque(maxlen=_CAPACITY)
        self._random = Random(1989)

    def capture(self, index, car, now, slip, wet=0.0, *, wear=None):
        if index in self._cars:
            previous, credit = self._cars[index]
        else:
            previous = now
            # Stagger the wheels and cars even through identical grid launches.
            credit = [(index * 0.618 + k * 0.381) % 1 for k in range(4)]
        self._cars[index] = now, credit
        dt = now - previous
        if not 0 < dt <= 0.05 or not car._contacts:
            return
        speed = hypot(car.vx, car.vy)
        if speed < 6:
            return
        pace = min(1.0, (speed - 6.0) / 29.0)
        dry = 1.0 - 0.86 * wet
        if wear is None and car.tyre_scrub is not None:
            wear = car.tyre_scrub.wear
        for k, (rolling, load, side, drive, _, _, grass, flat, _) in enumerate(
            car._contacts
        ):
            if grass or flat or load < 120 or abs(rolling) < 4:
                continue
            work = 1.28 * min(1.3, abs(side)) ** 2 + 0.35 * min(1.5, abs(drive)) ** 2
            age = (
                (wear[3 * k] + wear[3 * k + 1] + wear[3 * k + 2]) / 3
                if wear is not None
                else 0
            )
            rear = k >= 2
            rate = (
                (0.27 + work + 0.62 * slip + 0.95 * car.pickup[k])
                * min(1.35, load / (1800 if rear else 1450))
                * (1.55 if rear else 1.0)
                * (1 + 0.68 * age)
                * dry
                * pace
            )
            credit[k] += dt * rate
            # At most one fragment per tyre per physics step, even at peak load.
            if credit[k] >= 1.0:
                credit[k] -= 1.0
                delay = credit[k] / rate
                self._shed(k, car, now, delay, rolling, speed)

    def _shed(self, wheel, car, now, delay, rolling, speed):
        rng = self._random
        c, s = cos(car.heading), sin(car.heading)
        rear = wheel >= 2
        side = 1 if wheel % 2 else -1
        travel = copysign(1, rolling)
        along = (-car.REAR if rear else car.FRONT) - travel * 0.24
        across = side * (car.HALF_TRACK + (0.15 if rear else 0.11))
        x = car.x + c * along - s * across - delay * car.vx
        y = car.y + s * along + c * across - delay * car.vy
        # Rubber leaves the trailing shoulder with only a fraction of the
        # car's forward speed. The rear tyres cast it farther across the road.
        forward = travel * min(10.0, speed * rng.uniform(0.08, 0.19))
        outward = side * (0.50 + 0.50 * min(1.0, speed / 34.0))
        outward *= rng.uniform(4.75, 6.20) if rear else rng.uniform(3.10, 4.55)
        self._chips.append(
            _Chip(
                now - delay,
                x,
                y,
                c * forward - s * outward,
                s * forward + c * outward,
                car.road_height,
                rng.uniform(0.38, 0.56),
                0.023 + 0.048 * rng.random() ** 1.5,
                tau * rng.random(),
                side * rng.uniform(22, 66),
                rng.randrange(len(_SHAPES)),
            )
        )

    def snapshot(self, now):
        """Return only live chips, prepared for the renderer process at this instant."""
        fragments = []
        for chip in self._chips:
            age = now - chip.born
            after = age - chip.hop
            if age < 0 or after >= _BOUNCE + _ROLL:
                continue
            alpha = 1.0
            motion = age
            spin_age = age
            if after < 0:
                lift = (1 - age / chip.hop) * (_LIFT + _GRAVITY * age * chip.hop * 0.5)
            else:
                bounce = min(after, _BOUNCE)
                lift = _GRAVITY * bounce * (_BOUNCE - bounce) * 0.5
                progress = (after - bounce) / _ROLL
                rolling = bounce + _ROLL * progress * (1 - 0.5 * progress)
                alpha = (1 - progress) ** 2
                motion = chip.hop + _REBOUND * rolling
                spin_age = chip.hop + 0.78 * rolling
            spin = chip.spin * spin_age
            fragments.append(
                _Fragment(
                    chip.x + chip.vx * motion,
                    chip.y + chip.vy * motion,
                    lift,
                    chip.road_height,
                    chip.radius,
                    chip.phase + spin,
                    chip.phase * 1.7 + spin * 0.63,
                    chip.shape,
                    alpha,
                )
            )
        return tuple(fragments)


# Skewed, elongated fragments. The chipped ends and broad sides catch
# light at different points in the tumble.
_SHAPES = (
    (
        (-0.92, -0.29, -0.25),
        (-0.82, 0.39, -0.16),
        (-0.70, 0.03, 0.33),
        (0.55, -0.36, -0.20),
        (0.95, 0.20, -0.31),
        (0.72, -0.19, 0.42),
    ),
    (
        (-0.99, -0.24, -0.26),
        (-0.56, 0.33, -0.16),
        (-0.85, -0.11, 0.25),
        (0.88, -0.14, -0.23),
        (0.68, 0.36, -0.07),
        (0.93, 0.02, 0.32),
    ),
    (
        (-0.80, -0.28, -0.30),
        (-0.55, 0.34, -0.15),
        (-0.58, -0.02, 0.43),
        (0.84, -0.24, -0.31),
        (0.66, 0.41, -0.19),
        (0.52, 0.05, 0.35),
    ),
)
_ENDS = ((0, 2, 1), (3, 4, 5))


def _normal(corners, i, j, k):
    ax, ay, az = corners[i]
    bx, by, bz = corners[j]
    cx, cy, cz = corners[k]
    ux, uy, uz = bx - ax, by - ay, bz - az
    vx, vy, vz = cx - ax, cy - ay, cz - az
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    scale = 1.0 / hypot(nx, ny, nz)
    return nx * scale, ny * scale, nz * scale


def _facets(corners):
    faces = list(_ENDS)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        k, n = j + 3, i + 3
        # Choose the bend at the convex edge of each skewed side.
        nx, ny, nz = _normal(corners, i, j, k)
        x, y, z = corners[i]
        a, b, c = corners[n]
        if nx * (a - x) + ny * (b - y) + nz * (c - z) <= 0:
            faces.extend(((i, j, k), (i, k, n)))
        else:
            faces.extend(((i, j, n), (j, k, n)))
    return tuple((i, j, k, _normal(corners, i, j, k)) for i, j, k in faces)


_FACETS = tuple(_facets(shape) for shape in _SHAPES)


def _coordinate(row, x, y, z):
    a, b, c, d = row
    return a * x + b * y + c * z + d


def _local_direction(x, y, z, ca, sa, ct, st):
    u = ca * x + sa * y
    return ct * u - st * z, ca * y - sa * x, st * u + ct * z


def _shadow(out, height, f, radius):
    x, y = f.x + 0.36 * f.lift, f.y + 0.22 * f.lift
    alpha = 0.44 * f.alpha * (1 - f.lift / 0.26) ** 2
    quad = []
    for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        px, py = x + u * radius, y + v * radius * 0.74
        z = height(px, py, f.road_height) + 0.012
        quad.append((px, py, z, u, v, -1, 0.018, 0.016, 0.015, alpha))
    out.extend((quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]))


def airborne_rubber(out, view, terrain, fragments):
    """Emit shaded rubber and its contact shadows into the effects buffer."""
    if not fragments:
        return
    matrix = getattr(view, "matrix", None)
    clip = matrix.tolist() if matrix is not None else None
    eye_x, eye_y, eye_z = getattr(view, "eye", (0, 0, 1))
    ppm = getattr(view, "ppm", 30.0)
    height = terrain.road_sample
    for f in fragments:
        x, y, r = f.x, f.y, f.radius
        z = height(x, y, f.road_height) + f.lift + r * 1.24
        depth = 1.0
        if clip is not None:
            depth = _coordinate(clip[3], x, y, z)
            limit = 1.05 * depth + r
            if (
                abs(_coordinate(clip[0], x, y, z)) > limit
                or abs(_coordinate(clip[1], x, y, z)) > limit
            ):
                continue
        if r * ppm < 0.24 * depth:
            continue
        shadow_radius = 1.65 * r + 0.18 * f.lift
        if f.lift < 0.26 and shadow_radius * ppm > 1.1 * depth and f.alpha > 0.05:
            _shadow(out, height, f, shadow_radius)
        ca, sa = cos(f.heading), sin(f.heading)
        ct, st = cos(f.tumble), sin(f.tumble)
        ex, ey, ez = _local_direction(eye_x, eye_y, eye_z, ca, sa, ct, st)
        lx, ly, lz = _local_direction(-0.37, -0.23, 0.90, ca, sa, ct, st)
        points = []
        for a, b, c in _SHAPES[f.shape]:
            u = ct * a + st * c
            points.append(
                (
                    x + r * (ca * u - sa * b),
                    y + r * (sa * u + ca * b),
                    z + r * (ct * c - st * a),
                )
            )
        for i, j, k, (nx, ny, nz) in _FACETS[f.shape]:
            if nx * ex + ny * ey + nz * ez <= 0:
                continue
            diffuse = max(0.0, lx * nx + ly * ny + lz * nz)
            grey = 0.034 + 0.095 * diffuse + 0.04 * diffuse**6
            material = (0, 0, 1, grey, grey * 0.96, grey * 0.91, f.alpha)
            out.extend(
                (
                    (*points[i], *material),
                    (*points[j], *material),
                    (*points[k], *material),
                )
            )
