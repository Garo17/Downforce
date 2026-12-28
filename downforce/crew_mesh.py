"""Wren's 1989 service team, in metres. Local +Y faces the work, Z is up.

Each worker has a planted origin between the feet. Tool anchors are shared
with the pit choreography so that a gun can be positioned by its socket.
"""

from functools import lru_cache
from itertools import pairwise
from math import cos, hypot, pi, sin

import numpy as np

from . import crew_tools
from .car_1989_mesh import GOLD, NAVY
from .car_mesh import _Mesh, wheel_mesh
from .human_mesh import INK, LEATHER, METAL, SEAM, move
from .scene3d import rotation

ROLES = ("chief", "gun", "carrier", "jack")
POLE = (-0.35, 0.29, 0)
PADDLE_GRIP = (*POLE[:2], 1.25)
PADDLE_LENGTH = 1.36  # From the glove to the centre of the brake disc.
SOCKET = (0, 0.89, 0.361)
REAR_LIFT = 0.344 - 0.306
TYRE = (0, 0.44, 0.70)
PAD = (0, 1.96, 0)
REACH = 0.70  # From the carrier's stance to the centre of the rim at the hub.


def _wren(m, side, x, width, colour):
    """Block-cut lettering on the flat faces of the shirt."""
    strokes = (
        ((0, 1), (0.2, 0), (0.5, 0.56), (0.8, 0), (1, 1)),
        (
            (0, 0),
            (0, 1),
            (0.75, 1),
            (0.92, 0.82),
            (0.92, 0.58),
            (0.72, 0.48),
            (0, 0.48),
            (0.46, 0.48),
            (1, 0),
        ),
        ((1, 1), (0, 1), (0, 0), (1, 0)),
        ((0, 0), (0, 1), (1, 0), (1, 1)),
    )
    for i, letter in enumerate(strokes):
        lines = list(pairwise(letter))
        if i == 2:
            lines.append(((0, 0.51), (0.82, 0.51)))
        for (a, b), (c, d) in lines:
            u, v = c - a, (d - b) * 1.4
            size = 0.115 / hypot(u, v)
            points = [
                (
                    x + side * width * (1.45 * i + a - 2.675 + t * u + s * v),
                    side * 0.145,
                    0.403 + width * ((b - 0.5) * 1.4 + t * v - s * u),
                )
                for t, s in ((-size, size), (1 + size, size), (1 + size, -size), (-size, -size))
            ]
            m.face(colour, points, 0.06, [(0, side, 0)] * 4)


def _branding(m):
    _wren(m, 1, 0.073, 0.017, NAVY)
    _wren(m, -1, 0, 0.047, NAVY)


# Hip height, forward lean, head turn, eye-line pitch, then left and right
# (knee, foot placement, elbow, hand). Angles are in radians.
_STANCES = {
    "chief": (
        0.92,
        0.035,
        -0.42,
        0.015,
        (
            (
                (-0.14, 0.095, 0.49),
                ((-0.155, 0.056), 0.21, 0),
                (-0.335, -0.02, 1.185),
                (-0.35, 0.28, 1.30),
            ),
            (
                (0.16, -0.01, 0.49),
                ((0.178, -0.127), -0.34, 0),
                (0.405, -0.067, 1.173),
                (0.232, 0.102, 0.966),
            ),
        ),
    ),
    "gun": (
        0.452,
        0.74,
        -0.05,
        -0.5,
        (
            (
                (-0.302, 0.369, 0.484),
                ((-0.306, 0.33), 0.25, 0),
                (-0.14, 0.416, 0.553),
                (-0.032, 0.604, 0.275),
            ),
            (
                (0.135, 0.259, 0.104),
                ((0.155, -0.29), -0.08, 1.16),
                (0.205, 0.503, 0.545),
                (0.024, 0.755, 0.305),
            ),
        ),
    ),
    "carrier": (
        0.895,
        0.18,
        -0.94,
        -0.04,
        (
            (
                (-0.141, -0.025, 0.493),
                ((-0.238, -0.398), 0.08, 0.61),
                (-0.346, 0.189, 1.116),
                (-0.325, 0.444, 0.873),
            ),
            (
                (0.142, 0.181, 0.493),
                ((0.176, 0.175), -0.14, 0),
                (0.346, 0.189, 1.116),
                (0.325, 0.444, 0.873),
            ),
        ),
    ),
    "jack": (
        0.834,
        0.95,
        0.12,
        -0.39,
        (
            (
                (-0.22, 0.237, 0.47),
                ((-0.274, 0.103), 0.26, 0),
                (-0.239, 0.571, 0.895),
                (-0.115, 0.85, 0.86),
            ),
            (
                (0.176, -0.074, 0.463),
                ((0.235, -0.307), -0.12, 0),
                (0.239, 0.571, 0.895),
                (0.115, 0.85, 0.86),
            ),
        ),
    ),
}


def _radio(m):
    m.box((0.141, 0.17, 1.003), (0.092, 0.059, 0.156), INK)
    for i in range(5):
        m.box((0.141, 0.201, 1.046 - 0.009 * i), (0.066, 0.006, 0.004), SEAM)
    m.box((0.168, 0.202, 0.96), (0.014, 0.005, 0.012), 0xF14C21)
    m.rod((0.168, 0.171, 1.078), (0.17, 0.168, 1.225), 0.006, INK, caps=True)
    for i in range(2):
        m.rod(
            (0.109 + 0.024 * i, 0.17, 1.069),
            (0.109 + 0.024 * i, 0.17, 1.095),
            0.009,
            LEATHER,
            caps=True,
        )
    path = [(0.117, 0.028, 1.645), (0.13, 0.08, 1.56)]
    for i in range(49):
        t = i / 48
        path.append(
            (
                0.124 + 0.013 * cos(0.5 * pi * i),
                0.178 + 0.026 * sin(pi * t),
                1.48 - 0.378 * t + 0.01 * sin(0.5 * pi * i),
            )
        )
    path.append((0.109, 0.17, 1.085))
    for a, b in pairwise(path):
        m.rod(a, b, 0.006, INK, n=5, shine=0.15)


@lru_cache(maxsize=20)
def worker(role, colour=NAVY, accent=GOLD, branded=True, axle=None):
    """Bake the live pit rig at the study's authored knee, elbow and grip marks."""
    from . import crew_rig

    height, lean, yaw, pitch, sides = _STANCES[role]
    if role == "carrier" and axle:
        height, lean, yaw, pitch = 0.72, 0.84, 0, -0.89
    parts = crew_rig.rig(role, colour, branded, accent=accent, pit=True)
    pose = rotation(x=-lean)
    pose[2, 3] = height
    body = [move(parts["torso"], pose[:3, 3], pose[:3, :3])]
    chin = pose[:3, 3] + pose[:3, :3] @ crew_rig.STANDARD.neck
    head = move(parts["head"], chin, rotation(yaw, x=pitch)[:3, :3])
    for sign, (knee, boot, elbow, glove) in zip((-1, 1), sides, strict=True):
        if role == "carrier" and axle:
            knee = (sign * 0.225, 0.254, 0.424)
            boot = ((sign * 0.258, 0.032), -sign * 0.25, 0)
            elbow = (sign * 0.368, 0.445, 0.769)
            width, z = (0.288, 0.478) if axle == "front" else (0.325, 0.537)
            glove = (sign * width, REACH, z)
        if role == "gun" and axle == "rear":
            glove = (*glove[:2], glove[2] + REAR_LIFT)
        side = "left_" if sign < 0 else "right_"
        xy, angle, lift = boot
        foot = rotation(angle, x=-lift)[:3, :3]
        base = np.array((*xy, 0.212 * sin(lift)))
        body.append(move(parts[side + "shoe"], base, foot))
        ankle = base + foot[:, 2] * 0.086
        hip = (sign * crew_rig.STANDARD.hip, 0, height)
        shoulder = pose[:3, 3] + pose[:3, :3] @ crew_rig.STANDARD.shoulder(sign)
        for name, a, b, length, hanging in (
            ("thigh", hip, knee, crew_rig.THIGH, True),
            ("shin", knee, ankle, crew_rig.SHIN, True),
            ("upper_arm", shoulder, elbow, crew_rig.UPPER_ARM, True),
            ("forearm", elbow, glove, crew_rig.FOREARM, False),
        ):
            axes = crew_rig._bone(a, b, length, hanging=hanging)[:3, :3]
            mesh = move(parts[side + name], a, axes).copy()
            # The study poses may stretch a link along its local Y axis.
            normal = mesh[:, 3:6]
            normal[:] = parts[side + name][:, 3:6] @ np.linalg.inv(axes)
            normal /= np.linalg.norm(normal, axis=1, keepdims=True)
            body.append(mesh)
        body.append(move(parts[side + "hand"], glove))
    data = np.concatenate(body)
    data.setflags(write=False)
    return data, head


def _air_line(m, lift):
    # The hose leaves the heel of the gun, falls clear of the knuckles and
    # forms a loose loop on the concrete on the kneeling side.
    path = [
        (0, -0.285, -0.165),
        (0, -0.292, -0.22),
        (0.006, -0.314, -0.282),
        (0.033, -0.343, -0.328),
        (0.081, -0.365, -0.348),
    ]
    for i in range(33):
        a = -pi / 2 + i * 0.224
        path.append(
            (
                0.386 + 0.225 * cos(a),
                -0.228 + 0.145 * sin(a),
                -0.348 + 0.023 * max(0, 1 - abs(i - 28) / 3),
            )
        )
    path.extend(
        [
            (0.617, -0.24, -0.348),
            (0.622, -0.38, -0.348),
            (0.591, -0.6, -0.348),
            (0.47, -0.907, -0.348),
            (0.435, -1.148, -0.348),
        ]
    )
    path = [(x, y, z - lift * min(1, i / 4)) for i, (x, y, z) in enumerate(path)]
    for a, b in pairwise(path):
        m.rod(a, b, 0.011, INK, n=7, shine=0.21)
    m.rod(path[-1], (0.435, -1.208, -0.347 - lift), 0.013, METAL, caps=True)


@lru_cache(maxsize=1)
def brake_paddle():
    """The moving chief holds this paddle across the nose, along local +X."""
    m = _Mesh()
    end = PADDLE_LENGTH
    m.rod((-0.08, 0, 0), (end - 0.152, 0, 0), 0.014, 0xFFF4D6, n=10)
    m.rod((-0.086, 0, 0), (0.116, 0, 0), 0.019, INK, caps=True, shine=0.15)
    m.rod((end - 0.22, 0, 0), (end - 0.164, 0, 0), 0.018, METAL, caps=True)
    crew_tools.brake_disc(m, end, 0)
    m.box((end - 0.161, 0, 0), (0.044, 0.022, 0.032), METAL)
    for x in (end - 0.173, end - 0.149):
        m.rod((x, -0.014, 0), (x, 0.014, 0), 0.005, INK, caps=True)
    return move(m.finish(), PADDLE_GRIP)


@lru_cache(maxsize=1)
def jack_parts():
    frame, pad = _Mesh(), _Mesh()
    crew_tools.front_jack(frame)
    crew_tools.jack_saddle(pad)
    return move(frame.finish(), PAD), move(pad.finish(), PAD)


@lru_cache(maxsize=8)
def equipment(role, front=False, wet=False):
    if role == "carrier":
        return move(wheel_mesh(front, wet, vintage=True), TYRE)
    m = _Mesh()
    if role == "chief":
        crew_tools.lollipop(m)
        offset = POLE
    elif role == "gun":
        crew_tools.wheel_gun(m)
        lift = 0 if front else REAR_LIFT
        _air_line(m, lift)
        offset = (*SOCKET[:2], SOCKET[2] + lift)
    elif role == "jack":
        assembly = np.concatenate(jack_parts())
        assembly.setflags(write=False)
        return assembly
    else:
        raise ValueError(role)
    return move(m.finish(), offset)
