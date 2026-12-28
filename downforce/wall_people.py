"""Pit wall gestures at four standing stations. The track is in local +Y."""

from functools import lru_cache
from math import cos, pi, sin, tau

import numpy as np

from . import crew_rig, wall_uniform
from . import human_mesh as human
from .car_mesh import _Mesh
from .constructors_1989 import NAVY
from .crew_motion import _at, ease
from .human_mesh import INK, IVORY
from .scene3d import rotation
from .staff_conversation import Gesture
from .trackside_idle import idle, personal_time
from .wall_hands import DIAL as _DIAL
from .wall_hands import NIB as _NIB
from .wall_hands import hand as _hand
from .wall_portraits import PRINCIPALS, portrait
from .wall_portraits import profile as _profile

_RED = 0xF32324
_PLUG = wall_uniform.PLUG
_CUP = (0.115, -0.018, 0.076)
_REST_GESTURE = Gesture()


@lru_cache(maxsize=1)
def _common():
    uniform = human.Uniform(IVORY, NAVY)
    shoe, shin, thigh, wire, needle = (_Mesh() for _ in range(5))
    human._shoe(shoe, (0, 0), 0, 0, uniform.shoes)
    human._shin(shin, (0, crew_rig.SHIN, 0), (0, 0, 0), uniform)
    human._thigh(thigh, (0, crew_rig.THIGH, 0), (0, 0, 0), uniform)
    wire.rod((0, 0, 0), (0, 0.18, 0), 0.0054, INK)
    needle.box((0, 0.010, 0), (0.0037, 0.041, 0.002), _RED)
    return shoe.finish(), shin.finish(), thigh.finish(), wire.finish(), needle.finish()


@lru_cache(maxsize=64)
def rig(team, index):
    """Four different faces per team. Match crew_rig.pose's bone order."""
    head = _profile(team, index)
    principal = PRINCIPALS[team.code] if index == 0 else None
    torso = wall_uniform.torso(team, head, principal)
    upper, lower = wall_uniform.arms(team, head.skin, principal)
    shoe, shin, thigh, wire, needle = _common()
    parts = {"torso": torso, "head": portrait(head, principal)}
    shared = {
        "shoe": shoe,
        "shin": shin,
        "thigh": thigh,
        "upper_arm": upper,
        "forearm": lower,
    }
    for prefix in ("left_", "right_"):
        parts.update({prefix + name: mesh for name, mesh in shared.items()})
    parts["left_hand"] = _hand(index, -1, head.skin)
    parts["right_hand"] = _hand(index, 1, head.skin)
    parts["wire"] = wire
    if index == 3:
        parts["needle"] = needle
    return parts


def _window(t, start, stop):
    return ease(t, start, start + 0.44) - ease(t, stop - 0.51, stop)


def _record(now, active, cheer, look, loss):
    # The pen touches down for short strokes, lifts, then returns to the
    # start of a fresh row. Pull both hands clear before looking up.
    cycle = (now / 2.6) % 1
    stroke = cycle - ease(cycle, 0.80, 1)
    lift = sin(pi * ease(cycle, 0.75, 1))
    tip = (
        0.18 * stroke - 0.078,
        0.323 + 0.021 * sin(0.87 * now) + 0.009 * cos(25 * now),
        1.012 + 0.027 * lift + 0.004 * sin(10 * now) ** 8,
    )
    pen = np.subtract(tip, _NIB)
    pen += active * ((0.21, 0.126, 1.16 + 0.29 * cheer) - pen)
    watch = (-0.164, 0.134, 1.21 + 0.097 * look + 0.083 * cheer - 0.041 * loss)
    return (watch, pen), (rotation(0.2, x=0.65), rotation(x=0.79 * cheer))


def _conversation_arm(palm, listen, gesture, available, t, torso):
    side = gesture.hand
    speech, point = available * gesture.speech, available * gesture.point
    bob = sin(t * 6.1)
    palm += speech * ((side * (0.31 + 0.037 * bob), 0.072, 1.28 + 0.048 * bob) - palm)
    yaw = speech * (-0.32 * side)
    pitch = (1 - speech) * 0.28 * listen + speech * (0.62 + 0.22 * bob)
    bank = -(1 - speech) * 1.43 * listen + speech * side * 0.54

    if point:
        # Keep the selected arm on its side while the head follows the full bearing.
        aim_yaw = -side * max(-0.21, min(1.17, -side * gesture.yaw))
        aim_pitch = max(-0.26, min(0.31, gesture.pitch))
        shoulder = torso @ (*crew_rig.STANDARD.shoulder(side), 1)
        reach = shoulder[:3] + 0.59 * rotation(aim_yaw, x=aim_pitch)[:3, 1]
        # Keep the hand clear of the neighbour's bay and above the CRT hood.
        reach[0] = side * np.clip(side * reach[0], 0.13, 0.49)
        reach[1] = min(reach[1], 0.22 + 0.08 * ease(abs(reach[0]), 0.28, 0.43))
        reach[2] = max(reach[2], 1.61)
        lift = ease(point, 0, 0.52)
        extend = ease(point, 0.43, 1)
        palm += lift * ((side * 0.37, 0.048, 1.55) - palm)
        palm += extend * (reach - palm)
        # The wrist can turn farther across the track than the elbow.
        yaw += extend * (max(-1.17, min(1.17, gesture.yaw)) - yaw)
        pitch += extend * (aim_pitch - pitch)
        bank += extend * (-0.14 * side - bank)

    return rotation(yaw, y=bank, x=pitch)


def pose(
    index, now, action, age, gaze, *, first=7, attention=None, gesture=_REST_GESTURE
):
    """Sample the action at any time, with positive gaze looking up the straight."""
    key = f"wall/{first}/{index}"
    t = personal_time(key, now)
    motion = idle(key, now)
    engineer = index in (1, 2)
    active = _window(age, 0, 7 if action == "win" else 3.5) if action != "watch" else 0
    if action == "out":
        # The retirement reaches each headset at a slightly different time.
        # The timing screen itself still switches immediately.
        delay = 0.06 + 0.62 * (personal_time(key, 0) % 1)
        release = 0.55 * (personal_time(key, 1) % 1)
        active = _window(age, delay, 3.5 - release)
    cheer = active if action in ("pass", "win") else 0
    if attention is not None:
        cheer *= 1 - attention.alert
    loss = active if action == "out" else 0
    signal = active if action == "box" and index == 0 else 0
    leaning = active if action == "approach" else 0
    talk = active if action in ("radio", "box") else 0
    free = 1 - active
    available = float(action == "watch")
    if attention is not None:
        available *= 1 - max(attention.alert, attention.flinch)
    turning = available * gesture.weight
    listen = (
        talk
        + loss
        + free * (1 - turning) * motion.strength * (motion.gesture in (1, 4))
    )
    look = active + free * motion.strength * (motion.gesture in (0, 2, 3))
    scan = 0.24 * sin(1.37 * t) + motion.yaw
    yaw = scan * (1 - active) * (1 if index == 0 else look) - 0.89 * gaze * leaning
    yaw += 0.29 * cheer * sin(t * 3.7) + 0.26 * talk - 0.23 * loss
    nod = 0.048 * sin(3.15 * t) + 0.082 * listen * sin(10.1 * t)
    pitch = nod - 0.47 * loss + 0.14 * cheer - 0.12 * leaning
    pitch += 0.56 * free * motion.pitch
    pitch -= (1 - look) * (0.13 if index == 0 else 0.54 if engineer else 0.80)
    pump = 0.5 + 0.5 * cos(8.8 * age + 0.8 * index) if cheer or signal else 0
    lean = 0.195 + free * motion.lean - 0.22 * cheer + 0.13 * loss
    lean += (0.17 if engineer or index == 3 else 0.24) * leaning
    if index == 3:
        lean += 0.09 * (1 - look)
    hips = (
        free * motion.shift,
        -0.23 - 0.041 * leaning,
        0.901 - 0.037 * loss + 0.026 * cheer * pump,
    )
    twist = -0.21 * gaze * leaning + 0.078 * sin(2.2 * t) - 0.16 * signal
    head_bank = pause = 0.0
    if attention is not None and (attention.weight or attention.flinch):
        # Let a nearby incident interrupt the current gaze sooner than a pass.
        duty = max(cheer, signal, loss, talk)
        focus = attention.weight * (
            1 - (0.28 * duty + 0.20 * (1 - look)) * (1 - attention.alert)
        )
        yaw += focus * (attention.yaw - yaw)
        pitch += focus * (attention.pitch - pitch)
        alert, flinch = attention.alert, attention.flinch
        style = attention.style
        # Some staff lean out for a view. Others stiffen or lower their head.
        lean += (0.14, 0.03, -0.08, 0.10, -0.11, 0.07)[style] * alert - 0.24 * flinch
        pitch -= (0.12, 0.21, 0.29, 0.16, 0.09, 0.24)[style] * flinch
        head_bank = (-0.09, 0.07, -0.03, 0.11, 0.05, -0.12)[style] * alert
        hips = hips[0], hips[1] - 0.058 * flinch, hips[2] - 0.029 * flinch
        twist += 0.13 * yaw * alert
        pause = 0.68 * alert * free
    if turning:
        yaw += turning * (gesture.yaw - yaw)
        pitch += turning * (gesture.pitch - pitch + 0.041 * sin(t * 8.2))
        head_bank += turning * 0.066 * sin(t * 3.7)
        twist += turning * (0.13 if index == 3 else 0.32) * gesture.yaw
        lean -= turning * (0.038 if index == 3 else 0.10)

    feet = [_at(s * 0.145, -0.229 + s * 0.062, yaw=-s * 0.14) for s in (-1, 1)]
    if index == 3:
        hands, wrists = _record(t, active + pause, cheer, max(look, pause), loss)
    else:
        torso = rotation(twist, x=-lean)
        torso[:3, 3] = hips
        head = hips + torso[:3, :3] @ (0, 0.038, 0.612)
        face = rotation(yaw, y=head_bank, x=pitch)
        cup = head + face[:3, :3] @ (-0.165, 0, 0.114)
        left = np.array((-0.37 if engineer else -0.28, 0.174, 1.038))
        left += listen * (cup - left)
        left[0] -= 0.059 * sin(pi * listen)
        both = cheer if action == "win" else 0
        left += both * ((-0.348, 0.047, 1.837 + 0.115 * pump) - left)
        right = (
            np.array((0.4285, 0.124, 1.065 + 0.055 * (1 - talk)))
            if engineer
            # Leave room for the three curled fingers under the pointing hand.
            else np.array((0.28, 0.19, 1.05))
        )
        right += cheer * ((0.367, 0.07, 1.747 + 0.214 * pump) - right)
        # Block out the engines with both hands when the driver drops out.
        right_cup = head + face[:3, :3] @ (0.165, 0, 0.114)
        right += loss * (right_cup - right)
        right[0] += 0.059 * sin(pi * loss)
        right += signal * ((0.422, 0.169 + 0.195 * pump, 1.78 - 0.26 * pump) - right)
        if not engineer:
            right += leaning * ((0.29, 0.398, 1.103) - right)
        hands = (left, right)
        wrists = [
            rotation(y=-1.43 * listen, x=1.25 * both + 0.28 * listen),
            rotation(
                y=0.48 * cheer + 1.43 * loss,
                x=1.34 * cheer + signal * (0.81 - 0.92 * pump) + 0.28 * loss,
            ),
        ]
        if available and (gesture.speech or gesture.point):
            arm = int(gesture.hand > 0)
            wrists[arm] = _conversation_arm(
                hands[arm], listen if arm == 0 else 0, gesture, available, t, torso
            )
    bones = crew_rig.pose(
        "chief",
        hips,
        lean,
        yaw,
        pitch,
        feet,
        hands,
        twist=twist,
        head_bank=head_bank,
        wrists=[m[:3, :3] for m in wrists],
    )
    jack = bones["torso"] @ (*_PLUG, 1)
    cup = bones["head"] @ (*_CUP, 1)
    bones["wire"] = crew_rig._bone(jack[:3], cup[:3], 0.18)
    if index == 3:
        bones["needle"] = bones["left_hand"] @ _at(*_DIAL, yaw=tau * now / 60)
    return bones
