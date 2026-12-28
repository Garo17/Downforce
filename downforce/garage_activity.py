"""Tyre checks and runners on the garage side of the working lane."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import lru_cache
from math import atan, pi, sin
from random import Random

import numpy as np

from . import garage_mesh, pedestrians, stack_pressure, tyre_delivery
from .crew_motion import Part, ease
from .scene3d import rotation
from .trackside_idle import idle, personal_time


@dataclass(frozen=True, slots=True)
class Duty:
    walker: pedestrians.Walker
    colour: int
    # Start and finish of the checks during each stop, in itinerary seconds.
    checks: tuple[tuple[float, float], ...]
    transfers: tuple[tyre_delivery.Transfer, ...] = ()
    pressure: tuple[stack_pressure.Visit | None, ...] = ()


def _leg(start, x, end, y, speed, facing):
    duration = abs(end - x) / speed + pedestrians._RAMP
    heading = pi / 2 if end < x else -pi / 2
    return pedestrians.Leg(start, x, y, heading, speed, duration, 0, facing, None)


def _rounds(key, x, y, colour, engineer, mechanic=None, *, reach=3.15):
    """Local +X along the doors and +Y out to the lane.

    Check the tyres before delivery and after collection. The engineer clears
    the far end of the trolley while the mechanic works beside the pile.
    """
    rng = Random(key)
    side = rng.choice((-1, 1))
    paired = mechanic is not None
    roles = ("tyres", "engineer") if paired else ("engineer",)
    paths = {job: [] for job in roles}
    meetings = []
    transfers = []
    visits = []
    gauge_rng = Random(f"{key}/gauge")
    inspect = gauge_rng.sample(range(3), gauge_rng.choice((1, 2, 2))) if paired else ()
    clock = 0.0
    for trip in range(6):
        collect = paired and trip % 2 == 1
        if not collect:
            # Reuse the same parking mark on the collection run.
            meeting = x + rng.uniform(-0.45, 0.45)
            gap = rng.uniform(2.20, 2.37)
        marks = {}
        ready = clock
        for job, path in paths.items():
            cart = job == "tyres"
            sign = side if cart else -side
            home = x - sign * reach
            marks[job] = (
                meeting - sign * gap / 2
                if paired
                else x + sign * rng.uniform(1.6, reach)
            )
            stop = -sign * pi / 2 if paired else rng.uniform(-0.9, 0.9)
            speed = rng.uniform(0.81, 1.12) if cart else rng.uniform(1.13, 1.59)
            out = _leg(clock + rng.uniform(0, 2.6), home, marks[job], y, speed, stop)
            path.append(out)
            ready = max(ready, out.start + out.duration)
            if cart and collect:
                job_start = out.duration + rng.uniform(0.4, 1.8)
                transfer = tyre_delivery.plan(rng, job_start, collect)
                transfers.append(transfer)
                clock = out.start + transfer.end
        done = ready + rng.uniform(4.8, 9.3)
        meetings.append((ready, done))
        for job in reversed(paths):
            path = paths[job]
            if job == "tyres" and not collect:
                # The engineer has reached the next doorway. Unload one
                # slick at a time, then take the empty trolley away.
                job_start = clock - path[-1].start + rng.uniform(0.1, 1.4)
                transfer = tyre_delivery.plan(rng, job_start, collect)
                transfers.append(transfer)
                done = path[-1].start + transfer.end
            speed = (
                rng.uniform(0.65, 0.89) if job == "tyres" else rng.uniform(1.10, 1.48)
            )
            back = _leg(
                done + rng.uniform(0, 1.95),
                marks[job],
                path[-1].x,
                y,
                speed,
                rng.uniform(-0.7, 0.7),
            )
            path.append(back)
            clock = max(clock, back.start + back.duration)
        if paired and not collect:
            clock += rng.uniform(12, 39)
            visit = None
            if trip // 2 in inspect:
                parked, home = paths["tyres"][-2:]
                visit = stack_pressure.plan(gauge_rng, home, abs(parked.x - home.x))
                # Both crew members wait until the gauge is back in its socket.
                clock = max(
                    clock, home.start + visit.times[-1] + gauge_rng.uniform(1, 4)
                )
            visits.append(visit)
        else:
            clock += rng.uniform(4, 14)

    phase = rng.uniform(0, clock)
    for job, path in paths.items():
        # Keep the first departure offset on wrapping from the last visit.
        delay = path[0].start
        legs, checks, ends = [], [], []
        for i, leg in enumerate(path):
            end = path[i + 1].start if i + 1 < len(path) else clock + delay
            arrived = leg.start + leg.duration
            legs.append(replace(leg, start=leg.start - delay, rest=end - arrived))
            ends.append(end - delay)
            if i % 2 and rng.random() < 0.65:
                checks.append((end - delay, end - delay))
            else:
                # Allow time to plant both feet and turn. Check the tyres
                # and record them only while the trolley is parked.
                a, b = (arrived, end) if i % 2 else meetings[i // 2]
                length = rng.uniform(1.85, min(4.85, b - a - 2.4))
                at = rng.uniform(a + 1.05, b - length - 1.05) - delay
                checks.append((at, at + length))
        variant = mechanic if job == "tyres" else engineer
        walker = pedestrians.Walker(
            f"{key}/{job}", job, variant, phase - delay, tuple(legs), tuple(ends), True
        )
        yield Duty(
            walker,
            colour,
            tuple(checks),
            tuple(transfers) if job == "tyres" else (),
            tuple(visits) if job == "tyres" else (),
        )


def _apron():
    # Halfway between the DF-89 call-out positions. Leave the full width of
    # every standby crew, including the air reel, clear on both sides.
    for slot, colour, engineer, mechanic in (
        (0, 0xCC1D24, 0, 2),
        (2, 0x124B9F, 1, None),
        (3, 0x078A74, 6, None),
        (4, 0xEEB41C, 7, 4),
        (6, 0xCC1D24, 5, None),
        (7, 0x124B9F, 2, 3),
        (9, 0x373F57, 3, None),
        (10, 0x078A74, 4, 6),
        (12, 0xEEB41C, 7, None),
    ):
        yield from _rounds(
            f"apron/{slot}", 179.5 - 14 * slot, -18.39, colour, engineer, mechanic
        )
    # Behind the garages the walkway passes between the shutters and lorries.
    for x, colour, engineer in (
        (168, 0x015866, 6),
        (104, 0x23408A, 5),
        (40, 0xC94333, 7),
    ):
        yield from _rounds(f"paddock/{x}", x, -32.25, colour, engineer, reach=11)


def _step(duty, now):
    walker = duty.walker
    step = pedestrians.sample(walker, now)
    t = (now + walker.phase) % walker.ends[-1]
    index = bisect_right(walker.ends, t)
    start, end = duty.checks[index]
    check = ease(t, start, start + 0.67) * ease(t, end, end - 0.68)
    if walker.role == "tyres":
        # Pull the trolley back to its mark. Run both the gait and casters
        # backwards from their actual travel without swivelling the load.
        first = walker.legs[0]
        step = pedestrians.Step(
            step.x, step.y, first.heading, abs(step.x - first.x), step.motion, 0
        )
    return step, check, index


def _base(origin, terrain, x, y, angle, cart):
    base = origin @ rotation(angle)
    base[:3, 3] = origin[:3, 3] + origin[:3, :2] @ (x, y)
    if terrain is not None:
        x, y = base[:2, 3]
        ground = terrain.sample(x, y)
        base[2, 3] = ground
        if cart:
            # Fit the load to the apron slope, measured over the wheelbase.
            ahead, right = base[:2, 1], base[:2, 0]
            rise = terrain.sample(*(base[:2, 3] + ahead)) - ground
            bank = terrain.sample(*(base[:2, 3] + right)) - ground
            base @= rotation(y=-atan(bank), x=atan(rise))
    return base


def _delivery(duty, index, now, clock, bones, origin, terrain, base):
    walker = duty.walker
    visit = index // 2
    transfer = duty.transfers[visit]
    t = float((now + walker.phase) % walker.ends[-1])
    elapsed = t - walker.legs[2 * visit].start
    before, after = elapsed < transfer.beats[0], elapsed >= transfer.end
    if (before and not transfer.collect) or (after and transfer.collect):
        return {}
    angle = walker.legs[0].heading
    handling = not (before or after)
    parked = base
    if not handling:
        mark = walker.legs[2 * visit + 1]
        parked = _base(origin, terrain, mark.x, mark.y, angle, True)
    floor = 0.0
    if terrain is not None:
        x, y, z = parked[:3, 3] + tyre_delivery.STACK_Y * parked[:3, 1]
        floor = terrain.sample(x, y) - float(z)
    # In the separate DF-89 cutaway use the open aisle behind the
    # trolley, away from the timing crew.
    side = sin(angle) if terrain is not None else -sin(angle)
    if handling:
        tyre_delivery.handle(
            bones,
            walker.variant,
            clock,
            side,
            transfer.phase(elapsed),
            transfer.collect,
            floor,
        )
        return {}
    stack = tyre_delivery.stack(floor)
    if index % 4 == 1:
        check = duty.pressure[index // 4]
        beat = check.phase(t - walker.legs[index].start) if check else None
        if beat is not None:
            # Walk from the stationary trolley to the original parking mark.
            mark = rotation()
            mark[:3, :3] = base[:3, :3].T @ parked[:3, :3]
            mark[:3, 3] = base[:3, :3].T @ (parked[:3, 3] - base[:3, 3])
            rear = stack["rear_slick"].copy()
            rear[1, 3] -= tyre_delivery._FEET
            stack_pressure.handle(
                bones, walker.variant, clock, side, check, beat, mark, rear
            )
    return {name: parked @ pose for name, pose in stack.items()}


def _parts(duty, now, attention, origin, terrain=None):
    walker = duty.walker
    step, check, index = _step(duty, now)
    cart = walker.role == "tyres"
    base = _base(origin, terrain, step.x, step.y, step.angle, cart)
    clock = personal_time(walker.key, now)
    rest = idle(walker.key, now)
    yaw = rest.yaw + 0.055 * sin(clock * 1.36)
    pitch = rest.pitch - 0.07
    if cart:
        pitch -= 0.46 * check
        if index % 2:
            yaw -= 0.87 * step.motion * sin(step.angle)
    if attention is not None:
        cue = attention.watch(walker.key, base)
        weight = cue.weight * (1 - 0.65 * step.motion)
        yaw += (cue.yaw - yaw) * weight
        pitch += (cue.pitch - pitch) * weight
        check *= 1 - cue.alert
    kit = walker.variant, duty.colour, walker.role
    meshes = garage_mesh.rig(*kit)
    bones = garage_mesh.sample(kit, step, clock, yaw, pitch, check)
    stack = (
        _delivery(duty, index, now, clock, bones, origin, terrain, base) if cart else {}
    )
    for name, mesh in meshes.items():
        yield Part(
            f"{walker.key}/{name}",
            ("garage", *kit, name),
            mesh,
            stack[name] if name in stack else base @ bones[name],
        )


@lru_cache(maxsize=8)
def _service(livery):
    from .pit_apron import garage

    # A second, self-contained set for the close-up DF-89 pit camera.
    return (
        *_rounds("box/near", 0, -6.38, livery, 0, 6, reach=3.85),
        *_rounds("box/next", 12, -6.18, garage(1, livery)[1], 3, reach=5.3),
        *_rounds("box/previous", -12, -6.57, garage(-1, livery)[1], 5, reach=5.3),
    )


def service_parts(livery, seconds, attention, *, delivery=False):
    # The wheel-change clock resets and can hold mid-service. Keep the
    # background workers on the race clock across consecutive visits.
    now = attention.now if attention is not None else seconds
    origin = rotation()
    for duty in _service(livery):
        if delivery and duty.walker.key.startswith("box/near"):
            continue
        yield from _parts(duty, now, attention, origin)


class GarageActivity:
    """Cull each walk before posing. Reuse poses for shadows and mirrors."""

    def __init__(self, gpu, road, normal, terrain):
        self.terrain = terrain
        self.duties = tuple(_apron())
        self.origin = rotation()
        vx, vy = -normal[0]
        self.origin[:2, :2] = ((vy, vx), (-vx, vy))
        self.origin[:2, 3] = road[0]
        self.kits = {}
        centres, extents = [], []
        uploaded = {}
        for duty in self.duties:
            walker = duty.walker
            garage_mesh.cycle(walker.variant, walker.role)
            ends = np.array([(leg.x, leg.y) for leg in walker.legs])
            xy = ends @ self.origin[:2, :2].T + road[0]
            points = np.column_stack((xy, terrain.sample(*xy.T) + 1))
            centres.append((*((points.min(0) + points.max(0)) / 2), 1))
            margin = tyre_delivery.STACK_Y + 0.4 if walker.role == "tyres" else 1.0
            extents.append(np.ptp(points, axis=0) / 2 + (margin, margin, 1.35))
            for name, vertices in garage_mesh.rig(
                walker.variant, duty.colour, walker.role
            ).items():
                key = ("garage", walker.variant, duty.colour, walker.role, name)
                if id(vertices) not in uploaded:
                    uploaded[id(vertices)] = gpu._mesh(vertices)
                self.kits[key] = uploaded[id(vertices)]
        self.centres = np.array(centres)
        self.extents = np.array(extents)
        self.exposure = None
        self.transforms = {}

    def draw(self, matrix, camera, planes, layer, attention):
        if self.exposure is not attention:
            self.exposure = attention
            self.transforms.clear()
        far = 135 * np.linalg.norm(camera[1, :3])
        clip = np.vstack((planes, (0, 0, 0, far) - camera[3]))
        bounds = self.extents @ np.abs(clip[:, :3].T)
        visible = (self.centres @ clip.T >= -bounds).all(axis=1)
        for i in np.flatnonzero(visible):
            if i not in self.transforms:
                parts = _parts(
                    self.duties[i], attention.now, attention, self.origin, self.terrain
                )
                self.transforms[i] = [
                    (self.kits[p.key], p.model.T.tobytes()) for p in parts
                ]
            for meshes, transform in self.transforms[i]:
                matrix.write(transform)
                meshes[layer].render()
