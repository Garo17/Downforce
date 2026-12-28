"""Articulated medics and stretcher for an injured track marshal."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, pi, sin, tau

import numpy as np

from . import crew_rig
from .cleanup import _at, _workers
from .crew_motion import ease
from .medical_crew import (
    _DECK,
    _GRIP,
    _face,
    _kit,
    _parts,
    _point,
    _pose,
    _stretcher,
    _turn,
)
from .rescue_mesh import STRIDE
from .scene3d import rotation


@lru_cache(maxsize=2)
def _on_stretcher(outfit):
    """Use the marshal's own rig, lying with shoulders on the head cushion."""
    bones = crew_rig.pose(
        "carrier" if outfit == 0 else "gun",
        (0, 0, 0.935),
        0.03,
        0,
        -0.10,
        (_at(-0.11, 0, 0), _at(0.11, 0.02, 0.008)),
        ((-0.148, 0.175, 1.025), (0.136, 0.184, 1.045)),
    )
    recline = rotation(-pi / 2, x=pi / 2)
    recline[0, 3] = 0.93
    bones = {name: recline @ model for name, model in bones.items()}
    mesh = _workers()[outfit]
    lowest = min(
        (mesh[name][:, :3] @ model[2, :3]).min() + model[2, 3]
        for name, model in bones.items()
    )
    for model in bones.values():
        model[2, 3] += 0.073 - lowest
    return bones


def _handoff(start, end, weight):
    """Turn each bone over the short arc while raising it onto the mattress."""
    frame = start + weight * (end - start)
    frame[2, 3] += 0.16 * sin(pi * weight)
    turn = end[:3, :3] @ start[:3, :3].T
    skew = turn - turn.T
    axis = np.array((skew[2, 1], skew[0, 2], skew[1, 0]))
    sine = 0.5 * np.linalg.norm(axis)
    cosine = 0.5 * (np.trace(turn) - 1)
    if sine > 1e-6:
        skew /= 2 * sine
    elif cosine < 0:
        x, y, z = np.linalg.eigh(turn + turn.T)[1][:, -1]
        skew = np.array(((0, -z, y), (z, 0, -x), (-y, x, 0)))
    else:
        return frame
    angle = weight * atan2(sine, cosine)
    frame[:3, :3] = (
        np.eye(3) + sin(angle) * skew + (1 - cos(angle)) * (skew @ skew)
    ) @ start[:3, :3]
    return frame


class MarshalAidArt:
    """Both medics handle the litter, then tend to the casualty at ground level."""

    def __init__(self, gpu, terrain, people):
        self.terrain = terrain
        self.people = people
        self.kit = {
            key: gpu._mesh(vertices)
            for key, vertices in _kit().items()
            if not isinstance(key, tuple) or key[1] < 2
        }
        self.stretcher = gpu._mesh(_stretcher())

    def _floor(self, route):
        sample = self.terrain.road_sample
        segments = tuple(pairwise(route))

        def height(x, y):
            nearest = float("inf")
            for (ax, ay, az), (bx, by, bz) in segments:
                dx, dy = bx - ax, by - ay
                dot = (x - ax) * dx + (y - ay) * dy
                t = min(1, max(0, dot / max(1e-8, dx * dx + dy * dy)))
                px, py = ax + t * dx, ay + t * dy
                gap = (px - x) ** 2 + (py - y) ** 2
                if gap < nearest:
                    nearest = gap
                    rx, ry, rz = px, py, az + t * (bz - az)
            # Each bearer climbs the crest in turn. Preserve the bridge
            # deck's level when sampling a foot next to its edge.
            crown = sample(x, y, rz) - sample(rx, ry, rz)
            return rz + min(0.32, max(-0.32, crown))

        return height

    def _bed(self, pose, floor, low, walk, flip):
        heading = pose.heading + pi * flip
        flat = _at(pose.x, pose.y, pose.z, heading)
        x, y, _ = _point(flat, 0, 0.78 * low)
        along = flat[:2, 0] * 1.37
        across = flat[:2, 1] * 0.26
        centre = np.array((x, y))
        front, rear = floor(*(centre + along)), floor(*(centre - along))
        pitch = atan2(rear - front, 2.74)
        bank = atan2(floor(*(centre + across)) - floor(*(centre - across)), 0.52)
        bed = rotation(heading, y=pitch, x=bank)
        bob = 0.019 * sin(tau * pose.distance / (0.84 * STRIDE)) ** 2 * walk
        rest = floor(x, y)
        carried = max(rest + 0.195, 0.5 * (front + rear) + _DECK)
        bed[:3, 3] = x, y, carried + (rest + 0.195 - carried) * low + bob
        return bed

    def _medic(self, index, bed, contact, floor, gait, walk, care, low):
        end = 2 * index - 1
        rail = _point(bed, end * _GRIP, 0)
        home = _point(bed, end * 1.37, 0)
        bedside = contact - bed[:3, 1] * 0.65
        point = home + care * (bedside - home)
        point[2] = floor(*point[:2])
        look = rail + care * (contact - rail)
        yaw = _turn(_face(rail - home), _face(contact - bedside), care)
        base = _at(*point, yaw)
        palms = tuple(
            _point(bed, end * _GRIP, 0.205 * end * side) * (1 - care)
            + (contact + base[:3, 0] * 0.112 * side) * care
            for side in (-1, 1)
        )
        crouch = low * (0.85 + 0.15 * care)
        joints = _pose(
            base,
            look,
            gait + 0.82 * care,
            max(walk, 0.42 * sin(pi * care)),
            palms,
            1,
            0.42 * crouch,
            0.13 + 0.88 * crouch,
            -0.082 * crouch,
            floor=floor,
        )
        for key, model in _parts(index, joints):
            yield self.kit[key], base @ model
        if index == 1:
            holder = _point(joints["torso"], 0.149, 0.143, 0.104)
            yield self.kit["radio"], base @ _at(*holder)

    def frame(self, pose, route, ground, outfit, walk, returning):
        floor = self._floor(route)
        assess = 1.0 if pose.carrying else pose.assess
        low = ease(assess, 0, 0.66) * (1 - ease(pose.lift, 0.52, 1))
        care = ease(assess, 0.37, 1) * (1 - ease(pose.lift, 0.13, 0.57))
        previous, target = route[-2:]
        outbound = (target[0] - previous[0], target[1] - previous[1])
        # Bring the head cushion up to the casualty's head so the pair can
        # roll them onto the mattress without turning them end for end.
        flip = ground["torso"][:2, 2] @ outbound > 0
        bed = self._bed(pose, floor, low, walk, flip)
        yield self.stretcher, bed
        patient = ground
        if pose.carrying:
            loaded = ease(pose.lift, 0, 0.62)
            patient = {
                name: bed @ model for name, model in _on_stretcher(outfit).items()
            }
            if loaded < 1:
                patient = {
                    name: _handoff(ground[name], model, loaded)
                    for name, model in patient.items()
                }
        chest = _point(patient["torso"], 0, 0, 0.39)
        shins = 0.5 * (patient["left_shin"][:3, 3] + patient["right_shin"][:3, 3])
        for index, contact in enumerate((chest, shins)):
            contact = contact + (0, 0, 0.08)
            forward = 1 if returning == (bool(index) != flip) else -1
            yield from self._medic(
                index, bed, contact, floor, forward * pose.distance, walk, care, low
            )
        if pose.carrying:
            for name, model in patient.items():
                yield self.people[outfit][name], model
