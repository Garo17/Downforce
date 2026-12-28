"""Life behind the tool wall and in the adjoining DF-89 pit boxes."""

from functools import lru_cache
from math import cos, pi, sin

import numpy as np

from .car_mesh import _Mesh
from .crew_motion import Part, ease
from .garage_activity import service_parts
from .human_heads import Head
from .human_mesh import (
    INK,
    IVORY,
    METAL,
    Side,
    Stance,
    Uniform,
    forearm,
    hand,
    move,
    person,
)
from .livery_1989 import lettering
from .pit_apron import garage
from .scene3d import rotation
from .staff_attention import Cue
from .trackside_idle import idle, personal_time, pivot

_GOLD = 0xF4AC26
_PAPER = 0xFFFBEA
_RED = 0xC63323


def _camera(m):
    """Motor-drive SLR with a white barrel, two focus rings and a deep hood."""
    m.box((0, 0.247, 1.634), (0.195, 0.103, 0.134), INK)
    m.box((0.074, 0.26, 1.612), (0.064, 0.12, 0.16), 0x252B31)
    m.box((0, 0.242, 1.717), (0.088, 0.068, 0.042), INK)
    m.box((-0.064, 0.251, 1.707), (0.035, 0.043, 0.015), METAL)
    for y, end, radius, col in (
        (0.29, 0.355, 0.057, INK),
        (0.355, 0.534, 0.065, IVORY),
        (0.415, 0.479, 0.067, INK),
        (0.533, 0.577, 0.07, INK),
        (0.576, 0.637, 0.081, IVORY),
        (0.625, 0.637, 0.083, _RED),
        (0.637, 0.75, 0.086, INK),
        (0.75, 0.752, 0.073, 0x24445B),
    ):
        m.rod((0, y, 1.633), (0, end, 1.633), radius, col, n=12, caps=True)
    m.box((-0.165, 0.136, 1.16), (0.102, 0.066, 0.15), INK)
    lettering(m, "PRESS", INK, lambda u, v: (u * 0.208, 0.187, 1.300 + v * 0.046), (0, 1, 0))


def _clipboard(m):
    board = _Mesh()
    board.box((0, 0, 0), (0.268, 0.372, 0.016), 0x8F5834)
    board.box((0, 0, 0.010), (0.244, 0.339, 0.006), _PAPER)
    board.box((0, 0.157, 0.021), (0.13, 0.048, 0.014), METAL)
    for i in range(7):
        board.box((0, 0.102 - 0.034 * i, 0.014), (0.211, 0.004, 0.002), 0x738393)
    board.box((-0.063, 0, 0.015), (0.004, 0.274, 0.002), _RED)
    m.vertices.extend(move(board.finish(), (-0.043, 0.373, 1.185), rotation(x=0.64)[:3, :3]))


def _instrument(m, job, palm):
    x, y, z = palm
    if job == "Engineer":
        m.rod(
            (x - 0.064, y + 0.049, z - 0.072),
            (x + 0.074, y - 0.083, z + 0.105),
            0.008,
            _GOLD,
            caps=True,
        )
    elif job == "Timing":
        # A mechanical stopwatch with a crown, index and wrist loop.
        m.rod((x, y, z + 0.07), (x, y - 0.035, z + 0.09), 0.055, INK, n=16, caps=True)
        m.rod(
            (x, y - 0.035, z + 0.09),
            (x, y - 0.04, z + 0.093),
            0.046,
            _PAPER,
            n=16,
            caps=True,
        )
        m.rod((x, y - 0.041, z + 0.093), (x + 0.022, y - 0.022, z + 0.121), 0.004, _RED)
        m.box((x, y + 0.012, z + 0.142), (0.024, 0.027, 0.023), METAL)
        for side in (-1, 1):
            m.rod(
                (x + side * 0.046, y - 0.065, z - 0.039),
                (x, y - 0.05, z - 0.215),
                0.004,
                INK,
            )
    else:
        # Air gauge and a brass probe over the wheel on the floor.
        m.rod((x, y, z), (x - 0.085, y + 0.145, z - 0.02), 0.018, METAL, caps=True)
        m.rod(
            (x - 0.085, y + 0.145, z - 0.02),
            (x - 0.085, y + 0.145, z - 0.082),
            0.013,
            _GOLD,
            caps=True,
        )
        m.rod((x, y, z + 0.035), (x, y - 0.035, z + 0.071), 0.054, INK, n=12, caps=True)
        m.rod(
            (x, y - 0.035, z + 0.071),
            (x, y - 0.041, z + 0.077),
            0.047,
            _PAPER,
            n=12,
            caps=True,
        )


@lru_cache(maxsize=4)
def _actor(job):
    """Keep camera and viewfinder together. Other crews have a free right elbow."""
    # Reserve magenta in the template for panels and cap peaks in team paint.
    colour = 0xFF00FF
    knees = job == "Mechanic"
    press = job == "Press"
    hip = 0.54 if knees else 0.90
    if press:
        head = Head(0xD89465, 0x403127, cap=-1, cap_colour=0x7C8E83, moustache=True)
        shirt = Uniform(0xC48325, 0x65482B, gloves=head.skin, trousers=0x424450)
        hands = ((-0.049, 0.472, 1.555), (0.093, 0.225, 1.625))
        elbows = ((-0.231, 0.279, 1.299), (0.283, 0.128, 1.305))
        lean = 0.086
    elif knees:
        head = Head(0xBB7850, 0x382622, cap=-1, headset=True, peak=colour)
        shirt = Uniform(colour, _GOLD)
        hands = ((-0.244, 0.651, 0.65), (0.085, 0.589, 0.731))
        elbows = ((-0.308, 0.394, 0.697), (0.271, 0.375, 0.758))
        lean = 0.62
    else:
        watch = job == "Timing"
        head = Head(
            0xDF996A if watch else 0xF0B480,
            0x533835,
            cap=int(watch),
            headset=True,
            microphone=True,
            peak=colour,
            moustache=not watch,
            sunglasses=watch,
        )
        shirt = Uniform(
            IVORY if watch else colour,
            _GOLD,
            yoke=colour if watch else IVORY,
            gloves=head.skin,
        )
        hands = (
            ((-0.141, 0.241, 1.157), (0.074, 0.367, 1.224))
            if watch
            else ((-0.183, 0.345, 1.166), (0.057, 0.306, 1.259))
        )
        elbows = ((-0.288, 0.046, 1.078), (0.304, 0.097, 1.104))
        lean = 0.046
    sides = []
    for k, sign in enumerate((-1, 1)):
        knee = (sign * 0.208, 0.339, 0.34) if knees else (sign * 0.162, 0.113 + 0.054 * sign, 0.469)
        ankle = (sign * 0.224, 0.153) if knees else (sign * 0.182, sign * 0.105)
        sides.append(
            Side(
                knee,
                (ankle, -sign * 0.24, 0),
                elbows[k],
                hands[k] if press or not k else None,
            )
        )
    pose = Stance(hip, lean, 0, 0, *sides)
    prop = {"Press": _camera, "Engineer": _clipboard}.get(job)
    legs, body, face = person(pose, head, shirt, equipment=prop, split_hips=True)
    if press:
        joined = np.concatenate((body, face))
        joined.setflags(write=False)
        return legs, joined, None, None, None
    arm = _Mesh()
    forearm(arm, elbows[1], hands[1], head.skin, shirt)
    hand(arm, hands[1], 1, shirt)
    _instrument(arm, job, hands[1])
    return legs, body, face, arm.finish(), elbows[1]


@lru_cache(maxsize=32)
def _kit(job, colour):
    """Repaint the uniform and cap without rebuilding each person's geometry."""
    legs, body, face, arm, elbow = _actor(job)
    if face is None:
        return legs, body, face, arm, elbow
    rgb = tuple(((colour >> i) & 255) / 255 for i in (16, 8, 0))

    def paint(vertices):
        selected = (vertices[:, 6:9] == (1, 0, 1)).all(axis=1)
        if not selected.any():
            return vertices
        result = vertices.copy()
        result[selected, 6:9] = rgb
        result.setflags(write=False)
        return result

    return legs, paint(body), paint(face), arm, elbow


def _positions(livery, delivery=False):
    yield "Timing", livery, -2.75, -5.05, -0.18
    yield "Engineer", livery, 1.04, -5.02, 0.19
    yield "Press", 0, 5.66 if delivery else 4.86, -5.29, 0.69
    yield "Press", 0, -7.92, 8.42, -2.45
    yield "Press", 0, 15.06, 8.40, 2.74
    for i in (-4, -3, -2, -1, 1, 2, 3, 4, -5, -6, -7, 5, 6, 7):
        colour = garage(i, livery)[1]
        direction = 1 if i % 2 else -1
        yield "Mechanic", colour, 12 * i + 0.60 * direction, -1.91, -direction * pi / 2
        yield "Timing" if i % 2 else "Engineer", colour, 12 * i - 3.46, -2.29, 0.52


@lru_cache(maxsize=6)
def _cast(livery, delivery=False):
    # Batch the fixed legs. Each moving part is uploaded once per uniform.
    planted, cast = [], []
    for job, colour, x, y, angle in _positions(livery, delivery):
        base = rotation(angle)
        base[:3, 3] = (x, y, 0)
        legs, *parts = _kit(job, colour)
        planted.append(move(legs, (x, y, 0), base[:3, :3]))
        cast.append((job, colour, base, *parts))
    fixed = np.concatenate(planted)
    fixed.setflags(write=False)
    return fixed, cast


def background(livery, seconds, attention=None, *, delivery=False):
    """Absolute poses for the pass, arrival, timed service and departure."""
    legs, cast = _cast(livery, delivery)
    yield Part("Pit lane/Staff legs", ("pit staff legs", livery, delivery), legs, np.eye(4))
    for i, (job, colour, base, body, head, arm, elbow) in enumerate(cast):
        name = f"Pit lane/{job} {i + 1:02}"
        key = ("pit staff", job, colour)
        t = personal_time(name, seconds)
        rest = idle(name, seconds)
        cue = attention.watch(name, base) if attention is not None else Cue()
        if job == "Press":
            pan = 0.42 - 0.43 * ease(seconds, -2.3, 0.1) - 0.56 * ease(seconds, 7, 9.7)
            yaw = pan * (1 if base[1, 3] < 0 else -1)
            pitch = -0.145 - rest.lean
            # The head and camera move together while the eye is at the finder.
            yaw += (max(-0.78, min(0.78, cue.yaw)) - yaw) * cue.weight
            pitch += (0.70 * cue.pitch - pitch) * cue.weight
            torso = base @ pivot((0, 0, 0.90), yaw, pitch=pitch)
        elif job == "Mechanic":
            torso = base @ pivot((0, 0, 0.54), 0.14 * rest.yaw, rest.shift, -rest.lean)
        else:
            torso = base @ pivot((0, 0, 0.90), 0.32 * rest.yaw, rest.shift, -0.02 - rest.lean)
        yield Part(name + " body", key + ("body",), body, torso)
        if head is None:
            continue
        if job == "Mechanic":
            glance = rest.strength * (rest.gesture in (0, 5))
            point = (0, 0.389, 1.015)
            yaw = rest.yaw
            pitch = -0.76 + 0.55 * glance + rest.pitch * 0.4
            capacity = 0.59 + 0.34 * glance
            wrist = pivot(elbow, 0.12 * sin(3 * t), pitch=0.14 - 0.13 * cos(2.6 * t))
        else:
            glance = rest.strength * (rest.gesture in (0, 2, 4))
            point = (0, 0.063, 1.496)
            yaw = rest.yaw * (1 - glance)
            pitch = -0.11 - 0.68 * glance
            capacity = 1 - glance * (0.57 if job == "Engineer" else 0.35)
            if job == "Engineer":
                wrist = pivot(elbow, 0.14 * sin(6.1 * t) * glance, pitch=0.08 + 0.07 * cos(4 * t))
            else:
                wrist = pivot(elbow, 0.1 * cos(2 * t), pitch=-0.18 + 0.39 * glance)
        weight = cue.weight * capacity
        neck = pivot(
            point,
            yaw + (cue.yaw - yaw) * weight,
            pitch=pitch + (cue.pitch - pitch) * weight,
        )
        yield Part(name + " head", key + ("head",), head, torso @ neck)
        yield Part(name + " hand tool", ("pit staff", job, "arm"), arm, torso @ wrist)
    yield from service_parts(livery, seconds, attention, delivery=delivery)
