"""Walking spectators and drinks sellers on Adelaide's public footpaths."""

import math
import random
from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, sin

import numpy as np

from . import drink_handover, drink_stops, pedestrian_mesh
from .adelaide_grandstands import FRONT, PLANTER_FRONT, STAIR_RUN, plan
from .adelaide_villages import _concourses, _lawns
from .goldstone import _Site
from .scene3d import rotation

_RAMP = 0.62  # seconds to reach cruising pace


@dataclass(frozen=True, slots=True)
class Leg:
    start: float
    x: float
    y: float
    heading: float
    speed: float
    duration: float
    rest: float
    facing: float
    sip: float | None


@dataclass(frozen=True, slots=True)
class Sale:
    beats: tuple[float, ...]
    refill: float
    discard: float
    end: float

    def beat(self, t):
        i = min(5, bisect_right(self.beats, t) - 1)
        return i + (t - self.beats[i]) / (self.beats[i + 1] - self.beats[i])


def transaction(walker, now):
    t = (now + walker.phase) % walker.ends[-1]
    return next(sale for sale in walker.sales if t < sale.end), t


@dataclass(frozen=True, slots=True)
class Walker:
    key: str
    role: str
    variant: int
    phase: float
    legs: tuple[Leg, ...]
    ends: tuple[float, ...]
    trackside: bool
    sales: tuple[Sale, ...] = ()
    partner: str | None = None


def _walk(key, role, site, points, *, trackside=False):
    """Close an itinerary in space and time. Each stop specifies a local bearing."""
    rng = random.Random(key)
    seller = role == "vendor"
    pace = rng.uniform(0.89, 1.17) if seller else rng.uniform(1.06, 1.61)
    legs = []
    ends = []
    t = 0.0
    for (x, y, _), (u, v, facing) in pairwise([*points, points[0]]):
        a, b, _ = site.p(x, y, 0)
        dx, dy, _ = site.p(u, v, 0)
        speed = pace * rng.uniform(0.91, 1.07)
        duration = hypot(dx - a, dy - b) / speed + _RAMP
        rest = rng.uniform(3.8, 12.5) if seller else rng.uniform(2.0, 9.5)
        if trackside and not seller and rng.random() < 0.27:
            rest += rng.uniform(6, 18)
        angle = atan2(-site.vx, site.vy) + facing + rng.uniform(-0.24, 0.24)
        sip = None
        if role == "customer" and rest > 4.5 and rng.random() < 0.65:
            sip = rng.uniform(1.95, rest - 1.95)
        legs.append(
            Leg(t, a, b, atan2(a - dx, dy - b), speed, duration, rest, angle, sip)
        )
        t += duration + rest
        ends.append(t)
    return Walker(
        key,
        role,
        rng.randrange(8),
        rng.uniform(0, t),
        tuple(legs),
        tuple(ends),
        trackside,
    )


def _stroll(key, site, left, right, y, *, trackside=False, seller=False):
    """Several trips between entrances, with different stopping places on each pass."""
    rng = random.Random(key + "/path")
    role = "vendor" if seller else rng.choice(("fan", "fan", "customer"))
    points = []

    def stop(fraction):
        facing = pi if seller or (not trackside and rng.random() < 0.5) else 0
        points.append(
            (left + fraction * (right - left), y + rng.uniform(-0.12, 0.12), facing)
        )

    for trip in range(6):
        near = rng.uniform(0, 0.14)
        stop(1 - near if trip % 2 else near)
        if right - left > 12 and rng.random() < (0.83 if seller else 0.45):
            stop(rng.uniform(0.34, 0.66))
    return _walk(key, role, site, points, trackside=trackside)


@dataclass(frozen=True, slots=True)
class Lane:
    walker: Walker
    left: float
    right: float
    y: float


def _pause(rng, home, far, x):
    """Sometimes stop on the way, sometimes pass the meeting spot and come back."""
    if abs(x - home) > 6 and rng.random() < 0.72:
        return home + (x - home) * rng.uniform(0.31, 0.69)
    if abs(x - far) > 7:
        return x + (far - x) * rng.uniform(0.32, 1)
    return far + (home - far) * rng.uniform(0, 0.01)


def _pair(site, a, b):
    """Give two neighbours appointments without synchronising their walks."""
    seller, buyer = (a, b) if a.walker.role == "vendor" else (b, a)
    if seller.walker.role != "vendor" or buyer.walker.role == "vendor":
        return a.walker, b.walker
    rng = random.Random(f"drinks/{seller.walker.key}")
    lanes = (seller, buyer)
    left = max(a.left, b.left)
    right = min(a.right, b.right)
    # Keep the main path outside the stair toes. Its neighbour steps
    # forward within one bay. At stalls, meet just behind the queues.
    mid = (a.y + b.y) / 2
    if a.walker.trackside:
        mid = max(a.y, b.y) - 0.52
    sign = 1 if buyer.y > seller.y else -1
    ends = [rng.choice((-1, 1)) for _ in lanes]
    paths = [[], []]
    rounds = []
    start = 0
    for trip in range(4):
        x = rng.uniform(left + 1.85, right - 1.85)
        routes = []
        for i, lane in enumerate(lanes):
            direction = ends[i]
            home, far = (
                (lane.left, lane.right) if direction < 0 else (lane.right, lane.left)
            )
            look = pi if i == 0 else 0
            if not lane.walker.trackside and rng.random() < 0.5:
                look += pi
            meet = sign if i == 0 else -sign
            points = [
                (home, lane.y, -direction * pi / 2),
                (_pause(rng, home, far, x), lane.y, look),
                (x, mid - meet * 0.52, 0 if meet > 0 else pi),
                (_pause(rng, home, far, x), lane.y, look),
            ]
            if i == 1 and lane.walker.key.startswith("booth/"):
                if abs(points[-1][0] - 0.22) > 1.5:
                    points.extend(
                        [(0.22, lane.y, pi), (0.22, 3.02, pi), (0.22, lane.y, 0)]
                    )
            elif lane.right - lane.left > 15 and rng.random() < 0.63:
                pause = rng.uniform(lane.left + 4, lane.right - 4)
                if abs(pause - points[-1][0]) > 2.5:
                    points.append((pause, lane.y, look))
            role = "vendor" if i == 0 else "customer"
            path = _walk(f"{lane.walker.key}/round/{trip}", role, site, points)
            legs = [replace(leg, sip=None) for leg in path.legs]
            facing = atan2(-site.vx, site.vy)
            legs[1] = replace(legs[1], facing=facing + points[2][2])
            legs[-1] = replace(legs[-1], facing=facing + points[0][2])
            if i == 1:
                rest = rng.uniform(5, 13)
                legs[2] = replace(legs[2], rest=rest, sip=rng.uniform(2.2, rest - 2.2))
            routes.append(legs)

        # Spend spare time at the far end of the walkway. Both people must
        # have finished turning before the first hand moves.
        arrival = max(legs[0].duration + legs[1].duration for legs in routes)
        beats = [start + arrival + rng.uniform(6, 13)]
        for low, high in (
            (0.75, 1.34),
            (0.65, 1.22),
            (0.81, 1.56),
            (0.7, 1.13),
            (0.84, 1.37),
            (0.74, 1.24),
        ):
            beats.append(beats[-1] + rng.uniform(low, high))
        stops = []
        for i, legs in enumerate(routes):
            approach = legs[0].duration + legs[1].duration
            wait = rng.uniform(1.6, 3.65)
            legs[0] = replace(legs[0], rest=beats[0] - start - approach - wait)
            legs[1] = replace(
                legs[1], rest=wait + beats[-1] - beats[0] + rng.uniform(1.55, 3.1)
            )
            clock = start
            for leg in legs:
                paths[i].append(replace(leg, start=clock))
                clock += leg.duration + leg.rest
            stops.append(clock - legs[-1].rest + rng.uniform(1.5, 2.65))
        end = max(stops) + rng.uniform(5.8, 13.5)
        for path in paths:
            last = path[-1]
            path[-1] = replace(last, rest=end - last.start - last.duration)
        rounds.append(Sale(tuple(beats), *stops, end))
        start = end
    phase = rng.uniform(0, start)
    paired = []
    for i, lane in enumerate(lanes):
        legs = tuple(paths[i])
        paired.append(
            replace(
                lane.walker,
                role="vendor" if i == 0 else "customer",
                legs=legs,
                ends=tuple(leg.start for leg in legs[1:]) + (start,),
                phase=phase,
                sales=tuple(rounds),
                partner=lanes[1 - i].walker.key,
            )
        )
    return paired if a is seller else reversed(paired)


def routes(track):
    """Use the actual deck entrances, striped booths and fairground avenues."""
    for bank in plan(track):
        # The paddock deck backs directly onto a narrow fenced access strip.
        if bank.code == "Paddock":
            continue
        site = _Site(None, (bank.x, bank.y), (bank.vx, bank.vy))
        rng = random.Random(bank.code + "/visitors")
        limit = bank.width / 2 - 4.3
        main = _stroll(
            bank.code,
            site,
            -limit,
            limit,
            FRONT + STAIR_RUN + 0.97,
            trackside=True,
            seller=rng.random() < 0.21,
        )
        lanes = [Lane(main, -limit, limit, FRONT + STAIR_RUN + 0.97)]
        looks = {main.variant}
        # Inside the line of stair toes, stay in one bay between the handrails.
        edge = PLANTER_FRONT if bank.style == "corporate" else FRONT
        for i, (a, b) in enumerate(pairwise(bank.bays)):
            if rng.random() < 0.38:
                visitor = _stroll(
                    f"{bank.code}/bay/{i}",
                    site,
                    a + 1.7,
                    b - 1.7,
                    edge + 1.29,
                    trackside=True,
                    seller=rng.random() < 0.24,
                )
                while visitor.variant in looks:
                    visitor = replace(visitor, variant=(visitor.variant + 1) % 8)
                looks.add(visitor.variant)
                lanes.append(Lane(visitor, a + 1.7, b - 1.7, edge + 1.29))
        visitors = [lane.walker for lane in lanes]
        matches = [
            i
            for i, person in enumerate(visitors[1:], 1)
            if (person.role == "vendor") != (main.role == "vendor")
        ]
        if matches:
            i = rng.choice(matches)
            visitors[0], visitors[i] = _pair(site, lanes[0], lanes[i])
        yield from visitors

    for road, rear, stalls in _concourses(None):
        for x in stalls:
            site = _Site(None, road.p(x, rear - 6, 0)[:2], (road.vx, road.vy))
            # A gap between the two queues leads to the service counter.
            key = f"booth/{x}"
            side = 1 if x % 2 else -1
            customer = _walk(
                key,
                "customer",
                site,
                [
                    (0.22, 3.02, pi),
                    (0.22, 6.29, -side * pi / 2),
                    (side * 4.8, 6.42, pi),
                    (0.22, 6.29, pi),
                    (0.22, 3.02, pi),
                    (0.22, 6.29, side * pi / 2),
                    (-side * 4.3, 6.23, 0),
                    (0.22, 6.29, pi),
                ],
            )
            vendor = _stroll(key + "/tray", site, -5.4, 5.4, 7.88, seller=True)
            yield from _pair(
                site, Lane(customer, -4.3, 4.8, 6.35), Lane(vendor, -5.4, 5.4, 7.88)
            )

    lawn, _ = _lawns(None)
    for i in range(10):
        x = 36 * i
        lanes = []
        for j, y in enumerate((22, 24.5)):
            visitor = _stroll(
                f"fair/{i}/{j}", lawn, x + 2, x + 34, y, seller=j == i % 4
            )
            lanes.append(Lane(visitor, x + 2, x + 34, y))
        yield from _pair(lawn, *lanes)
        # The western end of the rear path is occupied by park furniture.
        if i:
            yield _stroll(f"fair/{i}/2", lawn, x + 2, x + 34, -42, seller=i % 4 == 2)


def _smooth(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


@dataclass(frozen=True, slots=True)
class Step:
    x: float
    y: float
    angle: float
    distance: float
    motion: float
    sip: float
    pivot: tuple[float, float] | None = None


def sample(walker, now):
    """Sample race time directly, including when a replay seeks across a stop."""
    t = (now + walker.phase) % walker.ends[-1]
    index = bisect_right(walker.ends, t)
    leg = walker.legs[index]
    following = walker.legs[(index + 1) % len(walker.legs)]
    t -= leg.start
    remaining = leg.duration - t
    if remaining > 0:
        # Integrate the acceleration ramps so a planted foot follows the ground.
        ramp = min(_RAMP, t, remaining)
        if remaining < _RAMP:
            distance = leg.speed * (leg.duration - _RAMP - remaining**2 / (2 * _RAMP))
        elif t < _RAMP:
            distance = leg.speed * t**2 / (2 * _RAMP)
        else:
            distance = leg.speed * (t - _RAMP / 2)
        return Step(
            leg.x - sin(leg.heading) * distance,
            leg.y + cos(leg.heading) * distance,
            leg.heading,
            distance,
            ramp / _RAMP,
            0,
        )
    elapsed = -remaining
    wait = leg.rest - elapsed
    sip = _smooth((1.25 - abs(elapsed - leg.sip)) / 0.72) if leg.sip is not None else 0
    # Two small steps into the stop and a separate turn to depart.
    if min(elapsed, wait) >= 0.82:
        return Step(following.x, following.y, leg.facing, 0, 0, sip)
    if elapsed < wait:
        start, end, u = leg.heading, leg.facing, elapsed / 0.82
    else:
        start, end, u = leg.facing, following.heading, 1 - wait / 0.82
    turn = math.remainder(end - start, math.tau)
    return Step(
        following.x, following.y, start + turn * _smooth(u), 0, 0, sip, (turn, u)
    )


def _bones(variant, role, *args, **kwargs):
    parts = pedestrian_mesh.pose(variant, role, *args, **kwargs)
    return np.array([parts[name] for name in pedestrian_mesh.rig(variant, role)])


@lru_cache(maxsize=24)
def _cycle(variant, role):
    """Share a metre-calibrated gait between visitors of the same build."""
    stride = pedestrian_mesh.stride(variant, role)
    walk = np.array([_bones(variant, role, i * stride / 24, 1, 0) for i in range(24)])
    idle = np.array([_bones(variant, role, 0, 0, t) for t in (-pi / 4.4, pi / 4.4)])
    return stride, walk, idle


def _pose(walker, step, base, attention, *, role=None, focus=1.0):
    variant, role = walker.variant, role or walker.role
    seed = walker.phase + (0.81 * variant if walker.sales else 0)
    clock = (attention.now + seed) * (0.86 + 0.28 * (seed % 1))
    yaw = 0.13 * sin(clock * 1.52) + 0.19 * sin(clock * 0.78)
    pitch = 0.042 * sin(clock * 1.86) - 0.04
    if role == "vendor":
        # Check the load occasionally, then scan the rows while offering drinks.
        pitch -= 0.37 * _smooth((sin(0.39 * clock) - 0.87) / 0.13)
        yaw += 0.28 * (1 - step.motion) * sin(clock * 1.26)
    if step.pivot:
        turn, progress = step.pivot
        yaw += 0.21 * turn * sin(pi * progress)
    if walker.trackside:
        cue = attention.watch(walker.key, base)
        interest = cue.weight * (1 - 0.54 * step.motion)
        yaw += (cue.yaw - yaw) * interest
        pitch += (cue.pitch - pitch) * interest
    if walker.sales:
        yaw *= focus
        pitch *= focus
        clock = attention.now + focus * sin(seed)
    if step.sip or step.pivot:
        return _bones(
            variant,
            role,
            0,
            0,
            clock,
            yaw * (1 - step.sip),
            pitch * (1 - step.sip),
            sip=step.sip,
            pivot=step.pivot,
        )
    stride, walk, idle = _cycle(variant, role)
    if step.motion == 1:
        phase = step.distance % stride * len(walk) / stride
        k = int(phase)
        pose = walk[k] + (walk[(k + 1) % len(walk)] - walk[k]) * (phase - k)
    elif step.motion == 0:
        pose = idle[0] + (idle[1] - idle[0]) * (0.5 + 0.5 * sin(2.2 * clock))
    else:
        # Solve short steps exactly during acceleration and braking.
        return _bones(variant, role, step.distance, step.motion, clock, yaw, pitch)
    head = pose[1]
    head[:3, :3] = rotation(yaw, x=pitch)[:3, :3]
    return pose


class Pedestrians:
    """Cull footpaths before posing figures. All passes share the same steps."""

    def __init__(self, gpu, track, terrain):
        self.terrain = terrain
        self.walkers = tuple(routes(track))
        self.index = {w.key: i for i, w in enumerate(self.walkers)}
        self.kits = {}
        centres, extents = [], []
        for walker in self.walkers:
            points = np.array(
                [
                    (leg.x, leg.y, terrain.sample(leg.x, leg.y) + 1)
                    for leg in walker.legs
                ]
            )
            centres.append((*((points.min(0) + points.max(0)) / 2), 1))
            extents.append(np.ptp(points, axis=0) / 2 + (1, 1, 1.45))
            kit = walker.variant, walker.role
            if kit not in self.kits:
                meshes = pedestrian_mesh.rig(*kit)
                self.kits[kit] = tuple(gpu._mesh(v) for v in meshes.values())
                _cycle(*kit)
        self.centres = np.array(centres)
        self.extents = np.array(extents)
        self.exposure = None
        self.steps = {}
        self.transforms = {}
        self.exchanges = {}
        self.cash = gpu._mesh(drink_handover.banknote())
        self.slot = drink_handover._placed(pedestrian_mesh.SALE_SLOT)
        part_tray = gpu._mesh(pedestrian_mesh.tray(full=False))
        self.selling = {
            v: (*kit[:-1], part_tray)
            for (v, role), kit in self.kits.items()
            if role == "vendor"
        }
        cooler = gpu._mesh(drink_stops.cooler())
        basket = gpu._mesh(drink_stops.basket())
        self.furniture = []
        stations = []
        for i, visitor in enumerate(self.walkers):
            if not visitor.sales:
                continue
            home = visitor.legs[0]
            base = rotation(visitor.legs[-1].facing)
            base[:3, 3] = home.x, home.y, terrain.sample(home.x, home.y)
            stations.append(base @ (0, 0.68, 0.65, 1))
            if visitor.role == "vendor":
                shopper = self.walkers[self.index[visitor.partner]]
                _, _, slot, _ = drink_handover.pose(
                    visitor.variant, shopper.variant, 5, 0
                )
                base[:3, 3] += base[:3, :3] @ slot[:3, 3]
                self.furniture.append((i, base, cooler))
            else:
                self.furniture.append((i, base, basket))
        self.stations = np.array(stations)

    def _location(self, i, now):
        if i not in self.steps:
            step = sample(self.walkers[i], now)
            z = self.terrain.sample(step.x, step.y)
            self.steps[i] = step, np.array((step.x, step.y, z + 0.95, 1))
        return self.steps[i]

    def _exchange(self, seller, buyer, beat, now):
        # Both actors and the props are solved together, even when a camera
        # sees only one participant. Heights can differ on the sloping paths.
        if seller not in self.exchanges:
            vendor = self.walkers[seller]
            customer = self.walkers[buyer]
            _, a = self._location(seller, now)
            _, b = self._location(buyer, now)
            self.exchanges[seller] = drink_handover.pose(
                vendor.variant, customer.variant, beat, now, b[2] - a[2]
            )
        return self.exchanges[seller]

    def _parts(self, i, step, base, attention):
        """Return kit, local pose and any loose objects for this exposure."""
        visitor = self.walkers[i]
        variant, role = visitor.variant, visitor.role
        if not visitor.sales:
            return self.kits[variant, role], _pose(visitor, step, base, attention), ()

        now = attention.now
        sale, t = transaction(visitor, now)
        times = sale.beats
        seller = role == "vendor"
        partner = self.index[visitor.partner]
        vendor, buyer = (i, partner) if seller else (partner, i)
        shopper = self.walkers[buyer].variant
        cup_mesh = self.kits[shopper, "customer"][-1]
        reset = sale.refill if seller else sale.discard
        duration = drink_stops.REFILL if seller else drink_stops.DISCARD
        cup = note = bones = None

        if times[0] <= t <= times[-1]:
            beat = sale.beat(t)
            staff, fan, drink, cash = self._exchange(vendor, buyer, beat, now)
            if seller:
                bones, note = staff, cash
                if beat < 5:
                    cup = drink
            else:
                bones = fan
                role = "fan" if beat < 5 else "customer"
        elif reset <= t <= reset + duration:
            if seller:
                bones, cup = drink_stops.refill(variant, shopper, t - reset, now)
            else:
                bones, cup = drink_stops.discard(variant, t - reset, now)
                if t - reset <= 0.92:
                    bones["drink"] = cup
                    cup = None
                else:
                    role = "fan"
        elif not seller and (t < times[0] or t > reset):
            role = "fan"

        if bones is None:
            # Settle the gaze before meeting. Keep passing cars from breaking
            # hand contact, then release the gaze smoothly back to the race.
            gap = min(
                abs(t - times[0]),
                abs(t - times[-1]),
                abs(t - reset),
                abs(t - reset - duration),
            )
            matrices = _pose(
                visitor, step, base, attention, role=role, focus=_smooth(gap / 0.58)
            )
            if seller and (t < times[0] or t > reset):
                cup = matrices[-1] @ self.slot
        else:
            matrices = np.array([bones[k] for k in pedestrian_mesh.rig(variant, role)])
        kit = self.kits[variant, role]
        if seller:
            kit = self.selling[variant]
        props = []
        if cup is not None:
            props.append((cup_mesh, cup))
        if note is not None:
            props.append((self.cash, note))
        return kit, matrices, props

    def _fixtures(self, matrix, clip, radius, layer, now):
        visible = (self.stations @ clip.T >= -radius).all(axis=1)
        for j in np.flatnonzero(visible):
            i, base, fixture = self.furniture[j]
            matrix.write(base.T.tobytes())
            fixture[layer].render()
            walker = self.walkers[i]
            if walker.role == "vendor":
                sale, t = transaction(walker, now)
                # After pickup, feed another cup forward from the back row.
                age = t - sale.refill
                if 1 <= age < 2.9:
                    continue
                stock = base.copy()
                if age >= 2.9:
                    stock[:3, 3] += (
                        stock[:3, 1] * 0.13 * (1 - _smooth((age - 2.9) / 1.1))
                    )
                matrix.write(stock.T.tobytes())
                shopper = self.walkers[self.index[walker.partner]]
                self.kits[shopper.variant, "customer"][-1][layer].render()

    def draw(self, matrix, camera, planes, layer, attention):
        if self.exposure is not attention:
            self.exposure = attention
            self.steps.clear()
            self.transforms.clear()
            self.exchanges.clear()
        # Reject paths beyond the point where a person spans a few pixels.
        far = 135 * np.linalg.norm(camera[1, :3])
        clip = np.vstack((planes, (0, 0, 0, far) - camera[3]))
        bounds = self.extents @ np.abs(clip[:, :3].T)
        visible = (self.centres @ clip.T >= -bounds).all(axis=1)
        radius = 1.35 * np.linalg.norm(clip[:, :3], axis=1)
        self._fixtures(matrix, clip, radius, layer, attention.now)
        for i in np.flatnonzero(visible):
            step, centre = self._location(i, attention.now)
            if (clip @ centre < -radius).any():
                continue
            if i not in self.transforms:
                base = rotation(step.angle)
                base[:3, 3] = step.x, step.y, centre[2] - 0.95
                kit, bones, props = self._parts(i, step, base, attention)
                parts = [
                    (m, pose.T.tobytes())
                    for m, pose in zip(kit, base @ np.asarray(bones, "f4"), strict=True)
                ]
                parts.extend(
                    (m, (base @ np.asarray(pose, "f4")).T.tobytes())
                    for m, pose in props
                )
                self.transforms[i] = parts
            for mesh, transform in self.transforms[i]:
                matrix.write(transform)
                mesh[layer].render()
