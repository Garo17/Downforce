"""Corner-local retry and garage runner sampled from a wheel-nut delay."""

from functools import lru_cache
from math import cos, pi, sin, tau

import numpy as np

from . import crew_tools, pedestrian_mesh
from .car_mesh import _Mesh
from .crew_motion import Part, _at, _body, _point, _proportions, ease
from .scene3d import WHEEL_NAMES, rotation
from .vehicle import Car
from .wheel_jam import BACKUP, FETCH

_PASS = 0.84
_DOCK = 2.55
_GRIPS = ((-0.028, -0.277, -0.084), (0.020, -0.140, -0.055))


def at_corner(jam, index):
    if jam and jam.phase != "release" and jam.corner == WHEEL_NAMES[index]:
        return jam
    return None


def swapped(jam):
    return jam.phase == "backup" or (jam.phase == "fetch" and jam.progress >= _PASS)


def _station(jam):
    x = Car.FRONT if jam.corner[0] == "F" else -Car.REAR
    side = -1 if jam.corner[1] == "L" else 1
    return x, side


def _mix(a, b, t):
    return a + t * (b - a)


def camera(view, angle, tilt):
    """Push in on the stalled corner. Widen for the run from the garage."""
    jam = view.jam
    t = jam.progress
    x, side = _station(jam)
    w, h = view.size
    close = 1.0
    wide = 0.0
    if jam.phase == "retry":
        close = ease(t, 0, 0.27) - ease(t, 0.74, 1)
    elif jam.phase == "fetch":
        wide = 1 - ease(t, 0.35, 0.77)
    elif jam.phase == "backup":
        close = 1 - ease(t, 0.68, 1)
    elif jam.phase in ("decision", "release"):
        close = 0
    # Keep both the car and the open bay in shot as the runner sets off.
    # The far-side mechanic's head projects above the tool wall. Give
    # the runner extra headroom on that side while the camera turns.
    centre = (x, -2.03 if side < 0 else 1.36)
    scale = min(w / 4.75, h / 2.95)
    if wide:
        frame, _, _ = _route(view, t)
        rx, ry = frame[:2, 3]
        centre = (_mix(x, rx * 0.25, wide), _mix(centre[1], ry * 0.48, wide))
        scale = _mix(scale, min(w / 12, h / (6.8 + 0.55 * abs(ry))), wide)
    origin = tuple(_mix(a, b, close) for a, b in zip(view.origin, centre, strict=True))
    azimuth = (-0.74 if x > 0 else 0.74) * (1 - wide)
    return (origin, _mix(view.ppm, scale, close), _mix(angle, azimuth, close),
            _mix(tilt, 0.66, close))


def _offer(side, origin=0):
    # The old gun is on the left, the spare on the right. The runner holds
    # each by its handle and the mechanic takes the barrel in front of it.
    return np.array((0.335 * side, origin - 1.765, 1.035))


def attempt(jam, tool, size, lean, yaw, pitch, twist, *, origin=0):
    """Re-seat axially, take the impact through the shoulders, then call for help."""
    t = jam.progress
    passing = call = pull = load = 0
    if jam.phase in ("retry", "backup"):
        pull = ease(t, 0, 0.25) - ease(t, 0.25, 0.47)
        load = ease(t, 0.46, 0.51) - ease(t, 0.85, 0.97)
    else:
        call = 1.0
        if jam.phase == "fetch":
            passing = ease(t, 0.62, 0.795) - ease(t, 0.88, 1)
            call = 1 - ease(t, 0.56, 0.77)
    side = 1 if swapped(jam) else -1
    back = pull + 0.82 * call
    tool = tool.copy()
    tool[:3, 3] += (0.07 * side * back, -0.29 * back, 0.22 * back)
    tool[:3, 3] = _mix(tool[:3, 3], _offer(side, origin), passing)
    chatter = load * sin(12 * tau * t)
    tool = tool @ rotation(x=-0.35 * back, y=0.18 * chatter - 0.24 * back)
    hands = [_point(tool, grip) for grip in _GRIPS]
    for i, sign in enumerate((-1, 1)):
        palm = _offer(sign, origin) + (0, -0.14, -0.045)
        hands[i] = _mix(hands[i], palm, passing)
    raised = np.array((0.41 * size.arm, origin - 1.59, 1.38 * size.leg))
    hands[1] = _mix(hands[1], raised, call)
    lean -= 0.35 * back + 0.73 * passing + 0.036 * chatter
    yaw -= 0.81 * call + 0.59 * passing
    pitch += 0.29 * pull + 0.66 * call + 0.52 * passing
    twist += 0.18 * pull - 0.34 * call + 0.097 * chatter
    return tool, hands, lean, yaw, pitch, twist


@lru_cache(maxsize=1)
def _band():
    m = _Mesh()
    for start, end in ((-0.322, -0.252), (-0.196, -0.151)):
        m.rod((0, start, 0), (0, end, 0), 0.062, 0xFFB513, n=14, caps=True)
    return m.finish()


def sleeve(name, model):
    return Part(name + "/Backup sleeve", ("spare gun sleeve",), _band(), model)


@lru_cache(maxsize=1)
def _spare():
    m = _Mesh()
    crew_tools.wheel_gun(m)
    return m.finish()


def _route(view, t):
    """Round the tool wall at running speed and brake behind the kneeling gunner."""
    x, side = _station(view.jam)
    # Always cross ahead of the nose. A teammate can arrive in the rear
    # entrance during the run, and the gap between the jacks is narrow.
    front = x > 0 or side > 0
    direction = 1 if front else -1
    door = direction * 4.22
    radius = 0.72
    straight = 8.66 + side * _DOCK - radius
    turn = radius * pi / 2
    length = straight + turn + abs(door - x) - radius
    # Cover the long straight uniformly. Slow over the last footfall.
    u = min(1, max(0, t / 0.76))
    run = length * (u if u <= 0.9 else u - 5 * (u - 0.9)**2) / 0.95
    arc = min(pi / 2, max(0, (run - straight) / radius))
    px = door - direction * (radius * (1 - cos(arc)) + max(0, run - straight - turn))
    py = -8.66 + min(straight, run) + radius * sin(arc)
    yaw = direction * _mix(arc, pi if side > 0 else 0, ease(u, 0.90, 1))
    return _at(px, py, yaw=yaw), run, 1 - ease(u, 0.90, 1)


def runner(view, colour):
    from .pit_compact import compact_body, compact_pose

    jam = view.jam
    after = swapped(jam)
    t = jam.progress if jam.phase == "fetch" else 1 + BACKUP / FETCH * jam.progress
    # Back out with the failed tool while the mechanic drives the spare.
    route = t if not after else 0.76 - max(0, t - 0.9) * 1.4
    frame, run, motion = _route(view, route)
    kit = colour, view.wren, view.crew_variant
    size = _proportions(kit)
    stride = 1.48 * size.leg
    if after:
        frame = frame @ rotation(pi * ease(t, 0.90, 1.04))
    cycle = (-run if after else run) / stride
    feet = tuple(pedestrian_mesh._foot(sign, (cycle + offset) % 1, stride, motion, size.leg)
                 for sign, offset in ((-1, 0), (1, 0.5)))
    offer = ease(t, 0.68, 0.80) - ease(t, 0.89, 1.01)
    lift = 0.058 * motion * sin(tau * cycle)**2
    side = -1 if after else 1
    carry = np.array((-side * 0.145, 0.55, 1.26 * size.leg + lift))
    gun = _at(*_mix(carry, _offer(side, _DOCK), offer),
              yaw=side * (1 - offer) * 1.00, pitch=0.22 * (1 - offer))
    hands = []
    for sign in (-1, 1):
        if sign == side:
            palm = _point(gun, (0, -0.28, -0.075))
        else:
            palm = _point(gun, (0, -0.125, -0.04))
            other = _offer(sign, _DOCK) + (0, -0.28, -0.075)
            palm = _mix(palm, other, offer)
        hands.append(palm)
    joints = compact_pose(
        "gun", (0, 0, 0.875 + lift - 0.14 * offer), 0.26 + 0.32 * offer,
        0, -0.16 - 0.19 * offer, feet, hands, size=size,
    )
    name = jam.corner + " runner"
    body = _body if view.crew89 else compact_body
    yield from body(name, "gun", kit, frame, joints, "alternate")
    yield Part(name + "/Wrench", ("runner gun",), _spare(), frame @ gun)
    if not after:
        yield sleeve(name, frame @ gun)
