"""Adelaide flag marshals. Each post uses the same elbow and pole anchors."""

from dataclasses import replace
from functools import lru_cache
from math import atan2, cos, hypot, sin, tau

import numpy as np

from .car_mesh import _Mesh
from .human_heads import Head
from .human_mesh import (
    INK,
    IVORY,
    Shoes,
    Side,
    Stance,
    Uniform,
    _upper_arm,
    forearm,
    hand,
    move,
    person,
)
from .scene3d import rotation
from .staff_attention import Cue
from .staff_conversation import Gesture
from .trackside_idle import idle, personal_time, pivot

_ORANGE, _NAVY = 0xFF6419, 0x23334A
_CLOTHES = Uniform(
    _ORANGE,
    0xFFF4D9,
    trousers=_NAVY,
    gloves=0x684131,
    shoes=Shoes(0x372E2A, 0x1D2128, 0x4E4035, 0xB69260, 0x554333),
    long_sleeves=True,
)
_FACES = (
    Head(0xD69A73, 0x422E27, 69, moustache=True, nose=131),
    Head(0xEEAF86, 0x82492D, 58, brow=146),
    Head(0xAC6D4C, 0x291C1B, 64, part=-1),
    Head(0xE29C70, 0x68605A, 73, nose=133, moustache=True),
    Head(0xF1BB95, 0xAF7744, 60, brow=145, part=-1),
    Head(0xBE855D, 0x2A1D1C, 67, nose=121),
    Head(0x8E573D, 0x1D1A1A, 62, brow=146),
)
MOTION = 64
FINISH_MOTION = 2 * MOTION  # alternating left and right cuts
ELBOW = (0.266, 0.222, 1.176)
_REACH = 0.346
_POLE = 0.028  # centre of the shaft between the palm and curled fingers
_CHECK = 0.158
_PACE = {"double": 1.14, "safety": 0.83, "green": 0.97, "finish": 1.54}


def _brace(index):
    """Palm resting on the front rail, just above its top at 0.96 m."""
    if index == 0:
        return (-0.34, 0.333, 0.997)
    if index % 3 == 1:
        return (-0.308, 0.506, 0.997)
    return None


def _badge(m):
    """A stitched patch with a small chequer motif above the pocket flap."""
    m.box((-0.078, 0.144, 0.399), (0.084, 0.006, 0.061), _NAVY, 0.08)
    for i in range(4):
        for j in range(3):
            if (i + j) % 2 == 0:
                m.box(
                    (-0.1035 + i * 0.017, 0.148, 0.382 + j * 0.017),
                    (0.017, 0.002, 0.017),
                    IVORY,
                )
    m.box((0.078, 0.143, 0.295), (0.096, 0.007, 0.073), 0xE75515, 0.08)
    m.box((0.078, 0.148, 0.323), (0.102, 0.009, 0.024), _ORANGE, 0.08)
    m.rod((0.078, 0.15, 0.323), (0.078, 0.155, 0.323), 0.006, INK, caps=True)
    # Belt radio with a rubber aerial, speaker slots and red transmit key.
    m.box((-0.138, 0.142, 0.118), (0.077, 0.053, 0.139), INK, 0.19)
    for j in range(4):
        m.box((-0.138, 0.169, 0.14 - j * 0.011), (0.055, 0.003, 0.005), 0x525968)
    m.box((-0.138, 0.17, 0.075), (0.036, 0.004, 0.01), 0xF94E23)
    m.rod((-0.163, 0.146, 0.18), (-0.174, 0.146, 0.336), 0.005, INK, caps=True)


def _height(index):
    return (0.930, 0.902, 0.946, 0.886, 0.918)[index % 5]


def _lean(index):
    return 0.146 if index % 3 == 1 else 0.063


def _width(index):
    return (1.05, 0.94, 1.0, 1.08)[index % 4]


@lru_cache(maxsize=32)
def _shoulder(index):
    return (0, 0, _height(index)) + rotation(x=-_lean(index))[:3, :3] @ (
        0.206 * _width(index),
        0,
        0.493,
    )


def _gaze(index, approach):
    return -approach * (0.58 + 0.09 * (index % 4))


def _pitch(index):
    return -0.12 if index == 0 else -0.19


@lru_cache(maxsize=128)
def marshal(index, approach, double=False, split=False, *, two_handed=False):
    """Fixed roster in circuit order. Approach is +1 for cars coming from +X."""
    headset = index % 4 == 0
    head = replace(
        _FACES[index % len(_FACES)],
        sunglasses=index % 5 in (0, 1, 3),
        headset=headset,
        microphone=headset,
        cap=0 if index % 5 == 2 else 1,
        peak=_NAVY if index % 3 == 0 else _ORANGE,
    )
    height = _height(index)
    swing = split and not double and not two_handed
    spread = (0.179, 0.148, 0.197)[index % 3]
    # Rest the free hand on the rail, brace it on a hip or let it hang.
    brace = _brace(index)
    if two_handed:
        # Both complete arms follow one shaft at the finish.
        elbow, palm = None, None
    elif double:
        # Both forearms are animated for double yellows.
        elbow, palm = (-ELBOW[0], *ELBOW[1:]), None
    elif brace:
        elbow = (-0.345, 0.060, 1.157) if index == 0 else (-0.298, 0.219, 1.163)
        palm = brace
    elif index % 3 == 2:
        elbow, palm = (-0.404, -0.125, height + 0.206), (-0.22, 0.093, height + 0.042)
    else:
        elbow, palm = (-0.315, -0.015, height + 0.182), (-0.255, 0.155, height - 0.092)
    stance = Stance(
        height,
        _lean(index),
        _gaze(index, approach),
        _pitch(index),
        Side(
            (-0.16, -0.012, 0.48),
            ((-spread, -0.117), 0.31, 0),
            elbow,
            palm,
            horizontal_grip=brace is not None,
        ),
        Side(
            (0.15, 0.156, 0.48),
            ((spread, 0.074), -0.205, 0),
            None if swing or two_handed else ELBOW,
            None,
        ),
        _width(index),
    )
    parts = person(stance, head, _CLOTHES, markings=_badge, split_hips=split)
    if not swing:
        return parts
    legs, body, face = parts
    sleeve = _Mesh()
    _upper_arm(sleeve, _shoulder(index), ELBOW, head.skin, _CLOTHES)
    return legs, body, sleeve.finish(), face


def _head(index, approach, cue, yaw, pitch):
    # The rest mesh already looks up the road. Resolve the target relative
    # to that pose, so the same sight line works on both sides of the track.
    chin = (0, 0, _height(index)) + rotation(x=-_lean(index))[:3, :3] @ (
        0,
        0.038,
        0.612,
    )
    heading = _gaze(index, approach)
    yaw += cue.weight * (cue.yaw - heading - yaw)
    pitch += cue.weight * (cue.pitch - _pitch(index) - pitch)
    pitch += cue.flinch * (0.13 if cue.style < 3 else -0.16)
    tilt = cue.flinch * (0.11 if cue.style % 2 else -0.11)
    return pivot(chin, yaw, tilt, pitch, heading=heading)


def signalling_head(index, approach, now, cue):
    """Keep both flag strokes anchored while watching traffic and the incident."""
    rest = idle(f"marshal/{index}", now)
    return _head(index, approach, cue, 0.43 * rest.yaw, 0.32 * rest.pitch)


def signal_tick(station, clock, state=None):
    """Give each post a cadence that can be sampled backwards or while paused."""
    beat = personal_time(f"flag/{station}", clock)
    # A steady warning, a more emphatic finish and a measured safety-car wave.
    cycles = (
        _PACE.get(state, 1.03) * beat
        + 0.065 * sin(1.65 * beat)
        + 0.023 * sin(3.2 * beat)
    )
    return round(cycles * MOTION) % (FINISH_MOTION if state == "finish" else MOTION)


def _stroke(phase):
    # Accelerate through the outward cut and ease into both changes of direction.
    return phase + 0.15 * sin(phase) + 0.068 * sin(2 * phase)


@lru_cache(maxsize=512)
def signalling_body(index, tick, double=False):
    """Drive the shoulders from the hips just ahead of the hand."""
    phase = _stroke(tau * tick / MOTION)
    push = sin(phase + 0.48)
    hips = (0, 0, _height(index))
    if double:
        return pivot(hips, 0.043 * cos(phase), pitch=-0.045 * push)
    palm = _brace(index)
    if palm:
        # Rock around the line from the waist to the planted glove. Rotating
        # about the hip alone would drag the glove up and down the handrail.
        x, y, z = palm
        bank = (0.135 if index == 0 else 0.094) * push
        return pivot((0, 0, z), bank=bank, heading=atan2(-x, y))
    return pivot(hips, 0.105 * cos(phase), 0.05 * push, -0.064 * push)


@lru_cache(maxsize=512)
def signalling_arm(index, tick, safety=False, *, green=False):
    """Swing the whole arm at the shoulder before the elbow and wrist unwind."""
    phase = _stroke(tau * tick / MOTION)
    # Bring the elbow forward before the cut. On the return tuck it back in,
    # especially on a compact green signal. At the line reach over the rail.
    drive = cos(phase + 0.26)
    lift = -sin(phase + 0.32)
    reach = 0.24 if index == 0 else 0.12 + 0.025 * (index % 4)
    swing = 0.22 + 0.15 * lift + 0.09 * drive
    if safety:
        swing = 0.30 + 0.075 * lift + 0.052 * drive
    elif green:
        swing = 0.15 + 0.08 * lift + 0.065 * drive
    elif index == 0:
        swing += 0.075 + 0.055 * drive
    return pivot(_shoulder(index), -reach * drive, -0.09 * drive, swing)


def waiting(index, approach, now, cue=None):
    """Leave the feet planted and keep the flag arm attached at the elbow."""
    body, head, _, arm = post_pose(index, approach, now, cue or Cue())
    return body, head, arm


def post_pose(index, approach, now, cue, gesture=None, *, key=None):
    """An idle signal marshal or observer, with a free right glove."""
    if gesture is None:
        gesture = Gesture()
    motion = idle(key or f"marshal/{index}", now)
    hips = (0, 0, _height(index))
    if gesture.weight:
        # Blend absolute targets before compensating for the baked head turn.
        total = gesture.weight + cue.weight * (1 - gesture.weight)
        share = gesture.weight / total
        cue = cue._replace(
            yaw=cue.yaw + share * (gesture.yaw - cue.yaw),
            pitch=cue.pitch + share * (gesture.pitch - cue.pitch),
            weight=total,
        )
    scale = 0.18 if _brace(index) else 1.0
    turn = scale * (0.17 + 0.10 * gesture.weight) * cue.yaw * cue.weight
    brace = scale * (0.17 * cue.flinch - (0.04 + 0.012 * cue.style) * cue.alert)
    body = pivot(
        hips,
        turn + 0.18 * scale * motion.yaw * (1 - cue.weight),
        scale * motion.shift * 1.6 * (1 - cue.alert),
        brace - scale * motion.lean * (1 - cue.alert),
    )
    glance = motion.strength if motion.gesture == 0 else 0
    check = motion.strength if motion.gesture == 1 else 0
    # Look down the other side of the post, or turn the glove up to inspect it.
    yaw = motion.yaw * (1 - glance - check) + approach * 1.38 * glance
    yaw += (-0.32 - _gaze(index, approach)) * check
    pitch = motion.pitch * (1 - check) - 0.48 * check
    head = body @ _head(
        index,
        approach,
        cue._replace(yaw=cue.yaw - turn, pitch=cue.pitch - brace),
        yaw,
        pitch,
    )
    # The closer finish rail passes under the forearm, farther rails under the glove.
    rest = 0 if index == 0 else 0.21
    flex = (0.2, 0.98, 0.04, 0.5, 0.33, 0.09)[motion.gesture] * motion.strength
    flex = rest + flex * (1 - cue.alert) * (1 - gesture.weight) + 0.22 * cue.alert
    flex += 0.68 * gesture.speech
    pan = (0.55 * check - 0.26 * motion.yaw) * (1 - cue.weight)
    pan += 0.32 * gesture.yaw * gesture.speech
    sleeve = body
    if gesture.point:
        # Lift at the shoulder, still slightly bent. Aim the forearm from
        # the new elbow rather than letting it orbit the old one.
        shoulder = _shoulder(index)
        dx, dy, dz = ELBOW - shoulder
        heading = atan2(-dx, dy)
        elevation = atan2(dz, hypot(dx, dy))
        aim = max(-1.15, min(1.15, gesture.yaw - turn))
        tilt = max(-0.34, gesture.pitch)
        reach = gesture.point
        # Keep the elbow ahead of the chest even when the glove follows
        # a car all the way across to the other side of the post.
        upper_yaw = max(-0.67, min(0.24, aim))
        sleeve = body @ pivot(
            shoulder,
            (upper_yaw - heading) * reach,
            pitch=(tilt - 0.20 - elevation) * reach,
            heading=heading,
        )
        pan += (aim - pan) * reach
        flex += (0.53 + tilt - flex) * reach
    arm = body @ pivot(ELBOW, pan, pitch=flex)
    if gesture.point:
        arm[:3, 3] += ((sleeve - body) @ (*ELBOW, 1))[:3]
    return body, head, sleeve, arm


def index_finger():
    """Gloved finger, tucked into the resting palm on the first frame."""
    m = _Mesh()
    m.rod((0, -0.035, 0), (0, 0.036, 0), 0.014, _CLOTHES.gloves, n=7, caps=True)
    return m.finish()


def pointing_finger(arm, reach):
    finger = rotation(x=-0.53)
    finger[:3, 3] = ELBOW + finger[:3, :3] @ (0, _REACH + 0.085 * reach, 0.029)
    return arm @ finger


def _lower_tie(double):
    # Grip close to the cloth for control. Hold paired flags farther down
    # their shafts to keep both sheets clear of each other and the fence.
    return 0.62 if double else 0.14


def shaft(double=False, *, butt=-0.13):
    pole = _Mesh()
    lower = _lower_tie(double)
    tip = lower + 6 * _CHECK
    pole.rod(
        (0, _POLE, butt),
        (0, _POLE, tip + 0.02),
        0.016,
        0xD9AC70,
        n=8,
        caps=True,
        shine=0.12,
    )
    for lo, hi in (
        (butt - 0.01, butt + 0.01),
        (lower - 0.01, lower + 0.02),
        (tip - 0.01, tip + 0.03),
    ):
        pole.rod((0, _POLE, lo), (0, _POLE, hi), 0.021, INK, n=8, caps=True)
    return pole.finish()


@lru_cache(maxsize=2)
def _arm_parts(double):
    """Rigid parts pivot separately at the elbow and wrist."""
    sleeve, glove = _Mesh(), _Mesh()
    forearm(sleeve, (0, 0, 0), (0, _REACH, 0), None, _CLOTHES)
    hand(glove, (0, 0, 0), 1, _CLOTHES)
    return sleeve.finish(), glove.finish(), shaft(double)


@lru_cache(maxsize=3 * MOTION + FINISH_MOTION)
def _fabric(phase, finish, double, *, sweep=None):
    """Bend fixed-length strips out from the shaft, keeping the checks intact."""
    m = _Mesh()
    edge = [(0, _POLE, _lower_tie(double) + j * _CHECK) for j in range(6, -1, -1)]
    for i in range(16):
        u = (i + 0.5) / 16
        # The pole reverses first. The loose edge carries on, then snaps back.
        if double:
            lift = 0.20 * cos(phase - 0.35 - 1.7 * u) - 0.10
        else:
            lift = 0.52 * cos(phase - 0.05 - 1.10 * u) - 0.035
        # A slack fold travels out on recovery, then opens on the next drive.
        slack = (0.08 if double else 0.45) * (0.5 - 0.5 * cos(phase - 1.6 * u))
        roll = 0
        if sweep is not None:
            # The two-handed pole points out over the road. The sheet trails
            # across it, then rolls under the shaft as the next cut begins.
            lag = sweep - 0.12 - 0.91 * u
            roll = -1.36 * cos(lag) - 0.48 * sin(2 * lag) * cos(lag)
            lift = 0.37 + 0.29 * cos(2 * lag - 0.72)
        strip = []
        for j, (x, y, z) in enumerate(edge):
            crease = 8.8 * u - 2 * phase + 0.23 * j
            fold = roll + (0.28 + 0.46 * u + slack) * sin(crease) - 0.06
            pitch = lift + 0.14 * cos(crease)
            span = 1.26 / 16
            along = span * cos(pitch)
            strip.append(
                (x + along * sin(fold), y + along * cos(fold), z + span * sin(pitch))
            )
        for j in range(6):
            paint = (0x141921 if (i // 2 + j) % 2 else 0xFFFDF1) if finish else 0xFFDA06
            m.face(
                paint,
                (edge[j], strip[j], strip[j + 1], edge[j + 1]),
                0.04,
            )
        edge = strip
    data = m.finish().copy()
    # Keep a backlit yellow legible against the stands.
    data[data[:, 6] > 0.98, 6:9] *= 1.25 if finish else 1.55
    data.setflags(write=False)
    return data


def signal_parts(phase, finish=False, *, wave=None, yaw=0):
    """Pose the sleeve, glove, pole and fabric about a common elbow."""
    sleeve, hand_mesh, pole = _arm_parts(wave is not None)
    bank = 0
    if wave is not None:
        angle, wrist = wave
        # Cant paired shafts apart to leave room for a crosswind.
        bank = 0.12 + 0.075 * cos(phase)
    elif phase is None:
        angle = -0.46 if finish else -0.53
        wrist = angle
    else:
        phase = _stroke(phase)
        # Unfold the forearm on the way out. Bring the hand back towards
        # the chest before cocking the wrist at the top of the next stroke.
        angle = 0.35 - 0.43 * sin(phase + 0.10) - 0.115 * cos(phase)
        yaw = -0.035 - 0.255 * cos(phase - 0.25)
        bank = 0.14 + 0.33 * cos(phase - 0.50)
        wrist = -0.115 - 0.35 * sin(phase - 0.10) + 0.055 * cos(2 * phase)
    elbow_axes = rotation(yaw, x=angle)[:3, :3]
    grip = ELBOW + elbow_axes @ [0, _REACH, 0]
    wrist_axes = rotation(yaw, bank, wrist)[:3, :3]
    parts = [move(sleeve, ELBOW, elbow_axes), move(hand_mesh, grip, wrist_axes)]
    if phase is not None:
        parts.append(move(pole, grip, wrist_axes))
        parts.append(move(_fabric(phase, finish, wave is not None), grip, wrist_axes))
    return parts


def signal_arm(phase=None, finish=False):
    """Complete the arm at rest or at a specific point in the signal cycle."""
    result = np.concatenate(signal_parts(phase, finish))
    result.setflags(write=False)
    return result
