"""Immutable render input and circuit camera mathematics. No GPU dependency."""

from dataclasses import dataclass
from math import atan, atan2, cos, hypot, pi, sin

import numpy as np
from pygame import Vector2

from .aerodynamics import Wing
from .brake_glow import pack_glow
from .driver_gestures import ArmGesture, sample_gesture
from .driver_head import HeadPose
from .gear_lever import lever_pose, paddle_pose
from .geometry import Alignment
from .grime import CLEAN, Grime
from .pedal_inputs import PEDALS_REST
from .tyre_1989 import FRESH, Tyre, contact_flex, fitted_tyres
from .vehicle import Car
from .visor import CLEAR, Visor
from .wheel_loss import WheelLoss, height, position

VIEWS = ("GRANDSTAND", "CHASE", "OVERHEAD")
_WHEELS = tuple(
    (x, y, radius)
    for x, radius in ((Car.FRONT, 0.306), (-Car.REAR, 0.344))
    for y in (-Car.HALF_TRACK, Car.HALF_TRACK)
)
# Contact centre, then four probes around the width of each tyre. A single array
# lookup keeps the cost independent of the size of the imported height map.
_R = 0.16
_PROBES = np.array(
    [(0, 0)]
    + [
        (x + dx, y + dy)
        for x, y, _ in _WHEELS
        for dx, dy in ((0, 0), (_R, 0), (-_R, 0), (0, _R), (0, -_R))
    ]
).T
_BOOM = np.linspace(1 / 32, 1, 32)
WHEEL_NAMES = ("FL", "FR", "RL", "RR")


def tyre_half_width(front, vintage):
    """Keep the posed contact patch, spindle and visible sidewalls together."""
    if vintage:
        return 0.150 if front else 0.200
    return 0.112 if front else 0.160


def _axle(health, axle):
    """Sign identifies the struck side. Distinguish wear from hard impacts."""
    if health is None:
        return 0
    severity = health.damage[axle]
    cause = health.cause.get(axle, "")
    if cause.endswith("impact"):
        level = 2 if severity >= 0.38 else 1 if severity >= 0.10 else 0
    else:
        level = 1 if severity >= 0.33 else 0
    return -level if cause.startswith("Left") else level


def _wing(health, part):
    """Signed impact side, with level three reserved for a missing assembly."""
    if health is None:
        return 0
    damage = health.damage.get(part, 0)
    level = 3 if damage >= 1 else 2 if damage >= 0.38 else 1 if damage > 0 else 0
    return -level if health.cause.get(part, "").startswith("Left") else level


def _angles(grade, bank):
    """Align local z with the road normal (-grade, -bank, 1)."""
    pitch = atan(grade)
    return pitch, atan(bank * cos(pitch))


def tyre_deflection(car):
    """Visual spring compression in metres at FL, FR, RL, RR.

    Follow the same axle and corner load transfer as Car.step. These are
    estimated carcass rates, not extra forces fed into the handling model.
    """
    if car.suspension:
        # The independent bars and dampers give each axle its own lateral
        # transfer. Use measured patch loads after the first physics step.
        wheels = car.wheels
        if wheels:
            return tuple(
                min(0.038, max(0.0, wheel.load) / (82000.0 if i < 2 else 102000.0))
                for i, wheel in enumerate(wheels)
            )
    front = min(0.67, max(0.22, (Car.REAR - Car.CG_HEIGHT * car._long_g) / (Car.FRONT + Car.REAR)))
    left = min(0.85, max(0.15, 0.5 + Car.CG_HEIGHT * car._lat_g / (2 * Car.HALF_TRACK)))
    weight = car.MASS * 9.81
    nose, tail = weight * front, weight * (1 - front)
    if car.wing.fitted and car.speed > 0:
        nose += car.wing.front_force(car.speed) * car.front_wing_factor
        tail += car.wing.rear_force(car.speed) * car.rear_wing_factor
    if car.floor and car.floor.active:
        load = car.floor_reading.load / (Car.FRONT + Car.REAR)
        nose += load * Car.REAR
        tail += load * Car.FRONT
    return tuple(
        min(0.038, load * side / rate)
        for load, rate in ((nose, 82000.0), (tail, 102000.0))
        for side in (left, 1 - left)
    )


@dataclass(frozen=True, slots=True)
class Pose:
    number: int
    x: float
    y: float
    heading: float
    speed: float
    pitch: float
    roll: float
    steering: float
    wheel_spin: float
    wing: Wing
    z: float = 0.0
    contacts: tuple[tuple[float, float, float], ...] = ()
    wet: bool = False
    puncture: str | None = None
    front: int = 0
    rear: int = 0
    brakes: bool = False
    smoke: float = 0.0
    yaw_rate: float = 0.0
    elapsed: float = 0.0
    deflection: tuple[float, ...] = ()
    skirt: str | None = None
    heave: float = 0.0
    alignment: tuple[Alignment, ...] = ()
    vacant: bool = False
    long_g: float = 0.0
    lat_g: float = 0.0
    brake_glow: tuple[float, ...] = ()
    front_angles: tuple[float, ...] = ()
    rim_degrees: float | None = None
    sigma_helmet: bool = False
    exhaust: float = 0.0  # fraction of redline while the engine can deliver power
    manual_lever: bool = False
    shift_reach: float = 0.0
    shift_throw: float = 0.0
    paddles: bool = False
    paddle_pull: tuple[float, float] = (0.0, 0.0)
    pedals: tuple[float, float, float] = PEDALS_REST  # clutch, brake, throttle
    brake_reach: float = 0.0  # Manual right foot, throttle to brake.
    paddle_reach: tuple[float, float] = (0.0, 0.0)
    grime: Grime = CLEAN
    visor: Visor = CLEAR
    tyres: tuple[Tyre, ...] = FRESH
    tyre_flex: tuple[tuple[float, float], ...] = ()
    wheel_spin_offsets: tuple[float, ...] = ()
    detached: tuple[str, ...] = ()
    pigment: tuple[int, ...] = ()
    sponsors: tuple[str, ...] = ()
    head: HeadPose | None = None
    wheel_loss: WheelLoss | None = None
    front_wing: int = 0
    rear_wing: int = 0
    gesture: ArmGesture | None = None

    @property
    def missing_wheel(self):
        return WHEEL_NAMES.index(self.wheel_loss.corner) if self.wheel_loss else 4

    @property
    def tearoff(self):
        if self.vacant or (self.vintage and self.number == 7 and not self.sigma_helmet):
            return 0.0
        return self.visor.phase

    @property
    def vintage(self):
        return getattr(self.wing, "year", None) == 1989

    @classmethod
    def sample(
        cls, index, car, terrain=None, health=None, wet=False, elapsed=0.0, *, stint=None, victory_age=None
    ):
        z, contacts = 0.0, ()
        pitch, roll = car.pitch, car.roll
        low_floor = getattr(car.wing, "year", None) == 1989 and not car.suspension
        road_pitch = road_roll = 0.0
        if terrain is not None and (not terrain.flat or getattr(terrain, "decks", ())):
            c, s = cos(car.heading), sin(car.heading)
            x, y = _PROBES
            heights = terrain.road_sample(car.x + c * x - s * y, car.y + s * x + c * y, car.road_height)
            z = float(heights[0])
            contacts = tuple(
                (h, *_angles((front - back) / (2 * _R), (right - left) / (2 * _R)))
                for h, front, back, right, left in heights[1:].reshape(4, 5).tolist()
            )
            # On the starting grid the physics model has not stepped. Ease into
            # its measured pitch and roll, which already contain grade and bank.
            if low_floor or abs(car.speed) < 1:
                fl, fr, rl, rr = (p[0] for p in contacts)
                grade = (fl + fr - rl - rr) / (2 * (Car.FRONT + Car.REAR))
                bank = (fr + rr - fl - rl) / (4 * Car.HALF_TRACK)
                road_pitch, road_roll = _angles(grade, bank)
                if car.suspension:
                    # Preserve static rake on the grid and suspension travel
                    # when the car comes to rest on a banked surface.
                    road_pitch += car.suspension.pitch
                    road_roll += car.suspension.roll
                if abs(car.speed) < 1:
                    pitch += (road_pitch - pitch) * (1 - abs(car.speed))
                    roll += (road_roll - roll) * (1 - abs(car.speed))
        if low_floor:
            # The stock load-transfer animation is for the soft DF-01.
            # Reduce sprung travel on the low DF-89, retaining the full
            # gradient and banking so the endplates clear the road.
            pitch = road_pitch + 0.26 * (pitch - road_pitch)
            roll = road_roll + 0.26 * (roll - road_roll)
        thermal = getattr(car, "brakes", None)
        if thermal is None:
            thermal = getattr(car, "disc_heat", None)
        smoke, brakes = 0.0, False
        if health:
            damage = health.damage
            smoke = min(1.0, max(
                0.0,
                1.6 * (car.internals.severity - 0.50) if getattr(car, "internals", None) else 0.0,
                (damage.get("Oil", 0) - 0.65) * 1.5,
                (damage.get("Pump", 0) - 0.70) * 1.6,
                (damage.get("Radiator", 0) - 0.35) * 1.65,
                (damage["Engine"] - 0.27) * 1.85,
                (damage["Clutch"] - 0.69) * 2,
                (damage.get("Gearbox", 0) - 0.78) * 1.7,
                (damage.get("Differential", 0) - 0.75) * 1.6,
            ))
            # Keep the old damage colour only for cars without thermal data.
            brakes = thermal is None and damage["Brakes"] >= 0.55 and abs(car.speed) > 4
        # Only the skirt generation selects a mesh. Ride changes move the
        # sprung chassis, leaving the contact patches on the road.
        skirt, heave = None, 0.0
        if car.floor and car.floor.active:
            skirt = car.floor.skirt
            heave = (car.floor_reading.gap_mm - 32) * 0.001
        if car.suspension:
            # Interpolate ride at the CG. Pitch and roll are already in the
            # attitude, so using the lowest skirt gap here would count them twice.
            rig = car.suspension
            ride = (rig.front_mm * Car.REAR + rig.rear_mm * Car.FRONT) / (Car.FRONT + Car.REAR)
            heave = (ride - (32 if skirt else 40)) * 0.001
        manual, reach, throw = lever_pose(car)
        paddles, paddle_pull, paddle_reach = paddle_pose(car)
        deflection = tyre_deflection(car)
        tyres, flex = FRESH, ()
        if manual or paddles:
            flex = contact_flex(car._contacts) or ((0.0, 0.0),) * 4
            if stint is not None:
                tyres = fitted_tyres(stint, car.pickup)
                # The GP pressure model already accounts for temperature and
                # leaks. Soften a low casing within the existing travel limit.
                deflection = tuple(
                    min(0.038, d * (1.0 - 0.12 * shape))
                    for d, shape in zip(deflection, stint.pressure.shape, strict=True)
                )
            elif car.tyre_scrub is not None:
                tyres = car.tyre_scrub.sample(car.pickup)
        visor = car.visor or CLEAR
        gesture = sample_gesture(car, elapsed, victory_age)
        if visor.phase or gesture:
            # A late shift still works. Keep the right hand steering and
            # leave the left hand free until the driver has regripped.
            reach = 0.0
            paddle_pull = (0.0, paddle_pull[1])
            paddle_reach = (0.0, paddle_reach[1])
        pedals, brake_reach = car.pedal_pose
        return cls(
            index + 7,
            car.x,
            car.y,
            car.heading,
            car.speed,
            pitch,
            roll,
            car.steering,
            car.wheel_spin,
            car.wing,
            z,
            contacts,
            wet,
            health.puncture if health is not None else car.puncture,
            _axle(health, "Front"),
            _axle(health, "Rear"),
            brakes,
            smoke,
            car.yaw_rate,
            elapsed,
            deflection,
            skirt,
            heave,
            car.alignment or (),
            long_g=car._long_g,
            lat_g=car._lat_g,
            brake_glow=tuple(thermal.glow) if thermal is not None else (),
            pigment=getattr(car, "pigment", ()),
            sponsors=tuple(getattr(car, "sponsors", ())),
            front_angles=car.front_angles if getattr(car, "rack", None) and car.rack.tick else (),
            rim_degrees=car.rack.wheel if getattr(car, "rack", None) and car.rack.tick else None,
            exhaust=min(1.0, car.rpm / car.REDLINE_RPM) if car.POWER > 0 and car.drive_factor > 0 else 0.0,
            manual_lever=manual,
            shift_reach=reach,
            shift_throw=throw,
            paddles=paddles,
            paddle_pull=paddle_pull,
            paddle_reach=paddle_reach,
            grime=car.grime,
            visor=visor,
            tyres=tyres,
            tyre_flex=flex,
            pedals=pedals,
            brake_reach=brake_reach,
            wheel_spin_offsets=car.wheel_spin_offsets,
            detached=tuple(sorted(getattr(health, "detached", ()))),
            head=car.neck.pose(index + 7) if car._contacts else None,
            wheel_loss=car.wheel_loss,
            front_wing=_wing(health, "Front wing") if car.wing.front else 0,
            rear_wing=_wing(health, "Rear wing") if car.wing.rear else 0,
            gesture=gesture,
        )


def rotation(z=0, y=0, x=0):
    """Local X points toward the nose. Y points to the driver's right."""
    cz, sz, cy, sy, cx, sx = cos(z), sin(z), cos(y), sin(y), cos(x), sin(x)
    return np.array(
        [
            [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx, 0],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx, 0],
            [-sy, cy * sx, cy * cx, 0],
            [0, 0, 0, 1],
        ],
        dtype="f4",
    )


def head_rotation(head: HeadPose):
    """G-load tilts the head in car space even when the driver looks aside."""
    return rotation(y=head.pitch, x=head.roll) @ rotation(z=head.yaw)


def _camber(pose, i):
    # With local +Y to the driver's right, positive rotation about X
    # moves the top of either tyre left. A negative setting leans both in.
    return pose.alignment[i].camber * (1 if i % 2 == 0 else -1)


def _support(width, wet, radius, angle):
    """Vertical extent of the outer tread and rounded shoulder when tilted."""
    radial, edge = radius * cos(angle), width * abs(sin(angle))
    return max(radial + (0.65 if wet else 0.64) * edge, 0.99 * radial + 0.81 * edge)


def puncture_tilt(corner):
    """Roll and pitch induced by the collapsed sidewall under load."""
    return (0.041 if corner[1] == "L" else -0.041, -0.022 if corner[0] == "F" else 0.022)


def transforms(car, *, wheel_angles=()):
    """Body pivots at the CG. Tyres follow the ground, independent of body roll."""
    roll, pitch = car.roll, car.pitch
    if car.wheel_loss:
        lean, dip = puncture_tilt(car.wheel_loss.corner)
        # Lean across the track more than along the wheelbase, so the low
        # DF-89 flaps and floor still clear level asphalt.
        roll += 1.10 * lean
        pitch += 0.32 * dip
    elif car.puncture:
        lean, dip = puncture_tilt(car.puncture)
        roll += lean
        pitch += dip
    body = rotation(car.heading, -pitch, roll)
    body[:3, 3] = (car.x, car.y, car.z + Car.CG_HEIGHT) - Car.CG_HEIGHT * body[:3, 2]
    body[:3, 3] += car.heave * body[:3, 2]
    yield body
    c, s = cos(car.heading), sin(car.heading)
    for i, (dx, dy, radius) in enumerate(_WHEELS):
        spin = wheel_angles[i] if wheel_angles else car.wheel_spin
        x = car.x + dx * c - dy * s
        y = car.y + dx * s + dy * c
        steer = (car.front_angles[i] if car.front_angles else car.steering) if dx > 0 else 0
        axle = car.front if dx > 0 else car.rear
        if WHEEL_NAMES[i] == car.puncture:
            radius *= 0.67
        if car.alignment:
            steer = car.alignment[i].steer
        bent = axle * dy > 0
        if bent or car.alignment:
            # Add crash deformation to the measured road-relative inclination.
            camber = _camber(car, i) if car.alignment else 0.0
            if bent:
                camber += axle * 0.16
                steer += axle * 0.14
            z, pitch, roll = car.contacts[i] if car.contacts else (car.z, 0, 0)
            road = rotation(car.heading, -pitch, roll)
            wheel = road @ rotation(z=steer, x=camber) @ rotation(y=spin)
            width = tyre_half_width(dx > 0, car.vintage)
            if WHEEL_NAMES[i] == car.puncture:
                # The collapsed sidewall bulges as the rim leans onto it.
                radius = radius * cos(camber) + 1.15 * width * abs(sin(camber)) - 0.004
            elif car.alignment:
                radius = _support(width, car.wet, radius, camber)
            else:
                radius = radius * 0.99 * cos(camber) + 0.81 * width * abs(sin(camber))
            wheel[:3, 3] = (x, y, z) + radius * road[:3, 2]
        elif car.contacts:
            z, pitch, roll = car.contacts[i]
            road = rotation(car.heading, -pitch, roll)
            wheel = road @ rotation(steer, spin)
            wheel[:3, 3] = (x, y, z) + radius * road[:3, 2]
        else:
            wheel = rotation(car.heading + steer, spin)
            wheel[:3, 3] = (x, y, car.z + radius)
        yield wheel


def loose_wheel_transform(loss, age, vintage, terrain):
    """Bounce on the road, roll, then settle on a sidewall."""
    x, y = position(loss, age)
    front = loss.corner[0] == "F"
    radius = 0.306 if front else 0.344
    width = tyre_half_width(front, vintage)
    distance = hypot(x - loss.x, y - loss.y)
    heading = loss.heading
    if distance > 0:
        turn = atan2(loss.vy, loss.vx) - heading
        heading += min(1.0, age * 2) * atan2(sin(turn), cos(turn))
    settling = min(1.0, max(0.0, (age - 2.5) / 4.0))
    settling = settling * settling * (3 - 2 * settling)
    wobble = 0.17 * sin(age * 10) * min(1.0, age * 3)
    side = -1 if loss.corner[1] == "L" else 1
    tilt = side * (settling * pi / 2 + (1 - settling) * wobble)

    hop = height(loss, age)
    ground, pitch, bank = loss.z, 0.0, 0.0
    if terrain is not None and (not terrain.flat or getattr(terrain, "decks", ())):
        c, s = cos(heading), sin(heading)
        px = x + _R * np.array((0, c, -c, -s, s))
        py = y + _R * np.array((0, s, -s, c, -c))
        ground, fore, aft, right, left = terrain.road_sample(px, py, loss.z)
        pitch, bank = _angles((fore - aft) / (2 * _R), (right - left) / (2 * _R))
    road = rotation(heading, -pitch, bank)
    model = road @ rotation(x=tilt) @ rotation(y=loss.spin + distance / radius)
    shoulder = radius * cos(tilt)
    edge = width * abs(sin(tilt))
    support = max(shoulder + 0.65 * edge, 0.935 * shoulder + edge)
    model[:3, 3] = x, y, ground + hop + support / road[2, 2]
    return model


def loaded_wheels(pose, wheels, *, wheel_angles=()):
    """Place hubs above each loaded contact patch, then pack the GPU parameters.

    The unused fourth row of each affine matrix carries the ground normal in
    the rotating wheel's XZ plane, free radius and vertical deflection. A bent
    axle or puncture already has a dedicated contact model in transforms().
    """
    reference_up = -sin(pose.wheel_spin), cos(pose.wheel_spin)
    for i, wheel in enumerate(wheels):
        _, y, radius = _WHEELS[i]
        bend = pose.front if i < 2 else pose.rear
        if not pose.deflection or y * bend > 0 or pose.puncture == WHEEL_NAMES[i]:
            continue
        up_x, up_z = (-sin(wheel_angles[i]), cos(wheel_angles[i])) if wheel_angles else reference_up
        d = pose.deflection[i]
        if pose.alignment:
            # The road normal now has a lateral component in wheel space.
            # Use a two-coordinate stereographic encoding so the shader can
            # recover all three components without changing the worker format.
            angle = _camber(pose, i)
            cx, sy = cos(angle), sin(angle)
            road_up = (up_x * cx, sy, up_z * cx)
            wheel[:3, 3] -= d * (wheel[:3, :3] @ road_up)
            scale = cx / (1 + sy)
            support = _support(tyre_half_width(i < 2, pose.vintage), pose.wet, radius, angle)
            wheel[3] = (up_x * scale, up_z * scale, -support, d)
            continue
        wheel[:3, 3] -= d * (wheel[:3, 0] * up_x + wheel[:3, 2] * up_z)
        wheel[3] = (up_x, up_z, radius, d)
    if any(pose.brake_glow):
        pack_glow(wheels, pose.brake_glow)


def _chase_tilt(car, angle, distance, terrain):
    """Aim above the hill behind the car, including crests between it and the eye."""
    tilt = 1.315
    if terrain is None or terrain.flat:
        return tilt
    d = distance * _BOOM
    h = terrain.sample(car.x + d * sin(angle), car.y + d * cos(angle))
    slopes = (h - car.z) / d
    # Match the mean rise over the boom, with a minimum line-of-sight
    # clearance for a crest closer to the car. Keep the eye above the focus.
    return max(0.05, min(1.53, tilt - atan(slopes[-1]), pi / 2 - atan(slopes.max() + 0.10)))


class Projection:
    """One world-to-clip transform for mesh drawing, badges and track effects.

    Offscreen row zero maps to pygame row zero. Y increases down the image.
    The orthographic cameras use metres. Chase uses a finite focal length.
    """

    def __init__(self, cam, poses, focus, mode, wide, size, terrain=None):
        car = next(p for p in poses if p.number == focus + 7)
        cam.frame(car, field=poses, wide=wide)
        w, h = self.size = size
        k = w / cam.size[0]
        angle = cam.angle
        ppm = cam.ppm * k
        middle = cam.middle * k
        self.mode = mode
        self.origin = car.x, car.y
        self.altitude = car.z
        self._terrain = terrain
        self._heights = {(p.x, p.y): p.z for p in poses}
        distance = 0
        tilt = 0
        if mode == 0:
            angle += 1.04 if cam.up else 0
            tilt = 0.94
            # Allow a full three-row start, then move alongside the selected car.
            ppm = cam.zoom * k * 1.72 / (1 + min(0.45, car.speed * 0.008))
            middle = Vector2(w / 2, h * 0.55)
            look = Vector2(cos(car.heading + angle), sin(car.heading + angle) * cos(tilt))
            middle -= look * min(w * 0.18, (80 + abs(car.speed) * 1.6) * k)
            if wide:
                points = [Vector2(p.x - car.x, p.y - car.y).rotate_rad(angle) for p in poses]
                for point, pose in zip(points, poses, strict=True):
                    point.y = point.y * cos(tilt) - (pose.z - car.z) * sin(tilt)
                lo, hi = min(p.x for p in points), max(p.x for p in points)
                top, bot = min(p.y for p in points), max(p.y for p in points)
                fit = min(ppm, (w - 70) / (hi - lo + 6), (h - 120) / (bot - top + 4))
                ppm += (fit - ppm) * wide
                mid = Vector2(w / 2 - (hi + lo) * ppm / 2, h * 0.55 - (top + bot) * ppm / 2)
                middle = middle.lerp(mid, wide)
        elif mode == 1:
            # Keep the horizon within the upper part of the frame.
            ppm = min(120, max(24, cam.zoom * 3.25)) * k
            distance = 0.68 * w / ppm
            tilt = _chase_tilt(car, angle, distance, terrain)
            middle = Vector2(w * 0.5, h * 0.72)
        else:
            middle.y += (h - cam.size[1] * k) / 2
        cam.angle = self.angle = angle
        self.tilt = tilt
        self.ppm = ppm
        self.middle = middle
        ca, sa, ct, st = cos(angle), sin(angle), cos(tilt), sin(tilt)
        # Right, down and toward the eye respectively.
        axes = np.array([[ca, -sa, 0], [sa * ct, ca * ct, -st], [sa * st, ca * st, ct]])
        self.eye = tuple(axes[2])
        xy = np.zeros((4, 4))
        xy[:3, :3] = axes
        xy[:3, 3] = -(axes @ [car.x, car.y, car.z])
        xy[3, 3] = 1
        clip = np.eye(4)
        clip[0, 0], clip[1, 1] = ppm * 2 / w, ppm * 2 / h
        if distance:
            # Infinite far plane. Keep the 25 cm near clip while letting
            # the full resident circuit stay visible down long straights.
            clip[3, 2] = -1 / distance
            clip[2] = clip[3]
            clip[2, 3] -= 2 * 0.25 / distance
        else:
            clip[2, 2] = -1 / 650
        clip[0] += clip[3] * (2 * middle.x / w - 1)
        clip[1] += clip[3] * (2 * middle.y / h - 1)
        self.matrix = clip @ xy

    def __getstate__(self):
        # The graphics worker receives the matrices and poses. The height field
        # for projecting track hazards stays in the interface process.
        return {**vars(self), "_terrain": None}

    def screen(self, point, z=0):
        """Project a point at z metres above the local road surface."""
        base = self._heights.get(tuple(point))
        if base is None:
            base = self._terrain.sample(*point) if self._terrain is not None else self.altitude
        x, y, _, depth = self.matrix @ (*point, base + z, 1)
        if depth < 0.05:
            return Vector2(-10000, -10000)
        return Vector2((x / depth + 1) * self.size[0] / 2, (y / depth + 1) * self.size[1] / 2)
