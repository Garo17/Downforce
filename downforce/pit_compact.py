"""A six-person pit stop sampled directly from the shared service clock."""

import itertools
from dataclasses import replace
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin

import numpy as np

from . import crew_heads, crew_rig, crew_tools, crew_workwear, human_mesh, pit_jam
from .car_mesh import _Mesh
from .crew_motion import (
    Part,
    _at,
    _body,
    _point,
    _proportions,
    _shoe,
    _watch_parts,
    ease,
)
from .scene3d import WHEEL_NAMES, rotation, tyre_half_width
from .strategy import tyre_seconds
from .vehicle import Car

_LIFT = 0.055
_IDLE_SHOES = ((-0.187, -1.58, 0.16), (0.175, -1.74, -0.24))
_GUN_GRIPS = ((-0.028, -0.277, -0.084), (0.020, -0.140, -0.055))
_GUN_HOSE = (0, -0.285, -0.164)


def _mix(a, b, t):
    return a + t * (b - a)


def _pulse(t, start, peak, end):
    return ease(t, start, peak) * (1 - ease(t, peak, end))


def _local(frame, target):
    return frame[:3, :3].T @ (target - frame[:3, 3])


@lru_cache(maxsize=36)
def _uniform(role, colour, branded, variant):
    cream, rubber = 0xF9EDCA, 0x18212A
    portrait = crew_heads.profile(role, colour, colour, variant)
    portrait = replace(portrait, pit=True, cap=1, cap_colour=cream, peak=colour)
    shoes = human_mesh.Shoes(upper=rubber, heel=rubber, stripe=colour, laces=rubber)
    suit = human_mesh.Uniform(colour, cream, yoke=cream, trousers=0x293843, gloves=rubber,
                              shoes=shoes, long_sleeves=True, kneepad=role == "gun")
    return crew_workwear.parts(role, portrait, suit, branded)


def compact_body(name, role, kit, base, joints, variant=None):
    if kit[2] != "standard":
        yield from _body(name, role, kit, base, joints, variant)
        return
    meshes = _uniform(role, *kit[:2], variant)
    for bone, motion in joints.items():
        yield Part(f"{name}/{bone}", ("compact", role, *kit, variant, bone),
                   meshes[bone], base @ motion)


def compact_pose(role, hips, lean, yaw, pitch, feet, hands, *,
                 size, twist=0.0, pelvis=0.0, bank=0.0, tuck=0.0):
    """Put the weight between reachable limbs before solving the elbow and knee."""
    torso = rotation(twist, y=bank, x=-lean)[:3, :3]
    half_hip = size.hip * np.array((cos(pelvis), sin(pelvis), 0))
    arm = (crew_rig.UPPER_ARM + crew_rig.FOREARM) * size.arm
    leg = (crew_rig.THIGH + crew_rig.SHIN) * size.leg
    packed = np.array(hips) * (1, 1, size.leg)
    restraints = []
    for side, foot, hand in zip((-1, 1), feet, hands, strict=True):
        ankle = foot[:3, 3] * (1, 1, size.leg) + 0.086 * size.leg * foot[:3, 2]
        restraints.append((hand - torso @ size.shoulder(side), arm))
        restraints.append((ankle - side * half_hip, leg))
    # Adjust from the animated weight transfer. Ease the correction in ahead
    # of the reach limit and keep a small bend in every loaded joint.
    for _ in range(4):
        moved = 0.0
        for contact, reach in restraints:
            delta = contact - packed
            distance = hypot(*delta)
            if distance > 0.93 * reach:
                change = (distance - 0.93 * reach) * ease(distance, 0.93 * reach, 0.965 * reach)
                packed += delta * (change / distance)
                moved += change
        if moved < 0.0005:
            break
    return crew_rig.pose(
        role, packed / (1, 1, size.leg), lean, yaw, pitch, feet, hands,
        size=size, twist=twist, pelvis=pelvis, bank=bank, tuck=tuck,
    )


def _stride(t, feet, steps):
    """Move one boot at a time and provide the load on the right boot."""
    feet = list(feet)
    weight = 0.5
    for start, end, foot, *target in steps:
        if t <= start:
            break
        if t < end:
            u = ease(t, start, end)
            rise = sin(pi * u)
            load = ease(u, 0.0, 0.34) - ease(u, 0.68, 1.0)
            weight += (0.43 if foot == 0 else -0.43) * load
            feet[foot] = (
                *(_mix(a, b, u) for a, b in zip(feet[foot], target, strict=True)),
                0.14 * rise,
                0.064 * rise,
            )
            break
        feet[foot] = target
    return tuple(_shoe(*foot) for foot in feet), weight


def _stance_yaw(delta):
    return max(-0.93, min(0.93, atan2(-delta[0], max(0.14, delta[1]))))


@lru_cache(maxsize=1)
def _tools():
    gun, socket, hose, cradle = (_Mesh() for _ in range(4))
    crew_tools.wheel_gun(gun, socket=False)
    crew_tools.gun_socket(socket)
    hose.rod((0, 0, 0), (0, 0, 1), 0.012, 0x1C2227, n=7, caps=True)
    cradle.box((0, -0.217, 0.024), (0.22, 0.36, 0.048), 0x343B3A)
    for side in (-1, 1):
        cradle.rod((side * 0.08, -0.343, 0.038), (side * 0.08, -0.106, 0.038), 0.019,
                   0xA99A6E, n=6, caps=True)
        cradle.rod((side * .055, -.151, .04), (side * .046, -.14, .173), .016,
                   0x343B3A, n=7, caps=True)
    cradle.rod((-.060, -.143, .153), (.060, -.143, .153), .017, 0x343B3A, n=7)
    return tuple(tool.finish() for tool in (gun, socket, hose, cradle))


def hose_sections(name, points, *, rubber_radius=1.0):
    """Put cached tubing between world-space knots without stretching normals."""
    tube = _tools()[2]
    for a, b in itertools.pairwise(points):
        d = np.asarray(b) - a
        reach = hypot(d[0], d[1])
        model = _at(*a, yaw=atan2(d[1], d[0]))
        model = model @ rotation(y=atan2(reach, d[2]))
        model[:3, :3] *= (rubber_radius, rubber_radius, hypot(reach, d[2]))
        yield Part(name, ("compact air line",), tube, model)


def phase_for(visit):
    """Give queued cars a settling beat before the crew enters the lane."""
    if visit.phase in ("out", "merge"):
        return 1 + 0.55 * visit.progress
    if getattr(visit, "jam", None) and visit.jam.phase == "release":
        # Retrace the first approach, backing off before the car comes down.
        return 0.17 - 0.20 * ease(visit.jam.progress, 0.08, 0.96)
    if visit.tyre is None:
        return -0.19
    if visit.phase == "in":
        return -0.45 * (1 - visit.progress) - (0.19 if visit.wait else 0)
    if visit.phase == "queue":
        return -0.19
    if visit.wait and visit.service_age < 0.75:
        return -0.16 * (1 - ease(visit.service_age, 0.1, 0.75))
    span = tyre_seconds(0, visit.fuel is not None)
    delay = max(0.0, 0.75 - visit.repair_seconds) / span if visit.wait else 0.0
    return max(0.0, (visit.tyre - delay) / (1 - delay))


def lift_at(phase):
    return _LIFT * (ease(phase, 0.045, 0.111) - ease(phase, 0.898, 0.932))


def settle_at(phase):
    return -0.011 * _pulse(phase, 0.925, 0.944, 0.977) + 0.004 * _pulse(
        phase, 0.947, 0.97, 1.0
    )


@lru_cache(maxsize=4)
def _steps(direction):
    """The remover makes room for the old wheel, then crosses to the fresh set."""
    steps = [
        (-0.030, 0.047, -1, -0.18, -1.16, 0.21),
        (0.047, 0.115, 1, 0.19, -1.42, 0.28),
        (0.321, 0.392, 1, 0.69, -1.44, 0.31),
        (0.392, 0.45, -1, 0.34, -1.60, 0.20),
        (0.45, 0.50, -1, -0.32, -1.58, 0.24),
        (0.50, 0.556, 1, -0.13, -1.71, -0.16),
        (0.556, 0.607, -1, -0.73, -1.46, 0.31),
        (0.607, 0.672, 1, -0.07, -1.17, 0.24),
        (0.672, 0.736, -1, -0.20, -1.40, 0.20),
    ]
    # The worker's left and right are absolute in the station frame.
    # Mirror foot order and yaw to keep the knee spread on each side.
    result = [
        (a, b, 0 if foot * direction < 0 else 1, direction * x, y, -direction * yaw)
        for a, b, foot, x, y, yaw in steps
    ]
    trailing = int(direction > 0)
    result.extend((
        (0.888, 0.949, trailing, *_IDLE_SHOES[trailing]),
        (0.949, 0.993, 1 - trailing, *_IDLE_SHOES[1 - trailing]),
    ))
    return tuple(result)


class Corner:
    """Track a wrench, two wheels and the worker that handles both."""

    def __init__(self, index, phase, *, flat=False):
        self.index = index
        self.sign = 1 if index % 2 else -1
        self.front = index < 2
        self.direction = (1 if self.front else -1) * -self.sign
        d = self.direction
        self.radius = 0.306 if self.front else 0.344
        self.width = tyre_half_width(self.front, False)
        self.frame = _at(Car.FRONT if self.front else -Car.REAR,
                         self.sign * Car.HALF_TRACK, yaw=pi if self.sign > 0 else 0)
        self.flat = flat
        # Keep the whole crew on the same lift and release beats. The right
        # rear starts faster, while the left rear takes longer to find the pegs.
        stag = ease(phase, 0.025, 0.137) * (1 - ease(phase, 0.865, 0.958))
        self.phase = phase - stag * (-0.014, 0.010, 0.019, -0.007)[index]
        self.rack = _at(d * 0.29, -0.79, 0.221, yaw=-d * 0.18)
        self.old_bay = np.array((d * 0.70, -0.88, self.radius * (0.67 if flat else 1)))
        self.fresh_bay = np.array((-d * 0.68, -0.86, self.radius))

    def spare(self, old):
        bay = self.old_bay if old else self.fresh_bay
        # Spin corresponds to the last bit of travel along the apron.
        roll = 0.20 * self.direction if old else -0.68 * (1 if self.front else -1) / self.radius
        return self.frame @ _at(*bay, yaw=pi if self.sign > 0 else 0) @ rotation(y=roll)

    def _travel(self, hub, bay, axial, across, hover, lean, spin):
        """Axial motion first, then turn the free rim, preserving contact height."""
        center = _local(self.frame, hub[:3, 3])
        clear = center.copy()
        clear[1] -= 0.43
        center = _mix(_mix(center, clear, axial), bay, across)
        center[2] += hover
        model = rotation(x=self.sign * lean, y=spin)
        # The mounted steering and camber fade as the rim leaves the spindle.
        ax = hub[:3, :3]
        yaw, camber = atan2(-ax[0, 1], ax[1, 1]), atan2(ax[2, 1], hypot(*ax[:2, 1]))
        model = rotation(yaw * (1 - axial), x=camber * (1 - axial)) @ model
        model[:3, 3] = _point(self.frame, center)
        return model

    def wheels(self, old_hub, fresh_hub):
        """Return both complete wheel transforms even while neither is mounted."""
        p = self.phase
        if p <= 0.281:
            old = old_hub
        elif p >= 0.463:
            old = self.spare(True)
        else:
            pull = ease(p, 0.281, 0.361)
            carry = ease(p, 0.337, 0.463)
            clear = _pulse(p, 0.281, 0.372, 0.463)
            old = self._travel(
                old_hub, self.old_bay, pull, carry, 0.073 * clear,
                -0.14 * clear, 0.20 * self.direction * carry,
            )
        if p <= 0.553:
            fresh = self.spare(False)
        elif p >= 0.756:
            fresh = fresh_hub
        else:
            roll = 1 - ease(p, 0.553, 0.681)
            insert = 1 - ease(p, 0.674, 0.756)
            if self.index == 2:
                # Back off a fraction when the first push catches a drive peg.
                insert += 0.11 * _pulse(p, 0.704, 0.729, 0.756)
            raise_up = _pulse(p, 0.578, 0.693, 0.756)
            fresh = self._travel(
                fresh_hub, self.fresh_bay, insert, roll, 0.075 * raise_up,
                -0.09 * raise_up, -0.68 * (1 if self.front else -1) * roll / self.radius,
            )
        return old, fresh

    def _nut(self, hub):
        tip = hub[:3, 3] + self.sign * 0.96 * self.width * hub[:3, 1]
        axis = self.sign * self.frame[:3, :3].T @ -hub[:3, 1]
        return _local(self.frame, tip), _stance_yaw(axis), atan2(axis[2], hypot(*axis[:2]))

    def _gun(self, p, old_hub, fresh_hub, hips, size):
        idle = np.array((hips[0] * 0.7, hips[1] + 0.55, 1.04 * size.leg))
        if old_hub is None:
            return _at(*idle, pitch=-0.37), 0.0
        old = p < 0.48
        bolt, yaw, pitch = self._nut(old_hub if old else fresh_hub)
        park = self.rack[:3, 3]
        apply = ease(p, 0.035, 0.150) if old else ease(p, 0.752, 0.809)
        rest = ease(p, 0.203, 0.248) if old else ease(p, 0.859, 0.947)
        tip = _mix(_mix(idle if old else park, bolt, apply), park if old else idle, rest)
        # Retract squarely before changing angle to clear the rim.
        if old:
            tip[1] -= 0.085 * _pulse(p, 0.200, 0.222, 0.250)
        hammer = _pulse(p, 0.152, 0.174, 0.202) if old else _pulse(p, 0.813, 0.836, 0.859)
        # The rotating socket stays in contact while the casting reacts.
        twist = 0.065 * hammer * sin(p * 470)
        rack_yaw = -self.direction * 0.18
        yaw = _mix(_mix(0 if old else rack_yaw, yaw, apply), rack_yaw if old else 0, rest)
        pitch = _mix(_mix(-0.37 if old else 0.0, pitch, apply), 0.0 if old else -0.37, rest)
        model = _at(*tip, yaw=yaw, pitch=pitch) @ rotation(y=twist)
        spin = 3.8 * (ease(p, 0.151, 0.198) if old else 1 - ease(p, 0.811, 0.854))
        return model, spin

    def _rim_contacts(self, wheel, old):
        # The palms follow the tyre centre and shoulder tilt. A replacement
        # rolls a short way under them, so keep the grip near ten and two.
        extent = self.radius * (0.67 if old and self.flat else 1.0)
        offset = 0.73 * self.width * self.sign
        axle = wheel[:3, 1]
        projected_up = np.array([0., 0., 1.]) - axle[2] * axle
        up = projected_up / hypot(*projected_up)
        out = np.cross(axle, up)
        world = wheel[:3, 3] + offset * axle + extent * 0.75 * up
        return tuple(_local(self.frame, world - s * self.sign * extent * 0.67 * out) for s in (-1, 1))

    def worker(self, kit, old_hub, fresh_hub, wheels, attention=None, number=None, *,
               repair_age=None, repair_seconds=None, jam=None):
        p = self.phase
        jam = pit_jam.at_corner(jam, self.index)
        if jam:
            p = 0.15
        if repair_age is not None:
            working = 0.17 + 0.025 * sin(5.1 * repair_age + 1.17 * self.index)
            if repair_seconds is None:
                p = working
            else:
                bend = ease(repair_age, 0, 0.45) * ease(repair_seconds - repair_age, 0, 0.45)
                # Recover to the next job's approach pose before changing tasks.
                p = _mix(max(p, -0.03), working, bend)
        role = "gun" if self.front else "jack"
        size = _proportions(kit)
        shoes, weight = _stride(p, _IDLE_SHOES, _steps(self.direction))
        support = _mix(shoes[0][:3, 3], shoes[1][:3, 3], _mix(0.5, weight, 0.63))
        reach = ease(p, -0.028, 0.128) * (1 - ease(p, 0.865, 0.970))
        centre = _pulse(p, 0.04, 0.17, 0.32) + _pulse(p, 0.66, 0.82, 0.93)
        cross = _pulse(p, 0.438, 0.508, 0.592)
        carry = _pulse(p, 0.286, 0.375, 0.47) + _pulse(p, 0.554, 0.637, 0.75)
        crouch = reach * (0.34 + 0.12 * centre) - 0.13 * cross
        put_down = _pulse(p, .194, .239, .273)
        flat_pick = _pulse(p, .232, .281, .341) if self.flat else 0.0
        seating = _pulse(p, .692, .758, .803)
        height = 0.859 - crouch + 0.022 * carry - 0.045 * sin(2 * pi * abs(weight - 0.5))
        height -= 0.078 * put_down + 0.082 * flat_pick
        hips = support + (
            0.109 * self.direction * put_down,
            0.04 + 0.16 * reach + 0.047 * flat_pick + 0.065 * seating,
            height,
        )
        gun, spin = self._gun(p, old_hub, fresh_hub, hips, size)
        hands = tuple(_point(gun, point) for point in _GUN_GRIPS)
        bank = 0.0
        yaw = _stance_yaw(gun[:3, 3] - hips)
        free = 0.0
        if wheels is not None:
            old = p < 0.49
            grip = (ease(p, .251, .279) - ease(p, .463, .487)) if old else (
                ease(p, .526, .552) - ease(p, .756, .782)
            )
            free = ease(p, .248, .274) - ease(p, .758, .789)
            wheel = wheels[0 if old else 1]
            rim = self._rim_contacts(wheel, old)
            target = _mix(wheels[0][:3, 3], wheels[1][:3, 3], ease(p, .463, .526))
            part = _mix(_local(self.frame, target), gun[:3, 3], 1 - free)
            yaw = _stance_yaw(part - hips)
            # Open the hands on the crossing step and take the weight with a
            # small twist of the hips on the planted leg.
            loose = (
                (hips[0] - 0.24, hips[1] + 0.32, height + 0.21),
                (hips[0] + 0.22, hips[1] + 0.37, height + 0.16),
            )
            hands = tuple(_mix(_mix(a, np.array(a_free), free), b, grip)
                          for a, a_free, b in zip(hands, loose, rim, strict=True))
            bank = -0.13 * yaw * (carry + 0.51 * cross)
        lean = 0.15 + reach * (0.74 - 0.27 * carry - 0.30 * cross) + 0.051 * seating
        head_pitch = -0.16 - reach * (0.49 - 0.20 * cross)
        twist = 0.70 * yaw
        if jam:
            gun, hands, lean, yaw, head_pitch, twist = pit_jam.attempt(
                jam, gun, size, lean, yaw, head_pitch, twist, origin=Car.HALF_TRACK
            )
        joints = compact_pose(
            role, hips, lean, yaw, head_pitch, shoes, hands,
            twist=twist, pelvis=0.29 * yaw, bank=bank,
            tuck=0.45 * centre, size=size,
        )
        # Carry the palm orientation off the wrench into the transfer. Blend
        # finger and thumb axes independently, then rebuild an orthonormal frame.
        for bone, angle in (("left_hand", -0.28), ("right_hand", 0.68)):
            joint = joints[bone]
            wrench = (gun @ rotation(y=angle, x=0.20))[:3, :3]
            fwd = _mix(wrench[:, 1], joint[:3, 1], free)
            fwd /= hypot(*fwd)
            across = _mix(wrench[:, 0], joint[:3, 0], free)
            up = np.cross(across, fwd)
            up /= hypot(*up)
            joint[:3, :3] = np.column_stack((np.cross(fwd, up), fwd, up))
        name = WHEEL_NAMES[self.index] + " gun"
        parts = compact_body(name, role, kit, self.frame, joints,
                             "alternate" if self.index in (1, 2) else None)
        yield from _watch_parts(parts, attention, 1 - reach * 0.95, number)
        gun_mesh, socket, _, cradle = _tools()
        dock = self.rack.copy()
        dock[2, 3] = 0
        yield Part(name + "/Cradle", ("compact wrench rest",), cradle, self.frame @ dock)
        yield Part(name + "/Wrench", ("compact wrench",), gun_mesh, self.frame @ gun)
        if jam and pit_jam.swapped(jam):
            yield pit_jam.sleeve(name, self.frame @ gun)
        yield Part(name + "/Socket", ("compact socket",), socket, self.frame @ gun @ rotation(y=spin))
        tail = _point(gun, _GUN_HOSE)
        points = (
            (self.direction * 1.04, -1.63, .019),
            (self.direction * .79, -1.31, .018),
            (tail[0] + self.direction * .22, tail[1] - .16, .033),
            tail,
        )
        yield from hose_sections(name + "/Air line", tuple(_point(self.frame, node) for node in points))
