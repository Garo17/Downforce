"""On-foot medical response for a marshal injured during an incident."""

from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, dist, hypot, sin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .npc_contact import NpcHit

CALL_DELAY = 1.15
APPROACH_SPEED = 3.45
CARRY_SPEED = 2.55
ASSESS_TIME = 2.15
LIFT_TIME = 1.05


@dataclass(frozen=True, slots=True)
class AidPose:
    x: float
    y: float
    z: float
    heading: float
    distance: float
    walking: bool
    assess: float
    lift: float
    carrying: bool


def _ease(value):
    t = max(0.0, min(1.0, value))
    return t * t * (3 - 2 * t)


def _walk(value):
    t = max(0.0, min(1.0, value))
    if t < 0.15:
        return t * t / 0.255
    if t > 0.85:
        return 1 - (1 - t) ** 2 / 0.255
    return (t - 0.075) / 0.85


@lru_cache(maxsize=128)
def _route(path, knock, heading):
    ax, ay, az = path[0]
    target = ax + knock[0], ay + knock[1], az
    outbound = [path[-1]]
    for point in (*reversed(path[1:-1]), target):
        if dist(outbound[-1], point) > 0.035:
            outbound.append(point)
    hx, hy, hz = outbound[0]
    test = next((point for point in outbound[1:] if hypot(point[0] - hx, point[1] - hy) > 0.15), None)
    if test is None:
        dx, dy = cos(heading), sin(heading)
    else:
        dx, dy = test[0] - hx, test[1] - hy
        length = hypot(dx, dy)
        dx, dy = dx / length, dy / length
    # The home waypoint clears the barrier. The litter goes a little
    # farther so the bearer at the back also reaches that protected side.
    outbound.insert(0, (hx - 1.75 * dx, hy - 1.75 * dy, hz))
    return tuple(outbound), sum(dist(a, b) for a, b in pairwise(outbound))


def _point(path, distance):
    for a, b in pairwise(path):
        length = dist(a, b)
        if distance <= length:
            return tuple(x + (y - x) * distance / length for x, y in zip(a, b, strict=True))
        distance -= length
    return path[-1]


@dataclass(frozen=True, slots=True)
class MarshalAid:
    hit: "NpcHit"

    @property
    def started(self):
        return self.hit.medical_started

    @property
    def route(self):
        return _route(self.hit.path, self.hit.knock, self.hit.heading)

    @property
    def arrival(self):
        return float("inf") if self.started is None else self.started + max(0.9, self.route[1] / APPROACH_SPEED)

    @property
    def lift(self):
        return self.arrival + ASSESS_TIME

    @property
    def withdraw(self):
        return self.lift + LIFT_TIME if self.hit.medical_recall is None else self.hit.medical_recall

    @property
    def end(self):
        if self.started is None:
            return float("inf")
        recalled = self.hit.medical_recall is not None
        distance = self.route[1]
        if recalled:
            distance *= _walk((self.withdraw - self.started) / (self.arrival - self.started))
        return self.withdraw + max(0.65, distance / (APPROACH_SPEED if recalled else CARRY_SPEED))

    def active(self, now):
        return self.started is not None and self.started <= now < self.end

    def pose(self, now):
        path, length = self.route
        if self.started is None:
            a, b = path[:2]
            return AidPose(*a, atan2(b[1] - a[1], b[0] - a[0]), 0, False, 0, 0, False)
        elapsed = min(now, self.withdraw)
        approach = (elapsed - self.started) / (self.arrival - self.started)
        retreat = (now - self.withdraw) / (self.end - self.withdraw)
        reached = length * _walk(approach)
        back = reached * _walk(retreat)
        progress = reached - back
        x, y, z = _point(path, progress)
        a = _point(path, max(0.0, progress - 0.5))
        b = _point(path, min(length, progress + 0.5))
        heading = atan2(b[1] - a[1], b[0] - a[0])
        recalled = self.hit.medical_recall is not None
        walking = 0 < approach < 1 and now < self.withdraw or 0 < retreat < 1
        assess = _ease((elapsed - self.arrival) / 0.55) * (1 - _ease((now - self.lift) / 0.8))
        if recalled:
            assess *= 1 - _ease((now - self.withdraw) / 0.38)
        lift = 0.0 if recalled else _ease((now - self.lift) / LIFT_TIME)
        return AidPose(
            x, y, z, heading, reached + back, walking, assess, lift,
            not recalled and self.lift <= now < self.end,
        )

    def patient(self, now):
        from .npc_contact import NpcPose

        if self.started is not None and self.hit.medical_recall is None and now >= self.lift:
            pose = self.pose(now)
            return NpcPose(pose.x, pose.y, pose.z, pose.heading, pose.distance, False, 1)
        age = now - self.hit.elapsed
        x, y, z = self.hit.path[0]
        dx, dy = self.hit.knock
        slide = _ease(age / 0.44)
        return NpcPose(x + dx * slide, y + dy * slide, z, self.hit.heading, 0, False, _ease(age / 0.36))


def _clear(hit, traffic):
    from .cleanup import safe_window

    if not hit.exposed:
        return True
    patient = MarshalAid(hit).patient(hit.elapsed + CALL_DELAY)
    # Nearby cars always count. Farther away, use the existing marshal
    # safety margin for traffic closing on the incident rather than departing.
    approaching = (
        car for car in traffic
        if hypot(car.x - patient.x, car.y - patient.y) < 16
        or (patient.x - car.x) * car.vx + (patient.y - car.y) * car.vy > 0
    )
    return safe_window(patient, approaching)


def schedule(hits, traffic, now):
    """Send two medics through the casualty's access route when a gap opens."""
    if not hits or round(now * 120) % 12:
        return hits
    traffic = tuple(traffic)
    active = []
    for hit in hits:
        if not hit.treatment:
            active.append(hit)
            continue
        aid = MarshalAid(hit)
        if hit.medical_recall is not None:
            if now < aid.end:
                active.append(hit)
                continue
            hit = replace(hit, medical_started=None, medical_recall=None)
        if hit.medical_started is None and now >= hit.elapsed + CALL_DELAY and _clear(hit, traffic):
            hit = replace(hit, medical_started=now)
        elif hit.medical_started is not None and now < aid.lift:
            pose = aid.pose(now)
            px, py, _ = hit.path[0]
            if hypot(pose.x - px, pose.y - py) < 9 and not _clear(hit, traffic):
                hit = replace(hit, medical_recall=now)
        active.append(hit)
    return tuple(active)


def caution_positions(hits, now):
    """Cover both the casualty and the approach or evacuation route."""
    for hit in hits:
        if not hit.exposed or not hit.elapsed <= now < hit.end:
            continue
        yield hit.pose(now)
        if hit.treatment:
            aid = MarshalAid(hit)
            if aid.active(now):
                yield aid.pose(now)
