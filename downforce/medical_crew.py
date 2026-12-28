"""Adelaide's medical team. World poses follow the frozen incident clock."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, remainder, sin, tau

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .constructors_1989 import team_for
from .crew_motion import ease
from .driver_1989_mesh import _helmet
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL, Uniform, move
from .livery_1989 import lettering
from .recovery_crew import _at, _foot
from .recovery_crew import _meshes as _workwear
from .rescue_mesh import STRIDE
from .scene3d import rotation
from .trackside_idle import idle, pivot

_TEAL, _DARK, _PANTS = 0x0B7874, 0x09545B, 0x1D3C4A
_SKY, _AMBER, _RED = 0x89D9EA, 0xFF9C20, 0xD83422
_FACES = (
    Head(0xD89A70, 0x5A4537, 69, cap_colour=IVORY, peak=_DARK, moustache=True),
    Head(0x8E5235, 0x281D1C, 64, cap_colour=_DARK, peak=INK, headset=True, microphone=True),
    Head(0xE6AB7B, 0x84512C, 60, cap_colour=IVORY, peak=_TEAL, sunglasses=True),
    Head(0xC17855, 0x40281C, 71, cap_colour=_TEAL, peak=INK, moustache=True),
)
_SHIRTS = (
    Uniform(IVORY, _DARK, yoke=IVORY, trousers=_PANTS, gloves=_SKY, long_sleeves=True),
    Uniform(_TEAL, 0xFFD970, trousers=_PANTS, gloves=_SKY, long_sleeves=True),
)


def _tube(m, line, radius, colour):
    for a, b in pairwise(line):
        m.rod(a, b, radius, colour, n=7)
        m.ball(a, (radius,) * 3, colour, n=7, m=4)


def _insignia(m, doctor):
    # A six-arm medical star on the chest. The long lettering
    # reads in the game's east/south/up coordinate system.
    m.box((0, -0.144, 0.401), (0.264, 0.012, 0.091), _DARK)
    lettering(
        m,
        "DOCTOR" if doctor else "MEDIC",
        IVORY,
        lambda u, v: (-u * 0.236, -0.151, 0.402 + v * 0.058),
        (0, -1, 0),
    )
    m.box((0, 0.144, 0.253), (0.011, 0.01, 0.27), _DARK)
    for s in (-1, 1):
        m.box((0, 0.144 * s, 0.216), (0.246, 0.012, 0.038), _TEAL if doctor else IVORY)
        m.box((s * 0.081, 0.145, 0.308), (0.10, 0.018, 0.086), 0xE3DEC8 if doctor else _DARK)
        m.box((s * 0.081, 0.155, 0.336), (0.105, 0.012, 0.03), IVORY if doctor else _TEAL)
    for i in range(3):
        d = 0.033 * np.array((cos(i * pi / 3), 0, sin(i * pi / 3)))
        p = (0.079, 0.154, 0.406)
        m.rod(p - d, p + d, 0.01, 0x155AAA, n=6, caps=True)
    m.box((-0.078, 0.149, 0.396), (0.095, 0.01, 0.056), _DARK)
    lettering(
        m,
        "DR" if doctor else "MED",
        IVORY,
        lambda u, v: (-0.078 + u * 0.075, 0.155, 0.397 + v * 0.032),
        (0, 1, 0),
    )
    if not doctor:
        return
    # Stethoscope, metal ear tubes and a chromed diaphragm above the pocket.
    line = [
        (-0.102, 0.173, 0.322),
        (-0.128, 0.163, 0.437),
        (-0.117, 0.078, 0.552),
        (-0.071, -0.069, 0.546),
        (0.077, -0.066, 0.545),
        (0.111, 0.087, 0.554),
        (0.126, 0.163, 0.443),
        (0.109, 0.17, 0.302),
    ]
    _tube(m, line, 0.011, INK)
    m.rod(line[-1], (0.109, 0.195, 0.302), 0.031, METAL, caps=True, n=12)
    for d in (-0.035, 0.035):
        _tube(
            m, [line[0], (-0.102 + d, 0.181, 0.264), (-0.10 + 0.5 * d, 0.178, 0.239)], 0.005, METAL
        )
    # A shoulder satchel keeps both hands available at the cockpit.
    _tube(
        m,
        [(0.171, 0.084, 0.525), (0.05, 0.171, 0.335), (-0.09, 0.152, 0.157), (-0.210, 0.077, 0.08)],
        0.016,
        INK,
    )
    _tube(
        m,
        [
            (0.171, 0.084, 0.525),
            (0.156, -0.07, 0.533),
            (-0.046, -0.171, 0.238),
            (-0.218, -0.175, 0.079),
        ],
        0.016,
        INK,
    )
    m.box((-0.227, -0.063, -0.028), (0.143, 0.363, 0.248), 0xBA331E)
    m.box((-0.226, -0.063, 0.084), (0.15, 0.373, 0.055), 0xFC6627)
    m.box((-0.304, -0.063, -0.016), (0.024, 0.242, 0.154), 0xEB5024)
    m.box((-0.217, -0.25, -0.008), (0.124, 0.019, 0.148), _RED)
    for s in (-1, 1):
        m.box((-0.315, -0.063 + s * 0.132, -0.021), (0.012, 0.026, 0.207), INK)
        m.box((-0.322, -0.063 + s * 0.132, 0.023), (0.012, 0.043, 0.037), METAL)
    m.box((-0.32, -0.063, -0.023), (0.011, 0.15, 0.08), _DARK)
    lettering(
        m, "MED", IVORY, lambda u, v: (-0.327, -0.063 + 0.125 * u, -0.023 + 0.053 * v), (-1, 0, 0)
    )


def _radio():
    m = _Mesh()
    m.box((0, 0.017, 0.041), (0.073, 0.05, 0.192), INK)
    m.box((0, 0.044, 0.091), (0.065, 0.006, 0.061), _DARK)
    for i in range(4):
        m.box((0, 0.049, 0.076 + 0.012 * i), (0.053, 0.007, 0.004), METAL)
    m.box((0.036, 0.019, 0.063), (0.01, 0.023, 0.037), _RED)
    m.rod((0.021, 0.017, 0.129), (0.029, 0.017, 0.329), 0.006, INK, caps=True)
    m.rod((-0.021, 0.017, 0.129), (-0.021, 0.017, 0.156), 0.012, INK, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def _kit():
    shared = _workwear()
    kit = {key: shared[key] for key in ("shoe", "shin", "thigh")}
    kit["radio"] = _radio()
    for index, face in enumerate(_FACES):
        uniform = _SHIRTS[int(index > 0)]
        body = _Mesh()
        body.ball((0, 0, 0), (0.196, 0.144, 0.137), _PANTS, 0.08, 12, 6)
        body.vertices.extend(
            human._shirt(uniform, face.skin, lambda m, i=index: _insignia(m, i == 0))
        )
        human._limb(
            body, (0, 0, 0.51), (0, 0.018, 0.67), [(0, 0.073, face.skin), (1, 0.058, face.skin)]
        )
        kit["torso", index] = body.finish()
        head = _Mesh()
        head.vertices.extend(head_mesh(face))
        head.box((0, 0.114, 0.196), (0.069, 0.011, 0.036), _DARK)
        lettering(head, "MED", IVORY, lambda u, v: (0.055 * u, 0.12, 0.196 + v * 0.022), (0, 1, 0))
        kit["head", index] = head.finish()
    for i, uniform in enumerate(_SHIRTS):
        arm, sleeve = _Mesh(), _Mesh()
        human._upper_arm(arm, np.zeros(3), (0, rig.UPPER_ARM, 0), None, uniform)
        human.forearm(sleeve, (0, 0, 0), (0, rig.FOREARM - 0.022, 0), None, uniform)
        kit["upper_arm", i] = arm.finish()
        kit["forearm", i] = sleeve.finish()
    for key, side in (("left_hand", -1), ("right_hand", 1)):
        kit[key] = rig._glove("gun", side, _SHIRTS[0])
    return kit


def _parts(index, joints):
    for name, mat in joints.items():
        if name in ("head", "torso"):
            key = name, index
        elif name.endswith("_hand"):
            key = name
        else:
            bone = name.split("_", 1)[1]
            key = (bone, int(index > 0)) if bone in ("upper_arm", "forearm") else bone
        yield key, mat


@lru_cache(maxsize=4)
def _standby(index):
    """Bake the resting stance once, splitting it at the waist and neck."""
    feet = tuple(_foot(s, 0, 0) for s in (-1, 1))
    joints = rig.pose(
        "gun",
        (0, 0, 0.9),
        0.06,
        (-0.36, 0.42, -0.55, 0.30)[index],
        -0.09,
        feet,
        ((-0.317, 0.148, 0.814), (0.209, 0.38, 1.235) if index == 1 else (0.284, 0.214, 0.82)),
    )
    kit = _kit()
    legs, body, head = [], [], []
    for key, mat in _parts(index, joints):
        if key in ("shoe", "shin", "thigh"):
            group = legs
        elif key == ("head", index):
            group = head
        else:
            group = body
        group.append(move(kit[key], mat[:3, 3], mat[:3, :3]))
    if index == 1:
        body.append(move(kit["radio"], joints["right_hand"][:3, 3]))
    pieces = tuple(np.vstack(group) for group in (legs, body, head))
    for piece in pieces:
        piece.setflags(write=False)
    return pieces, joints["torso"][:3, 3], joints["head"][:3, 3]


@lru_cache(maxsize=4)
def medic(index):
    data = np.vstack(_standby(index)[0])
    data.setflags(write=False)
    return data


def standby_meshes():
    return _standby(1)[0]


def standby_pose(site, base, now):
    _, hip, neck = _standby(1)
    motion = idle(f"medic/{site}", now)
    torso = base @ pivot(hip, motion.yaw * 0.25, motion.shift * 1.45, -motion.lean)
    # Check the handset in the right glove, then look back down the road.
    radio = motion.strength * (motion.gesture in (0, 3))
    yaw = motion.yaw * (1 - radio) - 1.02 * radio
    pitch = motion.pitch * (1 - radio) - 0.68 * radio
    return torso, torso @ pivot(neck, yaw, pitch=pitch, heading=0.42)


# Deck coordinates are in metres. Four transfer rollers put the deck at
# 0.88 m when it engages the ambulance's 0.69 m loading sill.
_DECK, _GRIP = 0.88, 1.017
_BED_Y = 1.94
_HIP = (-0.018, 0, 0.203)


@lru_cache(maxsize=1)
def _stretcher():
    m = _Mesh()
    m.box((0, 0, -0.026), (1.92, 0.511, 0.041), _AMBER)
    # Piped edges, head cushion and individual mattress panels.
    for x, length in ((-0.688, 0.487), (-0.147, 0.578), (0.556, 0.805)):
        m.box((x, 0, 0.021), (length, 0.496, 0.071), 0x1D776E)
        m.box((x, 0, 0.05), (length - 0.009, 0.487, 0.039), 0x60BDB3)
    m.box((-0.714, 0, 0.079), (0.36, 0.421, 0.026), IVORY)
    for s in (-1, 1):
        y = s * 0.26
        m.rod((-1.039, y, 0), (1.039, y, 0), 0.023, METAL, n=10, caps=True)
        for sign in (-1, 1):
            x = sign * 0.727
            m.box((x, y * 0.78, -0.082), (0.101, 0.055, 0.092), METAL)
            m.rod((x, s * 0.159, -0.13), (x, s * 0.221, -0.13), 0.06, INK, n=12, caps=True)
            m.rod((x, s * 0.213, -0.13), (x, s * 0.225, -0.13), 0.035, METAL, n=12, caps=True)
            m.rod((sign * 0.905, y, 0), (sign * 1.046, y, 0), 0.029, INK, n=8, caps=True)
            m.rod((sign * 0.899, y, 0), (sign * 0.923, y, 0), 0.031, _AMBER, n=8, caps=True)
            m.box((sign * 0.607, y, 0.008), (0.114, 0.047, 0.073), _AMBER)
            m.rod((sign * 0.607, y, 0.01), (sign * 0.607, y, 0.178), 0.019, METAL, n=8)
        m.rod((-0.611, y, 0.175), (0.611, y, 0.175), 0.021, METAL, n=8, caps=True)
        m.rod((-0.29, y, 0.175), (0.29, y, 0.175), 0.027, _AMBER, n=9, caps=True)
        m.rod((0, y, 0.013), (0, y, 0.175), 0.017, METAL, n=8)
        m.rod((s * _GRIP, -0.262, 0), (s * _GRIP, 0.262, 0), 0.021, INK, n=8, caps=True)
    return m.finish()


@lru_cache(maxsize=6)
def _driver(number):
    """Articulated at the waist so the helmet follows the shoulders out of the seat."""
    team = team_for(number)
    base, trim = team.base, team.trim
    jacket, legs, shell = _Mesh(), _Mesh(), _Mesh()
    _helmet(shell, number, base)
    jacket.vertices.extend(move(shell.finish(), (-0.028, 0, -0.056)))
    human._loft(
        jacket,
        [
            ([(w * x, d * y, h) for x, y in _circle(16)], colour)
            for w, d, h, colour in (
                (0.107, 0.131, 0, base),
                (0.116, 0.141, 0.109, base),
                (0.115, 0.142, 0.134, INK),
                (0.118, 0.154, 0.346, base),
                (0.117, 0.176, 0.413, trim),
                (0.091, 0.16, 0.504, base),
                (0.083, 0.08, 0.53, base),
                (0.076, 0.074, 0.608, IVORY),
            )
        ],
    )
    jacket.box((0.115, 0, 0.23), (0.012, 0.015, 0.393), trim)
    jacket.box((0.119, 0, 0.398), (0.015, 0.167, 0.068), IVORY)
    lettering(jacket, "GP", INK, lambda u, v: (0.128, -u * 0.103, 0.397 + 0.043 * v), (1, 0, 0))
    legs.ball((0, 0, 0), (0.142, 0.16, 0.119), base, n=12, m=7)
    for side in (-1, 1):
        shoulder = (0, side * 0.155, 0.442)
        elbow = (0.017, side * 0.175, 0.2)
        wrist = (0.143, side * 0.066, 0.254)
        jacket.ball(shoulder, (0.078, 0.073, 0.081), base)
        human._limb(
            jacket,
            shoulder,
            elbow,
            [(0, 0.071, base), (0.284, 0.076, base), (0.363, 0.075, trim), (1, 0.059, base)],
        )
        jacket.ball(elbow, (0.059, 0.06, 0.063), base)
        human._limb(
            jacket,
            elbow,
            wrist,
            [(0, 0.057, base), (0.65, 0.055, base), (0.7, 0.052, trim), (1, 0.046, INK)],
        )
        jacket.ball(wrist, (0.046, 0.068, 0.056), IVORY)
        for i in range(4):
            z = 0.22 + 0.022 * i
            jacket.rod(
                (0.153, side * 0.067, z), (0.157, side * 0.009, z + 0.008), 0.011, INK, caps=True
            )
        hip, knee, ankle = (
            (0, side * 0.085, 0),
            (0.418, side * 0.101, 0.047),
            (0.812, side * 0.097, -0.055),
        )
        human._limb(
            legs,
            hip,
            knee,
            [
                (0, 0.092, base),
                (0.3, 0.106, base),
                (0.87, 0.088, base),
                (0.95, 0.087, trim),
                (1, 0.083, base),
            ],
        )
        legs.ball(knee, (0.088, 0.084, 0.084), base)
        human._limb(
            legs,
            knee,
            ankle,
            [
                (0, 0.082, base),
                (0.28, 0.084, base),
                (0.70, 0.064, base),
                (0.75, 0.06, trim),
                (1, 0.056, INK),
            ],
        )
        legs.ball((0.832, ankle[1], 0.001), (0.078, 0.059, 0.131), INK)
        legs.box((0.897, ankle[1], 0.009), (0.031, 0.114, 0.216), 0x363E45)
        for h in (0.014, 0.036, 0.058):
            legs.rod(
                (0.776, ankle[1] - 0.025, h), (0.776, ankle[1] + 0.025, h), 0.006, trim, caps=True
            )
    return jacket.finish(), legs.finish()


@lru_cache(maxsize=1)
def _belts():
    """Broad restraints with sliding buckles over the chest and lower legs."""
    m = _Mesh()
    for x, h in ((-0.361, 0.346), (0.433, 0.342)):
        path = [
            (-0.251, 0.06),
            (-0.229, 0.263),
            (-0.136, h - 0.013),
            (0, h),
            (0.136, h - 0.013),
            (0.229, 0.263),
            (0.251, 0.06),
        ]
        for a, b in pairwise(path):
            m.face(INK, [(x - 0.037, *a), (x - 0.037, *b), (x + 0.037, *b), (x + 0.037, *a)])
            m.face(INK, [(x + 0.037, *a), (x + 0.037, *b), (x - 0.037, *b), (x - 0.037, *a)])
        m.box((x, 0, h + 0.004), (0.095, 0.076, 0.022), METAL)
        m.box((x, 0, h + 0.017), (0.056, 0.052, 0.009), _RED)
    return m.finish()


def _point(frame, x, y, z=0):
    return frame[:3, :3] @ (x, y, z) + frame[:3, 3]


def _turn(a, b, k):
    return a + remainder(b - a, tau) * k


def _face(v):
    return atan2(-v[0], v[1])


def _angle(base):
    return atan2(base[1, 0], base[0, 0])


def _bed(scene, side, t, terrain):
    """Two bearers withdraw the empty litter, then retrace the arc feet first."""
    van = scene.ambulance
    dock = van @ _at((-3.71, 0, _DECK))
    bedside = scene.patient @ _at((0, -side * _BED_Y, _DECK))
    rail = 1 - ease(t, -7.92, -6.47) + ease(t, 5.55, 7)
    out = ease(t, -6.47, -2.45) - ease(t, 2.72, 5.55)
    if out <= 0:
        return van @ _at((-3.71 + 2.45 * rail, 0, _DECK))
    # Face along the road throughout the turn. Start moving sideways before
    # passing the front wing, then line up squarely with the rear sill.
    offset = _point(van, -4.26, -side * 2.37, _DECK)
    aisle = _point(scene.patient, 2.79, -side * 2.18, _DECK)
    p = (
        (1 - out) ** 3 * dock[:3, 3]
        + 3 * out * (1 - out) ** 2 * offset
        + 3 * out**2 * (1 - out) * aisle
        + out**3 * bedside[:3, 3]
    )
    height = terrain.sample(*p[:2]) + _DECK
    k = ease(out, 0, 0.35)
    p[2] += k * (height - p[2]) + 0.017 * sin(8 * pi * out) ** 2
    m = _at(p, _turn(_angle(van), _angle(bedside), out))
    # Carry the pitch and bank of the van right up to the loading runners.
    if k < 1:
        a = m[:3, :3] * k + van[:3, :3] * (1 - k)
        x = a[:, 0] / np.linalg.norm(a[:, 0])
        z = np.cross(x, a[:, 1])
        z /= np.linalg.norm(z)
        m[:3, :3] = np.column_stack((x, np.cross(z, x), z))
    return m


def _patient(scene, bed, t):
    """At t=0 the car's seated model gives way to this articulated body."""
    seat = scene.patient
    if t >= 2.64:
        hips = bed @ _at(_HIP)
        return hips @ rotation(y=-pi / 2), hips
    free = ease(t, 0, 1.18)
    across = ease(t, 0.86, 2.64)
    hip = _point(seat, 0.245 - 0.26 * free, 0, 0.121 + 1.022 * free)
    pos = hip * (1 - across) + _point(bed, *_HIP) * across
    pos[2] += 0.064 * sin(pi * across)
    base = _at(pos, _angle(seat))
    recline = 0.326 + (pi / 2 - 0.326) * ease(t, 0.06, 1.48)
    return base @ rotation(y=-recline), base @ rotation(y=0.14 * sin(pi * free))


def _route(a, b, c, f):
    """Quadratic walk around an open door, with a tangent for the footfalls."""
    return a * (1 - f) ** 2 + 2 * f * (1 - f) * b + f * f * c, (1 - f) * (b - a) + f * (c - b)


def _pose(
    base, look, gait, walk, palms, handle, bend, lean, shift, radio=0, *, floor=None
):
    """Joint targets in world space. Glove centres stay attached to the load."""
    axis = base[:3, :3].T
    gait /= 0.84 * STRIDE
    swing = cos(tau * gait) * walk
    height = 0.901 + (0.009 - 0.026 * cos(tau * gait) ** 2) * walk - bend
    hip = (0.021 * swing, shift, height)
    lean += 0.069 * walk
    target = axis @ (look - base[:3, 3])
    yaw = max(-1.01, min(1.01, _face(target)))
    pitch = atan2(target[2] - height - 0.55, hypot(*target[:2]))
    feet = [_foot(s, gait, walk) for s in (-1, 1)]
    if floor is not None:
        for foot in feet:
            x, y, _ = _point(base, *foot[:3, 3])
            foot[2, 3] += floor(x, y) - base[2, 3]
    hands = []
    twist = 0.10 * swing * (1 - handle)
    torso = rotation(twist, x=-lean)[:3, :3]
    for i, s in enumerate((-1, 1)):
        hand = np.array((0.319 * s, 0.13 + 0.208 * s * swing, 0.813 + 0.087 * abs(swing)))
        if radio and s > 0:
            hand += radio * (np.array((0.148, 0.242, 1.367)) - hand)
        if handle:
            grip = axis @ (palms[i] - base[:3, 3])
            hand += handle * (grip - hand)
        # A brief overlap of the two teams at the handover must never
        # distort an elbow if the road slopes away from a wheel.
        shoulder = hip + torso @ (0.206 * s, 0, 0.493)
        delta = hand - shoulder
        hand = shoulder + delta * min(1, (rig.UPPER_ARM + rig.FOREARM) / max(1e-5, hypot(*delta)))
        hands.append(hand)
    return rig.pose("gun", hip, lean, yaw, max(-0.98, min(0.38, pitch)), feet, hands, twist=twist)


class MedicalCrew:
    def __init__(self, gpu, road, normal, walls, terrain):
        self.gpu = gpu
        self.path = road, normal, walls, terrain
        self.terrain = terrain
        self.kit = {k: gpu._mesh(data) for k, data in _kit().items()}
        self.bed = gpu._mesh(_stretcher())
        self.belts = gpu._mesh(_belts())
        self.drivers = {}
        self.specialists = None
        self.previous = None

    def _person(self, index, base, *args, radio=0):
        joints = _pose(base, *args, radio)
        for key, model in _parts(index, joints):
            yield self.kit[key], base @ model
        if index == 1:
            holder = _point(joints["torso"], 0.149, 0.143, 0.104)
            hand = joints["right_hand"][:3, 3]
            yield self.kit["radio"], base @ _at(holder + (hand - holder) * radio)

    def _ground(self, point, angle):
        p = point.copy()
        p[2] = self.terrain.sample(*p[:2])
        return _at(p, angle)

    def _assess(self, scene, side, t, index, jacket, legs):
        """The doctor supports the shoulders, the paramedic takes the legs."""
        doctor = index == 0
        if t < (-13 if doctor else -9.5) or t >= 8.6:
            return
        vehicle = scene.car if doctor else scene.ambulance
        # Give the opening and closing ambulance door its full sweep on
        # both journeys. The paramedic comes from beside the rear wheel.
        home = _point(vehicle, -0.49 if doctor else -1.39, -side * (1.26 if doctor else 1.83))
        clear = _point(vehicle, 0.14 if doctor else -3.06, -side * (2.67 if doctor else 3.42))
        approach = ease(t, -13, -8.77) if doctor else ease(t, -9.5, -5.97)
        leave = ease(t, 2.94 if doctor else 4.54, 8.6)
        spread = ease(t, 0.01, 1.56)
        weight = ease(t, -0.18, 1.26) - ease(t, 2.57, 3.24)
        homeward = approach - leave
        x = -0.189 - 0.918 * spread if doctor else 0.557 + 0.554 * spread
        marker = _point(scene.patient, x, -side * (1.092 + 0.11 * spread + 0.32 * leave))
        point, direction = _route(home, clear, marker, homeward)
        support = jacket if doctor else legs
        if doctor:
            care = _point(scene.patient, 0.036, -side * 0.09, 0.744)
            contact = _point(support, 0, -side * 0.133, 0.443)
        else:
            care = _point(scene.patient, 0.407, -side * 0.194, 0.614)
            contact = _point(support, 0.411, -side * 0.084, 0.051)
        assist = ease(t, 0, 0.67)
        aim = care + assist * (contact - care)
        yaw = _face(aim - point)
        transit = 1 - ease(homeward, 0.78, 1.0)
        yaw = _turn(yaw, _face(direction if leave == 0 else -direction), transit)
        base = self._ground(point, yaw)
        grips = [aim + base[:3, 0] * s * 0.094 for s in (-1, 1)]
        reach = (ease(t, -8.85, -7.72) if doctor else ease(t, -4.29, -3.21)) - ease(t, 2.49, 2.97)
        walk = min(1, 2.4 * sin(pi * homeward) + 0.67 * sin(pi * spread))
        distance = approach * hypot(*(home - marker)) + spread * 0.795 + leave * 5.65
        radio = 0 if doctor else ease(t, -9.38, -8.91) - ease(t, -5.51, -4.57)
        lean = 0.075 + reach * (0.894 - 0.36 * weight + 0.023 * sin(3 * t))
        yield from self._person(
            index,
            base,
            aim,
            distance,
            walk,
            grips,
            reach,
            reach * (0.152 - 0.128 * weight),
            lean,
            0.116 * reach,
            radio=radio,
        )

    def _carry(self, scene, side, t, bed, end):
        """Bearers hold the end rails, stepping to the side at the sill."""
        van = scene.ambulance
        loading = 1 - ease(t, -7.92, -6.47) + ease(t, 5.55, 7)
        near = 1 - ease(t, -5.61, -4.53) + ease(t, 4.12, 4.93)
        # The leading bearer moves to a side rail before meeting the van.
        aside = near if end > 0 else 0
        point = _point(
            bed,
            end * 1.343 - aside * (0.783 + 2.45 * loading) - (0.318 * loading if end < 0 else 0),
            -side * 0.726 * aside,
        )
        rail = _point(bed, end * _GRIP, 0)
        a = _point(bed, end * _GRIP, -0.204 * end)
        b = _point(bed, end * _GRIP, 0.204 * end)
        if aside:
            x = 0.613 - 1.515 * loading
            rail += aside * (_point(bed, x, -side * 0.26, 0.175) - rail)
            a += aside * (_point(bed, x - side * 0.183, -side * 0.26, 0.175) - a)
            b += aside * (_point(bed, x + side * 0.183, -side * 0.26, 0.175) - b)
        # Step outside the arc of each rear door before the pair shuts.
        retreat = ease(t, 6.96, 7.94)
        target = _point(van, -4.11, (-side if end > 0 else side) * 0.68)
        point += retreat * (target - point)
        yaw = _face(rail - point)
        if retreat:
            yaw = _turn(yaw, _face(van[:3, 0]), retreat)
        base = self._ground(point, yaw)
        gap = hypot(*(bed[:2, 3] - scene.patient[:2, 3]))
        travel = ease(t, -7.92, -2.45) if t < 0 else ease(t, 2.72, 7)
        walk = min(1.0, 1.82 * (sin(pi * travel) + sin(pi * retreat)))
        grip = 1 - ease(t, 6.93, 7.22)
        # Look along the mattress to the opposite bearer during the carry.
        # Only the worker guiding the rollers looks down at the runners.
        gaze = _point(bed, end * (0.27 + 0.16 * sin(2 * t)), 0, 0.31 + 0.11 * cos(1.8 * t))
        gaze += aside * (rail - gaze)
        yield from self._person(
            2 if end < 0 else 3,
            base,
            gaze,
            -end * (gap - retreat),
            walk,
            (a, b),
            grip,
            0.015,
            0.188 + 0.204 * loading * grip,
            0,
        )

    def _response(self, job, scene, now):
        from . import extraction

        t, side = now - job.lift, job.side
        bed = _bed(scene, side, t, self.terrain)
        jacket, legs = _patient(scene, bed, t)
        for i in (0, 1):
            yield from self._assess(scene, side, t, i, jacket, legs)
        for key, matrix in extraction.parts(scene, side, t, jacket, legs, self.terrain):
            if self.specialists is None:
                self.specialists = {k: self.gpu._mesh(v) for k, v in extraction.kit().items()}
            yield self.specialists[key], matrix
        if -7.92 <= t < 8.3:
            for end in (-1, 1):
                yield from self._carry(scene, side, t, bed, end)
        if t >= -7.92:
            yield self.bed, bed
        if t >= 0:
            number = job.driver + 7
            if number not in self.drivers:
                self.drivers[number] = tuple(self.gpu._mesh(m) for m in _driver(number))
            top, bottom = self.drivers[number]
            yield top, jacket
            yield bottom, legs
            if t >= 2.64:
                yield self.belts, bed

    def frame(self, jobs, now):
        from .medical_vehicles import scene

        active = tuple(job for job in jobs if job.assessment <= now < job.depart)
        if not active:
            return ()
        key = active, now
        if key != self.previous:
            self.parts = tuple(
                part for job in active for part in self._response(job, scene(job, *self.path), now)
            )
            self.previous = key
        return self.parts
