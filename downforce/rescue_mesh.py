"""Adelaide fire crews. Local +Y faces the incident, Z up, distance in metres."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin, sqrt, tau

import numpy as np

from .car_mesh import _circle, _Mesh
from .goldstone import _LETTERS
from .human_heads import Head, head_mesh
from .human_mesh import (
    INK,
    IVORY,
    METAL,
    Shoes,
    Side,
    Stance,
    Uniform,
    _leg,
    _limb,
    _loft,
    forearm,
    hand,
    move,
    person,
)
from .scene3d import rotation

STEPS, STRIDE = 16, 1.52
_HIPS, _LEAN = 0.89, 0.126
HIPS = (0, 0, _HIPS)
CHIN = tuple((0, 0, _HIPS) + rotation(x=-_LEAN)[:3, :3] @ (0, 0.038, 0.612))
GRIP = (0.164, 0.543, 1.137)
MUZZLE = (0, 0.255, 0)
_RED, _TAPE, _BOOT, _TRIM = 0xEF3721, 0xFFEB4D, 0x1F2430, 0x831F18
_GEAR = Uniform(
    _RED,
    _TAPE,
    yoke=_RED,
    trousers=0xD8271B,
    gloves=0x41444A,
    seams=_BOOT,
    shoes=Shoes(_BOOT, INK, _TAPE, _BOOT, _BOOT),
    long_sleeves=True,
)
_FACES = (
    Head(0xBB7953, 0x2B1915, 69, cap=0, moustache=True),
    Head(0xE5AC80, 0x704427, 62, cap=0, brow=146),
    Head(0xDF9264, 0x533324, 73, cap=0, nose=130),
    Head(0x865238, 0x211A17, 67, cap=0, moustache=True),
    Head(0xE7B387, 0x473A32, 62, cap=0, moustache=True),
    Head(0xCF8965, 0x3E2518, 72, cap=0, part=-1),
)


@lru_cache(maxsize=2)
def _helmet(backup):
    """Swept brim, turned edge, ear curtains and a hinged smoke visor."""
    m = _Mesh()
    colour = 0xFFBF1A if backup else IVORY
    # Lower the back of the brim to cover the nape. The front lip clears the eyes.
    shell = []
    for height, width, depth, rake, tint in (
        (0.120, 0.121, 0.143, 0.038, INK),
        (0.128, 0.153, 0.194, 0.054, INK),
        (0.136, 0.154, 0.194, 0.054, colour),
        (0.144, 0.128, 0.145, 0.042, colour),
        (0.163, 0.124, 0.143, 0.033, _TRIM),
        (0.178, 0.124, 0.142, 0.028, _TAPE),
        (0.221, 0.110, 0.129, 0.014, colour),
        (0.255, 0.076, 0.096, 0.006, colour),
        (0.266, 0.04, 0.053, 0, colour),
    ):
        ring = [
            (width * x, depth * y - 0.011, height + rake * y) for x, y in _circle(18)
        ]
        shell.append((ring, tint))
    _loft(m, shell)
    crest = [
        (0, -0.121, 0.211),
        (0, -0.069, 0.269),
        (0, 0.047, 0.277),
        (0, 0.115, 0.225),
    ]
    for a, b in pairwise(crest):
        m.rod(a, b, 0.014, colour, n=8)
    m.ball((0, -0.064, 0.056), (0.106, 0.07, 0.093), _BOOT, 0.07, 12, 6)
    for s in (-1, 1):
        m.ball((s * 0.09, -0.025, 0.069), (0.029, 0.079, 0.082), _BOOT, 0.06, 8, 5)
        m.rod((s * 0.093, 0.03, 0.094), (s * 0.052, 0.066, 0.009), 0.013, INK)
        m.rod(
            (s * 0.11, 0.017, 0.156), (s * 0.129, 0.017, 0.156), 0.023, INK, caps=True
        )
        m.rod(
            (s * 0.13, 0.017, 0.156), (s * 0.133, 0.017, 0.156), 0.012, METAL, caps=True
        )
    # The second member keeps the shield raised while reporting on the radio.
    visor = []
    for i in range(-7, 8):
        x, y = sin(i * 0.213), cos(i * 0.213)
        visor.append(
            [
                (x * 0.12, y * 0.139 + 0.006, 0.16 + dz * y)
                for dz in (
                    (0.005, 0.051, 0.062, 0.067)
                    if backup
                    else (-0.088, -0.082, -0.013, 0.007)
                )
            ]
        )
    for row, other in pairwise(visor):
        for i, tint in enumerate((INK, 0x25394B, 0x537F94)):
            m.face(tint, (row[i], row[i + 1], other[i + 1], other[i]), 0.85)
    return m.finish()


@lru_cache(maxsize=6)
def _face(index):
    # Omit the hair entirely above the brow so no locks pierce the shell.
    triangles = head_mesh(_FACES[index]).reshape(-1, 3, 10)
    visible = triangles[:, :, 2].min(axis=1) <= 0.155
    data = np.concatenate((triangles[visible].reshape(-1, 10), _helmet(index % 2)))
    data.setflags(write=False)
    return data


def head(index):
    """Place at CHIN. Even roster numbers carry the extinguisher."""
    return _face(index % len(_FACES))


def _badge(m):
    m.face(_BOOT, [(0, 0.15, 0.471), (-0.067, 0.113, 0.565), (0.067, 0.113, 0.565)])
    # Rear identification panel. White reflective lettering on dark cloth.
    m.box((0, -0.144, 0.403), (0.269, 0.012, 0.10), INK, 0.07)
    for i, letter in enumerate("FIRE"):
        for row, bits in enumerate(_LETTERS[letter]):
            for col in range(5):
                if bits & (16 >> col):
                    x = (i * 6 + col - 11) * 0.010
                    z = 0.403 + (3 - row) * 0.011
                    m.face(
                        IVORY,
                        [
                            (x + u, -0.151, z + v)
                            for u, v in (
                                (-0.005, -0.0055),
                                (0.005, -0.0055),
                                (0.005, 0.0055),
                                (-0.005, 0.0055),
                            )
                        ],
                        0.37,
                    )
    # Zip fly, utility pockets, belt pouches and reflective tape.
    m.box((0, 0.15, 0.297), (0.027, 0.011, 0.367), _TRIM, 0.07)
    for side in (-1, 1):
        x = side * 0.082
        m.box((x, 0.143, 0.286), (0.103, 0.018, 0.098), _TRIM)
        m.box((x, 0.155, 0.293), (0.10, 0.01, 0.081), _RED)
        m.box((x, 0.161, 0.321), (0.106, 0.012, 0.029), 0xCC2519)
        m.rod((x, 0.167, 0.317), (x, 0.171, 0.317), 0.006, METAL, caps=True)
        m.box((side * 0.117, -0.137, 0.074), (0.098, 0.055, 0.127), _BOOT)
        m.box((side * 0.117, -0.169, 0.099), (0.1, 0.015, 0.043), INK)
        m.box((0, side * 0.147, 0.197), (0.248, 0.022, 0.055), _TAPE)
        m.box((0, side * 0.16, 0.197), (0.248, 0.005, 0.031), IVORY)
    m.box((-0.077, 0.15, 0.407), (0.089, 0.009, 0.056), INK)
    for i in range(4):
        for j in range(3):
            if (i + j) % 2 == 0:
                m.box(
                    (-0.104 + i * 0.018, 0.156, 0.393 + j * 0.014),
                    (0.018, 0.003, 0.014),
                    IVORY,
                )


def _extinguisher(m, grip):
    x, y, z = grip
    y += 0.038
    red = 0xCE101C
    # Enamel bottle, rubber foot, inspection label and valve.
    bottle = []
    for h, r, paint in (
        (-0.559, 0.086, INK),
        (-0.542, 0.102, INK),
        (-0.506, 0.102, _BOOT),
        (-0.502, 0.098, red),
        (-0.219, 0.098, red),
        (-0.169, 0.098, IVORY),
        (-0.14, 0.098, red),
        (-0.113, 0.086, red),
        (-0.09, 0.05, red),
        (-0.086, 0.03, red),
        (-0.052, 0.028, METAL),
    ):
        bottle.append(([(x + r * u, y + r * v, z + h) for u, v in _circle(16)], paint))
    _loft(m, bottle)
    m.box((x, y + 0.095, z - 0.344), (0.092, 0.01, 0.184), IVORY)
    m.box((x, y + 0.101, z - 0.286), (0.081, 0.004, 0.043), 0x163655)
    for i in range(5):
        m.box((x, y + 0.101, z - 0.331 - 0.017 * i), (0.066, 0.003, 0.005), INK)
    m.rod((x, y, z - 0.058), (x, y, z - 0.015), 0.03, 0xB78A47, caps=True)
    m.rod(
        (x, y + 0.014, z - 0.06), (x, y + 0.055, z - 0.06), 0.023, INK, n=10, caps=True
    )
    m.rod(
        (x, y + 0.055, z - 0.06),
        (x, y + 0.058, z - 0.06),
        0.019,
        IVORY,
        n=10,
        caps=True,
    )
    m.box((x, y - 0.037, z - 0.023), (0.152, 0.036, 0.025), INK)
    m.box((x, y - 0.037, z + 0.029), (0.156, 0.032, 0.016), red)
    path = (
        (x, y, z - 0.047),
        (x + 0.082, y + 0.06, z - 0.046),
        (-0.198, 0.413, 0.784),
        (-0.085, 0.449, 0.731),
        (0.021, 0.489, 0.753),
        (0.12, 0.511, 0.863),
        (0.149, 0.525, 1.003),
        GRIP,
    )
    for a, b in pairwise(path):
        m.rod(a, b, 0.016, INK, n=8, shine=0.2)
        m.ball(a, (0.016,) * 3, INK, 0.2, 6, 4)


@lru_cache(maxsize=1)
def nozzle():
    """Rotate around GRIP. Local +Y passes through the centre of the outlet."""
    m = _Mesh()
    hand(m, (0, 0, 0), 1, _GEAR)
    for a, b, r, paint in (
        (-0.058, 0.095, 0.023, INK),
        (0.069, 0.092, 0.031, METAL),
        (0.092, 0.133, 0.027, _TAPE),
        (0.133, 0.235, 0.031, INK),
        (0.235, MUZZLE[1] - 0.001, 0.036, _BOOT),
        (MUZZLE[1] - 0.009, MUZZLE[1], 0.022, 0x050608),
    ):
        m.rod((0, a, 0), (0, b, 0), r, paint, n=12, caps=True)
    for y in (0.15, 0.169, 0.188):
        m.rod((0, y, 0), (0, y + 0.008, 0), 0.034, _BOOT, n=10, caps=True)
    return m.finish()


def _blanket(m, grip):
    x, y, z = grip
    z -= 0.162
    m.rod(
        (x, y - 0.233, z), (x, y + 0.233, z), 0.106, IVORY, n=14, caps=True, shine=0.08
    )
    for side in (-1, 1):
        strap = y + side * 0.139
        m.rod((x, strap - 0.018, z), (x, strap + 0.018, z), 0.111, INK, n=14, caps=True)
        m.box((x, strap, z + 0.126), (0.031, 0.024, 0.089), INK)
        # Edges of the folded blanket visible inside the webbing.
        for layer in range(4):
            r = 0.089 - layer * 0.022
            end = y + side * (0.234 + 0.002 * layer)
            m.rod(
                (x, end, z),
                (x, end + side * 0.003, z),
                r,
                (0xBCB9AF, IVORY)[layer % 2],
                n=14,
                caps=True,
            )
    m.box((x, y, z + 0.162), (0.032, 0.29, 0.023), _BOOT)
    m.box((x - 0.106, y, z), (0.012, 0.184, 0.082), _TRIM)
    m.box((x - 0.113, y, z), (0.005, 0.122, 0.02), IVORY)


def _radio(m, grip):
    x, y, z = grip
    x -= 0.035
    m.box((x, y, z), (0.069, 0.049, 0.171), _BOOT)
    m.box((x, y + 0.025, z + 0.051), (0.06, 0.006, 0.048), INK)
    for i in range(4):
        m.box((x, y + 0.029, z + 0.066 - i * 0.009), (0.05, 0.004, 0.004), 0x7F827F)
    m.box((x - 0.036, y, z + 0.019), (0.008, 0.022, 0.036), _RED)
    m.rod((x + 0.019, y, z + 0.085), (x + 0.026, y, z + 0.239), 0.006, INK, caps=True)
    m.rod((x - 0.014, y, z + 0.085), (x - 0.014, y, z + 0.106), 0.01, INK, caps=True)


@lru_cache(maxsize=4)
def torso(backup, working=False):
    """Two arm poses. Keep chin and nozzle pivots fixed between them."""
    carry = (-0.353, 0.261 if working else 0.167, 0.939 if working else 0.865)
    left = Side(
        (-0.16, -0.012, 0.48),
        ((-0.18, -0.132), 0.26, 0),
        (-0.335, 0.044, 1.081),
        carry,
        not backup,
    )
    if backup:
        elbow = (0.317, 0.261, 1.177) if working else (0.282, 0.096, 1.073)
        palm = (0.146, 0.315, 1.454) if working else (0.154, 0.389, 1.116)
    else:
        elbow = (0.308 if working else 0.252, 0.241, 1.158)
        palm = None
    right = Side((0.144, 0.194, 0.482), ((0.187, 0.125), -0.19, 0), elbow, palm)

    def equipment(m):
        if backup:
            _blanket(m, carry)
            _radio(m, palm)
        else:
            _extinguisher(m, carry)
            forearm(m, elbow, GRIP, None, _GEAR)
        m.rod(
            (0, 0.067, 1.393),
            (0, 0.091, 1.506),
            0.095,
            _BOOT,
            n=12,
            caps=True,
            shine=0.08,
        )

    stance = Stance(_HIPS, _LEAN, 0, 0, left, right)
    _, coat, _ = person(
        stance,
        _FACES[int(backup)],
        _GEAR,
        markings=_badge,
        equipment=equipment,
        split_hips=True,
    )
    return coat


def _stride(t):
    """Longitudinal foot position, boot pitch and clearance through one stride."""
    # The planted sole moves backwards relative to the hips at ground speed.
    if t < 0.5:
        return (
            (0.25 - t) * STRIDE,
            -0.11 * max(0, 1 - 8 * t) + 0.42 * max(0, 8 * t - 3),
            0,
        )
    u = 2 * t - 1
    swing = u * u * (3 - 2 * u)
    return (
        0.5 * STRIDE * (swing - 0.5 - u * (1 - u) * (1 - 2 * u)),
        0.42 * (1 - swing) - 0.11 * swing,
        0.126 * sin(pi * u) ** 2,
    )


@lru_cache(maxsize=STEPS + 1)
def lower(phase=None):
    """Planted feet or one of STEPS evenly spaced samples of a STRIDE metre gait."""
    m = _Mesh()
    t = phase / STEPS if phase is not None else 0
    height = _HIPS + 0.024 * (1 - cos(2 * tau * t))
    m.ball((0, 0, height), (0.196, 0.144, 0.137), _GEAR.trousers, 0.08, 12, 6)
    for sign in (-1, 1):
        if phase is None:
            y, pitch, lift = 0.131 * sign, 0, 0
            x, yaw = 0.183 * sign, -sign * 0.23
        else:
            y, pitch, lift = _stride((t + (0.5 if sign == 1 else 0)) % 1)
            x, yaw = 0.113 * sign, -sign * 0.054
        # Solve for the forward knee in the sagittal plane. Build each boot
        # on its own local floor, then raise the complete swinging leg.
        hip = (sign * 0.1, 0, height - lift)
        ankle = (
            x,
            y + 0.086 * sin(pitch),
            0.086 * cos(pitch) + max(0.212 * sin(pitch), -0.08 * sin(pitch)),
        )
        dy, dz = ankle[1], hip[2] - ankle[2]
        bend = sqrt(max(0, 0.45**2 / (dy**2 + dz**2) - 0.25))
        knee = ((hip[0] + x) / 2, dy / 2 + dz * bend, hip[2] - dz / 2 + dy * bend)
        leg = _Mesh()
        _leg(leg, hip, knee, ((x, y), yaw, pitch), _GEAR)
        _limb(
            leg,
            ankle,
            knee,
            [
                (0, 0.068, _BOOT),
                (0.30, 0.083, _BOOT),
                (0.34, 0.085, INK),
                (0.415, 0.086, _TAPE),
                (0.484, 0.09, IVORY),
                (0.536, 0.092, _TAPE),
                (0.555, 0.091, _TRIM),
            ],
            10,
        )
        m.vertices.extend(move(leg.finish(), (0, 0, lift)))
    return m.finish()
