"""The last cockpit instructions and external start on the Adelaide grid.

Workers face local +Y. The live rig and every piece of kit leave this
module in the car's frame, where +X points towards the nose. No history is
needed to replay a start or bring the operator back for a stalled engine.
"""

from functools import lru_cache
from math import cos, pi, sin, tau

import numpy as np

from . import crew_rig
from .car_mesh import _Mesh
from .crew_motion import _at, _point, ease
from .crew_tools import _lathe
from .recovery_crew import _foot
from .rescue_mesh import STRIDE
from .scene3d import rotation

_SIDES = (-1, 1)
_GRIPS = tuple((s * 0.174, -0.61, 0.124) for s in _SIDES)
# Clear the lamp on the centreline and the exhausts at +/-256 mm.
_SOCKET = (-1.488, 0.102, 0.275)


@lru_cache(maxsize=1)
def _motor():
    """Geared starter with an extension shaft, two grips and power pack.

    The drive tip is the local origin. Torque rocks the body about its
    spindle while the tip stays located in the transaxle.
    """
    m = _Mesh()
    red, chrome, steel, black = 0xD72D1B, 0xD0D4CC, 0x566472, 0x1B1F26
    sections = (
        (-0.760, 0.052, black),
        (-0.735, 0.078, steel),
        (-0.710, 0.078, chrome),
        (-0.702, 0.081, black),
        (-0.686, 0.081, red),
        (-0.502, 0.081, black),
        (-0.492, 0.081, chrome),
        (-0.464, 0.082, steel),
        (-0.427, 0.059, chrome),
        (-0.406, 0.059, black),
        (-0.400, 0.032, steel),
        (-0.355, 0.032, chrome),
        (-0.350, 0.016, chrome),
        (-0.071, 0.016, steel),
        (-0.061, 0.022, black),
        (-0.045, 0.022, chrome),
        (-0.038, 0.017, steel),
        (0, 0.017, steel),
    )
    m.face(steel, _lathe(m, sections)[::-1])
    for j in range(12):
        c, s = cos(j * tau / 12), sin(j * tau / 12)
        m.rod(
            (c * 0.081, -0.672, s * 0.081), (c * 0.081, -0.605, s * 0.081), 0.005, black
        )
        m.rod(
            (c * 0.068, -0.497, s * 0.068),
            (c * 0.068, -0.451, s * 0.068),
            0.006,
            chrome,
            caps=True,
        )
    m.box((0, -0.604, -0.104), (0.22, 0.223, 0.090), black)
    m.box((0, -0.604, -0.131), (0.223, 0.227, 0.012), steel)
    m.box((0, -0.718, -0.099), (0.139, 0.008, 0.038), 0xFFBD22)
    for x, y, _ in _GRIPS:
        m.rod((0, y, 0), (x, y, 0), 0.025, steel)
        m.rod((x, y, -0.014), (x, y, 0.204), 0.021, chrome, caps=True)
        m.rod((x, y, 0.048), (x, y, 0.179), 0.027, black)
        m.rod((x, y, 0.177), (x, y, 0.193), 0.031, steel, caps=True)
        m.rod((x, y, 0.201), (x, y, 0.213), 0.015, red, caps=True)
        m.rod((x * 0.62, -0.50, -0.061), (x * 0.62, -0.55, 0), 0.009, black)
        m.rod((x * 0.62, -0.55, 0), (x * 0.82, y, 0), 0.009, black)
    return m.finish()


def _step(start, end, u):
    """One foot steps round the other. Plant it before moving its partner."""
    x, y, yaw = (a + (b - a) * u for a, b in zip(start, end))
    return _at(x, y, 0.092 * sin(pi * u), yaw)


def _route(t, engineer, limit=None):
    """Turn in place, then walk at constant speed after the first half step.

    A returning starter operator approaches from the same verge facing
    towards the track. Reverse the path distance but keep the gait advancing.
    """
    arriving = t < 0 and not engineer
    if arriving:
        t = 6.0 - t
    if engineer:
        angle, stop, speed = -pi, 7.08, 1.56
        # Round the cockpit in three steps. Move the right foot twice to
        # keep the ankles apart while the worker turns through 180 degrees.
        a, b, c = ease(t, 6.04, 6.38), ease(t, 6.38, 6.73), ease(t, 6.73, stop)
        yaw = angle * (a + b + c) / 3
        corner = (0, -0.298, -1.69)
        feet = (
            _step((-0.181, 0.078, 0.18), (0.181, 0.078, angle + 0.18), b),
            _step((0.181, -0.078, -0.18), corner, a)
            if b == 0
            else _step(corner, (-0.181, -0.078, angle - 0.18), c),
        )
    else:
        direction = -1 if arriving else 1
        angle, stop, speed = direction * pi / 2, 7.88, 1.342 if arriving else 1.76
        a, b = ease(t, 7.22, 7.55), ease(t, 7.55, stop)
        yaw = angle * (a + b) / 2
        feet = (
            _step(
                (-0.181, 0.078, 0.18),
                (0.078 * direction, -0.181 * direction, angle + 0.18),
                a,
            ),
            _step(
                (0.181, -0.078, -0.18),
                (-0.078 * direction, 0.181 * direction, angle - 0.18),
                b,
            ),
        )
    if t <= stop:
        # Counter the changing body frame so the planted sole stays fixed.
        return rotation(yaw), [rotation(-yaw) @ foot for foot in feet], 0, 0
    dt = t - stop
    distance = speed * (dt * dt / 0.56 if dt < 0.28 else dt - 0.14)
    walk = ease(dt, 0, 0.28)
    if limit is not None and not arriving:
        # Shorten the last stride, bring both feet down and hold the kit
        # clear of the wall until the TV camera cuts to the driver's seat.
        u = min(1, max(0, distance - limit + 0.5))
        if u:
            distance = limit - 0.5 * (1 - u) ** 2
            walk *= 1 - ease(u, 0, 1)
    if arriving:
        distance = -distance
    gait = distance / (0.84 * STRIDE)
    feet = [_foot(s, gait, walk) for s in _SIDES]
    return rotation(angle) @ _at(0, distance), feet, walk * cos(tau * gait), walk


def engineer(t, limit=None):
    """Brace at the cockpit lip, point to the controls and listen for the call."""
    t = max(0, t)
    turn, feet, swing, walk = _route(t, True, limit)
    base = _at(0.25, -1.105) @ turn
    radio = ease(t, 1.25, 1.81) - ease(t, 3.05, 3.48)
    indicate = ease(t, 0.22, 0.82) - ease(t, 0.91, 1.39)
    indicate += ease(t, 3.32, 3.97) - ease(t, 4.72, 5.34)
    stand = ease(t, 5.33, 6.04)
    lean = (1 - stand) * (1.056 - 0.079 * radio + 0.032 * sin(4.06 * t))
    lean += 0.064 * stand + 0.094 * walk
    hips = (0.020 * swing, 0, 0.857 + 0.046 * stand + 0.007 * walk - 0.028 * swing**2)
    # Glance at the controls, then look up the straight before turning.
    glance = ease(t, 4.94, 5.88) - ease(t, 6.12, 7.13)
    yaw = (0.39 - 0.46 * indicate + 0.075 * sin(t * 3.75)) * (1 - stand) - 0.84 * glance
    nod = sin(11.4 * t) * (ease(t, 2.04, 2.3) - ease(t, 2.91, 3.18))
    pitch = -0.63 + 0.17 * radio + 0.094 * nod + 0.52 * stand + 0.045 * cos(4 * t)
    twist = 0.10 * swing - 0.052 * indicate
    neck = hips + rotation(twist, x=-lean)[:3, :3] @ (0, 0.038, 0.612)
    cup = neck + rotation(yaw, x=pitch)[:3, :3] @ (0.172, -0.004, 0.112)
    right = np.array((0.272, 0.57, 1.012))
    right += indicate * ((0.102, 0.835, 0.823 + 0.024 * cos(t * 10)) - right)
    right += radio * (cup - right)
    right[0] += 0.108 * sin(pi * radio)
    hands = []
    for s, palm in zip(_SIDES, ((-0.214, 0.838, 0.626), right)):
        release = ease(t, 5.11 if s < 0 else 5.26, 5.96)
        rest = np.array(
            (0.30 * s, 0.135 + 0.223 * s * swing, 0.82 + 0.097 * abs(swing))
        )
        hand = (1 - release) * np.asarray(palm) + release * rest
        hand[2] += 0.126 * sin(pi * release)
        hands.append(hand)
    wrists = [
        rotation(x=-1.31 * stand - 0.24 * (1 - stand))[:3, :3],
        rotation(y=1.27 * radio, x=0.18 * radio - 0.48 * indicate - 1.31 * stand)[
            :3, :3
        ],
    ]
    pose = crew_rig.pose(
        "chief", hips, lean, yaw, pitch, feet, hands, twist=twist, wrists=wrists
    )
    return {part: base @ model for part, model in pose.items()}, ()


def starter(t, limit=None):
    """Come back for a stalled car at t=-5. Normal starts begin seated at t=0."""
    turn, feet, swing, walk = _route(t, False, limit)
    base = _at(_SOCKET[0] - 1.34, _SOCKET[1], yaw=-pi / 2) @ turn
    crank = ease(t, 5.0, 5.12) - ease(t, 6.26, 6.4)
    # Reverse only the extraction and lift for the final 1.22 s of approach.
    work = 6.43 - t * (7.22 - 6.43) / 1.22 if t < 0 else t
    pull = ease(work, 6.43, 6.88)
    lift = ease(work, 6.68, 7.22)
    look = ease(t, 2.09, 2.76) - ease(t, 3.72, 4.33)
    leave = ease(t, 6.93, 7.35) - ease(t, 7.48, 7.93)
    leave += ease(t, -2.27, -1.88) - ease(t, -1.80, -1.26)
    hips = (0.02 * swing, 0.158 * (1 - pull), 0.543 + 0.349 * lift - 0.024 * swing**2)
    # For a restart go straight from seating the shaft to the ignition cue.
    # Loop the idle motion so the pose at zero also matches that cut.
    breath = tau * t / 4.64
    lean = 0.926 - 0.788 * lift + 0.025 * sin(4 * breath) + 0.026 * walk
    yaw = -0.32 * look + 0.53 * leave + 0.041 * cos(2 * breath)
    pitch = -0.78 + 0.74 * look + 0.60 * lift + 0.03 * sin(3 * breath)
    # Leave the socket axially before lifting. A small amount of counter-
    # torque at the grips makes the running motor visible from the side.
    roll = crank * (0.046 * sin(tau * 8.3 * t) + 0.018 * sin(tau * 12.2 * t))
    tool = _at(0, 1.34 - 0.284 * pull, _SOCKET[2] + 0.431 * lift - 0.022 * swing**2)
    tool = tool @ rotation(0.035 * swing, y=roll, x=-0.125 * lift + 0.022 * swing)
    hands = [_point(tool, p) for p in _GRIPS]
    wrists = [tool[:3, :3]] * 2
    pose = crew_rig.pose(
        "gun", hips, lean, yaw, pitch, feet, hands, twist=0.072 * swing, wrists=wrists
    )
    gear = (("grid starter", _motor(), base @ tool),)
    return {part: base @ model for part, model in pose.items()}, gear
