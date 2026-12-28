"""Adelaide press room. The guest list is the race's actual finishing order."""

from functools import lru_cache
from math import cos, pi, sin

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from .car_1989_mesh import _number
from .car_mesh import _Mesh
from .constructors_1989 import team_for
from .crew_motion import _at, ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, METAL, Uniform
from .livery_1989 import _LABELS, lettering
from .race_officials import _palm
from .scene3d import rotation
from .tower_mesh import BLUE, GOLD, NAVY, RED, WHITE, _checks, _label

_SEATS = (0, -1.08, 1.08)
_HOST = -2.16
_BACK = -0.372
_OAK = 0x995732
_PAPER = 0xFFF6DA
_INTERVAL = 6.0

# Centre the winner between second and third. The two reporters sit along
# the edges of the wide shot, leaving a clear line to the rostrum.
SHOTS = (
    ((-0.49, -0.06, 1.12), (-0.12, 5.55, 1.01), 5.82),
    *(((x, -0.04, 1.062), (-0.38 - 0.3 * x, 1.94, 0.18), 1.63) for x in _SEATS),
    ((_HOST, -0.04, 1.064), (-0.18, 1.94, 0.16), 1.66),
)


def speaker(now, numbers):
    """Two seconds for the question, then four seconds to answer."""
    if not numbers or now % _INTERVAL < 2:
        return None
    return numbers[int(now // _INTERVAL) % min(3, len(numbers))]


def _logo(m, x, y, z, height, ink=WHITE):
    _label(m, "GP", (x - 0.35 * height, y, z), 1.89 * height, height, ink)
    # Raked numeral matching the slant of the GP stencil.
    for points in (
        ((0.89, -0.5), (1.18, -0.5), (1.30, 0.5), (1.01, 0.5)),
        ((0.73, 0.11), (1.0, 0.25), (1.01, 0.5), (0.76, 0.37)),
    ):
        m.face(
            ink,
            [(x + u * height, y, z + v * height) for u, v in points],
            0.2,
            [(0, 1, 0)] * 4,
        )


def _chair(m, x, y, facing):
    m.box((x, y, 0.409), (0.482, 0.45, 0.095), NAVY)
    m.box((x, y - 0.244 * facing, 0.734), (0.47, 0.073, 0.442), NAVY)
    for sign in (-1, 1):
        for side in (-1, 1):
            dx = sign * 0.207
            top = 0.88 if side == -facing else 0.39
            m.rod(
                (x + dx, y + side * 0.249, 0),
                (x + dx, y + side * 0.222, top),
                0.017,
                METAL,
            )


@lru_cache(maxsize=1)
def _room():
    m = _Mesh()
    m.box((0, 0, -0.067), (9.1, 5.96, 0.134), 0x384A65)
    m.box((0, -1.33, 1.57), (9.1, 0.15, 3.14), NAVY)
    for sign in (-1, 1):
        m.box((sign * 4.46, 0.8, 1.57), (0.12, 4.35, 3.14), 0x324862)
        for i in range(10):
            m.box(
                (sign * (3.5 + 0.092 * i), -1.075, 1.54),
                (0.085, 0.151, 3.08),
                0x631E30 if i % 2 else 0x8E2A37,
            )
    # Fabric sponsor wall, alternating screen-printed tiles and a gold hairline.
    for i in range(-4, 5):
        for j in range(5):
            x, z = 0.752 * i, 0.791 + 0.235 * j
            light = (i + j) % 2 == 0
            m.box((x, -1.225, z), (0.744, 0.04, 0.229), WHITE if light else BLUE)
            if not light:
                _label(m, "EDS", (x, -1.20, z), 0.395, 0.121, WHITE)
    for z in (1.90, 2.38):
        m.box((0, -1.21, z), (6.83, 0.062, 0.021), GOLD)
    _label(m, "ADELAIDE", (-0.06, -1.195, 2.14), 2.12, 0.242)
    for s in (-1, 1):
        _checks(m, s * 1.71, -1.20, 2.14, 0.088)
        _logo(m, s * 2.62, -1.20, 2.14, 0.214)
    # Timber-edged head table and pleated cloth.
    m.box((-0.54, 0.31, 0.763), (4.62, 0.45, 0.062), _OAK)
    m.box((-0.54, 0.31, 0.797), (4.6, 0.446, 0.006), 0x2D4263)
    for x in (-2.746, 1.666):
        m.box((x, 0.30, 0.37), (0.056, 0.404, 0.74), _OAK)
    for i in range(72):
        m.box(
            (-2.793 + 0.0635 * i, 0.485, 0.378),
            (0.064, 0.04, 0.711),
            0x20396E if i % 2 else NAVY,
        )
    m.box((-0.54, 0.516, 0.413), (3.01, 0.032, 0.385), BLUE)
    _logo(m, -1.54, 0.54, 0.413, 0.197)
    _label(m, "PRESS", (-0.847, 0.54, 0.413), 0.573, 0.119)
    _label(m, "CONFERENCE", (0.151, 0.54, 0.413), 1.21, 0.119)
    # Press bench and two shorthand pads, with a cassette recorder between them.
    m.box((-0.5, 1.575, 0.766), (3.28, 0.419, 0.068), _OAK)
    for x in (-2.03, 1.03):
        m.box((x, 1.575, 0.37), (0.071, 0.375, 0.74), _OAK)
    for x in (-1.76, 0.76):
        _chair(m, x, 2.23, -1)
        m.box((x, 1.611, 0.807), (0.35, 0.328, 0.014), _PAPER)
        for k in range(10):
            m.box((x, 1.465 + k * 0.032, 0.815), (0.307, 0.003, 0.001), 0x88A0BC)
    m.box((-0.4, 1.653, 0.831), (0.275, 0.171, 0.062), INK)
    m.box((-0.4, 1.66, 0.864), (0.15, 0.084, 0.005), METAL)
    for s in (-1, 1):
        x = -0.4 + s * 0.034
        m.rod((x, 1.66, 0.864), (x, 1.66, 0.868), 0.014, INK, n=10, caps=True)
    for j in range(5):
        m.box(
            (-0.48 + 0.041 * j, 1.722, 0.858),
            (0.036, 0.024, 0.013),
            METAL if j else RED,
        )
    return m.finish()


@lru_cache(maxsize=27)
def _station(number):
    m = _Mesh()
    _chair(m, 0, _BACK, 1)
    # Weighted gooseneck and foam windshield. The red tally is a separate part.
    m.box((0.305, 0.356, 0.827), (0.129, 0.166, 0.054), INK)
    m.rod((0.30, 0.352, 0.85), (0.296, 0.352, 1.023), 0.011, METAL, n=9)
    m.rod((0.296, 0.352, 1.023), (0.163, 0.10, 1.173), 0.011, INK, n=9)
    m.rod((0.197, 0.162, 1.136), (0.155, 0.082, 1.184), 0.025, METAL, n=10)
    m.ball((0.145, 0.062, 1.195), (0.039, 0.048, 0.04), INK, n=12, m=7)
    m.rod((0.305, 0.437, 0.831), (0.313, 0.456, 0.799), 0.006, INK)
    # Water bottle with narrow neck, paper label and cap.
    for bottom, top, r, c in (
        (0.8, 0.964, 0.038, 0x047574),
        (0.845, 0.919, 0.040, WHITE),
        (0.964, 1.021, 0.022, 0x047574),
        (1.019, 1.049, 0.025, RED),
    ):
        m.rod((-0.356, 0.249, bottom), (-0.356, 0.249, top), r, c, n=12, caps=True)
    m.box((-0.356, 0.289, 0.883), (0.063, 0.005, 0.022), BLUE)
    m.box((0, 0.457, 0.866), (0.476, 0.045, 0.132), WHITE)
    if number:
        team = team_for(number)
        m.box((0, 0.481, 0.812), (0.475, 0.006, 0.021), team.base)
        m.box((-0.152, 0.481, 0.874), (0.139, 0.006, 0.102), NAVY)
        _number(
            m,
            number,
            lambda u, v: (-0.152 + 0.094 * u, 0.486, 0.874 + 0.075 * v),
            WHITE,
            (0, 1, 0),
        )
        _label(m, _LABELS[team.code][0], (0.073, 0.482, 0.875), 0.253, 0.056, NAVY)
    else:
        _label(m, "PRESS", (0, 0.482, 0.87), 0.315, 0.064, BLUE)
        m.box((0, 0.23, 0.805), (0.33, 0.253, 0.01), _PAPER)
    return m.finish()


def _uniform(number):
    if number > 0:
        team = team_for(number)
        colours = Uniform(team.base, team.trim, trousers=team.base, long_sleeves=True)
        face = Head(
            (0xE39D72, 0xA55B39, 0xD79268, 0xEDB380, 0x985539)[number % 5],
            (0x38201A, 0x6B4329, 0x272026, 0x9B673B)[number % 4],
            57 + number % 14,
            part=1 if number % 2 else -1,
            cap=0,
            moustache=number % 4 == 1,
            nose=120 + number % 12,
            brow=138 + number % 8,
        )
    elif number == 0:
        face = Head(0xD59466, 0x938881, 67, cap=0, moustache=True, headset=True)
        colours = Uniform(
            0xC4D9E0, BLUE, yoke=0xC4D9E0, trousers=NAVY, long_sleeves=True
        )
    else:
        face = Head(
            0xB57349 if number == -1 else 0xECA373,
            0x341D1C if number == -1 else 0x935B3D,
            cap=0,
        )
        colours = Uniform(0xDAAF76 if number == -1 else 0x478890, NAVY)
    return face, colours


def _patches(m, number):
    if number > 0:
        team = team_for(number)
        m.box((0, 0.146, 0.402), (0.237, 0.01, 0.077), WHITE)
        _label(m, _LABELS[team.code][0], (0, 0.153, 0.401), 0.209, 0.05, NAVY)
        for sign in (-1, 1):
            m.box((sign * 0.131, 0, 0.54), (0.071, 0.096, 0.024), team.trim)
            m.box((sign * 0.094, 0.143, 0.298), (0.086, 0.006, 0.052), WHITE)
            _label(m, "EDS", (sign * 0.094, 0.149, 0.297), 0.067, 0.023, NAVY)
    elif number == 0:
        m.box((0, 0.15, 0.381), (0.051, 0.017, 0.226), 0x9F2036)
        m.box((0, 0.157, 0.443), (0.052, 0.025, 0.031), 0xC0303A)
        m.box((-0.093, 0.154, 0.364), (0.115, 0.017, 0.106), NAVY)
        _logo(m, -0.093, 0.165, 0.38, 0.03)
    else:
        m.box((0, -0.145, 0.395), (0.267, 0.01, 0.082), NAVY)
        lettering(
            m,
            "PRESS",
            WHITE,
            lambda u, v: (-0.207 * u, -0.152, 0.393 + 0.044 * v),
            (0, -1, 0),
        )


@lru_cache(maxsize=29)
def _person(number):
    head, kit = _uniform(number)
    torso, arm, sleeve = _Mesh(), _Mesh(), _Mesh()
    torso.vertices.extend(human._shirt(kit, head.skin, lambda m: _patches(m, number)))
    torso.ball((0, 0, 0), (0.188, 0.132, 0.123), kit.trousers)
    human._limb(
        torso,
        (0, 0, 0.517),
        (0, 0.012, 0.668),
        [(0, 0.071, head.skin), (1, 0.059, head.skin)],
    )
    human._upper_arm(arm, np.zeros(3), (0, rig.UPPER_ARM, 0), head.skin, kit)
    human._limb(
        sleeve,
        (0, 0, 0),
        (0, rig.FOREARM, 0),
        [
            (0, 0.064, kit.shirt),
            (0.21, 0.07, kit.shirt),
            (0.65, 0.051, kit.shirt),
            (0.74, 0.048, kit.trim),
            (0.84, 0.041, kit.shirt),
            (0.85, 0.038, head.skin),
            (1, 0.029, head.skin),
        ]
        if kit.long_sleeves
        else [
            (0, 0.051, head.skin),
            (0.25, 0.06, head.skin),
            (0.85, 0.034, head.skin),
            (1, 0.028, head.skin),
        ],
    )
    # Seated legs stay still, including on cuts to an earlier question.
    shin, thigh, shoe = _Mesh(), _Mesh(), _Mesh()
    human._shoe(shoe, (0, 0), 0, 0, kit.shoes)
    human._shin(shin, (0, rig.SHIN, 0), (0, 0, 0), kit)
    human._thigh(thigh, (0, rig.THIGH, 0), (0, 0, 0), kit)
    legs = _Mesh()
    rest = _pose(number, 0, 0, False, False)
    for side in ("left_", "right_"):
        for name, mesh in (("shoe", shoe), ("shin", shin), ("thigh", thigh)):
            bone = rest[side + name]
            legs.vertices.extend(human.move(mesh.finish(), bone[:3, 3], bone[:3, :3]))
    return {
        "legs": legs.finish(),
        "head": head_mesh(head),
        "torso": torso.finish(),
        "left_upper_arm": arm.finish(),
        "right_upper_arm": arm.finish(),
        "left_forearm": sleeve.finish(),
        "right_forearm": sleeve.finish(),
        "left_hand": _palm(2, -1, head.skin),
        "right_hand": _palm(1 if number < 0 else 2, 1, head.skin),
    }


def _pose(number, now, x, turn, report):
    """Turn to the speaker. Exchange a raised hand for shorthand as the answer begins."""
    t = now + number * 1.25
    age = now % _INTERVAL
    question = ease(age, 0, 0.32) - ease(age, 1.53, 2)
    answer = ease(age, 2, 2.48) - ease(age, 5.46, 6)
    talk = (question if number == 0 else answer) if turn else 0
    lean = 0.122 + 0.084 * talk + 0.019 * cos(2.52 * t)
    pitch = -0.054 + 0.046 * sin(2.85 * t) + 0.046 * talk * sin(10.3 * t)
    yaw = 0.128 * sin(2.23 * t)
    wrists = [rotation(), rotation()]
    if number < 0:
        ask = question if report else 0
        pitch -= 0.69 * (1 - ask)
        yaw -= 0.28 * x
        lean = 0.12 + 0.008 * cos(t)
        hands = (
            (-0.131 - 0.162 * ask, 0.518 - 0.218 * ask, 0.851 + 0.751 * ask),
            (
                0.067 + 0.045 * sin(t * 2.8),
                0.505 + 0.031 * sin(t * 7.1),
                0.868 + 0.003 * sin(35 * t),
            ),
        )
        wrists[0] = rotation(x=1.51 * ask)
    else:
        host = number == 0
        yaw += -0.42 if host else 0.48 * question + 0.32 * x * answer * (1 - talk)
        if not host:
            yaw += talk * (0.18 + 0.17 * sin(3 * t))
        # Hand off the question, explain with both palms, point along the
        # table or draw a corner in the air. Break up the motion with pauses.
        gesture = talk * (0.65 + 0.34 * sin(4.31 * t))
        left, right = 0, 0
        if host:
            right = question
        elif x == 0:
            left = talk * (0.72 + 0.21 * sin(t * 2.91))
            right = gesture
        elif x < 0:
            right = gesture * 0.83
        else:
            left = gesture
        hands = (
            (
                -0.127 - 0.14 * left,
                0.51 - 0.054 * left,
                0.86 + (0.21 if x else 0.139) * left,
            ),
            (
                0.112 + 0.028 * sin(t) + 0.078 * right,
                0.50 - 0.149 * right,
                0.86 + 0.018 * cos(t * 2.74) ** 6 + 0.153 * right,
            ),
        )
        wrists[0] = rotation(-0.22 * left, y=-2.42 * left, x=0.35 * left)
        wrists[1] = rotation(-0.86 * right, y=2.17 * right, x=0.49 * right)
    feet = [_at(side * 0.144, 0.412) for side in (-1, 1)]
    return rig.pose(
        "gun",
        (0, 0, 0.574),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        twist=yaw * 0.131,
        wrists=[m[:3, :3] for m in wrists],
    )


@lru_cache(maxsize=1)
def _mouth():
    m = _Mesh()
    m.ball((0, 0, 0), (0.021, 0.004, 0.009), 0x44242A, n=9, m=5)
    return m.finish()


@lru_cache(maxsize=1)
def _tally():
    m = _Mesh()
    m.box((0.304, 0.429, 0.849), (0.064, 0.025, 0.019), RED)
    return m.finish()


def parts(now, numbers):
    """Host 0 and reporters -1/-2 are internal actor IDs, never race entries."""
    numbers = numbers[:3]
    if not numbers:
        return
    yield ("press", "room"), _room(), rotation()
    active = speaker(now, numbers)
    queue = int(now // _INTERVAL)
    actors = [(0, _HOST), *zip(numbers, _SEATS, strict=False), (-1, -1.76), (-2, 0.76)]
    for number, x in actors:
        report = number == -1 - queue % 2
        turn = number == 0 or number == numbers[queue % len(numbers)]
        if number >= 0:
            base = _at(x, _BACK)
            yield ("press", "station", number), _station(number), _at(x, 0)
            if number == (active or 0):
                yield ("press", "light"), _tally(), _at(x, 0)
        else:
            base = _at(x, 2.23, yaw=pi)
        pose = _pose(number, now, x, turn, report)
        for bone, data in _person(number).items():
            matrix = base if bone == "legs" else base @ pose[bone]
            yield ("press", number, bone), data, matrix
