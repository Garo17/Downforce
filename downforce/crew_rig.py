"""Rigid pit-crew parts and a two-link solve for each arm and leg.

Coordinates are metres, with +Y forward and +Z up. Limb meshes start at
their proximal joint and end along local +Y. All matrices returned by pose
are absolute in the worker's frame, ready for the renderer or a GLB node.
"""

from functools import lru_cache
from math import atan2, cos, hypot, sin, sqrt
from typing import NamedTuple

import numpy as np

from . import crew_gear, crew_heads, crew_workwear
from . import human_mesh as human
from .car_1989_mesh import GOLD
from .car_mesh import _Mesh
from .crew_mesh import _branding, _radio
from .human_heads import head_mesh
from .scene3d import rotation

THIGH, SHIN = 0.435, 0.425
UPPER_ARM, FOREARM = 0.32, 0.36  # Includes the palm, not just the wrist.
_SIDES = (("left_", -1), ("right_", 1))
_ZERO = (0, 0, 0)


class Proportions(NamedTuple):
    """Scale the body in its own frame, keeping tool targets in metres."""

    torso: tuple[float, float, float] = (1.0, 1.0, 1.0)
    leg: float = 1.0
    arm: float = 1.0
    glove: float = 1.0

    @property
    def neck(self):
        return 0, 0.038 * self.torso[1], 0.612 * self.torso[2]

    def shoulder(self, sign):
        return sign * 0.206 * self.torso[0], 0, 0.493 * self.torso[2]

    @property
    def hip(self):
        return 0.1 * self.torso[0]


STANDARD = Proportions()
PETITE = Proportions(torso=(0.80, 0.83, 0.89), leg=0.91, arm=0.94, glove=0.88)


def _fit(mesh, scale):
    """Bake the cut into the cached part, including its surface normals."""
    data = mesh.copy()
    data[:, :3] *= scale
    normals = data[:, 3:6]
    normals /= scale
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    data.setflags(write=False)
    return data


def _padded_shin(shin, size):
    """Keep the pad deep enough for the gunner's planted knee to meet the floor."""
    pad = _fit(crew_gear.knee_pad(), (0.84, size.leg, size.leg))
    padded = np.concatenate((shin, pad))
    padded.setflags(write=False)
    return padded


def _glove(role, sign, uniform):
    """Palm-centred grip. The chief's free hand is open for the stop signal."""
    m = _Mesh()
    horizontal = role == "jack"
    wave = role == "chief" and sign > 0
    colour = uniform.gloves

    def point(back, forward, across):
        if horizontal:
            return -sign * across, forward, back
        return sign * back, forward, across

    def finger(a, b, c, radius):
        root, joint, tip = point(*a), point(*b), point(*c)
        m.rod(root, joint, radius, colour, n=6, shine=0.13, caps=True)
        # Round off each fingertip rather than exposing the cap of a tube.
        human._limb(
            m,
            joint,
            tip,
            [
                (-0.18, radius, colour),
                (0.80, radius * 0.90, colour),
                (1.0, radius * 0.51, colour),
            ],
            6,
        )

    # The thumb opposes fingers curled around the grip or spread over a slick.
    palm = (0.057, 0.05, 0.041) if horizontal else (0.041, 0.05, 0.057)
    m.ball(_ZERO, palm, colour, 0.16, 10, 6)
    for j, length in enumerate((0.059, 0.074, 0.080, 0.071)):
        t = (j - 1.5) * 0.024
        if wave or role == "carrier":
            curl = 0.01 if wave else 0.043
            knuckle = (0.006, 0.025 + length * 0.5, 1.1 * t)
            tip = (-curl, 0.025 + length - curl * 0.6, 1.24 * t)
        else:
            knuckle = (0.015, length * 0.68, t)
            tip = (-0.031, length * 0.47, t)
        finger((0.018, 0.009, t), knuckle, tip, 0.013)
    finger(
        (-0.016, -0.019, 0.018),
        (-0.037, 0.01, 0.043),
        (-0.047, 0.032, 0.068 if wave else 0.022),
        0.017,
    )
    # Reinforced leather across the backs of the knuckles.
    patch = (0.047, 0.02, 0.012) if horizontal else (0.012, 0.02, 0.047)
    m.ball(point(0.032, 0.011, 0), patch, human.INK, 0.11, 8, 4)
    if uniform.shoulders is not None:
        # White stitched label on the back of the work glove.
        tab = (0.052, 0.017, 0.005) if horizontal else (0.005, 0.017, 0.052)
        m.box(point(0.043, 0.011, 0), tab, human.IVORY, 0.08)
    return m.finish()


def pit_uniform(role, colour, accent, variant=None):
    """Summer service kit. The same cut is used for the static crew studies."""
    white = 0xFAFAF4
    shorts = role != "chief" and variant != "alternate"
    if variant in ("alternate", "fresh_alt"):
        shoes = human.Shoes(upper=white, heel=colour, stripe=colour, laces=white)
    else:
        shoes = human.Shoes(upper=colour, heel=colour, stripe=white, laces=white, sole=white)
    return human.Uniform(
        white,
        accent,
        yoke=white,
        shoulders=colour,
        trousers=colour,
        shorts=shorts,
        kneepad=role == "gun",
        seams=human.INK,
        gloves=colour,
        shoes=shoes,
    )


@lru_cache(maxsize=64)
def rig(role, colour, branded=True, variant=None, *, accent=GOLD, pit=False):
    """Build a reusable skeleton with independent gloves at the two palms."""
    head = crew_heads.profile(role, colour, accent, variant, pit=pit)
    if pit:
        uniform = pit_uniform(role, colour, accent, variant)
        return crew_workwear.parts(role, head, uniform, branded)
    fresh = variant == "fresh"
    shoes = human.Shoes(heel=accent, stripe=colour) if fresh else human.Shoes()
    uniform = human.Uniform(colour, accent, shoes=shoes, long_sleeves=fresh)
    return parts(role, head, uniform, _branding if branded else None)


def parts(role, head, uniform, markings=None):
    """Build the articulated kit for a specific face, uniform and shirt print."""
    skin = head.skin
    torso = _Mesh()
    torso.ball(_ZERO, (0.196, 0.144, 0.137), uniform.trousers, 0.08, 12, 6)
    torso.vertices.extend(human._shirt(uniform, skin, markings))
    human._limb(torso, (0, 0, 0.51), (0, 0.018, 0.669), [(0, 0.073, skin), (1, 0.058, skin)], 10)
    if role == "chief":
        # The radio was drawn in the original standing pose. Undo its hip
        # offset and forward lean so the belt and cable move with the shirt.
        radio = _Mesh()
        _radio(radio)
        local = human.move(radio.finish(), (0, 0, -0.92))
        torso.vertices.extend(human.move(local, _ZERO, rotation(x=0.035)[:3, :3]))
    bones = {"torso": torso.finish(), "head": head_mesh(head)}
    shoe, shin, thigh, upper = _Mesh(), _Mesh(), _Mesh(), _Mesh()
    human._shoe(shoe, (0, 0), 0, 0, uniform.shoes)
    human._shin(shin, (0, SHIN, 0), _ZERO, uniform, skin)
    human._thigh(thigh, (0, THIGH, 0), _ZERO, uniform, skin)
    human._upper_arm(upper, np.zeros(3), (0, UPPER_ARM, 0), skin, uniform)
    lower = _Mesh()
    # Bury the end of the leather cuff inside the palm, allowing wrist flexion.
    human.forearm(lower, _ZERO, (0, FOREARM - 0.023, 0), skin, uniform)
    shared = {
        "shoe": shoe.finish(),
        "shin": shin.finish(),
        "thigh": thigh.finish(),
        "upper_arm": upper.finish(),
        "forearm": lower.finish(),
    }
    for prefix, _ in _SIDES:
        for name, mesh in shared.items():
            bones[prefix + name] = mesh
    if uniform.kneepad:
        human._kneepad(shin, (0, SHIN, 0), _ZERO)
        bones["right_shin"] = shin.finish()
    for prefix, sign in _SIDES:
        bones[prefix + "hand"] = _glove(role, sign, uniform)
    return bones


def _joint(root, target, first, second, pole):
    """Intersect two spheres in the bend plane defined by the pole vector."""
    x, y, z = root
    dx, dy, dz = target[0] - x, target[1] - y, target[2] - z
    d2 = dx * dx + dy * dy + dz * dz
    if d2 >= (first + second) ** 2:
        # Out of reach. Share the excess between the links proportionally.
        t = first / (first + second)
        return x + t * dx, y + t * dy, z + t * dz
    if d2 <= (first - second) ** 2:
        # Fold fully rather than collapsing both links at a coincident target.
        if d2 < 1e-12:
            k = min(first, second) / hypot(*pole)
            return x + k * pole[0], y + k * pole[1], z + k * pole[2]
        t = 1 + second / sqrt(d2) if first > second else -first / sqrt(d2)
        return x + t * dx, y + t * dy, z + t * dz
    t = (d2 + first * first - second * second) / (2 * d2)
    px, py, pz = pole
    along = (px * dx + py * dy + pz * dz) / d2
    px, py, pz = px - along * dx, py - along * dy, pz - along * dz
    if hypot(px, py, pz) < 1e-8:
        px, py, pz = dy, -dx, 0
    lift = sqrt(max(0, first * first - t * t * d2)) / hypot(px, py, pz)
    return x + t * dx + lift * px, y + t * dy + lift * py, z + t * dz + lift * pz


def _bone(a, b, length, *, hanging=False):
    """Swing local Y to the segment, independent of the elbow or knee bend.

    Start from the hanging rest frame for legs and for the tyre handlers'
    upper arms. They pull their elbows almost straight back as they release
    the rim, where rotating from forward would spin the sleeves abruptly.
    """
    x, y, z = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    d = hypot(x, y, z)
    p, q, r = (x / d, -z / d, y / d) if hanging else (x / d, y / d, z / d)
    if p or r:
        # Rodrigues rotation about (r, 0, -p) in the rest frame.
        k = (1 - q) / (p * p + r * r)
        u, v, w = 1 - p * p * k, -p * r * k, 1 - r * r * k
    else:
        u, v, w = 1.0, 0.0, q
    yx, yz, zx, zz = (v, w, p, r) if hanging else (-p, -r, v, w)
    return np.array(
        [
            (u, x / length, v, a[0]),
            (yx, y / length, yz, a[1]),
            (zx, z / length, zz, a[2]),
            (0, 0, 0, 1),
        ],
        dtype="f4",
    )


def _knee(hip, ankle, side, kneel, scale):
    """Shift the bend direction before solving, so the knee follows an arc."""
    thigh, shin = THIGH * scale, SHIN * scale
    if side < 0 or kneel <= 0:
        # Open the raised knee out of the gunner's elbow path.
        return _joint(hip, ankle, thigh, shin, (side * (0.28 + 0.53 * kneel), 1, 0))
    dz = 0.103 * scale - ankle[2]
    run = sqrt(max(0, shin**2 - dz**2))
    contact = (ankle[0], ankle[1] + run, 0.103 * scale)
    if kneel >= 1:
        return contact
    # Blend the normal bend pole towards the ankle-to-contact direction.
    # Weight the length constraint much more heavily than floor contact once
    # the knee unloads. This keeps thigh stretch under 1% during a pit stop.
    pole = (0.28 * (1 - kneel), 1 - kneel + kneel * run / shin, kneel * dz / shin)
    reach = hypot(contact[0] - hip[0], contact[1] - hip[1], contact[2] - hip[2])
    contact_weight = kneel / (kneel + 256 * (1 - kneel))
    thigh += (reach - thigh) * contact_weight
    return _joint(hip, ankle, thigh, shin, pole)


def _arm(shoulder, palm, pole, size, *, hanging=False):
    upper, lower = UPPER_ARM * size.arm, FOREARM * size.arm
    elbow = _joint(shoulder, palm, upper, lower, pole)
    return _bone(shoulder, elbow, upper, hanging=hanging), _bone(elbow, palm, lower)


def pose(
    role,
    hips,
    lean,
    yaw,
    pitch,
    feet,
    hands,
    *,
    twist=0.0,
    kneel=0.0,
    wrists=None,
    tuck=0.0,
    bank=0.0,
    head_bank=0.0,
    pelvis=0.0,
    size=STANDARD,
):
    """Match rig() order. Feet are shoe-base matrices and hands are palm XYZs.

    Left (-X) comes first. Lean is positive forwards. Head yaw and pitch are
    relative to upright, independent of the torso twist. Kneel blends from
    0 (free stance) to 1 (right knee braced on the apron at the planted toe).
    Wrists are optional absolute 3x3 orientations in the same frame as hands.
    A neutral glove points its fingers along +Y. The pelvis can lead the
    shoulders on a sidestep while the neck compensates for sideways lean.
    """
    # The service paths specify a stock hip height and heel rise. Keep the
    # footprint on the apron while fitting the stance to the shorter legs.
    if size.leg != 1:
        hips = (hips[0], hips[1], hips[2] * size.leg)
    torso = rotation(twist, y=bank, x=-lean)
    torso[:3, 3] = hips
    head = rotation(yaw, y=head_bank, x=pitch)
    head[:3, 3] = hips + torso[:3, :3] @ size.neck
    bones = {"torso": torso, "head": head}
    x, y, z = map(float, hips)
    ct, st = cos(twist), sin(twist)
    cx, cy = size.hip * cos(pelvis), size.hip * sin(pelvis)
    # A carrier opens the elbows wider to clear the sidewall of the tyre.
    outward, down = (1.0, 0.45) if role == "carrier" else (0.58, 1.0)
    # The two fitters between the axles have little room to flare their elbows.
    outward *= 1 - 0.96 * tuck
    down += 0.31 * tuck
    hands = tuple(hands)
    for (prefix, sign), foot, palm in zip(_SIDES, feet, hands, strict=True):
        hip = (x + sign * cx, y + sign * cy, z)
        if size.leg != 1:
            foot = foot.copy()
            foot[2, 3] *= size.leg
        ankle = tuple(map(float, foot[:3, 3] + 0.086 * size.leg * foot[:3, 2]))
        knee = _knee(hip, ankle, sign, kneel, size.leg)
        shoulder = torso[:3, 3] + torso[:3, :3] @ size.shoulder(sign)
        pole = (sign * outward * ct + 0.6 * st, sign * outward * st - 0.6 * ct, -down)
        palm = tuple(map(float, palm))
        bones[prefix + "shoe"] = foot
        bones[prefix + "shin"] = _bone(knee, ankle, SHIN * size.leg, hanging=True)
        bones[prefix + "thigh"] = _bone(hip, knee, THIGH * size.leg, hanging=True)
        bones[prefix + "upper_arm"], bones[prefix + "forearm"] = _arm(
            shoulder, palm, pole, size, hanging=role == "carrier"
        )
    if role == "jack":
        # Both palms turn with the crossbar, even as the elbows open.
        left, right = hands
        bar = atan2(right[1] - left[1], right[0] - left[0])
    if wrists is None:
        wrists = (None, None)
    for (prefix, sign), palm, wrist in zip(_SIDES, hands, wrists, strict=True):
        forearm = bones[prefix + "forearm"]
        if wrist is not None:
            hand = np.eye(4, dtype="f4")
            hand[:3, :3] = wrist
        elif role == "jack":
            hand = rotation(bar, x=atan2(forearm[2, 1], hypot(*forearm[:2, 1])))
        elif role == "chief" and sign < 0:
            # Keep the grip vertical around the shaft of the stop paddle.
            hand = rotation(atan2(-forearm[0, 1], forearm[1, 1]))
        else:
            hand = forearm.copy()
            hand[:3, 1] /= hypot(*hand[:3, 1])
        hand[:3, 3] = palm
        bones[prefix + "hand"] = hand
    return bones
