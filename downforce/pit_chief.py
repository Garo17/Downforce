"""The DF-89 chief watches the corners and controls the release from the box."""

from math import atan2, pi, sin, tau

from . import crew_rig
from .crew_mesh import PADDLE_GRIP, brake_paddle
from .crew_motion import Part, _at, _body, _point, _proportions, _shoe, ease
from .scene3d import rotation


def _stance(p, halt, ready, follow, breath, brace, shift, send, recoil):
    """Step onto the left foot to receive the car, then back away on the right."""
    plant = ease(p, -0.447, -0.367)
    back = ease(p, 1.002, 1.057)
    recover = ease(p, 1.132, 1.195)
    left = sin(pi * (plant - recover)) ** 2
    right = sin(pi * back) ** 2
    feet = (
        _shoe(
            -0.127 - 0.035 * plant,
            -0.069 + 0.142 * plant - 0.173 * recover,
            0.08 + 0.13 * plant - 0.26 * recover,
            heel=0.14 * left,
            rise=0.046 * left,
        ),
        _shoe(
            0.179 + 0.073 * back,
            -0.118 - 0.192 * back,
            -0.34 - 0.38 * back,
            heel=0.16 * right,
            rise=0.049 * right,
        ),
    )
    # Transfer weight onto the supporting leg before the free heel rises.
    hips = (
        0.035 * (1 - plant)
        - 0.044 * halt
        + 0.013 * breath
        - 0.054 * ready
        + 0.046 * shift
        - 0.044 * send
        + 0.066 * follow
        + 0.038 * left
        - 0.035 * right
        + 0.045 * recoil,
        -0.033 + 0.054 * halt - 0.116 * back - 0.038 * recover + 0.049 * brace - 0.063 * recoil,
        0.898
        - 0.035 * halt
        - 0.058 * ready
        - 0.042 * brace
        - 0.015 * shift**2
        - 0.023 * follow
        - 0.024 * (left + right)
        - 0.032 * recoil
        + 0.006 * breath,
    )
    return feet, hips


def _paddle(p, release):
    """Reach across the nose and present the board squarely to the driver."""
    approach = 1 - ease(p, -0.397, -0.214)
    rest = ease(p, 1.055, 1.205)
    # The glove lifts first. Let the roll of the face trail the sweep of
    # the pole as he takes the load back over his feet. The driver sees
    # the red disc dip to meet the nose as the brakes bite.
    catch = sin(pi * ease(p, -0.119, 0))
    lift = release + 0.037 * sin(pi * release)
    turn = release - 0.12 * sin(pi * release)
    sway = sin(2 * tau * p + 0.23)
    grip = (
        -0.344 - 0.043 * approach - 0.069 * release - 0.026 * rest,
        0.419 - 0.138 * approach - 0.111 * release - 0.117 * rest,
        1.222 + 0.007 * sway - 0.087 * approach + 0.038 * release - 0.123 * rest,
    )
    shaft = rotation(
        z=pi / 2 - 0.62 - 0.08 + 0.009 * sway + 0.008 * release,
        y=0.021
        + 0.008 * sin(3 * tau * p)
        + 0.036 * catch
        - 1.35 * approach
        - 1.412 * lift
        - 0.14 * rest,
        x=0.066 + 0.467 * approach + 1.062 * turn - 0.65 * rest,
    )
    shaft[:3, 3] = grip
    return grip, shaft @ _at(*(-v for v in PADDLE_GRIP))


def _grip(joints, grip, pole, size):
    """Tuck the elbow under the load and let the shaft roll in the palm."""
    shoulder = joints["left_upper_arm"][:3, 3]
    bend = joints["torso"][:3, :3] @ (-0.23, -0.23, -1)
    joints["left_upper_arm"], forearm = crew_rig._arm(shoulder, grip, bend, size)
    joints["left_forearm"] = forearm
    # The knuckles follow the forearm while the fingers wrap around local X.
    _, y, z = pole[:3, :3].T @ forearm[:3, 1]
    glove = pole @ rotation(y=pi / 2) @ rotation(atan2(z, y))
    joints["left_hand"][:3, :3] = glove[:3, :3]


def _signal(p, halt, prepare, release, hips, twist, listen, ear, gaze, transmit, key, size):
    """Guide the car in, catch the radio call and send it away."""
    # Let the pole go first. Keep a palm up until the jack pulls back.
    sweep = ease(release, 0.42, 1)
    hold = 1 - ease(p, 1.064, 1.186)
    send = sweep * hold
    stop = halt * (1 - sweep)
    wait = prepare * (1 - sweep)
    idle = 1 - stop - wait - send
    arc = sin(pi * idle)
    rest = _point(_at(*hips, yaw=twist), (0.295, 0.185, 0.148))
    # Reach down the lane. Turn the palm up a fraction ahead of the
    # forearm, then let the elbow absorb the end of the stop gesture.
    beckon = ease(p, -0.227, -0.148)
    guide = beckon - ease(p, -0.132, -0.064)
    wrist_lead = beckon - ease(p, -0.14, -0.076)
    check = sin(pi * ease(p, -0.093, -0.032))
    palm = (
        rest[0] * idle + (0.374 + 0.068 * guide) * stop + 0.424 * wait + 0.698 * send + 0.041 * arc,
        rest[1] * idle
        + (0.366 + 0.202 * guide + 0.039 * check) * stop
        + 0.368 * wait
        + 0.089 * send
        + 0.101 * arc,
        rest[2] * idle
        + (1.79 - 0.402 * guide + 0.049 * check) * stop
        + 1.65 * wait
        + 1.38 * send
        + 0.085 * sin(pi * sweep),
    )
    # Fit the signalling arc before blending towards the moving radio.
    if size != crew_rig.STANDARD:
        palm = (
            hips[0] + (palm[0] - hips[0]) * size.arm,
            hips[1] + (palm[1] - hips[1]) * size.arm,
            palm[2] * size.leg,
        )
    if listen:
        # The car passing in the fast lane is loud. Cup the right headset
        # as the head turns, opening the elbow before making contact.
        palm = palm + listen * (ear - palm)
        palm[0] += 0.104 * sin(pi * listen)
        palm[1] += 0.055 * sin(pi * listen)
    if transmit:
        palm = palm + transmit * (key - palm)
        palm[0] += 0.043 * sin(pi * transmit)
    # Fingers lead the stop and trail the sweep. Roll the palm down at full reach.
    yaw, pitch, roll = gaze
    flick = ease(release, 0.29, 1)
    high = (halt + prepare) * (1 - flick)
    point = flick * hold
    wrist = rotation(
        z=(0.19 + twist * idle) * (1 - listen)
        + listen * yaw
        - 1.13 * transmit
        - 1.17 * high
        - 1.88 * point
        + 0.55 * wrist_lead,
        y=roll * listen + 0.48 * transmit,
        x=-0.36
        + 1.875 * high
        + 0.52 * point
        + 0.15 * arc
        - 0.91 * transmit
        - 1.32 * wrist_lead
        + (1.62 + pitch) * listen,
    ) @ rotation(y=0.06 * (1 - transmit) - 1.22 * point)
    return palm, wrist[:3, :3]


def _chief(kit, change, attention=None, number=None):
    size = _proportions(kit)
    p, release = change.phase, change.release
    # A repair-only visit has no tyre clock on departure. For a queued
    # teammate, finish the previous release before planting the paddle again.
    if p == 0 and change.jack > 1:
        p = change.jack
    if change.handover is not None:
        release = max(release, 1 - ease(change.handover, 0.20, 0.72))
    # Stand ahead of the front-left remover's right elbow as he crosses the hub.
    base = _at(3.22, -1.51, 0, 0.62)
    breath = sin(2 * tau * p + 0.23)
    incoming = ease(p, -0.344, -0.229) - ease(p, 0.02, 0.108)
    halt = incoming * (1 - release)
    prepare = ease(p, 0.763, 0.852)
    ready = prepare * (1 - release)
    follow = ease(p, 1.022, 1.164) - ease(p, 1.309, 1.525)
    send = ease(release, 0.38, 1) * (1 - ease(p, 1.008, 1.114))
    listen = ease(p, 0.235, 0.319) - ease(p, 0.463, 0.553)
    brace = (ease(p, -0.194, -0.118) - ease(p, -0.035, 0.054)) * (1 - release)
    # Stay planted while the driver brakes. Rock back over the trailing
    # boot as the nose reaches the mark, keeping the disc in his eyeline.
    recoil = sin(pi * ease(p, -0.066, 0.036)) * halt
    # Stay tall through the release. Take the weight on the outside boot
    # as the exhaust comes level, then look up again along the lane.
    blast = sin(pi * ease(p, 1.106, 1.213))
    recoil += 0.87 * blast
    shift = ease(p, 0.136, 0.26) - 2 * ease(p, 0.425, 0.574) + ease(p, 0.704, 0.812)
    feet, hips = _stance(p, halt, ready, follow, breath, brace, shift, send, recoil)
    grip, pole = _paddle(p, release)

    # The eyes lead the shoulders. Catch the front signals, check the fast
    # lane, then wait for the left rear before looking back at the driver.
    arrive = 1 - ease(p, -0.181, -0.027)
    front = ease(p, 0.014, 0.10) - ease(p, 0.13, 0.212)
    across = ease(p, 0.132, 0.224) - ease(p, 0.424, 0.506)
    rear = ease(p, 0.47, 0.533) - ease(p, 0.581, 0.667)
    traffic = ease(p, 0.581, 0.659) - ease(p, 0.737, 0.817)
    last = ease(p, 0.755, 0.835) - ease(p, 0.921, 0.986)
    track = ease(p, 1.061, 1.198) - ease(p, 1.282, 1.479)
    yaw = (
        0.526
        + 0.34 * arrive
        + 0.044 * (1 - ease(p, -0.528, -0.268))
        + 0.53 * front
        - 0.57 * across
        + 0.505 * rear
        - 0.26 * traffic
        + 0.48 * last
        - 2.40 * track
        + 0.023 * breath
        - 0.217 * sin(pi * ease(p, 0.378, 0.478))
    )
    pitch = (
        -0.20
        + 0.15 * arrive
        + 0.036 * (1 - ease(p, -0.422, -0.242))
        - 0.273 * front
        - 0.149 * across
        - 0.139 * rear
        + 0.123 * traffic
        - 0.036 * last
        + 0.15 * follow
        - 0.24 * blast
        + 0.016 * sin(3 * tau * p)
        + 0.208 * listen
        - 0.078 * sin(pi * ease(p, -0.068, -0.004))
    )
    if attention is not None:
        # Follow the actual fast-lane pass during the radio check. Resolve the
        # hand-to-ear motion against that gaze before building the arm pose.
        scan = 0.77 * listen + 0.56 * traffic
        scan += 0.58 * (1 - ease(p, -0.42, -0.29) + ease(p, 1.20, 1.42))
        if scan:
            cue = attention.watch("Pit box/Chief", base, number=number)
            weight = cue.weight * scan
            yaw += (cue.yaw - yaw) * weight
            pitch += (cue.pitch - pitch) * weight
    twist = (
        0.218 * halt - 0.196 * across + 0.184 * rear + 0.058 * ready - 0.718 * follow - 0.272 * send
    )
    lean = 0.091 + 0.118 * halt + 0.118 * ready + 0.01 * breath + 0.129 * brace + 0.082 * rear
    lean -= 0.102 * recoil
    bank = -0.046 * halt - 0.056 * ready + 0.053 * follow + 0.009 * breath + 0.061 * shift
    roll = 0.042 * front + 0.087 * listen + 0.062 * last - 0.035 * track - 0.092 * blast
    ear = key = None
    # The chief lets go of the earcup, keys the belt radio for the reply
    # and gets the free hand up again before the wheel signals arrive.
    transmit = ease(p, 0.55, 0.618) - ease(p, 0.706, 0.76)
    if listen or transmit:
        torso = rotation(twist, y=bank, x=-lean)
        torso[:3, 3] = hips[0], hips[1], hips[2] * size.leg
    if listen:
        head = rotation(yaw, y=roll, x=pitch)
        head[:3, 3] = _point(torso, size.neck)
        ear = _point(head, (0.18, -0.002, 0.11))
    if transmit:
        w, d, h = size.torso
        key = _point(torso, (0.169 * w, 0.249 * d, 0.101 * h))
    wave, open_hand = _signal(
        p,
        incoming,
        prepare,
        release,
        hips,
        twist,
        listen,
        ear,
        (yaw, pitch, roll),
        transmit,
        key,
        size,
    )
    joints = crew_rig.pose(
        "chief",
        hips,
        lean,
        yaw,
        pitch,
        feet,
        (grip, wave),
        size=size,
        twist=twist,
        wrists=(None, open_hand),
        bank=bank,
        head_bank=roll,
        pelvis=0.071 * halt - 0.41 * follow + 0.092 * shift - 0.092 * send,
    )
    _grip(joints, grip, pole, size)
    yield from _body("Chief", "chief", kit, base, joints)
    yield Part("Chief/Paddle", ("paddle",), brake_paddle(), base @ pole)
