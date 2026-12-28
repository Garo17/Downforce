"""Pose wheel pickup crews and the reactions of struck track marshals."""

from functools import lru_cache
from math import cos, inf, nextafter, pi, sin, tau
from typing import TYPE_CHECKING

import numpy as np

from . import crew_rig
from .cleanup import _at, _face, _feet, _upload_workers, _workers
from .crew_motion import ease
from .damage3d import _wheel
from .drink_handover import _mix
from .rescue_mesh import STRIDE
from .scene3d import WHEEL_NAMES, loose_wheel_transform, rotation, tyre_half_width
from .wheel_1989_mesh import rim_for
from .wheel_loss import motion_age

if TYPE_CHECKING:
    from .npc_contact import NpcHit
    from .wheel_recovery import WheelPickup


@lru_cache(maxsize=1)
def _worker_bounds():
    return tuple(
        {
            name: (vertices[:, :3].min(axis=0), vertices[:, :3].max(axis=0))
            for name, vertices in worker.items()
        }
        for worker in _workers()
    )


def _fall(bones, hips, angle, amount, outfit):
    # Tip the entire articulated rig about the hips towards the knockback.
    tip = rotation(angle, x=-1.52 * amount) @ rotation(-angle)
    tip[:3, 3] = hips - tip[:3, :3] @ hips
    bones = {name: tip @ model for name, model in bones.items()}
    sole = float("inf")
    bounds = _worker_bounds()[outfit]
    for name, model in bones.items():
        lower, upper = bounds[name]
        up = model[2, :3]
        lowest = model[2, 3] + up @ np.where(up > 0, lower, upper)
        sole = min(sole, lowest)
    # Lower the body as it rolls over. The lowest limb or torso contacts the
    # floor, even when the impact arrives from behind or across the shoulder.
    drop = min(0.0, sole) + max(0.0, sole) * ease(amount, 0.08, 0.52)
    return bones, drop


def _wheel_at_stance(job, terrain):
    """Express the settled assembly in the frame of both feet at pickup."""
    x, y, z = job.path[-1]
    base = _at(x, y, z, _face((job.x - x, job.y - y)))
    age = motion_age(job.wheel, job.picked)
    model = loose_wheel_transform(job.wheel, age, job.vintage, terrain)
    model[:3, 3] -= base[:3, 3]
    model[:3] = base[:3, :3].T @ model[:3]
    return model


def _grips(wheel, front, vintage):
    """Wrap the gloves around the sidewall in the same frame as the wheel."""
    up = wheel[:3, 1] * (1 if wheel[2, 1] >= 0 else -1)
    across = np.cross((0, 1, 0), up)
    span = np.linalg.norm(across)
    across = across / span if span > 1e-8 else np.array((1, 0, 0))
    forward = np.cross(up, across)
    radius = (0.306 if front else 0.344) + 0.026
    width = tyre_half_width(front, vintage)
    angle = 0.4
    for side in (-1, 1):
        fingers = side * sin(angle) * across + cos(angle) * forward
        hand = np.eye(4)
        hand[:3, :3] = np.column_stack((np.cross(fingers, up), fingers, up))
        hand[:3, 3] = wheel[:3, 3] + (
            radius * (side * cos(angle) * across - sin(angle) * forward) + 0.46 * width * up
        )
        yield hand


class WheelPickupCrew:
    """A picker with a lookout at the protected end of the access route."""

    def __init__(self, gpu, terrain):
        self.gpu = gpu
        self.people = _upload_workers(gpu)
        self.terrain = terrain
        self.medical = None

    def _floor(self, base):
        # Preserve the access path's height on the wall or post platform.
        x, y, z = base[:3, 3]
        sample = self.terrain.road_sample
        rise = z - sample(x, y, z)
        return lambda px, py: sample(px, py, z) + rise, rise

    def _parts(self, parts, person, base, bones):
        parts.extend((self.people[person][name], base @ model) for name, model in bones.items())

    def _lookout(self, parts, job, now):
        from .npc_contact import lookout_xy

        x, y, z = job.path[0]
        nx, ny, _ = job.path[1]
        yaw = _face((nx - x, ny - y))
        x, y = lookout_xy(job, self.gpu.track.adelaide)
        base = _at(x, y, self.terrain.road_sample(x, y, z), yaw)
        floor, _ = self._floor(base)
        age = now - job.started
        radio = ease(age, 0.25, 0.67) * (1 - ease(age, 1.30, 1.80))
        scan = sin(1.9 * age)
        radio_hand = (0.25 - 0.28 * radio, 0.09 + 0.12 * radio, 0.83 + 0.46 * radio)
        bones = crew_rig.pose(
            "gun",
            (0, 0, 0.88 + 0.007 * sin(3.2 * age)),
            0.05,
            1.03 * scan,
            0.02,
            _feet(floor, base, 0, 0),
            ((-0.24, 0.095, 0.83), radio_hand),
            twist=0.17 * scan,
        )
        self._parts(parts, 1, base, bones)

    def _picker(self, parts, job, now):
        actor = job.pose(now)
        returning = now >= job.retreat
        heading = actor.heading
        if job.recall is not None and returning:
            heading -= pi * (1 - ease(now, job.recall, job.recall + 0.32))
        base = _at(actor.x, actor.y, actor.z, heading - pi / 2)
        floor, rise = self._floor(base)
        distance = job.distance
        if job.recall is not None:
            distance = job.pose(job.recall).distance
        walking = 0.0
        if actor.walking:
            step = actor.distance - distance if returning else actor.distance
            walking = ease(step, 0, 0.46) * ease(distance - step, 0, 0.46)
        phase = actor.distance / (0.86 * STRIDE)
        swing = sin(tau * phase)
        climb = ease(rise, 0.30, 0.93) * walking
        bob = 0.046 * swing**2 * walking

        reach_time = min(now, job.recall) if job.recall is not None else now
        grip = ease(reach_time, job.arrival, job.picked)
        if job.recall is not None:
            grip *= 1 - ease(now, job.recall, job.recall + 0.25)
        carrying = job.carrying(now)
        lift = ease(now, job.picked, job.retreat) if carrying else 0.0
        crouch = grip * (1 - lift)
        reach = 0.09 + 0.18 * climb
        height = 0.83 + 0.12 * walking + 0.29 * climb
        hands = [
            np.array((0.245 * side, reach + side * 0.23 * swing * walking, height))
            for side in (-1, 1)
        ]
        wheel = None
        grips = ()
        if grip:
            wheel = _wheel_at_stance(job, self.terrain)
            wheel[:3, :3] = rotation(x=0.36 * lift)[:3, :3] @ wheel[:3, :3]
            rest = wheel[:3, 3].copy()
            carry = np.array((0, 0.58, 0.96 + bob))
            wheel[:3, 3] += (carry - rest) * lift
            grips = tuple(_grips(wheel, job.wheel.corner[0] == "F", job.vintage))
            hands = [
                hand + grip * (glove[:3, 3] - hand)
                for hand, glove in zip(hands, grips, strict=True)
            ]

        feet = tuple(_feet(floor, base, phase, walking))
        if carrying and not returning:
            pivot = (now - job.picked) / (job.retreat - job.picked)
            for foot, delay in zip(feet, (0.0, 0.45), strict=True):
                step = min(1.0, max(0.0, (pivot - delay) / 0.55))
                foot[2, 3] += 0.12 * sin(pi * step) ** 2
        bones = crew_rig.pose(
            "carrier",
            (0, -0.054 * crouch, 0.89 + bob - 0.36 * crouch - 0.15 * climb),
            0.09 + 0.87 * crouch + 0.26 * climb,
            0.12 * swing * walking * (1 - grip),
            -0.72 * crouch - 0.13 * grip,
            feet,
            hands,
            twist=0.105 * swing * walking * (1 - grip),
        )
        for name, wrist in zip(("left_hand", "right_hand"), grips):
            bones[name] = _mix(bones[name], wrist, ease(grip, 0.42, 1))
        self._parts(parts, 0, base, bones)
        return (base @ wheel) if carrying else None

    def frame(self, jobs: tuple["WheelPickup", ...], now: float, hits: tuple["NpcHit", ...] = ()):
        from .npc_contact import pickup_key

        struck = {hit.key for hit in hits if hit.elapsed <= now < hit.end}
        people, wheels = [], []
        for job in jobs:
            if job.started <= now < job.end:
                if pickup_key(job, lookout=True) not in struck:
                    self._lookout(people, job, now)
                if pickup_key(job) in struck:
                    continue
                wheel = self._picker(people, job, now)
                if wheel is not None:
                    corner = WHEEL_NAMES.index(job.wheel.corner)
                    rim = rim_for(job.number) if job.vintage else None
                    mesh = _wheel(self.gpu, job.number, rim, corner < 2, job.wheel.wet)
                    wheels.append((mesh, wheel, job.number, job.vintage, corner))
        return people, wheels

    def _reaction_pose(self, hit: "NpcHit", now: float):
        actor = hit.pose(now)
        age = now - hit.elapsed
        yaw = actor.heading - pi / 2
        base = _at(actor.x, actor.y, actor.z, yaw)
        floor, rise = self._floor(base)
        walking = 0.0
        if actor.walking:
            walking = ease(min(actor.distance, hit.distance - actor.distance), 0.0, 0.45)
        phase = actor.distance / (0.86 * STRIDE)
        swing = sin(tau * phase)
        climb = ease(rise, 0.3, 0.93) * walking
        fallen = actor.fallen
        angle = _face(hit.knock) - yaw if any(hit.knock) else pi
        sideways = sin(angle)
        shock = ease(age, 0.0, 0.10) * (1 - ease(age, 0.28, 0.59))
        brace = ease(age, 0.80, 0.92) * ease(fallen, 0.06, 0.50) * (1 - ease(fallen, 0.72, 0.99))
        crouch = 0.19 * fallen + 0.15 * shock + 0.26 * brace
        bob = 0.046 * swing**2 * walking
        hips = np.array((0.03 * sideways * shock, 0.0, 0.88 + bob - crouch - 0.13 * climb))
        hands = [
            (
                side * (0.25 + 0.19 * shock + 0.17 * fallen) + 0.22 * sideways * brace,
                0.09 + side * 0.21 * swing * walking + 0.25 * fallen + 0.23 * cos(angle) * brace,
                0.86 + (0.33 - side * 0.13 * sideways) * shock + 0.18 * fallen
                - (0.38 - side * 0.10 * sideways) * brace,
            )
            for side in (-1, 1)
        ]
        bones = crew_rig.pose(
            "carrier" if hit.outfit == 0 else "gun",
            hips,
            0.08 + 0.21 * climb + 0.13 * fallen + 0.24 * brace,
            0.13 * swing * walking,
            -0.23 * shock - 0.34 * fallen,
            _feet(floor, base, phase, walking),
            hands,
            twist=0.09 * swing * walking - 0.24 * sideways * shock,
        )
        if fallen:
            bones, drop = _fall(bones, hips, angle, fallen, hit.outfit)
            base[2, 3] += 0.055 * shock * sin(pi * fallen) - drop
        return {name: base @ model for name, model in bones.items()}

    def reaction_parts(self, hits: tuple["NpcHit", ...], now: float):
        from .marshal_medical import MarshalAid

        parts = []
        for hit in hits:
            if not hit.elapsed <= now < hit.end:
                continue
            aid = MarshalAid(hit) if hit.treatment else None
            if aid is not None and aid.active(now):
                from .marshal_aid_art import MarshalAidArt

                if self.medical is None:
                    self.medical = MarshalAidArt(self.gpu, self.terrain, self.people)
                pose = aid.pose(now)
                returning = now >= aid.withdraw
                if returning:
                    start, end = aid.withdraw, aid.end
                else:
                    start, end = aid.started, min(aid.arrival, aid.withdraw)
                walk = (
                    ease(now, start, start + 0.32) * ease(end - now, 0, 0.32)
                    if pose.walking
                    else 0.0
                )
                patient = self._reaction_pose(
                    hit, nextafter(aid.lift, -inf) if pose.carrying else now
                )
                parts.extend(
                    self.medical.frame(
                        pose, aid.route[0], patient, hit.outfit, walk, returning
                    )
                )
                if pose.carrying:
                    continue
            else:
                patient = self._reaction_pose(hit, now)
            parts.extend(
                (self.people[hit.outfit][name], model) for name, model in patient.items()
            )
        return parts
