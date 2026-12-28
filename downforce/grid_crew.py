"""Working parties on the Adelaide start grid, before the field goes live."""

from functools import cache
from math import hypot

import numpy as np

from . import crew_rig, grid_blankets, grid_engineers, grid_marshal
from .adelaide_grid import ENTRIES
from .car_mesh import _Mesh
from .constructors_1989 import NAVY, team_for
from .crew_motion import ease
from .grid_walk import (
    BOARD,
    CHECK,
    CLEAR,
    CRANK,
    DELAY,
    PARADE_END,
    RECRANK,
    STALL_NUMBER,
    WIDE,
)
from .human_mesh import CANVAS, INK, IVORY
from .ignition_audio import ENGAGE
from .livery_1989 import _LABELS, lettering
from .scene3d import rotation
from .trackside_idle import idle

_CORNERS = ((True, -1), (True, 1), (False, -1), (False, 1))
_FACES = (None, "alternate", "fresh", None)
_SLOTS = {number: i for i, number in enumerate(ENTRIES)}
_MARSHAL = (0xEC551C, IVORY, "GRID")


def _colours(number):
    team = team_for(number)
    return team.base, team.trim, _LABELS[team.code][0]


def _closeup(role, variant, base, trim, name):
    """Use the crew's usual kit with the same sponsor as the nose of their car."""
    parts = crew_rig.rig(role, base, False, variant, accent=trim).copy()
    marks = _Mesh()
    for side in (-1, 1):
        width = 0.258 if side < 0 else 0.114
        centre = 0.0 if side < 0 else 0.076
        lettering(
            marks,
            name,
            NAVY,
            lambda u, v, x=centre, s=side, w=width: (
                x + s * w * u,
                s * 0.145,
                0.403 + 0.063 * v,
            ),
            (0, side, 0),
        )
    parts["torso"] = np.vstack((parts["torso"], marks.finish()))
    return parts


def _distant(base, trim):
    """On the far rows keep the articulated silhouette, headset and shirt bands."""
    torso, head, shoe, hand = _Mesh(), _Mesh(), _Mesh(), _Mesh()
    skin = 0xCD895D
    torso.ball((0, 0, 0.26), (0.246, 0.173, 0.36), base, n=7, m=5)
    torso.box((0, 0, 0.395), (0.393, 0.292, 0.084), trim)
    torso.ball((0, 0, 0), (0.206, 0.15, 0.159), CANVAS, n=6, m=4)
    head.ball((0, 0.02, 0.081), (0.111, 0.12, 0.166), skin, n=7, m=5)
    head.ball((0, 0, 0.179), (0.123, 0.148, 0.08), IVORY, n=7, m=4)
    head.box((0, 0.125, 0.146), (0.189, 0.128, 0.024), base)
    for side in (-1, 1):
        head.box((side * 0.117, 0, 0.092), (0.06, 0.10, 0.124), INK)
    shoe.box((0, 0.064, 0.051), (0.129, 0.274, 0.1), IVORY)
    hand.box((0, 0, 0), (0.095, 0.145, 0.108), INK)
    limbs = {"shoe": shoe.finish(), "hand": hand.finish()}
    for key, length, radius, colour in (
        ("shin", crew_rig.SHIN, 0.073, CANVAS),
        ("thigh", crew_rig.THIGH, 0.093, CANVAS),
        ("upper_arm", crew_rig.UPPER_ARM, 0.085, base),
        ("forearm", crew_rig.FOREARM, 0.056, skin),
    ):
        limb = _Mesh()
        limb.rod((0, -0.026, 0), (0, length + 0.02, 0), radius, colour, caps=True)
        limbs[key] = limb.finish()
    parts = {"torso": torso.finish(), "head": head.finish()}
    for side in ("left_", "right_"):
        parts.update({side + key: vertices for key, vertices in limbs.items()})
    return parts


def _waiting(job, key, t, weight):
    """Move only the gaze between cues, preserving shared poses and tool grips."""
    if not weight:
        return job
    bones, gear = job
    glance = idle(key, t)
    lift = glance.strength * (glance.gesture in (1, 3, 5))
    turn = rotation(weight * glance.yaw, x=weight * (0.32 * lift + 0.5 * glance.pitch))
    return {**bones, "head": bones["head"] @ turn}, gear


def _jobs(number, t, delayed, sample):
    """Each job uses a fixed slot offset. No frame counters or random draws."""
    slot = _SLOTS[number]
    # Two staggered columns at +/-2 m on a 12 m straight. The chief goes
    # left, the starter right. Allow for their offsets from the car centre.
    lane = 2 if slot % 2 else -2
    if delayed:
        if number == STALL_NUMBER and t < DELAY:
            yield (
                "chief",
                None,
                True,
                sample(grid_marshal.sample, min(t, 6 + 8 * 0.36), True, number),
            )
            age = t - RECRANK
            yield (
                "gun",
                None,
                False,
                sample(
                    grid_engineers.starter,
                    age if age < 0 else age + 5 - ENGAGE,
                    5.92 - lane,
                ),
            )
        return
    if t >= CLEAR:
        return
    if slot % 8 == 0:
        yield (
            "chief",
            None,
            True,
            sample(grid_marshal.sample, min(t - BOARD, 9 + 15 * 0.36), False, number),
        )
    # Leave #07's flanks open for the presenters until the camera cuts
    # away. The blankets and rear starter are in place from the first frame.
    presenting = number == 7 and t < PARADE_END
    shift = (number - 7) % 6
    work = max(0.083 * t, t - CHECK)
    if not presenting and t < WIDE:
        phase = work + 0.087 * shift
        yield (
            "chief",
            None,
            False,
            _waiting(
                sample(grid_engineers.engineer, phase, 5.1 + lane),
                f"grid/{number}/engineer",
                t,
                0.52 * (1 - ease(phase, 0.81, 1.25)),
            ),
        )
    crank = max(0.055 * t, t - CRANK + 5 - ENGAGE - 0.085 * shift)
    yield (
        "gun",
        "alternate" if number % 2 else None,
        False,
        _waiting(
            sample(grid_engineers.starter, crank, 5.92 - lane),
            f"grid/{number}/starter",
            t,
            1 - ease(crank, 1.8, 2.4),
        ),
    )
    if t >= WIDE:
        return
    for index, (front, side) in enumerate(_CORNERS):
        phase = work - 0.096 * ((index + shift) % 4)
        # Finish the last step at the verge, with both shoes planted.
        end = 5.68 + 0.375 * (8 if side * lane > 0 else 16)
        yield (
            None if presenting else "carrier",
            _FACES[index],
            False,
            _waiting(
                sample(grid_blankets.sample, front, side, min(phase, end)),
                f"grid/{number}/blanket/{index}",
                t,
                1 - ease(phase, 1.7, 2.32) + ease(phase, end, end + 0.55),
            ),
        )


class GridCrews:
    """Hold only reusable GPU meshes between frames, never the last worker pose."""

    def __init__(self, gpu):
        self.gpu = gpu
        self.people = {}
        self.props = {}

    def _kit(self, role, variant, colours, detailed):
        key = (role, variant, colours) if detailed else colours[:2]
        if key not in self.people:
            parts = (
                _closeup(role, variant, *colours)
                if detailed
                else _distant(*colours[:2])
            )
            # Several bones share one model, including both shoes.
            meshes = {}
            for vertices in parts.values():
                if id(vertices) not in meshes:
                    meshes[id(vertices)] = self.gpu._mesh(vertices)
            self.people[key] = {bone: meshes[id(v)] for bone, v in parts.items()}
        return self.people[key]

    def parts(self, view, poses):
        t = view.grid_time
        if not view.delayed and t >= CLEAR:
            return
        m = view.matrix
        planes = np.vstack((m[3] - m[:3], m[3] + m[:3]))
        radius = 9.6 if view.delayed or t > CRANK else 5.5
        limits = -radius * np.linalg.norm(planes[:, :3], axis=1)

        # Reuse a pose at identical cues on different rows. Drop it at the end
        # of this frame so even a long pause or repeated restart stays bounded.
        @cache
        def sample(method, *args):
            return method(*args)

        for car in poses:
            if view.delayed and car.number != STALL_NUMBER:
                continue
            distance = hypot(car.x - view.origin[0], car.y - view.origin[1])
            if (
                distance > 10
                and (planes @ (car.x, car.y, car.z + 0.85, 1) < limits).any()
            ):
                continue
            frame = rotation(car.heading, -car.pitch, car.roll)
            frame[:3, 3] = car.x, car.y, car.z
            for role, variant, marshal, (bones, gear) in _jobs(
                car.number, t, view.delayed, sample
            ):
                if role:
                    colours = _MARSHAL if marshal else _colours(car.number)
                    kit = self._kit(role, variant, colours, distance < 13)
                    for bone, matrix in bones.items():
                        yield kit[bone], frame @ matrix
                for key, vertices, matrix in gear:
                    if key not in self.props:
                        self.props[key] = self.gpu._mesh(vertices)
                    yield self.props[key], frame @ matrix
