"""Adelaide grid marshal, with a reversible seconds board or a delayed start."""

from functools import lru_cache
from math import cos, pi, sin

from . import crew_rig
from .car_mesh import _Mesh
from .crew_motion import _at, _point, _shoe, ease
from .livery_1989 import lettering
from .scene3d import rotation
from .trackside_idle import idle, personal_time

_INK, _WHITE, _YELLOW, _RED = 0x10171E, 0xFFF9E8, 0xFFCE21, 0xD92A1F
_RIM, _GRIP = 0xA0A8AC, 0.497
_SIDES = (-1, 1)


def _art(m, side, stalled):
    # The plate flips around X. Paint the reverse face upside down so it
    # reads left to right from the cockpit after a half revolution. The
    # fixed delayed-start board can be read from both directions at once.
    sx, sz = (side, 1) if stalled else (1, side)
    normal = (0, side, 0)

    def paint(ink, points, y=0.018):
        m.face(
            ink,
            [(sx * x, side * y, sz * z) for x, z in points],
            0.08,
            [normal] * len(points),
        )

    def bar(x, z, w, h, ink, y=0.018):
        a, b = w / 2, h / 2
        paint(ink, ((x - a, z - b), (x + a, z - b), (x + a, z + b), (x - a, z + b)), y)

    def label(word, x, z, w, h, ink):
        def point(u, v):
            return sx * (x + u * w), side * 0.02, sz * (z + v * h)

        lettering(m, word, ink, point, normal, slant=0)

    if stalled:
        bar(0, 0.115, 0.818, 0.256, _RED, 0.016)
        bar(0, -0.128, 0.818, 0.23, _YELLOW, 0.016)
        label("START", 0, 0.116, 0.566, 0.17, _WHITE)
        label("DELA", -0.155, -0.125, 0.394, 0.154, _INK)
        label("ED", 0.258, -0.125, 0.188, 0.154, _INK)
        # The tyre stencils lack a Y. Join the branches to the vertical stem.
        for s in _SIDES:
            paint(
                _INK,
                [
                    (0.103 + s * u, v)
                    for u, v in (
                        (0, -0.106),
                        (0.021, -0.048),
                        (0.045, -0.048),
                        (0.011, -0.141),
                    )
                ],
            )
        bar(0.103, -0.156, 0.024, 0.092, _INK)
        return

    paper, ink = (_INK, _WHITE) if side > 0 else (_YELLOW, _INK)
    bar(0, 0, 0.818, 0.486, paper, 0.016)
    bar(0.267, -0.125, 0.229, 0.144, _YELLOW if side > 0 else _INK)
    label("SEC", 0.267, -0.125, 0.195, 0.094, _INK if side > 0 else _WHITE)
    # Condensed numerals, with a heavy foot and a sloping flag on the one.
    for x, digit in zip((-0.258, -0.001), "30" if side > 0 else "15", strict=True):
        if digit == "1":
            bar(x, 0, 0.067, 0.384, ink)
            bar(x, -0.161, 0.189, 0.062, ink)
            paint(
                ink,
                (
                    (x - 0.0335, 0.111),
                    (x - 0.094, 0.063),
                    (x - 0.094, 0.138),
                    (x - 0.0335, 0.192),
                ),
            )
            continue
        for z in (-0.161, 0.161):
            bar(x, z, 0.209, 0.062, ink)
        if digit != "0":
            bar(x, 0, 0.209, 0.062, ink)
        for s in _SIDES:
            if digit == "0":
                bar(x + 0.0735 * s, 0, 0.062, 0.26, ink)
            else:
                dx = -0.0735 if digit == "5" and s > 0 else 0.0735
                bar(x + dx, 0.0805 * s, 0.062, 0.099, ink)


@lru_cache(maxsize=2)
def _plate(stalled):
    m = _Mesh()
    m.box((0, 0, 0), (0.842, 0.026, 0.51), _INK)
    for s in _SIDES:
        m.box((0, 0, s * 0.25), (0.843, 0.039, 0.012), _RIM)
        m.box((s * 0.416, 0, 0), (0.012, 0.039, 0.489), _RIM)
        for z in (-0.219, 0.219):
            x = 0.389 * s
            m.rod((x, -0.021, z), (x, 0.021, z), 0.008, _RIM, caps=True)
        _art(m, s, stalled)
    return m.finish()


@lru_cache(maxsize=1)
def _handles():
    m = _Mesh()
    for s in _SIDES:
        x = _GRIP * s
        m.rod((x, 0, 0), (0.41 * s, 0, 0), 0.013, _RIM, n=10)
        m.rod((0.422 * s, 0, 0), (0.446 * s, 0, 0), 0.028, _INK, n=10, caps=True)
        m.rod((x, 0, -0.108), (x, 0, 0.108), 0.021, _RIM, n=10, caps=True)
        m.rod((x, 0, -0.088), (x, 0, 0.088), 0.024, _INK, n=10, shine=0.12, caps=True)
    return m.finish()


def _exit(age):
    """Open the right foot first, then take alternating steps towards +Y."""
    # The boot positions stay fixed on the asphalt through each stance,
    # including the quarter turn. Solve them back into the pelvis frame.
    step_time, speed = 0.36, 1.63
    stride = step_time * speed
    moving = max(0, age - 0.15)
    ramp = min(step_time, moving)
    travel = (0.5 * ramp**2 / step_time + moving - ramp) * speed
    turn = ease(age, 0, 0.62)
    root = _at(4, travel, yaw=(1 - turn) * pi / 2)
    inverse = rotation((turn - 1) * pi / 2)
    inverse[:3, 3] = -inverse[:3, :3] @ root[:3, 3]
    phase = max(0, age) / step_time
    step = int(phase)
    u = phase - step
    feet = []
    for s in _SIDES:
        swinging = s == (1 if step % 2 == 0 else -1)
        landing = step if swinging else step - 1
        target = stride * (landing + 0.60)
        f = ease(u, 0, 1) if swinging else float(landing >= 0)
        lift = sin(pi * f)
        if landing < 2:
            y = 0.17 * s
            yaw = pi / 2 - 0.11 * s
        else:
            y, yaw = target - 2 * stride, -s * 0.054
        foot = _shoe(
            4 + 0.112 * s,
            y + (target - y) * f,
            yaw + (-s * 0.054 - yaw) * f,
            0.32 * lift * (1 - f),
            0.097 * lift,
        )
        feet.append(inverse @ foot)
    return root, feet, turn, phase


def sample(t, stalled=False, number=7):
    """Return bones and two reusable board parts in the starting car's frame."""
    age = t - (6 if stalled else 9)
    root, feet, turn, phase = _exit(age)
    flip = 0 if stalled else ease(t, 4.08, 4.92)
    reach = sin(pi * flip)
    sway = sin(phase * pi)
    bob = turn * (0.054 * sway**2 - 0.061)
    key = f"grid/{number}/board"
    rest = idle(key, t)
    clock = personal_time(key, t)
    breath = 0.012 * sin(2.6 * clock)
    hips = (rest.shift * (1 - turn) - 0.024 * sway, 0, 0.913 + bob)
    # Extend the elbows to give the rotating panel room to clear the chest.
    board = rotation(
        0.049 * sway, y=0.021 * sin(3.31 * clock), x=0.016 * cos(clock) - 0.24 * turn
    )
    board[:3, 3] = (
        hips[0],
        0.403 + 0.119 * reach - 0.087 * turn,
        1.187 + breath + bob * 0.65 + 0.082 * reach - 0.172 * turn,
    )
    hands = [_point(board, (s * _GRIP, 0, 0)) for s in _SIDES]
    glance = ease(age, -0.36, 0.23) - turn
    yaw = rest.yaw * (1 - turn) - 0.86 * glance
    pitch = -0.092 + rest.pitch * (1 - turn) - 0.23 * reach
    pose = crew_rig.pose(
        "chief",
        hips,
        0.048 + 0.079 * turn,
        yaw,
        pitch,
        feet,
        hands,
        wrists=[(board @ rotation(-s * 0.32))[:3, :3] for s in _SIDES],
        twist=0.068 * sway,
        pelvis=-0.109 * sway,
    )
    grip = root @ board
    return {key: root @ m for key, m in pose.items()}, (
        (("grid handles",), _handles(), grip),
        (("grid sign", stalled), _plate(stalled), grip @ rotation(x=pi * flip)),
    )
