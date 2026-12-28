"""Max Rowe and Eva Kent in the GP1 commentary box above the pit straight."""

from functools import lru_cache
from math import cos, sin

import numpy as np

from . import crew_rig
from . import human_mesh as human
from .car_mesh import _Mesh
from .crew_motion import _at, ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, METAL, Uniform
from .media_control import _type
from .media_press import _chair, _logo
from .race_officials import _palm
from .scene3d import rotation
from .tower_mesh import BLUE, GOLD, NAVY, RED, WHITE, _checks, _label

SHOTS = (
    ((0, 0.02, 1.19), (0.17, 4.74, 0.61), 3.26),
    ((-0.544, 0.09, 1.19), (0.65, 2.29, 0.17), 1.37),
    ((0.544, 0.09, 1.19), (-0.65, 2.29, 0.17), 1.37),
)
_SEATS = (-0.565, 0.565)
_HEADS = (
    Head(
        0xE69E6F,
        0x897368,
        71,
        cap=0,
        headset=True,
        microphone=True,
        moustache=True,
        trim=GOLD,
    ),
    Head(
        0xB86C45,
        0x422623,
        54,
        cap=0,
        headset=True,
        microphone=True,
        part=-1,
        trim=RED,
        brow=136,
        nose=116,
    ),
)
_BLUE = 0x17345E
_OAK = 0xA46131
_AQUA = 0x79EFE4


@lru_cache(maxsize=1)
def _room():
    m = _Mesh()
    m.box((0, 0, -0.04), (5.6, 4, 0.08), INK)
    m.box((0, -1.17, 1.3), (5.6, 0.10, 2.6), _BLUE)
    for s in (-1, 1):
        m.box((s * 2.71, 0, 1.25), (0.13, 2.4, 2.5), NAVY)
        for i in range(9):
            m.box(
                (s * (1.06 + i * 0.187), -1.105, 1.28), (0.114, 0.079, 2.52), 0x24466A
            )
    for z, h, c in (
        (0.97, 0.017, GOLD),
        (1.035, 0.045, RED),
        (1.902, 0.036, WHITE),
        (1.96, 0.018, GOLD),
    ):
        m.box((0, -1.03, z), (5.39, 0.016, h), c)
    _checks(m, -1.22, -1.005, 1.645, 0.066)
    _checks(m, 1.22, -1.005, 1.645, 0.066)
    _logo(m, 0, -1.086, 1.68, 0.211)
    _label(m, "ADELAIDE", (0, -1.091, 1.448), 0.714, 0.086, GOLD)
    for i, x in enumerate(_SEATS):
        _chair(m, x, 0, 1)
        # Running order sheets and biro, two ceramic coffee mugs.
        m.box((x, 0.437, 0.784), (0.349, 0.254, 0.009), BLUE)
        m.box((x, 0.439, 0.790), (0.326, 0.238, 0.005), WHITE)
        for j in range(9):
            for offset, w in ((-0.096, 0.09), (-0.014, 0.048), (0.085, 0.082)):
                m.box((x + offset, 0.356 + j * 0.021, 0.793), (w, 0.003, 0.0008), INK)
        m.rod((x + 0.15, 0.49, 0.796), (x + 0.20, 0.365, 0.796), 0.006, RED, caps=True)
        gx = x + (-0.405 if i == 0 else 0.405)
        m.rod((gx, 0.4, 0.78), (gx, 0.4, 0.9), 0.055, WHITE, n=18, caps=True)
        m.rod((gx, 0.4, 0.901), (gx, 0.4, 0.902), 0.048, 0x3B1E13, n=18, caps=True)
        m.rod((gx, 0.4, 0.803), (gx, 0.4, 0.832), 0.056, BLUE, n=18)
        m.rod(
            (gx + 0.03, 0.4, 0.872), (gx + 0.093, 0.4, 0.872), 0.009, WHITE, caps=True
        )
        m.rod(
            (gx + 0.093, 0.4, 0.872), (gx + 0.093, 0.4, 0.813), 0.009, WHITE, caps=True
        )
        m.rod((gx + 0.093, 0.4, 0.813), (gx + 0.03, 0.4, 0.813), 0.009, WHITE)
        # Headset return volume and individual red tally lamps.
        m.box((x, 0.628, 0.813), (0.328, 0.08, 0.072), INK)
        for j in range(3):
            a = x - 0.119 + j * 0.04
            m.rod((a, 0.662, 0.811), (a, 0.689, 0.811), 0.014, METAL, n=10, caps=True)
        _type(m, ("MAX ROWE", "EVA KENT")[i], x, 0.733, 0.665, 0.042)
    m.box((0, 0.484, 0.747), (3.3, 0.494, 0.065), _OAK)
    m.box((0, 0.695, 0.364), (3.273, 0.065, 0.724), NAVY)
    m.box((0, 0.729, 0.566), (3.273, 0.009, 0.011), GOLD)
    # A red mic-live box and a separate three-row timing terminal.
    m.box((0, -1.015, 1.239), (0.61, 0.104, 0.202), INK)
    m.box((0, -0.952, 1.239), (0.573, 0.024, 0.167), 0xD92C27)
    _type(m, "ON AIR", 0, -0.938, 1.243, 0.085)
    m.box((0, 0.488, 0.946), (0.379, 0.218, 0.319), 0x6A7686)
    m.box((0, 0.601, 0.946), (0.35, 0.014, 0.295), INK)
    for i in range(3):
        _type(m, f"P{i + 1}", -0.082, 0.612, 1.03 - 0.081 * i, 0.046, _AQUA)
    return m.finish()


@lru_cache(maxsize=2)
def _kit(i):
    head = _HEADS[i]
    main = 0x99C6DB if i == 0 else 0xEFD58C
    uniform = Uniform(main, NAVY, yoke=main, trousers=NAVY)

    def badge(m):
        m.box((-0.091, 0.151, 0.346), (0.108, 0.008, 0.075), _BLUE)
        _logo(m, -0.091, 0.157, 0.349, 0.032)
        if not i:
            m.box((0, 0.154, 0.368), (0.055, 0.008, 0.236), 0x9D2831)
            m.box((0, 0.154, 0.471), (0.062, 0.022, 0.041), 0xC43F38)

    torso, upper, lower = _Mesh(), _Mesh(), _Mesh()
    torso.vertices.extend(human._shirt(uniform, head.skin, badge))
    human._limb(
        torso,
        (0, 0, 0.507),
        (0, 0.018, 0.67),
        [(0, 0.069, head.skin), (1, 0.055, head.skin)],
    )
    human._upper_arm(upper, np.zeros(3), (0, crew_rig.UPPER_ARM, 0), head.skin, uniform)
    human._limb(
        lower,
        (0, 0, 0),
        (0, crew_rig.FOREARM, 0),
        [(0, 0.055, head.skin), (0.29, 0.059, head.skin), (1, 0.03, head.skin)],
    )
    upper, lower = upper.finish(), lower.finish()
    face = head_mesh(head)
    if i:
        hair = _Mesh()
        hair.ball((0, -0.093, 0.075), (0.102, 0.066, 0.133), head.hair, n=12)
        hair.ball((0, -0.149, 0.114), (0.067, 0.07, 0.067), head.hair, n=12)
        face = np.vstack((face, hair.finish()))
    kit = {"torso": torso.finish(), "head": face}
    for s, prefix in ((-1, "left_"), (1, "right_")):
        kit[prefix + "upper_arm"] = upper
        kit[prefix + "forearm"] = lower
        kit[prefix + "hand"] = _palm(2, s, head.skin)
    return kit


def _pose(i, t):
    # Rowe calls the action, Kent responds four seconds later. They look
    # across at the handover and down to the timing sheet between calls.
    age = (t - 4 * i) % 8
    s = 1 - 2 * i
    talking = ease(age, 0, 0.38) - ease(age, 3.27, 3.96)
    listen = ease(age, 4.07, 4.78) - ease(age, 5.68, 6.27)
    notes = ease(age, 5.92, 6.5) - ease(age, 7.25, 7.94)
    glance = ease(age, 2.68, 3.37) - ease(age, 4.94, 5.81)
    yaw = -s * (0.11 + 0.586 * glance) + 0.093 * sin(2 * t)
    pitch = (
        -0.075 - 0.606 * notes + 0.056 * cos(1.98 * t) + 0.044 * sin(8.2 * t) * talking
    )
    lean = 0.118 + 0.166 * notes + 0.023 * sin(2.8 * t)
    hips = (0, 0, 0.554)
    ear = (
        hips
        + rotation(x=-lean)[:3, :3] @ (0, 0.038, 0.612)
        + rotation(yaw, x=pitch)[:3, :3] @ (-s * 0.161, 0, 0.11)
    )
    outer = np.array((-s * 0.262, 0.418, 0.82))
    outer += listen * (ear - outer)
    outer[0] -= s * 0.082 * sin(listen * 3.14159)
    beat = talking * (0.65 + 0.35 * sin(t * 6.52))
    inner = (s * (0.162 + 0.141 * beat), 0.43 + 0.068 * beat, 0.829 + 0.236 * beat)
    hands = [outer, inner]
    wrists = [rotation(y=-s * 1.28 * listen), rotation(-s * 0.62 * beat, x=0.73 * beat)]
    feet = [_at(sign * 0.135, 0.394) for sign in (-1, 1)]
    return crew_rig.pose(
        "gun",
        hips,
        lean,
        yaw,
        pitch,
        feet,
        hands[::s],
        wrists=[r[:3, :3] for r in wrists[::s]],
    )


@lru_cache(maxsize=26)
def _digits(n):
    m = _Mesh()
    _type(m, f"{n:02}", 0, 0, 0, 0.056, GOLD)
    return m.finish()


@lru_cache(maxsize=1)
def _tally():
    m = _Mesh()
    m.box((0, 0, 0), (0.106, 0.008, 0.031), RED)
    m.box((0, 0.005, 0), (0.089, 0.003, 0.019), 0xFFBE82)
    return m.finish()


def parts(now, numbers, phase):
    yield "box", _room(), rotation()
    for rank, n in enumerate(numbers):
        yield ("number", n), _digits(n), _at(0.082, 0.613, 1.03 - 0.081 * rank)
    for i, x in enumerate(_SEATS):
        base = _at(x, 0)
        bones = _pose(i, now)
        for name, vertices in _kit(i).items():
            yield (i, name), vertices, base @ bones[name]
        if i == int(now // 4) % 2:
            yield "tally", _tally(), _at(x + 0.067, 0.671, 0.815)
