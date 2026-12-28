"""Two Wren crew members signal the car into its bay after the flag.

Each person's local +Y points towards the car, +X is their right.
Legs and shoes are baked together in the planted stance. The upper
body, headset, arms and signalling gloves retain their animation.
"""

from dataclasses import replace
from functools import lru_cache
from math import cos, sin, tau

import numpy as np

from downforce import crew_heads, crew_rig, human_heads
from downforce.car_mesh import _Mesh
from downforce.constructors_1989 import GOLD, NAVY
from downforce.crew_motion import _at, _shoe, ease
from downforce.human_mesh import INK, IVORY, move
from downforce.scene3d import rotation

_WORKERS = {
    "chief": _at(-4.46, -11.65, 0, -0.36),
    "gun": _at(-0.52, -9.4, 0, 1.17),
}
_LOWER = ("shoe", "thigh", "shin")


def _thumb():
    """A curled glove held in a thumbs-up, pointing up in wrist space."""
    m = _Mesh()
    m.ball((0, 0, 0), (0.043, 0.050, 0.054), IVORY, 0.13)
    for i in range(4):
        z = (i - 1.5) * 0.025
        y = 0.055 - 0.003 * abs(i - 2)
        a, b, c = (0.029, 0.013, z), (0.011, y, z), (-0.027, y - 0.015, z)
        for start, end in ((a, b), (b, c)):
            m.rod(start, end, 0.013, IVORY, n=8, shine=0.1)
            m.ball(end, (0.013,) * 3, IVORY, 0.13, 8, 5)
    m.ball((-0.027, -0.009, 0.023), (0.022, 0.038, 0.028), IVORY, 0.13)
    a, b, c = (-0.025, -0.016, 0.023), (-0.024, -0.010, 0.073), (-0.017, -0.018, 0.112)
    for start, end, r in ((a, b, 0.019), (b, c, 0.016)):
        m.rod(start, end, r, IVORY, n=9, shine=0.1)
        m.ball(end, (r,) * 3, IVORY, 0.13, 9, 6)
    m.ball((0.032, 0.0, 0.0), (0.014, 0.022, 0.038), INK, 0.12)
    m.box((0.046, 0.0, 0.0), (0.002, 0.019, 0.035), GOLD, 0.15)
    return m.finish()


def _models(role):
    chief = role == "chief"
    variant = None if chief else "alternate"
    parts = crew_rig.rig(role, NAVY, variant=variant, pit=True).copy()
    head = crew_heads.profile(role, NAVY, GOLD, variant, pit=True)
    head = replace(
        head,
        cap=1 if chief else -1,
        sunglasses=True,
        earcup=GOLD if chief else NAVY,
        moustache=chief,
    )
    parts["head"] = human_heads.head_mesh(head)
    uniform = replace(crew_rig.pit_uniform(role, NAVY, GOLD, variant), gloves=IVORY)
    if chief:
        right = crew_rig._glove("chief", 1, uniform)
        left = right.reshape(-1, 3, 10)[:, ::-1, :].copy().reshape(-1, 10)
        left[:, [0, 3]] *= -1
        parts["left_hand"], parts["right_hand"] = left, right
    else:
        # Turn the mechanic's mouth up at the corners. Use the two lip
        # pigments as a mask to keep the jaw, throat and headset untouched.
        face = parts["head"].copy()
        lips = np.isin(np.rint(face[:, 6] * 255), (0x91, 0x52))
        face[lips, 2] += 0.017 * (face[lips, 0] / 0.03) ** 2
        face[lips, 1] += 0.003
        parts["head"] = face
        parts["left_hand"] = crew_rig._glove(role, -1, uniform)
        parts["right_hand"] = _thumb()
    stance = _pose(role, 0)
    planted = []
    for name in list(parts):
        if name.endswith(_LOWER):
            mat = stance[name]
            planted.append(move(parts.pop(name), mat[:3, 3], mat[:3, :3]))
    parts["stance"] = np.concatenate(planted)
    return parts


@lru_cache(maxsize=1)
def parts():
    return {
        f"{role} {key}": model
        for role in _WORKERS
        for key, model in _models(role).items()
    }


def _blend(a, b, weight):
    return tuple(x + weight * (y - x) for x, y in zip(a, b, strict=True))


def _glove(p):
    # Fingers along +Y. Wrist flex and forearm twist remain independent,
    # so open hands can turn around for STOP while elbows keep moving.
    x, y, z, flex, twist = p
    return (x, y, z), (rotation(x=flex) @ rotation(y=twist))[:3, :3]


def _signal(t, side):
    t += side * 0.028
    raise_hands = ease(t, 5.34, 6.28)
    stop = ease(t, 9.26, 9.77)
    relax = ease(t, 10.6, 11.42)
    # Three sweeps inviting the car forward, easing to a two-palm stop.
    wave = 0.5 - 0.5 * cos((t - 6.22) * tau / 1.04)
    rest = (side * 0.268, 0.124, 0.79 + 0.007 * sin(t * 3), -1.23, 0.0)
    draw = (
        side * (0.269 - 0.030 * wave),
        0.423 - 0.171 * wave,
        1.366 + 0.219 * wave,
        0.19 + 1.32 * wave,
        1.39 * side,
    )
    halt = (side * 0.29, 0.383, 1.694 + 0.014 * sin(7 * t), 1.46, -1.54 * side)
    active = _blend(_blend(rest, draw, raise_hands), halt, stop)
    return _glove(_blend(active, rest, relax))


def _acknowledge(t, side):
    sway = sin(3.7 * t)
    if side == -1:
        return _glove((-0.232, 0.142, 0.909 + 0.007 * sway, -0.83, 0.17))
    lift = ease(t, 12.12, 12.83) - ease(t, 14.17, 14.97)
    pop = ease(t, 12.58, 12.83) - ease(t, 12.83, 13.16)
    rest = (0.256, 0.122, 0.794 + 0.008 * sway, -1.11, 0.1)
    yes = (0.184, 0.452, 1.427 + 0.051 * pop + 0.012 * sway, 0.04, -0.14)
    hand = list(_blend(rest, yes, lift))
    hand[1] += 0.15 * sin(tau * 0.5 * lift)
    return _glove(hand)


def _pose(role, t):
    if role == "chief":
        feet = _shoe(-0.183, 0.080, 0.21), _shoe(0.197, -0.123, -0.29)
        hips = (0, 0, 0.923)
        watch = ease(t, 2, 6)
        align = ease(t, 6.5, 10)
        nod = ease(t, 10.22, 10.51) - ease(t, 10.51, 10.84)
        yaw = 0.74 - 0.61 * watch - 0.481 * align
        pitch = -0.05 - 0.214 * align - 0.136 * nod
        lean = 0.077 + 0.097 * (watch - ease(t, 9.27, 9.84)) + 0.055 * nod
        twist = yaw * 0.69
        signal = _signal
    else:
        feet = _shoe(-0.174, -0.09, 0.19), _shoe(0.182, 0.074, -0.16)
        hips = (0, 0, 0.915)
        ready = ease(t, 5.7, 8.07)
        align = ease(t, 7.2, 9.93)
        nod = ease(t, 13.32, 13.60) - ease(t, 13.60, 14.05)
        yaw = -0.44 - 0.47 * ease(t, 0, 4.8) + 1.31 * align
        pitch = -0.081 - 0.27 * align - 0.172 * nod
        lean = 0.08 + 0.126 * ready - 0.12 * ease(t, 10.14, 11.73) + 0.054 * nod
        twist = 0.42 * yaw
        signal = _acknowledge
    hands, wrists = zip(*(signal(t, s) for s in (-1, 1)), strict=True)
    return crew_rig.pose(
        role,
        hips,
        lean + 0.009 * sin(2.9 * t),
        yaw + 0.024 * sin(2.15 * t),
        pitch + 0.01 * sin(4.42 * t),
        feet,
        hands,
        wrists=wrists,
        twist=twist,
        bank=0.018 * sin(t * 1.9),
        head_bank=0.023 * sin(t * 2.3),
        tuck=0.26,
    )


def matrices(t):
    result = {}
    for role, world in _WORKERS.items():
        for name, local in _pose(role, t).items():
            if not name.endswith(_LOWER):
                result[f"{role} {name}"] = world @ local
        result[f"{role} stance"] = world
    return result
