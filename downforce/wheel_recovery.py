"""Dispatch and time a marshal's trip from cover to a stopped wheel and back."""

from dataclasses import dataclass, replace
from itertools import pairwise
from math import atan2, dist, hypot, pi, remainder

import numpy as np

from . import marshal_medical, npc_contact, wheel_loss
from .track import BARRIER, ROAD

PICKUP = 0.9
LIFT = 0.65


@dataclass(frozen=True, slots=True)
class MarshalPose:
    x: float
    y: float
    z: float
    heading: float
    distance: float
    walking: bool


@dataclass(frozen=True, slots=True)
class WheelPickup:
    source: int
    number: int
    vintage: bool
    wheel: wheel_loss.WheelLoss
    x: float
    y: float
    z: float
    path: tuple[tuple[float, float, float], ...]
    started: float
    recall: float | None = None

    @property
    def distance(self):
        return sum(dist(a, b) for a, b in pairwise(self.path))

    @property
    def arrival(self):
        return self.started + max(1.25, self.distance / 3.45)

    @property
    def picked(self):
        return self.arrival + PICKUP

    @property
    def retreat(self):
        return self.picked + LIFT if self.recall is None else self.recall

    @property
    def end(self):
        distance = self.distance
        if self.recall is not None:
            distance *= _ease((self.recall - self.started) / (self.arrival - self.started))
        return self.retreat + max(0.6, distance / (2.5 if self.recall is None else 3.45))

    def carrying(self, now):
        return self.recall is None and self.picked <= now < self.end

    def pose(self, now):
        outbound = (min(now, self.retreat) - self.started) / (self.arrival - self.started)
        returning = (now - self.retreat) / (self.end - self.retreat)
        distance = self.distance
        reached = distance * _ease(outbound)
        backed = reached * _ease(returning)
        x, y, z, angle = _along(self.path, reached - backed)
        walking = 0 < outbound < 1 and now < self.retreat or 0 < returning < 1
        facing = atan2(self.y - y, self.x - x) if outbound >= 1 and now < self.retreat else angle
        if now >= self.retreat:
            facing += pi
        elif self.carrying(now):
            facing += pi * _ease((now - self.picked) / LIFT)
        return MarshalPose(x, y, z, facing, reached + backed, walking)


def _ease(t):
    t = max(0.0, min(1.0, t))
    if t < 0.15:
        return t * t / 0.255
    if t > 0.85:
        return 1 - (1 - t) ** 2 / 0.255
    return (t - 0.075) / 0.85


def _along(path, distance):
    for a, b in pairwise(path):
        length = dist(a, b)
        if length and distance <= length:
            u = distance / length
            return (*(p + u * (q - p) for p, q in zip(a, b, strict=True)), atan2(b[1] - a[1], b[0] - a[0]))
        distance -= length
    a, b = path[-2:]
    return *b, atan2(b[1] - a[1], b[0] - a[0])


def _point(track, xy, reference, lift=0):
    x, y = map(float, xy)
    return x, y, track.driving_height(x, y, reference) + lift


def _adelaide_path(track, x, y, z, station):
    from .adelaide import PIT_IN, PIT_OUT, cross_sections, wall_distances
    from .rescue_posts import SETBACK, SITES

    road, normal, _ = cross_sections(track)
    walls = wall_distances(track)
    n = len(road)
    # Use a real break in the catch fence. Approach pit-straight incidents
    # from the grandstand side so the crew never crosses the live pit lane.
    pits = PIT_IN - 40 < remainder(station, n) < PIT_OUT + 100
    post = min(
        (p for p, side in SITES.items() if not pits or side < 0),
        key=lambda p: abs(remainder(p - station, n)),
    )
    side = SITES[post]
    width = walls[int(side > 0)]

    def at(i, offset, lift=0):
        i %= n
        return _point(track, road[i] + side * normal[i] * (width[i] + offset), z, lift)

    path = [at(post, SETBACK, 0.24), at(post, 0.3, 1.03), at(post, -0.65)]
    span = round(remainder(station - post, n))
    step = 5 if span > 0 else -5
    path.extend(at(i, -0.65) for i in range(post + step, post + span, step))
    if span:
        path.append(at(station, -0.65))
    target = np.array((x, y)) + 0.58 * side * normal[station]
    path.append(_point(track, target, z))
    return tuple(path)


def _painted_path(track, x, y, z, station):
    road = track._base
    tangent = road[(station + 2) % len(road)] - road[station - 2]
    normal = np.array((-tangent[1], tangent[0])) / hypot(*tangent)
    target = np.array((x, y))
    paths = []
    for direction in (-normal, normal):
        edge, wall, fallback = None, None, None
        for step in range(2, 129):
            d = step * 0.25
            px, py = target + d * direction
            if not (0 <= px < track.width and 0 <= py < track.height):
                break
            surface = track.surface_at(px, py, z)
            if surface == BARRIER:
                wall = d if wall is None else wall
                continue
            if wall is not None:
                if surface != ROAD:
                    xy = target + (d + 0.65) * direction
                    path = (_point(track, xy, z), _point(track, target + (wall + d) / 2 * direction, z, 0.98))
                    paths.append((True, d, path + (_point(track, target + 0.58 * direction, z),)))
                break
            if surface == ROAD:
                if fallback:
                    break  # A different racing lane lies beyond the verge.
                edge = None
            else:
                edge = d if edge is None else edge
                if fallback is None and d - edge >= 3:
                    fallback = False, d, (_point(track, (px, py), z), _point(track, target + 0.58 * direction, z))
        if fallback:
            paths.append(fallback)
    return min(paths, key=lambda item: (not item[0], item[1]))[2] if paths else ()


def _start(track, source, number, car, loss, point, now):
    x, y = point.x, point.y
    z = track.driving_height(x, y, loss.z)
    road = track._base
    distance = ((road - (x, y)) ** 2).sum(axis=1)
    if track.decks:
        distance += (track._base_elevations - z) ** 2 * 16
    station = int(distance.argmin())
    path = (_adelaide_path if track.adelaide else _painted_path)(track, x, y, z, station)
    if not path:
        return None
    return WheelPickup(source, number, getattr(car.wing, "year", None) == 1989, loss, x, y, z, path, now)


def warnings(track, cars, now, jobs, hits=()):
    ground = wheel_loss.obstructions(track, cars, now)
    crew = (wheel_loss.WheelObstruction(job.x, job.y, job.source) for job in jobs if now < job.end)
    struck = (wheel_loss.WheelObstruction(pose.x, pose.y, -1) for pose in marshal_medical.caution_positions(hits, now))
    return tuple(dict.fromkeys((*ground, *crew, *struck)))


def _retreat_path(path, point):
    def error(segment):
        start, end = path[segment:segment + 2]
        step = tuple(b - a for a, b in zip(start, end, strict=True))
        length2 = sum(d * d for d in step)
        along = sum((p - a) * d for p, a, d in zip(point, start, step, strict=True))
        t = min(1.0, max(0.0, along / max(1e-8, length2)))
        return dist(point, tuple(a + t * d for a, d in zip(start, step, strict=True)))

    segment = min(range(len(path) - 1), key=error)
    return point, *reversed(path[:segment + 1])


def _workers(track, jobs, now):
    for job in jobs:
        if not job.started <= now < job.end:
            continue
        last = job.pose(max(job.started, now - npc_contact.DT))
        pose = job.pose(now)
        point = pose.x, pose.y, pose.z
        path = _retreat_path(job.path, point)
        exposed = dist(point, job.path[0]) > 0.75 * dist(job.path[0], job.path[1]) or track.racing_surface_at(*point)
        yield npc_contact.NpcBody(
            npc_contact.pickup_key(job), 0, (last.x, last.y, last.z), point, pose.heading, path, exposed,
        )
        x, y = npc_contact.lookout_xy(job, track.adelaide)
        home = x, y, track.driving_height(x, y, job.path[0][2])
        heading = atan2(job.path[1][1] - y, job.path[1][0] - x)
        yield npc_contact.NpcBody(npc_contact.pickup_key(job, True), 1, home, home, heading, (home,), False)


def advance(track, cars, running, now, jobs, hits, *, old=None, numbers=None, other_workers=(), moving=None):
    """Resolve strikes before a serviced wheel can be transferred to a marshal."""
    bodies = (*_workers(track, jobs, now), *other_workers)
    hits, fresh = npc_contact.resolve(
        track, cars, running if moving is None else moving, now, bodies, hits, old=old,
    )
    if fresh:
        fresh = tuple(replace(hit, treatment=True) for hit in fresh)
        hits = (*hits[:-len(fresh)], *fresh)
    hits = marshal_medical.schedule(hits, (cars[i] for i in running), now)
    picker_hits = {hit.key: hit for hit in fresh}
    interrupted = []
    for job in jobs:
        hit = picker_hits.get(npc_contact.pickup_key(job))
        if hit is not None and job.recall is None:
            car = cars[job.source]
            wheel = car.wheel_loss
            if job.carrying(now) and wheel.collected is not None:
                x, y, z = hit.path[0]
                dx, dy = hit.knock
                car.wheel_loss = replace(
                    wheel, collected=None, redirected=now, awaiting_pickup=False,
                    x=x, y=y, z=track.driving_height(x, y, wheel.z),
                    vx=4 * dx, vy=4 * dy, lift=0.6, rise=min(2.4, 0.82 + max(0, z - wheel.z)),
                )
            job = replace(job, recall=now)
        interrupted.append(job)
    return update(track, cars, running, now, interrupted, numbers=numbers, hits=hits), hits, fresh


def update(track, cars, running, now, jobs=(), *, numbers=None, hits=()):
    """Reserve still wheels for pickup, withdrawing if the scene becomes unsafe."""
    if not jobs and not any(wheel_loss.active(getattr(car, "wheel_loss", None), now) for car in cars):
        return ()
    from .cleanup import safe_window

    review = round(now * 120) % 12 == 0
    traffic = tuple(cars[i] for i in running) if review else ()
    remaining = []
    for job in jobs:
        car = cars[job.source]
        if job.recall is None:
            current = car.wheel_loss
            same = current is not None and (current.elapsed, current.redirected) == (
                job.wheel.elapsed, job.wheel.redirected,
            )
            pose = job.pose(now) if review and now < job.picked else None
            exposed = pose and hypot(pose.x - job.x, pose.y - job.y) < 8
            if not same or (exposed and not safe_window(job, traffic)):
                job = replace(job, recall=now)
            elif now >= job.picked and current.collected is None:
                car.wheel_loss = replace(current, collected=job.picked, awaiting_pickup=False)
        if now < job.end:
            remaining.append(job)
    if review:
        for point in wheel_loss.obstructions(track, cars, now):
            car = cars[point.source]
            loss = car.wheel_loss
            if not wheel_loss.settled(loss, now):
                continue
            if not loss.awaiting_pickup:
                loss = car.wheel_loss = replace(loss, awaiting_pickup=True)
            if any(point.source == j.source or hypot(point.x - j.x, point.y - j.y) < 10 for j in remaining):
                continue
            if any(hit.exposed and hypot(point.x - hit.path[0][0], point.y - hit.path[0][1]) < 10 for hit in hits):
                continue
            if safe_window(point, traffic):
                number = point.source + 7 if numbers is None else numbers[point.source]
                job = _start(track, point.source, number, car, loss, point, now)
                if job:
                    remaining.append(job)
    return tuple(remaining)
