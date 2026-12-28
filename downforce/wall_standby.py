"""Two mechanics answer the pit wall on the apron, leaving the fast lane open."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, sin, sqrt

from . import crew_rig, crew_tools
from .car_mesh import _Mesh, wheel_mesh
from .constructors_1989 import TEAMS
from .crew_motion import _at, _point, _shoe, ease
from .grid_crew import _closeup, _colours
from .scene3d import rotation

_SIGNS = (-1, 1)
_RADIUS = 0.344
_BAY, _MARK = 0.87, 3.12
_GRIPS = ((-0.028, -0.277, -0.084), (0.02, -0.14, -0.055))


@lru_cache(maxsize=26)
def _equipment(team, carrier):
    """Use the same team kit, air wrench and magnesium rims as a wheel change."""
    number = 7 + 2 * TEAMS.index(team)
    if carrier:
        bones = _closeup("carrier", "fresh", *_colours(number))
        bones["slick"] = wheel_mesh(False, vintage=True, number=number, servicing=True)
    else:
        bones = _closeup("gun", None, *_colours(number))
        m = _Mesh()
        crew_tools.wheel_gun(m)
        bones["wrench"] = m.finish()
    return bones


def _walk(age, side):
    """Plant each shoe in apron space, including during the turn back to the bay."""
    x = -1.84 if side < 0 else 1.79
    angle = side * 0.49
    steps = [(_BAY, 0.0)]
    # Five short paces, close both feet, pivot in three steps, walk back.
    for j in range(1, 7):
        steps.append((_BAY + (_MARK - _BAY) * min(j / 5, 1), angle if j >= 5 else 0))
    # Both turn towards the air reel. Turning the gunner the other way
    # would drag the returning hose across his feet.
    steps.extend((_MARK, angle - (pi + angle) * i / 3) for i in (1, 2, 3, 3))
    for j in range(1, 7):
        steps.append((_MARK - (_MARK - _BAY) * min(j / 5, 1), -pi))
    departure = 0.65 + 0.069 * (side < 0)
    return_at = 6.18 + 0.074 * (side > 0)
    phase = min(6, max(0, (age - departure) / 0.363))
    phase += min(4, max(0, (age - return_at) / 0.226))
    phase += min(6, max(0, (age - return_at - 0.904) / 0.303))
    index = int(phase)
    blend = ease(phase - index, 0, 1)
    foot_poses = []
    for sign in _SIGNS:
        swing = sign == (side if index % 2 == 0 else -side)
        before = max(0, index - int(swing))
        after = min(index + 1, len(steps) - 1) if swing else before
        y0, a0 = steps[before]
        y1, a1 = steps[after]
        yaw = a0 + (a1 - a0) * blend
        rise = sin(pi * blend) if swing else 0
        foot_poses.append(
            _shoe(
                0.164 * sign * cos(yaw),
                y0 + (y1 - y0) * blend + 0.164 * sign * sin(yaw),
                yaw - sign * 0.094,
                0.182 * rise,
                0.074 * rise,
            )
        )

    # A shallow acceleration and braking ramp across the two half-strides.
    def advance(p):
        p = min(6, max(0, p))
        if p < 1:
            return p * p / 10
        if p > 5:
            return 1 - (6 - p) ** 2 / 10
        return (p - 0.5) / 5

    y = _BAY + (_MARK - _BAY) * (advance(phase) - advance(phase - 10))
    facing = angle * ease(phase, 4.22, 6) - (pi + angle) * ease(phase, 6, 10)
    frame = _at(x, y, yaw=facing)
    feet = [rotation(-facing) @ _at(0, -y) @ m for m in foot_poses]
    return frame, feet, side * sin(pi * phase)


def _motion(age, carrier, attention=None):
    frame, feet, sway = _walk(age, -1 if carrier else 1)
    set_down = ease(age, 2.96, 3.61) - ease(age, 5.45, 6.12)
    waiting = ease(age, 3.5, 3.99) - ease(age, 5.0, 5.48)
    scan = 0.091 * sin(3.69 * age)
    breath = 0.007 * cos(age * 4.25)
    x = sway * 0.026
    z = 0.905 + breath - 0.028 * sway**2 - (0.262 if carrier else 0.105) * set_down
    for sign, shoe in zip(_SIGNS, feet, strict=True):
        dx, dy, dz = _point(shoe, (0, 0, 0.086))
        reach = 0.854**2 - (x + sign * 0.1 - dx) ** 2 - dy**2
        z = min(z, dz + sqrt(max(0, reach)))
    if carrier:
        lean = 0.173 + 0.551 * set_down
        yaw = scan - 0.79 * waiting
        pitch = -0.19 - 0.52 * set_down + 0.591 * waiting
        # Keep both hands in contact with the tread as it comes to rest.
        load = _at(
            x * 0.72,
            0.495 + 0.144 * set_down,
            _RADIUS + (z - _RADIUS + 0.072) * (1 - set_down),
        )
        grip = 0.36 + 0.56 * set_down
        hands = [
            _point(load, (s * 0.353 * cos(grip), 0, 0.353 * sin(grip))) for s in _SIGNS
        ]
        wrists = [rotation(y=-s * grip, x=-0.087)[:3, :3] for s in _SIGNS]
    else:
        lean = 0.141 + 0.303 * set_down
        yaw = scan - 1.06 * waiting + 0.28 * (set_down - waiting)
        pitch = -0.234 + 0.192 * waiting - 0.24 * (set_down - waiting)
        load = _at(
            0.027 + x,
            0.59 + 0.081 * set_down,
            z + 0.199 + 0.032 * sway,
            -0.45 + 0.27 * set_down,
            -0.234 - 0.17 * set_down,
        )
        hands = [_point(load, p) for p in _GRIPS]
        # Acknowledge the call, keeping the trigger hand on the wrench.
        up = ease(age, 3.72, 4.14) - ease(age, 4.94, 5.34)
        signal = (0.41 + 0.074 * sin(age * 12.8), 0.41, 1.74 + breath)
        hands[1] += up * (signal - hands[1])
        hands[1][0] += 0.143 * sin(pi * up)
        wrists = [
            (load @ rotation(y=-0.28, x=0.2))[:3, :3],
            (load @ rotation(y=0.74 - 0.5 * up, x=0.25 + 1.53 * up))[:3, :3],
        ]
    if attention is not None and (attention.weight or attention.flinch):
        # A mechanic can glance up from a tool without breaking contact.
        focus = attention.weight * (0.66 + 0.34 * max(waiting, attention.alert))
        yaw += focus * (attention.yaw - yaw)
        pitch += focus * (attention.pitch - pitch)
        lean -= (0.12 + 0.025 * attention.style) * attention.flinch
        pitch -= (0.10 + 0.029 * attention.style) * attention.flinch
    bones = crew_rig.pose(
        "carrier" if carrier else "gun",
        (x, 0, z),
        lean,
        yaw,
        pitch,
        feet,
        hands,
        wrists=wrists,
        tuck=0.39,
        twist=0.038 * sway,
    )
    bones["slick" if carrier else "wrench"] = load
    return {key: frame @ matrix for key, matrix in bones.items()}


@lru_cache(maxsize=1)
def _air():
    """Retracting rubber line on a steel drum in the corner of the bay."""
    drum, line = _Mesh(), _Mesh()
    rubber, steel, red = 0x172136, 0x778492, 0xC83323
    drum.box((0, 0, 0.038), (0.49, 0.44, 0.076), steel)
    drum.rod((-0.147, 0, 0.286), (0.147, 0, 0.286), 0.164, rubber, n=22)
    for s in _SIGNS:
        drum.rod(
            (s * 0.144, 0, 0.286), (s * 0.166, 0, 0.286), 0.2, red, caps=True, n=22
        )
        drum.box((s * 0.181, 0, 0.179), (0.03, 0.077, 0.315), steel)
        drum.rod((s * 0.166, 0, 0.286), (s * 0.205, 0, 0.286), 0.042, rubber, caps=True)
    drum.rod((0, 0.148, 0.286), (0, 0.204, 0.286), 0.027, 0xD3A457, caps=True)
    line.rod((0, 0, -0.026), (0, 0, 1.026), 0.013, rubber, n=8, caps=True)
    return drum.finish(), line.finish()


def _supply(wrench, body):
    """Lead the hose down beyond the toes, then curve back to the reel."""
    x, y, z = _point(wrench, (0, -0.285, -0.165))
    f, g = body[:2, 1]
    path = []
    for i in range(8):
        u = i / 7
        a = 0.5 * pi * u
        bow = 0.25 * sin(a)
        path.append(
            (
                x + f * bow + 0.85 * (1 - cos(a)),
                y + g * bow,
                0.016 + (z - 0.016) * (1 - sin(a)),
            )
        )
    path += [(2.93, 0.79, 0.016), (2.98, 0.64, 0.089), (2.98, 0.584, 0.286)]
    for point, end in pairwise(path):
        dx, dy, dz = (b - a for a, b in zip(point, end, strict=True))
        link = rotation(atan2(dy, dx), atan2(hypot(dx, dy), dz))
        link[:3, 3] = point
        link[:3, 2] = (dx, dy, dz)
        yield link


def watch(attention, bay, first, number, age):
    """Sample each rehearsing mechanic at their current position and heading."""
    return tuple(
        attention.watch(
            f"standby/{first}/{role}", bay @ _walk(age, side)[0], number=number
        )
        for role, side in (("fitter", -1), ("gunner", 1))
    )


def parts(team, age, *, watches=None):
    """Sample a nine-second call in local garage coordinates, +Y to the track."""
    if not 0 <= age < 9:
        return
    if watches is None:
        watches = (None, None)
    for carrier, attention in zip((True, False), watches, strict=True):
        equipment = _equipment(team, carrier)
        role = "fitter" if carrier else "gunner"
        pose = _motion(age, carrier, attention)
        for part, matrix in pose.items():
            yield ("standby", team.code, role, part), equipment[part], matrix
        if not carrier:
            drum, line = _air()
            yield ("standby", "reel"), drum, _at(2.98, 0.38)
            for link in _supply(pose["wrench"], pose["torso"]):
                yield ("standby", "hose"), line, link
