"""Pit interviews. The microphone, camera, boom and cables share the crew's poses."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, sin

import numpy as np

from . import crew_rig, wall_people
from . import human_mesh as human
from .car_mesh import _Mesh
from .constructors_1989 import team_for
from .crew_motion import _at, _point, ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL
from .livery_1989 import lettering
from .scene3d import rotation
from .trackside_idle import idle, personal_time
from .tv_mesh import _patches

# Positions are local to the apron. +Y is towards the pit wall.
SHOTS = (
    ((-0.28, 0, 1.14), (0.15, 9.0, 1.6), 7.1),
    ((-0.045, -0.47, 1.39), (-0.54, 3.30, 0.29), 1.90),
    ((-2.26, 0.75, 1.25), (1.68, 3.20, 0.72), 2.78),
)
_BLUE, _RED, _GOLD, _GREY = 0x18499F, 0xED3026, 0xFFBD18, 0x465268
_REPORTER = _at(0.41, -0.51, yaw=0.54)
_GUEST = _at(-0.45, -0.61, yaw=-0.61)
_CAMERA = _at(-1.62, 1.05, yaw=-2.31)
_SOUND = _at(1.98, -0.28, yaw=0.38)
_ASSISTANT = _at(-2.91, 0.34, yaw=-1.14)
_DRUM = _at(-3.08, 1.10)
_FACES = {
    "reporter": Head(0xD69769, 0x41251B, 63, cap=0, part=-1, brow=143),
    "camera": Head(
        0xE8B182,
        0x56321E,
        71,
        cap=-1,
        cap_colour=IVORY,
        peak=_BLUE,
        headset=True,
        microphone=True,
        moustache=True,
    ),
    "sound": Head(0x9F5D3C, 0x211C1A, 66, cap=0, sunglasses=True, headset=True),
    "assistant": Head(
        0xE8AC7C,
        0x885532,
        58,
        cap=1,
        cap_colour=_BLUE,
        peak=_RED,
        headset=True,
        microphone=True,
    ),
}


def _mark(m, point, normal):
    """The GP1 logo has a gold numeral beside a white italic GP."""
    lettering(m, "GP", IVORY, lambda u, v: point(0.7 * u - 0.15, v), normal)
    for a, b, lo, hi in ((0.295, 0.46, -0.5, 0.5), (0.21, 0.295, 0.27, 0.45)):
        m.face(
            _GOLD,
            [point(x + 0.05 * z, z) for x, z in ((a, lo), (b, lo), (b, hi), (a, hi))],
            0.12,
            [normal] * 4,
        )


def _press(m):
    _patches(m)
    _mark(m, lambda u, v: (0.068 + 0.105 * u, 0.146, 0.406 + 0.038 * v), (0, 1, 0))
    lettering(
        m,
        "TV",
        _BLUE,
        lambda u, v: (-0.083 + 0.05 * u, 0.155, 0.371 + 0.017 * v),
        (0, 1, 0),
    )


def _grip(side, skin):
    hand = _Mesh()
    hand.ball((0, -0.012, 0), (0.040, 0.033, 0.055), skin, n=8, m=5)
    for i in range(4):
        h = (i - 1.5) * 0.022
        knuckle = (side * 0.031, 0.027, h)
        hand.rod((side * 0.028, -0.011, h), knuckle, 0.012, skin)
        hand.rod(knuckle, (-side * 0.018, 0.041, h), 0.012, skin, caps=True)
    hand.rod(
        (-side * 0.03, -0.014, 0.01),
        (-side * 0.026, 0.028, 0.043),
        0.016,
        skin,
        caps=True,
    )
    return hand.finish()


@lru_cache(maxsize=4)
def _crew(role):
    head = _FACES[role]
    style = human.Uniform(
        _RED if role == "reporter" else _BLUE, _GOLD if role == "reporter" else _RED
    )
    torso, upper, forearm = _Mesh(), _Mesh(), _Mesh()
    torso.ball((0, 0, 0), (0.19, 0.143, 0.135), style.trousers)
    torso.vertices.extend(human._shirt(style, head.skin, _press))
    human._limb(
        torso,
        (0, 0, 0.51),
        (0, 0.018, 0.665),
        [(0, 0.07, head.skin), (1, 0.061, head.skin)],
    )
    human._upper_arm(upper, np.zeros(3), (0, crew_rig.UPPER_ARM, 0), head.skin, style)
    human._limb(
        forearm,
        (0, 0, 0),
        (0, crew_rig.FOREARM, 0),
        [
            (0, 0.052, head.skin),
            (0.26, 0.061, head.skin),
            (0.81, 0.034, head.skin),
            (1, 0.03, head.skin),
        ],
    )
    shoe, shin, thigh, _, _ = wall_people._common()
    limbs = {
        "shoe": shoe,
        "shin": shin,
        "thigh": thigh,
        "upper_arm": upper.finish(),
        "forearm": forearm.finish(),
    }
    kit = {"head": head_mesh(head), "torso": torso.finish()}
    for prefix, side in (("left_", -1), ("right_", 1)):
        for name, data in limbs.items():
            kit[prefix + name] = data
        kit[prefix + "hand"] = _grip(side, head.skin)
    return kit


@lru_cache(maxsize=1)
def _microphone():
    m = _Mesh()
    m.rod((0, 0, -0.12), (0, 0, 0.19), 0.019, INK, n=12, caps=True)
    m.rod((0, 0, -0.105), (0, 0, -0.085), 0.021, METAL, n=12)
    m.box((0, 0, 0.112), (0.121, 0.108, 0.086), _BLUE)
    for s in (-1, 1):
        _mark(
            m,
            lambda u, v, s=s: (s * 0.099 * u, s * 0.055, 0.113 + 0.047 * v),
            (0, s, 0),
        )
        lettering(
            m,
            "TV",
            IVORY,
            lambda u, v, s=s: (s * 0.061, -s * 0.078 * u, 0.111 + 0.044 * v),
            (s, 0, 0),
        )
    m.rod((0, 0, 0.155), (0, 0, 0.186), 0.027, METAL, n=12)
    m.ball((0, 0, 0.217), (0.057, 0.057, 0.073), _RED, 0.06)
    return m.finish()


@lru_cache(maxsize=1)
def _notes():
    m = _Mesh()
    for i in range(3):
        m.box((0.01 * i, 0.003 * i, 0.062 + 0.011 * i), (0.176, 0.003, 0.132), IVORY)
    m.box((0.02, 0.009, 0.126), (0.175, 0.002, 0.045), _BLUE)
    _mark(m, lambda u, v: (0.02 + 0.075 * u, 0.011, 0.126 + 0.03 * v), (0, 1, 0))
    for j in range(5):
        m.box(
            (0.018, 0.009, 0.091 - 0.012 * j),
            (0.122 - 0.011 * (j % 3), 0.002, 0.003),
            _GREY,
        )
    return m.finish()


@lru_cache(maxsize=1)
def _camera():
    """Shoulder-mount tape camera. Local +Y runs along the optical axis."""
    m = _Mesh()
    m.box((0, -0.061, 0), (0.179, 0.444, 0.204), _GREY)
    m.box((0, -0.31, 0), (0.158, 0.066, 0.188), INK)
    m.box((0, 0, -0.111), (0.138, 0.233, 0.048), INK)
    m.box((0, 0.077, 0), (0.192, 0.159, 0.205), METAL)
    for side in (-1, 1):
        m.box((side * 0.091, -0.118, 0.009), (0.014, 0.213, 0.095), _BLUE)
        _mark(
            m,
            lambda u, v, s=side: (s * 0.099, -0.118 - s * 0.165 * u, 0.01 + 0.065 * v),
            (side, 0, 0),
        )
        for j in range(7):
            m.box((side * 0.091, -0.22 + 0.025 * j, -0.068), (0.008, 0.013, 0.03), INK)
        for j in range(3):
            m.box((side * 0.098, 0.027 + 0.037 * j, -0.012), (0.011, 0.018, 0.043), INK)
    # Red tally lamp, crown handle and right-eye viewfinder.
    for y in (-0.14, 0.076):
        m.box((0, y, 0.132), (0.032, 0.031, 0.079), INK)
    m.box((0, -0.026, 0.171), (0.043, 0.251, 0.033), INK)
    m.box((0, 0.13, 0.13), (0.08, 0.048, 0.044), 0xFF2717)
    m.box((-0.096, 0.174, 0.044), (0.198, 0.084, 0.068), INK)
    m.rod((-0.16, 0.169, 0.044), (-0.16, 0.112, 0.044), 0.04, _GREY, n=12, caps=True)
    # Manual zoom, lens hood and coated glass.
    for a, b, r, c in (
        (0.15, 0.244, 0.077, INK),
        (0.244, 0.255, 0.079, _RED),
        (0.255, 0.376, 0.071, _GREY),
        (0.376, 0.465, 0.109, INK),
        (0.465, 0.469, 0.087, 0x1F666E),
        (0.469, 0.471, 0.074, 0x1B2A46),
        (0.471, 0.474, 0.046, 0x090D1E),
    ):
        m.rod((0, a, 0), (0, b, 0), r, c, n=18, caps=True)
    m.ball((0.03, 0.474, 0.042), (0.019, 0.003, 0.011), 0xC7EBFF, n=7, m=4)
    for y in (0.274, 0.293, 0.321, 0.347):
        m.rod((0, y, 0), (0, y + 0.009, 0), 0.074, INK, n=16)
    m.box((0.085, 0.213, -0.046), (0.071, 0.108, 0.083), INK)
    m.rod((0, -0.341, 0), (0, -0.388, 0), 0.018, METAL, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def _boom():
    m = _Mesh()
    # The positive Y end carries the suspended shotgun microphone.
    m.rod((0, -0.83, 0), (0, 2.005, 0), 0.016, _GREY, n=9, caps=True)
    for y in (-0.82, -0.39, 0.32, 0.94, 1.59):
        m.rod((0, y, 0), (0, y + 0.084, 0), 0.021, INK, n=9, caps=True)
        m.rod((0, y, 0), (0, y + 0.013, 0), 0.022, _GOLD, n=9)
    m.rod((0, 1.98, 0), (0, 1.98, -0.099), 0.018, INK)
    m.rod((0, 1.82, -0.151), (0, 2.09, -0.151), 0.069, 0x626975, n=14)
    for y in (1.82, 2.09):
        m.ball((0, y, -0.151), (0.069, 0.073, 0.069), 0x626975, 0.06)
    for y in (1.87, 2.022):
        m.rod((0, y, -0.151), (0, y + 0.021, -0.151), 0.072, INK, n=14)
    return m.finish()


@lru_cache(maxsize=1)
def _reel():
    m = _Mesh()
    for s in (-1, 1):
        x = 0.211 * s
        m.rod((x, -0.134, 0.03), (x, 0.111, 0.026), 0.023, INK, caps=True)
        m.rod((x, 0, 0.03), (x, 0, 0.274), 0.02, INK)
    m.rod((-0.23, 0, 0.274), (0.23, 0, 0.274), 0.037, METAL, n=12, caps=True)
    for x in (-0.17, 0.151):
        m.rod((x, 0, 0.274), (x + 0.019, 0, 0.274), 0.239, _RED, n=18, caps=True)
    m.rod((-0.15, 0, 0.274), (0.15, 0, 0.274), 0.181, INK, n=18)
    for i in range(15):
        x = -0.15 + i * 0.02
        m.rod((x, 0, 0.274), (x + 0.01, 0, 0.274), 0.186, _GREY, n=18)
    return m.finish()


@lru_cache(maxsize=2)
def _flex(radius):
    m = _Mesh()
    m.rod((0, 0, 0), (0, 1, 0), radius, INK)
    return m.finish()


def _lead(start, end, slack, radius=0.009):
    points = []
    for i in range(9):
        f = i / 8
        p = (1 - f) * start + f * end
        p[2] -= 4 * slack * f * (1 - f)
        points.append(p)
    for a, b in pairwise(points):
        yield ("media_pit", "lead", radius), _flex(radius), crew_rig._bone(a, b, 1)


def _pose(t, hands, yaw, pitch, *, twist=0, lean=0.08, wrists=None):
    feet = [_at(0.151 * s, 0.062 * s, yaw=-s * 0.13) for s in (-1, 1)]
    return crew_rig.pose(
        "chief",
        (0.014 * sin(t * 1.8), 0, 0.908 + 0.004 * sin(3.2 * t)),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        twist=twist,
        wrists=wrists,
    )


def _person(role, base, pose, team=None):
    kit = wall_people.rig(team, 1) if team else _crew(role)
    code = team.code if team else role
    for name, matrix in pose.items():
        yield ("media_pit", code, name), kit[name], base @ matrix


def _prop(name, vertices, frame):
    return ("media_pit", name), vertices, frame


def parts(now, number, phase):
    """A reporter takes a question to the selected constructor's engineer."""
    t = now
    beat = t % 8.4
    answer = ease(beat, 2.15, 3.04) - ease(beat, 7.1, 8.14)
    host = idle("interview/reporter", now)
    guest_key = f"interview/engineer/{number}"
    listen = idle(guest_key, now)
    nod = sin(9.8 * t) * 0.071 + 0.035 * sin(4.7 * t)
    # Ask to camera, then offer the microphone and wait for the answer.
    mic = rotation(y=0.09 - 0.66 * answer, x=0.16)
    mic[:3, 3] = (
        0.195 - 0.304 * answer,
        -0.258 + 0.035 * sin(4 * t),
        1.291 + 0.014 * sin(5 * t),
    )
    cards = _at(0.26, 0.247, 1.1 + 0.035 * sin(2.8 * t), yaw=-0.25, pitch=0.55)
    local_mic = _REPORTER[:3, :3].T @ mic[:3, :3]
    hands = (_REPORTER[:3, :3].T @ (mic[:3, 3] - _REPORTER[:3, 3]), cards[:3, 3])
    reporter = _pose(
        personal_time("interview/reporter", now),
        hands,
        0.22 + 0.50 * answer + 0.072 * sin(3 * t) + 0.38 * host.yaw * answer,
        nod * (1 - answer) + host.pitch * answer,
        twist=0.15 * answer,
        wrists=(local_mic, cards[:3, :3]),
    )
    yield from _person("reporter", _REPORTER, reporter)
    yield _prop("microphone", _microphone(), mic)
    yield _prop("cards", _notes(), _REPORTER @ cards)
    belt = _point(_REPORTER @ reporter["torso"], (-0.146, 0.15, 0.104))
    yield from _lead(_point(mic, (0, 0, -0.12)), belt, 0.36, 0.005)

    # The engineer listens to the headset, then illustrates the answer.
    talk = answer * (0.66 + 0.34 * sin(5.83 * t))
    view = -0.72 + 0.18 * answer + 0.08 * sin(t * 2.54)
    view += 0.42 * listen.yaw * (1 - answer)
    tilt = listen.pitch * (1 - answer) + nod * answer
    if phase in ("RED", "FINISH"):
        tilt -= 0.12 if phase == "RED" else -0.06
    guest = _pose(
        personal_time(guest_key, now),
        ((-0.28, 0.22 + 0.157 * talk, 1.08 + 0.22 * talk), (0.282, 0.145, 0.91)),
        view,
        tilt,
        twist=-0.1 * answer,
    )
    guest["wire"] = crew_rig._bone(
        _point(guest["torso"], wall_people._PLUG),
        _point(guest["head"], wall_people._CUP),
        0.18,
    )
    yield from _person("engineer", _GUEST, guest, team_for(number))

    # Aim the lens between chin and collar. Both hands stay on the controls
    # as the camera pans with the microphone across the two speakers.
    at = _point(_REPORTER @ reporter["head"], (0, 0.084, -0.045))
    to = _point(_GUEST @ guest["head"], (0, 0.084, -0.045))
    origin = (0.213, 0.07, 1.56 + 0.004 * cos(3.7 * t))
    target = at + (to - at) * answer
    dx, dy, dz = _CAMERA[:3, :3].T @ (target - _point(_CAMERA, origin))
    pan = atan2(-dx, dy)
    camera = _at(*origin, pan, atan2(dz, hypot(dx, dy)))
    grips = [
        _point(camera, p) for p in ((-0.051, 0.304, -0.083), (0.112, 0.205, -0.041))
    ]
    operator = _pose(
        personal_time("interview/camera", now),
        grips,
        pan,
        -0.04,
        twist=pan * 0.5,
        lean=0.115,
    )
    yield from _person("camera", _CAMERA, operator)
    yield _prop("camera", _camera(), _CAMERA @ camera)

    # The pole pivots between two planted grips. Keep the windscreen clear of
    # the pair as the sound operator angles the microphone towards the guest.
    boom = _at(
        0,
        0.319,
        1.807 + 0.022 * sin(2.16 * t),
        1.34 - 0.079 * answer,
        0.233 + 0.019 * sin(2.84 * t),
    )
    hands = [_point(boom, (0, s, 0)) for s in (0.344, -0.344)]
    wr = (boom @ rotation(x=-pi / 2))[:3, :3]
    watch = idle("interview/boom", now)
    sound = _pose(
        personal_time("interview/boom", now),
        hands,
        0.89 + 0.13 * answer + watch.yaw * 0.6,
        0.19 + watch.pitch,
        lean=0.017,
        wrists=(wr, wr),
    )
    yield from _person("sound", _SOUND, sound)
    yield _prop("boom", _boom(), _SOUND @ boom)

    cable = idle("interview/cable", now)
    feed = 0.084 * sin(2.7 * t) * (1 - 0.85 * cable.strength)
    assistant = _pose(
        personal_time("interview/cable", now),
        ((-0.25, 0.27, 1.18 - feed), (0.215, 0.37, 1.18 + feed)),
        0.18 + cable.yaw,
        -0.28 + cable.pitch,
    )
    yield from _person("assistant", _ASSISTANT, assistant)
    yield _prop("reel", _reel(), _DRUM)
    hand_a = _point(_ASSISTANT @ assistant["left_hand"], (0, 0, 0))
    hand_b = _point(_ASSISTANT @ assistant["right_hand"], (0, 0, 0))
    yield from _lead(_point(_CAMERA @ camera, (0, -0.388, 0)), hand_b, 0.41)
    yield from _lead(hand_b, hand_a, 0.88)
    yield from _lead(hand_a, _point(_DRUM, (0, -0.18, 0.28)), 0.11)
