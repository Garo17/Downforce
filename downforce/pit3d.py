"""The virtual pit lane. Geometry follows the existing shared crew's service clock."""

from dataclasses import dataclass, replace
from math import cos, sin

import numpy as np

from . import graphics, pit_jam, pit_surface, wheel_jam
from .car_mesh import _Mesh, wheel_mesh
from .crew_motion import WheelChange, crew
from .damage import REPAIR_TIME
from .pit_approach import distance, lane_pose, lane_y, rolling_wheel
from .pit_data import PitState, completed_wings
from .pit_delivery import HANDOFF, deliveries, fitters
from .pit_wings import WingChange
from .scene3d import WHEEL_NAMES, Pose, puncture_tilt, rotation
from .staff_attention import StaffAttention
from .stint import WET
from .strategy import ENTRY, EXIT, tyre_seconds
from .tyre_1989 import FRESH, fitted_tyres
from .tyre_staging import readings

CREAM = 0xF9EDCA
RUBBER = 0x18212A
STEEL = 0x879598
GOLD = 0xF3AE30
RED = 0xC2452B


def _ease(t, a, b):
    k = max(0, min(1, (t - a) / (b - a)))
    return k * k * (3 - 2 * k)


def _place(x, y, z, angle=0):
    m = rotation(angle)
    m[:3, 3] = (x, y, z)
    return m


def _level_on_jacks(car, lift):
    """Transfer weight off a flat as the jacks lift, before the set changes."""
    if not car.puncture or not lift:
        return car
    lean, dip = puncture_tilt(car.puncture)
    load = lift / 0.055
    return replace(car, roll=car.roll - load * lean, pitch=car.pitch - load * dip)


@dataclass(frozen=True)
class Work:
    car: Pose
    phase: str
    progress: float
    wait: float
    tyre: float | None
    wet: bool
    fuel: float | None
    repair: str | None
    service_age: float
    old_wet: bool = False
    repair_seconds: float = 0.0
    extended: bool = False
    old_puncture: str | None = None
    repair_age: float = 0.0
    prepared: str | None = None
    compound: int | None = None
    jam: wheel_jam.Reading | None = None
    retained: bool = False

    @classmethod
    def sample(cls, gp, i):
        v = gp.pits.visits[i]
        pose = Pose.sample(
            i,
            gp.cars[i],
            health=gp.health[i],
            wet=gp.stints[i].compound == WET,
            elapsed=gp.race.elapsed,
            stint=gp.stints[i],
        )
        job = PitState.sample(v, i + 7, jam=wheel_jam.reading(gp, i))
        orders = getattr(gp.pits, "preparations", ())
        order = orders[i] if i < len(orders) else None
        prepared = v.stop.set_id if order and order.delivered_set_id == v.stop.set_id else None
        retained = bool(getattr(v, "jam", None) and v.jam.decision == "release")
        if retained:
            # The stopped order is retained for the crew report. No replacement
            # wheels should appear on the apron or affect the departing car.
            prepared = None
        if v.phase == "service" and not v.progress and getattr(v, "tyre_wait", 0):
            job = replace(job, repair=None)
        for wing in completed_wings(v, job.service_age):
            pose = replace(pose, front_wing=0) if wing == "Front wing" else replace(pose, rear_wing=0)
        # The new wheels appear before the crew finishes the entire stop.
        if job.tyre is not None and job.tyre > 0.5:
            tyres = pose.tyres
            if (pose.manual_lever or pose.paddles) and not v.fitted:
                # A previously used set comes back with its own worn strips.
                code = v.stop.set_id
                tyres = fitted_tyres(gp.allocation.sets[i][code]) if code else FRESH
            pose = replace(pose, grime=pose.grime._replace(wheels=0.0), tyres=tyres)
        # Lane and jack animations supply their own wheel motion, so discard
        # any stale braking and cornering forces from the last on-track tick.
        pose = replace(
            pose, tyre_flex=(), wheel_spin_offsets=(), head=None, yaw_rate=0, lat_g=0, long_g=0
        )
        return cls(
            pose,
            job.phase,
            job.progress,
            job.wait,
            job.tyre,
            v.stop.compound == WET,
            job.fuel,
            job.repair,
            job.service_age,
            v.old_compound == WET,
            v.repair_seconds,
            getattr(gp.era, "year", None) == 1989 or pose.vintage,
            v.old_puncture or pose.puncture,
            job.repair_age,
            prepared,
            v.stop.compound,
            job.jam,
            retained,
        )

    @property
    def travel_time(self):
        if self.phase == "in":
            return ENTRY * (self.progress - 1)
        if self.phase in ("out", "merge"):
            return EXIT * self.progress
        return 0

    @property
    def x(self):
        if self.phase == "in":
            run = distance(self.travel_time) if self.extended else -7.5 * (1 - self.progress) ** 2
            return run - (5.8 if self.wait > 0 else 0)
        if self.phase == "queue":
            return -5.8
        if self.phase == "service" and self.wait > 0:
            return -5.8 * (1 - _ease(self.service_age, 0, 0.75))
        if self.phase in ("out", "merge"):
            return distance(self.travel_time) if self.extended else 9 * self.progress**2
        return 0.0

    @property
    def compact_speed(self):
        if self.phase == "in":
            return 15 * (1 - self.progress) / ENTRY
        if self.phase in ("out", "merge"):
            return 18 * self.progress / EXIT
        return self.roll_up_speed

    def compact_motion(self, box):
        """Position and speed on the short apron, including a shared release."""
        if self.phase in ("out", "merge") and box is not None and box.wait:
            # Spend 5.8 m clearing the next car, then keep rolling to the 9 m exit.
            run = 9 - 5.8
            return (
                box.x + 5.8 + run * self.progress**2,
                box.roll_up_speed + 2 * run * self.progress / EXIT,
            )
        return self.x, self.compact_speed

    @property
    def roll_up_speed(self):
        if self.phase == "service" and self.wait > 0:
            # Derivative of the smooth step that rolls the next car to its mark.
            u = min(1, max(0, self.service_age / 0.75))
            return 5.8 * 6 * u * (1 - u) / 0.75
        return 0.0


class PitView:
    """The same camera convention as the circuit but anchored to the box."""

    mode = 0
    altitude = 0
    angle = -0.22

    def __init__(self, gp, focus, paint, size, *, catgirls=None, schoolgirls=None, maids=False):
        self.size = size
        self.elapsed = getattr(getattr(gp, "race", None), "elapsed", 0.0)
        self.staging = readings(gp.pits, focus // 2, self.elapsed)
        self.work = [Work.sample(gp, i) for i in (focus, focus ^ 1) if gp.pits.visits[i]]
        self.delivery = bool(self.staging or any(getattr(v, "prepared", None) for v in self.work))
        self.team = (paint, 4, 5)[focus // 2]
        cars = getattr(gp, "cars", ())
        self.vintage = bool(cars and getattr(cars[focus].wing, "year", None) == 1989)
        self.crew89 = self.vintage or getattr(getattr(gp, "era", None), "year", None) == 1989
        if not cars:
            self.crew89 = any(v.extended for v in self.work)
        track = getattr(gp, "track", None)
        self.adelaide = bool(getattr(track, "adelaide", False))
        self.adelaide_parody = getattr(track, "adelaide_parody", False)
        self.wren = gp.teams[focus // 2] == "Wren Racing"
        # Cars 07 and 08 share the player's stall, including in a custom career.
        # An explicit preview takes precedence over the session setting.
        selected = "standard"
        if focus < 2:
            if maids:
                selected = "maids"
            elif schoolgirls:
                selected = "schoolgirls"
            elif catgirls:
                selected = "catgirls"
            elif catgirls is None and schoolgirls is None:
                selected = graphics.crew_choice()
        self.crew_variant = selected
        self.maids = selected == "maids"
        self.schoolgirls = selected == "schoolgirls"
        self.catgirls = selected == "catgirls"
        self.box = next((job for job in self.work if job.phase == "service"), None)
        self.jam = getattr(self.box, "jam", None)
        self.fetching = bool(self.jam and self.jam.phase in ("fetch", "backup"))
        self.transfer_phase = None
        if getattr(self.box, "prepared", None):
            from .pit_compact import phase_for

            self.transfer_phase = _service(self.box).phase if self.crew89 else phase_for(self.box)
        # A release and a new service can share the same physics tick.
        # Hold the preceding car clear as its team-mate takes the stall.
        self.locations = [job.x for job in self.work]
        if len(self.work) > 1:
            for j, v in enumerate(self.work):
                if v.phase in ("out", "merge") and self.work[1 - j].phase not in (
                    "out",
                    "merge",
                ):
                    other = self.work[1 - j]
                    if self.crew89 and other.wait:
                        # A double stop needs a brisker initial push to clear
                        # the following car. Blend back onto the normal run.
                        self.locations[j] += (
                            5.8
                            * _ease(v.travel_time, 0, 0.75)
                            * (1 - _ease(v.travel_time, 0.78, 2.5))
                        )
                    elif not self.crew89:
                        self.locations[j], _ = v.compact_motion(self.box)
                    self.locations[j] = max(self.locations[1 - j] + 5.7, self.locations[j])
        x = self.locations[0] if self.locations else 0.0
        pair = 0
        if len(self.work) > 1:
            gap = self.locations[1] - x
            pair = 1 - _ease(abs(gap), 6.0, 10.0)
            x += 0.44 * pair * gap
        self.origin = (x + 0.26, 0.0)
        w, h = size
        self.ppm = min(w / 7.8, h / 3.85) * (0.88 - 0.14 * pair)
        a, t = self.angle, 0.89
        if self.crew89:
            # Leave room for the jack handle and the lower timing strip.
            self.origin = (x + 0.56, lane_y(x))
            self.ppm = min(w / 10.2, h / 5.89) * (1 - 0.16 * pair)
            self.angle = a = -0.105
            t = 0.93
        else:
            # Keep the standing mechanics, staging bays and release paddle
            # in frame as the crew goes from the apron to the stall.
            height = 5.32 if self.crew_variant == "standard" else 5.60
            self.ppm = min(self.ppm, h / height)
        if self.delivery:
            # Follow a delivery from the doors to the stop. Leave both
            # pairs of carts in shot while a second car waits behind.
            transit = max((1 - s.progress if s.phase == "fetch" else s.progress
                           for s in self.staging if s.phase != "ready"), default=0)
            show = 1 if self.staging else 0
            if not self.staging and self.box:
                show = 1 - _ease(self.box.tyre or 0, 0.29, 0.51)
            centre = -0.90 * pair, -1.05 - 3.56 * transit
            self.origin = tuple(a0 + show * (b0 - a0)
                                for a0, b0 in zip(self.origin, centre, strict=True))
            self.ppm += show * (min(w / (11.8 + 2.0 * pair), h / (6.8 + 1.6 * transit)) - self.ppm)
            self.angle = a = a + show * (-0.052 - a)
        if self.jam:
            self.origin, self.ppm, self.angle, t = pit_jam.camera(self, a, t)
            a = self.angle
        axes = np.array(
            [
                [cos(a), -sin(a), 0],
                [sin(a) * cos(t), cos(a) * cos(t), -sin(t)],
                [sin(a) * sin(t), cos(a) * sin(t), cos(t)],
            ]
        )
        self.eye = tuple(axes[2])
        self.matrix = np.eye(4)
        self.matrix[:3, :3] = np.diag([2 * self.ppm / w, 2 * self.ppm / h, -0.04]) @ axes
        self.matrix[:3, 3] = -self.matrix[:3, :3] @ [
            *self.origin,
            0.66 if self.crew89 else 0.52,
        ]
        self.matrix[1, 3] -= 0.12 if self.crew89 else 0.022


def _apron(livery, crew89=False, adelaide=False, parody=False, delivery=False):
    if crew89:
        from .pit_apron import apron89

        return apron89(livery, adelaide=adelaide, parody=parody, delivery=delivery)
    m = _Mesh()
    if delivery:
        from .pit_apron import _garage, _paint

        _paint(m, 0, -8.36, 42, 6.25, 0x827F75, -0.007, finish=pit_surface.COMPACT)
        for index in (-1, 0, 1):
            _garage(m, index, index * 12, "PITS", livery, tool_wall=False)
    for i in range(-10, 11):
        for j in range(-3, 4):
            shade = ((i * 17 + j * 27) % 7) * 0x010101
            if delivery:
                _paint(m, i * 2, j * 1.5, 2, 1.5, 0x99978D + shade, -0.001, finish=pit_surface.COMPACT)
            else:
                m.box((i * 2, j * 1.5, -0.031), (1.998, 1.495, 0.06), 0x99978D + shade, pit_surface.COMPACT)
    for y in (-1.1, 1.1):
        m.box((0.04, y, 0.003), (4.48, 0.062, 0.006), CREAM, pit_surface.PAINT)
        for x in (-2.2, 2.28):
            m.box((x, y * 0.86, 0.003), (0.066, 0.34, 0.006), CREAM, pit_surface.PAINT)
    for sign in (-1, 1):
        m.box((0, sign * 2.58, 0.005), (40, 0.11, 0.008), CREAM, pit_surface.PAINT)
        for i in range(-15, 16):
            m.box((i, sign * 2.86, 0.005), (0.94, 0.39, 0.008), livery if i % 2 else CREAM, pit_surface.PAINT)
    for x in (-1.03, 1.42):
        for y in (-0.72, 0.72):
            m.box((x, y, 0.004), (0.075, 0.50, 0.008), GOLD, pit_surface.PAINT)
    for x in ((-14, -9, 0, 11) if delivery else range(-14, 15, 5)):
        # Low pit wall with timber workbench, fuel drums and a wheeled tool chest.
        m.box((x, -3.4, 0.39), (4.98, 0.28, 0.78), livery)
        m.box((x, -3.4, 0.81), (5, 0.34, 0.06), CREAM)
        for j in (-1.85, -1.23):
            p = x + j
            m.rod((p, -2.98, 0.01), (p, -2.98, 0.87), 0.265, RED, n=18, caps=True)
            for z in (0.15, 0.62):
                m.rod((p, -2.98, z), (p, -2.98, z + 0.065), 0.276, CREAM, n=18)
            m.rod((p + 0.14, -3, 0.87), (p + 0.14, -3, 0.92), 0.045, STEEL, n=8, caps=True)
        m.box((x + 0.5, -2.92, 0.42), (1.23, 0.54, 0.78), RUBBER)
        for z in (0.19, 0.35, 0.51, 0.67):
            m.box((x + 0.5, -2.643, z), (1.19, 0.03, 0.146), RED)
            m.box((x + 0.5, -2.623, z + 0.035), (0.92, 0.02, 0.021), CREAM)
        m.box((x + 0.5, -2.92, 0.84), (1.29, 0.54, 0.06), STEEL)
        for j in range(6):
            m.rod(
                (x + 0.04 + j * 0.12, -3, 0.89),
                (x + 0.14 + j * 0.12, -2.76, 0.89),
                0.024,
                RUBBER,
                caps=True,
            )
    return m.finish()



def _service(v):
    """Extend the service clock through approach and departure for follow-through."""
    seconds = tyre_seconds(WET, False)
    if v.phase in ("in", "queue"):
        return WheelChange((v.progress - 1) * ENTRY / seconds if v.phase == "in" else -0.15)
    if v.phase in ("out", "merge"):
        exit_phase = 1 + v.progress * EXIT / seconds
        if v.tyre is None:
            return WheelChange(0, jack=exit_phase, signal=1)
        return WheelChange(exit_phase)
    # A queued car spends its first 0.75 seconds moving to the mark.
    phase = v.tyre or 0.0
    ready = max(0, (v.service_age - 0.64) * 0.4) if v.wait else 1.0
    phase = min(phase, ready)
    jack = phase
    if getattr(v, "retained", False):
        # Finish re-securing and withdraw the jacks before any remaining fuel work.
        t = v.jam.progress if v.jam else 1
        phase = 0.15 * (1 - _ease(t, 0.20, 0.76))
        jack = 0.88 + 0.12 * t
    elif v.tyre is None:
        jack = min(v.progress, ready) if v.repair_seconds else 0
    elif v.repair_seconds:
        jack = max(phase, min(0.13, ready, v.service_age / seconds))
    if v.wait and not getattr(v, "retained", False):
        # Stay out of the lane while the waiting car rolls up to the mark.
        jack = min(jack, 0.33 * (v.service_age - 0.729))
    return WheelChange(
        phase,
        jack=jack,
        signal=v.progress if v.fuel is not None or v.tyre is None else phase,
        handover=v.service_age if v.wait else None,
    )


class PitBox:
    """Keep reusable meshes on the graphics worker, animate by service progress."""

    def __init__(self, gpu):
        self.gpu = gpu
        self.models = {}

    def _get(self, key, factory, *args, **kwargs):
        if key not in self.models:
            self.models[key] = self.gpu._mesh(factory(*args, **kwargs))
        return self.models[key]

    def parts(self, view, paint):
        from .car_1989_mesh import NAVY
        from .car_mesh import _PAINT

        self.effects = []
        col = NAVY if view.crew89 and view.wren and view.team == 0 else _PAINT[view.team]
        adelaide = getattr(view, "adelaide", False)
        parody = getattr(view, "adelaide_parody", False)
        delivery = getattr(view, "delivery", False)
        open_doors = delivery or getattr(view, "fetching", False)
        yield (
            self._get(
                ("floor", col, view.crew89, adelaide, parody, open_doors),
                _apron, col, view.crew89, adelaide, parody, open_doors,
            ),
            np.eye(4),
        )
        self.car_end = 1
        if not view.work:
            if view.crew89:
                from .pit_background import background

                for part in background(col, -4, StaffAttention(view.elapsed, ()), delivery=True):
                    yield self._draw_part(part)
        elif view.crew89:
            yield from self._extended(view, col, paint)
        else:
            yield from self._compact(view, col, paint)
            if getattr(view, "fetching", False):
                for part in pit_jam.runner(view, col):
                    yield self._draw_part(part)
        if delivery:
            for part in deliveries(view, col):
                yield self._draw_part(part)

    def _extended(self, view, col, paint):
        from . import damage3d

        serviced = []
        cars = []
        job = view.box
        wing = WingChange.sample(job, paint)
        chassis = None
        change = _service(job or view.work[0])
        change.jam = getattr(view, "jam", None)
        if wing:
            change.lift *= wing.on_jacks
        if job and len(view.work) > 1:
            other = next(v for v in view.work if v is not job)
            change.next_car = other.wait > 0 and other.phase in ("in", "queue")
            if other.phase in ("out", "merge"):
                change.previous_flat = other.old_puncture
        phase = change.phase
        lift = change.lift
        for v, x in zip(view.work, view.locations, strict=True):
            p = v.car
            car = replace(
                p,
                x=x,
                y=0,
                z=lift if v is job else 0,
                heading=0,
                roll=0,
                pitch=0,
                wheel_spin=x / 0.32,
                steering=0,
            )
            if v is job and v.tyre is not None and phase > 0.5:
                car = replace(car, wet=v.wet, puncture=None)
            car = lane_pose(car, x, v.travel_time, v.service_age)
            if v.phase == "out":
                from .pit_effects import effects

                self.effects.extend(effects(car, v.travel_time))
            if v is job:
                car = _level_on_jacks(car, lift)
                car = replace(
                    car,
                    heave=car.heave + change.settling,
                    deflection=tuple(d * (1 - lift / 0.055) for d in p.deflection),
                )
            cars.append(replace(car, speed=v.roll_up_speed or car.speed))
            if wing and v is job:
                car = wing.chassis(car)
            separate = v is (job or view.work[0]) and car.vintage and v.tyre is not None
            onboard = car.vintage and car.number == 7 and getattr(view, "onboard", False)
            missing = car.missing_wheel
            for k, (mesh, model) in enumerate(
                damage3d.parts(self.gpu, car, paint, servicing=separate, onboard=onboard)
            ):
                if k == 0 and v is job:
                    chassis = model
                corner = k - 1
                corner += corner >= missing
                if 0 <= corner < 4:
                    if car.x:
                        rolling_wheel(model, car, corner)
                    elif v is job:
                        change.position_wheel(model, corner)
                    if separate:
                        serviced.append((corner, model))
                self.car_end += 1
                yield mesh, model
        yield from self._crew89(view, col, change, serviced, cars, wing, chassis)

    def _compact(self, view, colour, paint):
        from . import damage3d, pit_compact
        from .pit_compact_attendants import attendants
        from .scene3d import loaded_wheels, transforms

        def tyre(corner, wet, flat=False, hot=False):
            # The loose wheel maps to the apron rather than the car shader.
            return self._get(("compact tyre", corner.front, wet, flat, hot), wheel_mesh,
                             corner.front, wet, flat, hot)

        visit = view.box or next(
            (v for v in view.work if v.phase not in ("out", "merge")), view.work[0]
        )
        phase = pit_compact.phase_for(visit)
        wing = WingChange.sample(view.box, paint)
        work = visit.phase == "service" and not (visit.wait and visit.service_age < 0.75)
        securing = visit.jam and visit.jam.phase == "release"
        exchange = work and (visit.tyre is not None or securing) and not visit.repair
        fresh = phase > 0.5
        lift = pit_compact.lift_at(phase) if exchange else 0.0
        chassis = None
        axle_pairs = ()
        wheel_pairs = ()
        car_poses = []
        corners = tuple(
            pit_compact.Corner(i, phase, flat=visit.old_puncture == name)
            for i, name in enumerate(WHEEL_NAMES)
        )
        for v, x in zip(view.work, view.locations, strict=True):
            _, speed = v.compact_motion(view.box)
            car = replace(
                v.car, x=x, y=0, z=lift if v is visit else 0.0, heading=0, roll=0, pitch=0,
                wheel_spin=x / 0.32, steering=0, speed=speed,
            )
            servicing = v is visit and exchange
            if servicing:
                car = replace(
                    car, front_angles=(), steering=0,
                    heave=car.heave + pit_compact.settle_at(phase),
                    deflection=tuple(d * (1 - lift / 0.055) for d in car.deflection),
                )
                incoming = replace(car, wet=v.wet, puncture=None)
                leaving = _level_on_jacks(replace(car, wet=v.old_wet), lift)
                car = incoming if fresh else leaving
                pairs = []
                for member in (leaving, incoming):
                    hubs = list(transforms(member))[1:]
                    loaded_wheels(member, hubs)
                    pairs.append(hubs)
                axle_pairs = tuple(zip(*pairs, strict=True))
                wheel_pairs = tuple(
                    corner.wheels(*axles) for corner, axles in zip(corners, axle_pairs, strict=True)
                )
            car_poses.append(car)
            if wing and v is visit:
                car = wing.chassis(car)
            missing = car.missing_wheel
            for k, (mesh, model) in enumerate(damage3d.parts(self.gpu, car, paint)):
                if v is visit and k == 0:
                    chassis = model
                corner = k - 1
                corner += corner >= missing
                if servicing and 0 <= corner < 4:
                    model = wheel_pairs[corner][int(fresh)]
                self.car_end += 1
                yield mesh, model
        attention = StaffAttention(car_poses[0].elapsed, car_poses)
        kit = (colour, view.wren, view.crew_variant)
        repair_hubs = ()
        repair_age = repair_seconds = None
        if work and visit.repair and not wing:
            # Only the first job loses time while the queued car rolls up.
            start = visit.service_age - visit.repair_age
            delay = max(0, 0.75 - start) if visit.wait else 0
            repair_age = visit.repair_age - delay
            repair_seconds = REPAIR_TIME[visit.repair] - delay
            parked = replace(visit.car, x=0, y=0, heading=0, roll=0, pitch=0,
                             wheel_spin=0, steering=0, front_angles=())
            repair_hubs = tuple(transforms(parked))[1:]
        for i, corner in enumerate(corners):
            hubs = axle_pairs[i] if exchange else (None, None)
            wheels = wheel_pairs[i] if exchange else None
            repairing = work and not wing and (
                visit.repair == "Brakes"
                or (visit.repair == "Front" and corner.front)
                or (visit.repair not in (None, "Front") and not corner.front)
            )
            if repairing:
                # Service the affected end while retaining its fitted wheels.
                hubs = (repair_hubs[i], repair_hubs[i])
            for part in corner.worker(
                kit, *hubs, wheels, attention, visit.car.number,
                repair_age=repair_age if repairing else None,
                repair_seconds=repair_seconds if repairing else None,
                jam=getattr(view, "jam", None),
            ):
                yield self._draw_part(part)
            if visit.tyre is not None:
                # At the midpoint both sets are upright in their own bays.
                # The spare and car draw switch roles while neither moves.
                old = fresh or visit.phase in ("out", "merge")
                if not old and visit.prepared and phase < HANDOFF:
                    continue
                spare = wheels[0 if old else 1] if exchange else corner.spare(old)
                wet = visit.old_wet if old else visit.wet
                yield tyre(corner, wet, old and corner.flat, old and visit.car.brakes), spare
        handover = bool(visit is view.box and visit.wait and any(
            v.phase in ("out", "merge") for v in view.work
        ))
        for part in attendants(kit, visit, phase, chassis, attention, handover):
            yield self._draw_part(wing.clearance(part) if wing else part)
        if wing:
            for part in wing.parts(chassis, kit, False):
                yield self._draw_part(part)

    def _draw_part(self, part):
        if part.key not in self.models:
            self.models[part.key] = self.gpu._mesh(part.vertices)
        return self.models[part.key], part.model

    def _crew89(self, view, col, change, serviced, cars, wing, chassis):
        from .car_mesh import _PAINT
        from .constructors_1989 import team_for
        from .pit_background import background
        from .pit_traffic import traffic, traffic_poses

        v = view.box or view.work[0]
        tyres = v.tyre is not None
        old_puncture = getattr(v, "old_puncture", None) or v.car.puncture
        vintage = v.car.vintage
        seconds = change.phase * tyre_seconds(WET, False)
        through = tuple(traffic_poses(seconds, team=(v.car.number - 7) // 2))
        attention = StaffAttention(v.car.elapsed, (*cars, *through))
        doors = getattr(view, "delivery", False) or getattr(view, "fetching", False)
        for part in background(col, seconds, attention, delivery=doors):
            yield self._draw_part(part)
        for part in traffic(seconds, poses=through):
            yield self._draw_part(part)
        sockets = {}
        if getattr(view, "maids", False):
            crew_option = {"maids": True}
        elif getattr(view, "schoolgirls", False):
            crew_option = {"schoolgirls": True}
        else:
            crew_option = {"catgirls": view.catgirls}
        # A career can use the 1989 stall with a car in the player's paint.
        # Only the DF-89 chassis has a fixed constructor livery.
        uniform = col
        if any(crew_option.values()):
            uniform = team_for(v.car.number).base if vintage else _PAINT[view.team]
        if getattr(view, "fetching", False):
            for part in pit_jam.runner(view, uniform):
                yield self._draw_part(part)
        workers = crew(
            change,
            uniform,
            view.wren,
            vintage,
            tyres,
            old_puncture,
            v.car.number,
            attention=attention,
            **crew_option,
        )
        if getattr(view, "transfer_phase", None) is not None:
            workers = fitters(view, uniform, workers)
        for part in workers:
            if part.name.endswith(" gun/Socket"):
                sockets[part.name[:2]] = part.model
            yield self._draw_part(wing.clearance(part) if wing else part)
        if wing:
            kit = (uniform, view.wren, view.crew_variant)
            for part in wing.parts(chassis, kit, True):
                yield self._draw_part(part)
        if not tyres:
            return
        if serviced:
            from .pit_lock import centre_lock

            for i, model in serviced:
                lock = centre_lock(i, change, model, sockets[WHEEL_NAMES[i]], number=v.car.number)
                yield self._draw_part(lock)
        wet = v.wet if change.outgoing else v.old_wet
        if change.outgoing and v.prepared and change.phase < HANDOFF:
            return
        for i, label in enumerate(WHEEL_NAMES):
            front = i < 2
            _, (sx, sy), _ = change.positions(front)
            flat = not change.outgoing and old_puncture == label
            spare = self._get(
                ("spare", front, wet, flat, vintage, v.car.number),
                wheel_mesh,
                front,
                wet,
                flat,
                vintage=vintage,
                number=v.car.number,
                servicing=vintage,
            )
            radius = 0.306 if front else 0.344
            model = _place(sx, sy if i % 2 else -sy, radius * (0.67 if flat else 1))
            change.position_spare(model, i)
            yield spare, model
