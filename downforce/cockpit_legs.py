"""DF-89 seated leg kinematics and driving boots. Local sewing patterns use mm."""

from math import atan2, sin

import numpy as np

from .car_mesh import _circle, _Mesh, _unit
from .cockpit_arms import _CLOTH, _IVORY, _KNIT, _LEATHER, _PAD, _SEAM, _TRIM, _sew
from .crew_rig import _joint
from .livery_1989 import lettering
from .pedal_box import MANUAL, PADDLES, pedal_pose
from .scene3d import rotation

THIGH, SHIN = 0.419, 0.423
ANKLE = (-0.073, 0, 0.063, 1)


def _contact(reach):
    t = max(0.0, (reach - 0.7) / 0.3)
    return t * t * (3 - 2 * t)


def foot_poses(paddles, pedals, brake_reach):
    """Return the hinged pedals and both boots, all in chassis coordinates."""
    clutch, brake, gas = pedals
    if paddles:
        left = pedal_pose(1, PADDLES[1], brake)
        right = pedal_pose(2, PADDLES[2], gas)
        return (None, left, right), (left, right)

    # Lift the right foot clear before crossing between the two pedals.
    # Any throttle blip while braking is made with the outside of the boot.
    reach = brake_reach
    on_brake = _contact(reach)
    left = pedal_pose(0, MANUAL[0], clutch)
    middle = pedal_pose(1, MANUAL[1], brake * on_brake)
    right = pedal_pose(2, MANUAL[2], gas * (_contact(1 - reach) + on_brake))
    boot = (middle if reach > 0.5 else right).copy()
    boot[1, 3] = MANUAL[2] + reach * (MANUAL[1] - MANUAL[2])
    # Angle the toes inwards for ordinary right-foot braking. During a
    # blip the ball of the foot bridges the two plates, 40 mm between
    # contact points and 165 mm from the heel. Roll to match their depths.
    overlap = on_brake * min(1.0, gas * 5)
    lean = reach * 0.155 * (1 - overlap)
    relative = middle[:3, 0] @ right[:3, 2]
    pitch = 0.5 * overlap * atan2(relative, middle[:3, 2] @ right[:3, 2])
    twist = -overlap * atan2(0.165 * relative, 0.040)
    boot = boot @ rotation(y=pitch, x=lean) @ rotation(z=twist)
    lift = max(0, 1 - ((reach - 0.5) / 0.30) ** 2)
    boot[0, 3] -= 0.016 * overlap * abs(relative) + 0.026 * lift
    boot[1, 3] += reach * 0.039 + overlap * 0.015
    boot[2, 3] += 0.012 * lift
    return (left, middle, right), (left, boot)


def _link(a, b):
    """Aim local X along the bone with the seam facing upwards."""
    axis = _unit(np.subtract(b, a))
    across = _unit((-axis[1], axis[0], 0))
    model = np.eye(4, dtype="f4")
    model[:3, :3] = np.column_stack((axis, across, np.cross(axis, across)))
    model[:3, 3] = a
    return model


def leg_pose(side, boot):
    hip = (0.146, side * 0.082, 0.246)
    ankle = (boot @ ANKLE)[:3]
    knee = _joint(hip, ankle, THIGH, SHIN, (0, side * 0.14, 1))
    return _link(hip, knee), _link(knee, ankle)


def leg_mesh(thigh):
    """Folded suit fabric with a knee patch, piping and elastic ankle cuff."""
    length = (THIGH if thigh else SHIN) * 1000
    profile = (
        (-35, 70, 63, _CLOTH), (50, 75, 70, _CLOTH), (173, 71, 69, _CLOTH),
        (275, 67, 66, _CLOTH), (305, 69, 67, _CLOTH), (319, 63, 62, _CLOTH),
        (335, 65, 65, _CLOTH), (351, 60, 62, _CLOTH), (357, 59, 61, _SEAM),
        (362, 59, 61, _IVORY), (385, 61, 62, _LEATHER), (410, 60, 62, _PAD),
        (length + 21, 57, 58, _PAD), (length + 42, 44, 43, _LEATHER),
        (length + 55, 24, 24, _LEATHER), (length + 59, 8, 8, _LEATHER),
    ) if thigh else (
        (-23, 48, 48, _LEATHER), (22, 57, 58, _LEATHER), (49, 55, 57, _LEATHER),
        (52, 54, 56, _IVORY), (57, 54, 56, _SEAM), (72, 59, 59, _CLOTH),
        (83, 55, 56, _CLOTH), (102, 59, 60, _CLOTH), (144, 60, 61, _CLOTH),
        (207, 53, 54, _CLOTH), (251, 48, 50, _CLOTH), (275, 50, 52, _CLOTH),
        (288, 46, 48, _CLOTH), (308, 48, 47, _CLOTH), (322, 43, 45, _CLOTH),
        (332, 45, 46, _CLOTH), (340, 41, 42, _CLOTH), (345, 41, 42, _SEAM),
        (351, 40, 41, _IVORY), (362, 39, 39, _TRIM), (365, 37, 37, _SEAM),
        (length, 31, 32, _KNIT),
    )
    rings, colours = [], []
    for x, width, height, material in profile:
        ring, row = [], []
        for j, (c, s) in enumerate(_circle(40)):
            fold = 1.7 * sin(0.067 * x + j * 0.94) if material == _CLOTH else 0
            ring.append((x + fold * 1.5, (width + fold) * c, (height + fold) * s))
            if material == _CLOTH and j in (5, 6, 7, 14, 15, 16):
                material_at = _TRIM if j in (6, 15) else _IVORY
            else:
                material_at = material
            row.append(material_at)
        rings.append(ring)
        colours.append(row)
    mesh = _Mesh()
    _sew(mesh, rings, colours[1:])
    return mesh.finish()


def boot_mesh():
    """Low-profile suede racing shoe, laced instep and padded ankle strap."""
    mesh = _Mesh()
    rings, colours = [], []
    # Height along the foot, half-width, instep depth, sole rocker, leather.
    for z, w, depth, rocker, material in (
        (0, 16, 61, 17, _SEAM), (4, 27, 84, 7, _SEAM), (13, 34, 108, 2, _LEATHER),
        (32, 38, 121, 0, _LEATHER), (59, 39, 122, 0, _CLOTH),
        (82, 40, 117, 2, _CLOTH), (97, 39, 107, 4, _TRIM),
        (104, 39, 103, 4, _IVORY), (110, 39, 100, 4, _SEAM),
        (121, 40, 94, 3, _CLOTH), (155, 45, 77, 0, _CLOTH),
        (179, 46, 66, 0, _CLOTH), (188, 46, 62, 0, _IVORY),
        (193, 46, 61, 0, _TRIM), (209, 45, 58, 0, _LEATHER),
        (222, 41, 55, 3, _LEATHER), (224, 40, 54, 4, _SEAM), (234, 34, 51, 7, _PAD),
        (243, 22, 45, 13, _PAD), (247, 8, 37, 22, _PAD),
    ):
        ring, row = [], []
        for j, (c, s) in enumerate(_circle(32)):
            # Flatten the rubber tread against the face of the pedal.
            tread = 1 if z in (0, 247) else 0.84
            x = -rocker - (depth - rocker) * max(0, (tread - c) / (1 + tread))
            ring.append((x, w * s, z))
            edge = min(j, 33 - j)
            if 110 < z <= 188 and 7 <= edge <= 14:
                row.append(_LEATHER if edge != 13 else _SEAM)
            else:
                row.append(_SEAM if edge <= 5 else _IVORY if edge == 6 else material)
        rings.append(ring)
        colours.append(row)
    _sew(mesh, rings, colours[1:])

    # High collar sewn into the heel. The shin disappears inside it.
    rings, colours = [], []
    for x, radius, col in (
        (-150, 36, _SEAM), (-146, 40, _LEATHER), (-142, 42, _IVORY),
        (-138, 43, _SEAM), (-115, 44, _LEATHER), (-112, 44, _TRIM),
        (-107, 43, _IVORY), (-91, 41, _LEATHER), (-70, 37, _CLOTH),
    ):
        rings.append([(x, radius * c, 63 + radius * s) for c, s in _circle(32)])
        colours.append(col)
    _sew(mesh, rings, colours[1:])
    lettering(mesh, "DF", _IVORY, lambda u, v: (-0.126 + v * 0.014, u * 0.028, 0.108), (0, 0, 1))

    # Crossed laces bridge a dark tongue. Curve the centre of each lace
    # away from the instep so it sits on the leather.
    def lace(y, z):
        return (-0.156 + 0.5 * z + 14 * y * y, y, z)

    for i in range(6):
        z = 0.112 + i * 0.012
        for side in (-1, 1):
            eye = lace(side * 0.019, z)
            mesh.ball(eye, (0.0025, 0.004, 0.004), _SEAM, n=8, m=4)
            mesh.ball((eye[0] - 0.001, eye[1], z), (0.0018, 0.003, 0.003), 0xAEB2B9, n=8, m=4)
            if i < 5:
                a = lace(0, z + 0.006)
                b = lace(-side * 0.019, z + 0.012)
                mesh.rod(eye, a, 0.0016, _IVORY, shine=0.1)
                mesh.rod(a, b, 0.0016, _IVORY, shine=0.1)
    return mesh.finish()
