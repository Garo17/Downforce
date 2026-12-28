"""Swept on-foot contacts on the racing clock, shared by all camera views."""

from dataclasses import dataclass, replace
from itertools import pairwise
from math import atan2, cos, dist, exp, hypot, pi, sin, sqrt

from . import wheel_loss
from .contact_data import Strike
from .marshal_medical import MarshalAid
from .track import BARRIER

DT = 1 / 120
RECOVER = 1.55
BODY_RADIUS = 0.28


@dataclass(frozen=True, slots=True)
class NpcBody:
    key: str
    outfit: int
    previous: tuple[float, float, float]
    position: tuple[float, float, float]
    heading: float
    path: tuple[tuple[float, float, float], ...]
    exposed: bool


@dataclass(frozen=True, slots=True)
class NpcPose:
    x: float
    y: float
    z: float
    heading: float
    distance: float
    walking: bool
    fallen: float


@dataclass(frozen=True, slots=True)
class NpcHit:
    key: str
    outfit: int
    cause: str
    elapsed: float
    heading: float
    knock: tuple[float, float]
    path: tuple[tuple[float, float, float], ...]
    exposed: bool
    treatment: bool = False
    medical_started: float | None = None
    medical_recall: float | None = None

    @property
    def distance(self):
        return sum(dist(a, b) for a, b in pairwise(self.path))

    @property
    def end(self):
        if self.treatment:
            return float("inf") if self.medical_recall is not None else MarshalAid(self).end
        return self.elapsed + max(2.6, RECOVER + self.distance / 2.8)

    def pose(self, now):
        if self.treatment:
            return MarshalAid(self).patient(now)
        age = max(0, now - self.elapsed)
        route_length = self.distance
        walked = min(route_length, 2.8 * max(0, age - RECOVER))
        x, y, z = self.path[-1] if walked else self.path[0]
        heading = self.heading
        remaining = walked
        for first, second in pairwise(self.path):
            length = dist(first, second)
            if length and remaining <= length:
                x, y, z = _mix(first, second, remaining / length)
                if walked:
                    heading = atan2(second[1] - first[1], second[0] - first[0])
                break
            remaining -= length
        fallen = _ease(age / 0.36) * (1 - _ease((age - 0.80) / 0.67))
        slide = _ease(age / 0.44) * (1 - _ease((age - 1.15) / 0.60))
        return NpcPose(
            x + slide * self.knock[0], y + slide * self.knock[1], z,
            heading, walked, 0 < walked < route_length, fallen,
        )


@dataclass(frozen=True, slots=True)
class _Contact:
    fraction: float
    actor: NpcBody
    cause: str
    source: int
    normal: tuple[float, float]
    speed: float
    wheel_velocity: tuple[float, float] = (0.0, 0.0)
    rise: float = 0.0


def pickup_key(job, lookout=False):
    return f"pickup/{job.source}/{job.started:.9f}/{'lookout' if lookout else 'picker'}"


def lookout_xy(job, adelaide):
    x, y, _ = job.path[0]
    nx, ny, _ = job.path[1]
    heading = atan2(ny - y, nx - x) - pi / 2
    offset = 2.08 if adelaide else 0.83
    return x + offset * cos(heading), y + offset * sin(heading)


def report(hit):
    impact = "Marshal struck by a car." if hit.cause == "car" else "Marshal struck by a loose tyre."
    return impact + " Medical crew called." if hit.treatment else impact


def _mix(a, b, fraction):
    return tuple(p + (q - p) * fraction for p, q in zip(a, b, strict=True))


def _ease(fraction):
    t = min(1.0, max(0.0, fraction))
    return t * t * (3 - 2 * t)


def _blocked(track, start, end, height):
    steps = max(1, int(hypot(end[0] - start[0], end[1] - start[1]) * 5))
    return any(
        track.surface_at(*_mix(start[:2], end[:2], i / steps), height) == BARRIER
        for i in range(1, steps + 1)
    )


def _car_contact(track, car, previous, actor, index, dt):
    if abs(actor.position[0] - car.x) > 4 or abs(actor.position[1] - car.y) > 4:
        return None
    approach = wheel_loss._candidate(car, previous, actor.previous, actor.position, BODY_RADIUS)
    if approach is None:
        return None
    at = _mix(actor.previous, actor.position, approach.fraction)
    if not car.road_height - 1.55 <= at[2] <= car.road_height + 0.76:
        return None
    centre = _mix(previous, (car.x, car.y), approach.fraction)
    if _blocked(track, centre, at, car.road_height):
        return None
    nx, ny = approach.normal
    # The sweep can still reach a worker when a barrier stops the car
    # later in the same physics tick.
    swept_speed = ((car.x - previous[0]) * nx + (car.y - previous[1]) * ny) / dt
    projected = max(car.vx * nx + car.vy * ny, swept_speed)
    actor_speed = ((actor.position[0] - actor.previous[0]) * nx + (actor.position[1] - actor.previous[1]) * ny) / dt
    if projected >= 1.8 and projected - actor_speed >= 1.3:
        return _Contact(approach.fraction, actor, "car", index, (nx, ny), projected - actor_speed)
    return None


def _circle(a, b, radius):
    dx, dy = b[0] - a[0], b[1] - a[1]
    speed2 = dx * dx + dy * dy
    gap = a[0] * a[0] + a[1] * a[1] - radius * radius
    if speed2 < 1e-12:
        return (0.0, 1.0) if gap <= 0 else None
    approach = a[0] * dx + a[1] * dy
    discriminant = approach * approach - speed2 * gap
    if discriminant < 0:
        return None
    root = sqrt(discriminant)
    near, far = max(0.0, (-approach - root) / speed2), min(1.0, (-approach + root) / speed2)
    return (near, far) if near <= far else None


def _wheel_contacts(track, loss, actors, index, now, dt):
    age = wheel_loss.motion_age(loss, now)
    if age <= 0:
        return
    before = max(0.0, age - dt)
    a, b = wheel_loss.position(loss, before), wheel_loss.position(loss, age)
    bottom_a = track.driving_height(*a, loss.z) + wheel_loss.height(loss, before)
    bottom_b = track.driving_height(*b, loss.z) + wheel_loss.height(loss, age)
    falling = abs(bottom_b - bottom_a) / dt
    if hypot(b[0] - a[0], b[1] - a[1]) < dt and falling < 1.5:
        return  # A marshal can approach a wheel that has already stopped.
    radius = 0.306 if loss.corner[0] == "F" else 0.344
    for actor in actors:
        if abs(actor.position[0] - b[0]) > 1.8 or abs(actor.position[1] - b[1]) > 1.8:
            continue
        old = actor.previous[0] - a[0], actor.previous[1] - a[1]
        new = actor.position[0] - b[0], actor.position[1] - b[1]
        bounds = _circle(old, new, BODY_RADIUS + radius)
        if bounds is None:
            continue
        start = bottom_a - actor.previous[2]
        finish = bottom_b - actor.position[2]
        dz = finish - start
        lo, hi = bounds
        lower, upper = 0.08 - 2 * radius, 1.72
        if abs(dz) > 1e-8:
            u, v = sorted(((lower - start) / dz, (upper - start) / dz))
            lo, hi = max(lo, u), min(hi, v)
        elif not lower <= start <= upper:
            continue
        if lo > hi:
            continue
        centre = _mix(a, b, lo)
        at = _mix(actor.previous, actor.position, lo)
        age_at = before + (age - before) * lo
        ground = track.driving_height(*centre, loss.z)
        rise = wheel_loss.height(loss, age_at)
        if not actor.exposed and rise < 0.65:
            continue
        if rise < 1.0 and _blocked(track, centre, at, ground):
            continue
        after_landing = max(0.0, age_at - wheel_loss._landing(loss.lift, loss.rise))
        factor = exp(-0.85 * after_landing) if after_landing < 5 else 0.0
        vx, vy = loss.vx * factor, loss.vy * factor
        nx, ny = _mix(old, new, lo)
        span = hypot(nx, ny)
        if span < 1e-5:
            nx, ny = (vx, vy) if hypot(vx, vy) > 1e-5 else (cos(actor.heading), sin(actor.heading))
            span = hypot(nx, ny)
        nx, ny = nx / span, ny / span
        closing = ((old[0] - new[0]) * nx + (old[1] - new[1]) * ny) / dt
        speed = max(closing, falling * 0.75)
        if speed >= 1.5:
            yield _Contact(lo, actor, "wheel", index, (nx, ny), speed, (vx, vy), rise)


def _apply(track, cars, contact, now):
    actor = contact.actor
    at = _mix(actor.previous, actor.position, contact.fraction)
    nx, ny = contact.normal
    speed = contact.speed
    car = cars[contact.source]
    if contact.cause == "car":
        impulse = min(1.6, speed * 0.06, max(0.0, car.vx * nx + car.vy * ny))
        dx, dy = -nx * impulse, -ny * impulse
        car.vx += dx
        car.vy += dy
        car.neck.impulse(car.heading, dx, dy)
        car.record_strike(Strike("debris", speed, 0, "front", "centre"))
    else:
        loss = car.wheel_loss
        vx, vy = contact.wheel_velocity
        along = max(0, nx * vx + ny * vy)
        vx, vy = 0.66 * vx - nx * (1.02 * along + 0.5), 0.66 * vy - ny * (1.02 * along + 0.5)
        radius = 0.306 if loss.corner[0] == "F" else 0.344
        x, y = at[0] - nx * (radius + BODY_RADIUS + 0.05), at[1] - ny * (radius + BODY_RADIUS + 0.05)
        car.wheel_loss = replace(
            loss, x=x, y=y, z=track.driving_height(x, y, loss.z), vx=vx, vy=vy,
            redirected=now, rise=min(3.3, contact.rise), lift=min(2.0, speed * 0.085), awaiting_pickup=False,
        )
    distance = min(0.93 if contact.cause == "car" else 0.63, 0.05 * speed)
    knock = (nx * distance, ny * distance)
    if _blocked(track, at, (at[0] + knock[0], at[1] + knock[1]), at[2]):
        knock = (0.0, 0.0)
    return NpcHit(actor.key, actor.outfit, contact.cause, now, actor.heading, knock, (at, *actor.path), actor.exposed)


def resolve(track, cars, running, now, bodies, hits=(), *, old=None, dt=DT):
    """A worker reacts to the first impact and leaves by their protected route."""
    current = tuple(hit for hit in hits if now < hit.end)
    known = {hit.key for hit in current}
    vulnerable = tuple(actor for actor in bodies if actor.key not in known)
    if not vulnerable:
        return current, ()
    contacts = []
    for i in running:
        car = cars[i]
        previous = (car.x - car.vx * dt, car.y - car.vy * dt) if old is None else old[i]
        for actor in vulnerable:
            if (contact := _car_contact(track, car, previous, actor, i, dt)):
                contacts.append(contact)
    for i, car in enumerate(cars):
        loss = getattr(car, "wheel_loss", None)
        if wheel_loss.active(loss, now):
            contacts.extend(_wheel_contacts(track, loss, vulnerable, i, now, dt))
    fresh = []
    used_wheels = set()
    for contact in sorted(contacts, key=lambda hit: hit.fraction):
        if contact.actor.key in known or (contact.cause == "wheel" and contact.source in used_wheels):
            continue
        fresh.append(_apply(track, cars, contact, now))
        known.add(contact.actor.key)
        if contact.cause == "wheel":
            used_wheels.add(contact.source)
    return (*current, *fresh), tuple(fresh)
