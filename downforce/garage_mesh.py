"""Walking pit mechanics and their equipment, in metres with +Y forward."""

from dataclasses import replace
from functools import lru_cache
from math import pi, sin

import numpy as np

from . import crew_rig, pressure_gauge
from . import human_mesh as human
from . import pedestrian_mesh as people
from .car_mesh import _Mesh, wheel_mesh
from .human_heads import Head
from .scene3d import rotation

_SIDES = (("left_", -1), ("right_", 1))
_BAR_Y, _BAR_Z = 0.430, 1.095
_GRIP_X = 0.225
_WHEEL_R = 0.092
_AXLES = (("rear_", 0.738), ("front_", 1.396))
LOAD_Y = 1.119
# Centre heights for the wide rear on the bed and the narrower front above it.
LOAD = {"rear_slick": 0.40, "front_slick": 0.75}
_BOARD_HAND = (-0.126, -0.062, -0.022)
_PEN_TIP = (0.032, 0.086, -0.036)
_PAPER_Z = 0.014
_RED, _DARK_RED = 0xBE392C, 0x852C26
_ALLOY, _STEEL, _RUBBER = 0xBAC0C1, 0x52595C, 0x25282A
_TROLLEY_COLOURS = (_RED, 0x3B6D8A, 0x42755E)
RIM_NUMBERS = (7, 16, 27)
GAUGE_DOCK = (0.20, 0.425, 0.768)


def stride(variant: int, job: str) -> float:
    """Metres travelled in one gait cycle, including both steps."""
    return people.stride(variant, "vendor" if job == "tyres" else "fan")


def _placed(position, *, yaw=0.0, pitch=0.0):
    matrix = rotation(yaw, x=pitch)
    matrix[:3, 3] = position
    return matrix


@lru_cache(maxsize=3)
def _trolley(variant):
    colour = _TROLLEY_COLOURS[variant]
    m = _Mesh()
    m.box((0, 1.075, 0.178), (0.698, 0.90, 0.044), _STEEL)
    for _, side in _SIDES:
        x = side * 0.348
        m.box((x, 1.075, 0.196), (0.037, 0.90, 0.081), colour)
        m.rod(
            (side * 0.297, 0.699, 0.209),
            (side * 0.297, 0.542, 0.971),
            0.025,
            colour,
            n=8,
        )
        m.rod(
            (side * 0.297, 0.542, 0.971),
            (side * 0.297, _BAR_Y, _BAR_Z),
            0.025,
            colour,
            n=8,
        )
        m.rod((side * 0.297, 0.571, 0.838), (side * 0.345, 0.840, 0.237), 0.014, colour)
        # Low rubber stops locate the bottom tyre, leaving both treads free.
        m.box((0, LOAD_Y + side * 0.365, 0.231), (0.312, 0.042, 0.062), _RUBBER)
    # A socket on the inside of the right upright, clear of the push bar.
    x, y, z = GAUGE_DOCK
    m.rod((0.297, 0.582, 0.798), (x, y, z + 0.018), 0.011, _STEEL, caps=True)
    m.rod((x, y, z - 0.009), (x, y, z + 0.039), 0.024, _RUBBER, caps=True)
    m.rod((-0.299, _BAR_Y, _BAR_Z), (0.299, _BAR_Y, _BAR_Z), 0.020, _ALLOY, n=12)
    for _, side in _SIDES:
        m.rod(
            (side * 0.149, _BAR_Y, _BAR_Z),
            (side * 0.285, _BAR_Y, _BAR_Z),
            0.026,
            _RUBBER,
            n=12,
            caps=True,
        )
    for y in (0.642, 1.500):
        m.box((0, y, 0.193), (0.719, 0.044, 0.078), colour)
    for x in (-0.25, 0.25):
        m.box((x, 1.524, 0.199), (0.096, 0.003, 0.034), _DARK_RED, 0.14)
        m.box((x, 1.526, 0.200), (0.072, 0.003, 0.021), 0xF4DF9A, 0.18)
    for _, y in _AXLES:
        m.rod((-0.390, y, _WHEEL_R), (0.390, y, _WHEEL_R), 0.017, _ALLOY, caps=True)
        for _, side in _SIDES:
            m.box((side * 0.321, y, 0.133), (0.049, 0.104, 0.078), _STEEL)
    return m.finish()


@lru_cache(maxsize=1)
def _cart_wheel():
    m = _Mesh()
    for width, radius, colour in (
        (0.040, _WHEEL_R, _RUBBER),
        (0.049, 0.082, 0x33373A),
        (0.054, 0.057, _ALLOY),
        (0.059, 0.041, _STEEL),
        (0.066, 0.018, _ALLOY),
    ):
        m.rod((-width / 2, 0, 0), (width / 2, 0, 0), radius, colour, n=24, caps=True)
    for _, side in _SIDES:
        for y, z in ((0.037, 0.009), (-0.027, 0.027), (-0.011, -0.036)):
            m.rod((side * 0.030, y, z), (side * 0.033, y, z), 0.006, _ALLOY, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def _clipboard():
    m = _Mesh()
    m.box((0, 0, 0), (0.268, 0.358, 0.015), 0x8F5834, 0.10)
    m.box((0, 0, 0.011), (0.238, 0.320, 0.006), 0xFFFBEA, 0.05)
    m.box((0, 0.144, 0.021), (0.122, 0.035, 0.014), _ALLOY)
    m.rod((-0.059, 0.129, 0.024), (0.059, 0.129, 0.024), 0.006, _STEEL, caps=True)
    for i in range(7):
        y = 0.101 - 0.035 * i
        m.box((0, y, 0.0145), (0.204, 0.003, 0.001), 0x7D8692, 0.04)
        m.box((-0.067, y + 0.007, 0.0145), (0.037, 0.004, 0.001), 0x40596E, 0.04)
    m.box((-0.046, -0.004, 0.0145), (0.003, 0.248, 0.001), _DARK_RED, 0.04)
    return m.finish()


@lru_cache(maxsize=1)
def _pen():
    m = _Mesh()
    grip, cap = (0.033, 0.069, -0.022), (0.040, -0.031, 0.060)
    m.rod(_PEN_TIP, grip, 0.003, _ALLOY, caps=True)
    m.rod(grip, cap, 0.005, 0x2C4B69, caps=True)
    return m.finish()


@lru_cache(maxsize=64)
def rig(variant: int, colour: int, job: str) -> dict[str, np.ndarray]:
    """Return cached, read-only vertex arrays for a team member and their tools."""
    look = people._LOOKS[variant]
    size = look.size
    tyres = job == "tyres"
    uniform = crew_rig.pit_uniform("chief", colour, human.IVORY)
    head = Head(
        look.skin,
        look.hair,
        jaw=(60, 67, 56, 68, 55, 67, 65, 58)[variant],
        cap=look.cap if tyres else 0,
        cap_colour=colour,
        peak=human.IVORY,
        part=(-1, 1, 1, -1, -1, 1, -1, 1)[variant],
        moustache=variant in (3, 5),
        headset=not tyres,
        microphone=not tyres,
        earcup=colour,
    )
    crew = crew_rig.parts("jack", head, uniform)
    kit = {"torso": crew_rig._fit(crew["torso"], size.torso), "head": crew["head"]}
    limbs = {
        name: crew_rig._fit(crew["left_" + name], (scale,) * 3)
        for name, scale in (
            ("shoe", size.leg),
            ("shin", size.leg),
            ("thigh", size.leg),
            ("upper_arm", size.arm),
            ("forearm", size.arm),
        )
    }
    if not tyres:
        limbs.update(people._arms(replace(look, shirt=colour, tank=False), "fan"))
    for prefix, side in _SIDES:
        kit.update({prefix + name: mesh for name, mesh in limbs.items()})
        kit[prefix + "hand"] = (
            crew[prefix + "hand"]
            if tyres
            else people._hand(look.skin, side, "customer")
        )
    if tyres:
        cart = variant % len(_TROLLEY_COLOURS)
        kit["trolley"] = _trolley(cart)
        for axle, _ in _AXLES:
            for prefix, _ in _SIDES:
                kit[axle + prefix + "wheel"] = _cart_wheel()
        for name in LOAD:
            kit[name] = wheel_mesh(
                name == "front_slick",
                vintage=True,
                number=RIM_NUMBERS[cart],
                servicing=True,
            )
        kit.update(gauge=pressure_gauge.gauge(), needle=pressure_gauge.needle())
    else:
        kit.update(clipboard=_clipboard(), pen=_pen())
    return kit


def _arm(bones, size, prefix, side, hand, bend):
    torso = bones["torso"]
    shoulder = torso[:3, 3] + torso[:3, :3] @ size.shoulder(side)
    palm = hand[:3, 3]
    upper, fore = crew_rig.UPPER_ARM * size.arm, crew_rig.FOREARM * size.arm
    elbow = crew_rig._joint(shoulder, palm, upper, fore, bend)
    bones[prefix + "upper_arm"] = crew_rig._bone(shoulder, elbow, upper, hanging=True)
    bones[prefix + "forearm"] = crew_rig._bone(elbow, palm, fore, hanging=True)
    bones[prefix + "hand"] = hand


def _push(bones, size, distance, motion):
    torso = bones["torso"]
    torso[:] = torso @ rotation(x=-0.054 - 0.104 * motion)
    bones["head"][:3, 3] = torso[:3, 3] + torso[:3, :3] @ size.neck
    for prefix, side in _SIDES:
        palm = (side * _GRIP_X, _BAR_Y - 0.032, _BAR_Z + 0.024)
        _arm(bones, size, prefix, side, _placed(palm), (0.18 * side, -0.53, -1.0))
    bones["trolley"] = rotation()
    _roll(bones, distance)
    for name, height in LOAD.items():
        bones[name] = _placed((0, LOAD_Y, height), pitch=pi / 2)
    bones["gauge"] = _placed(GAUGE_DOCK)
    bones["needle"] = bones["gauge"] @ pressure_gauge.needle_pose(0)


def _roll(bones, distance):
    for axle, y in _AXLES:
        for prefix, side in _SIDES:
            bones[axle + prefix + "wheel"] = _placed(
                (side * 0.359, y, _WHEEL_R), pitch=-distance / _WHEEL_R
            )


def _notes(bones, size, work, now):
    hips = bones["torso"][:3, 3]
    board = _placed(
        hips + (-0.144 + 0.101 * work, 0.275 + 0.080 * work, 0.217 + 0.120 * work),
        yaw=-0.12 * (1.0 - work),
        pitch=0.94 - 0.58 * work,
    )
    axes, centre = board[:3, :3], board[:3, 3]
    left = _placed(centre + axes @ _BOARD_HAND, yaw=-0.30, pitch=0.57 - 0.28 * work)
    _arm(bones, size, "left_", -1, left, (-0.15, -0.52, -1.0))

    # The pen tip follows short strokes on the page as the wrist leads it.
    scribble = (
        0.045 + 0.029 * sin(5.8 * now),
        -0.038 + 0.015 * sin(1.6 * now) + 0.005 * sin(29.0 * now),
        _PAPER_Z,
    )
    right = rotation(0.42 * work, x=-1.26 + 1.16 * work)
    carry = bones["right_hand"][:3, 3]
    write = centre + axes @ scribble - right[:3, :3] @ _PEN_TIP
    right[:3, 3] = carry + work * (write - carry)
    _arm(bones, size, "right_", 1, right, (0.17, -0.43, -1.0))
    bones.update(clipboard=board, pen=right.copy())


def pose(
    variant: int,
    job: str,
    distance: float,
    motion: float,
    now: float,
    yaw: float = 0.0,
    pitch: float = 0.0,
    *,
    pivot: tuple[float, float] | None = None,
    work: float = 0.0,
) -> dict[str, np.ndarray]:
    """Return local matrices for gait, gaze and a blend into stationary work."""
    size = people._LOOKS[variant].size
    if job == "tyres":
        bones = people.pose(variant, "vendor", distance, motion, now, yaw, pitch)
        del bones["tray"]
        _push(bones, size, distance, motion)
    else:
        writing = people._smooth(work) * (1.0 - motion)
        bones = people.pose(
            variant,
            "fan",
            distance,
            motion,
            now,
            yaw * (1.0 - writing),
            pitch * (1.0 - writing) - 0.58 * writing,
            pivot=pivot,
        )
        _notes(bones, size, writing, now)
    return bones


@lru_cache(maxsize=16)
def cycle(variant, job):
    """Bake one stride and the two ends of a breath, independent of livery."""
    length = stride(variant, job)

    def frame(distance, motion, t):
        return np.array(list(pose(variant, job, distance, motion, t).values()))

    # The longer unladen stride passes through a brief near-straight knee.
    count = 64 if job == "engineer" else 32
    walk = np.array([frame(i * length / count, 1, 0) for i in range(count)])
    rest = np.array([frame(0, 0, t) for t in (-pi / 4.4, pi / 4.4)])
    return length, walk, rest


def sample(kit, step, clock, yaw, pitch, check):
    """Solve turns, acceleration, braking and pen strokes at shutter time."""
    variant, colour, job = kit
    if step.pivot or 0 < step.motion < 1 or (job == "engineer" and check):
        return pose(
            variant,
            job,
            step.distance,
            step.motion,
            clock,
            yaw,
            pitch,
            pivot=step.pivot,
            work=check,
        )

    length, walk, rest = cycle(variant, job)
    if step.motion:
        phase = step.distance % length * len(walk) / length
        i = int(phase)
        a, b, blend = walk[i], walk[(i + 1) % len(walk)], phase - i
    else:
        a, b, blend = rest[0], rest[1], 0.5 + 0.5 * sin(2.2 * clock)
    # Replay timestamps can be NumPy doubles. Keep GL model matrices float32.
    matrices = a + (b - a) * float(blend)
    bones = dict(zip(rig(variant, colour, job), matrices, strict=True))
    bones["head"][:3, :3] = rotation(yaw, x=pitch)[:3, :3]
    if job == "tyres":
        # Casters stay in phase with travel even when the gait wraps or stops.
        _roll(bones, step.distance)
    return bones
