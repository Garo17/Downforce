"""Race control's twin-cam fastback. Chassis space in metres, +X forward."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin, tau

import numpy as np

from .car_mesh import _Mesh
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL, Side, Stance, Uniform, move, person
from .medical_mesh import _cockpit, _text
from .scene3d import rotation

AXLE, TRACK, RADIUS = 1.315, 0.78, 0.309
BAR_X, BAR_Z = -0.175, 1.565
BEACONS = (-0.525, -0.262, 0.525, 0.262)
GOLD, NAVY, WHITE = 0xFFCA12, 0x143575, 0xFFFBE8
TYRE, BLACK, GLASS = 0x272732, 0x131723, 0x304864
AMBER, RED, CHROME = 0xF06E0B, 0xCB1519, 0xE1E7E3


@lru_cache(maxsize=1)
def wheel():
    """Polished six-spoke alloys with a recessed barrel and five studs."""
    m = _Mesh()
    m.rod((0, -0.105, 0), (0, 0.105, 0), RADIUS, TYRE, n=32, caps=True, shine=0.10)
    for side in (-1, 1):

        def p(d, a=0, r=0, side=side):
            return (r * cos(a), side * d, r * sin(a))

        for d, r, c in (
            (0.111, 0.289, BLACK),
            (0.114, 0.226, TYRE),
            (0.119, 0.204, CHROME),
            (0.122, 0.182, INK),
            (0.127, 0.103, METAL),
            (0.136, 0.050, NAVY),
        ):
            m.rod(p(d - 0.012), p(d), r, c, n=24, caps=True, shine=0.17 if r > 0.21 else 0.78)
        for j in range(6):
            a = tau * j / 6
            points = (
                p(0.128, a - 0.38, 0.065),
                p(0.128, a + 0.38, 0.065),
                p(0.123, a + 0.23, 0.193),
                p(0.123, a - 0.025, 0.193),
            )
            m.face(CHROME, points, 0.87, [(0, side, 0)] * 4)
        for j in range(5):
            a = tau * j / 5
            m.rod(p(0.126, a, 0.071), p(0.139, a, 0.071), 0.012, BLACK, caps=True)
        m.rod(p(0.134), p(0.141), 0.022, GOLD, caps=True, n=10)
    return m.finish()


def _seated(observer):
    """A radio observer at left and a gloved driver at the right-hand wheel."""
    m = _Mesh()
    head = Head(
        0xB9744E if observer else 0xE3A173,
        0x2C2023,
        cap_colour=NAVY if observer else WHITE,
        peak=NAVY,
        trim=GOLD,
        headset=True,
        microphone=True,
        moustache=observer,
        sunglasses=not observer,
    )
    suit = Uniform(
        NAVY if observer else WHITE,
        GOLD,
        yoke=GOLD if observer else NAVY,
        trousers=NAVY,
        gloves=head.skin if observer else INK,
        long_sleeves=True,
    )
    if observer:
        m.box((0.09, 0.265, 0.73), (0.072, 0.049, 0.162), INK)
        m.rod((0.106, 0.26, 0.805), (0.106, 0.245, 0.96), 0.006, BLACK)
        for i in range(4):
            m.box((0.09, 0.291, 0.761 + i * 0.011), (0.052, 0.008, 0.005), METAL)
        m.box((-0.069, 0.345, 0.48), (0.214, 0.292, 0.031), NAVY)
        m.box((-0.069, 0.345, 0.501), (0.199, 0.262, 0.012), IVORY)
    else:
        ring = [
            (0.171 * cos(t), 0.401 + 0.071 * sin(t), 0.654 + 0.152 * sin(t))
            for t in np.linspace(0, tau, 21)
        ]
        for a, b in pairwise(ring):
            m.rod(a, b, 0.017, BLACK, shine=0.17)
        m.rod((0, 0.63, 0.54), (0, 0.401, 0.654), 0.036, INK)
        m.box((0, 0.401, 0.654), (0.333, 0.034, 0.065), INK)
        m.box((0, 0.38, 0.654), (0.045, 0.012, 0.026), GOLD)

    def arm(s):
        if observer:
            hand = (0.09, 0.258, 0.69) if s > 0 else (-0.146, 0.314, 0.545)
        else:
            hand = (s * 0.161, 0.424, 0.703)
        return Side(
            (s * 0.144, 0.372, 0.366),
            ((s * 0.133, 0.56), -0.094 * s, 0),
            (s * 0.255, 0.126, 0.56),
            hand,
        )

    pose = Stance(
        0.261, -0.052, 0.26 if observer else 0, -0.066 if observer else 0, arm(-1), arm(1)
    )
    return move(
        np.vstack((*person(pose, head, suit), m.finish())),
        (0, -0.4 if observer else 0.4, 0.205),
        rotation(-pi / 2)[:3, :3],
    )


def _flanks(m):
    m.box((0, 0, 0.27), (4.28, 1.305, 0.186), INK)
    m.box((-0.35, 0, 0.325), (1.71, 1.69, 0.12), BLACK)
    for s in (-1, 1):
        # Recessed arch liners, rolled flares and wraparound sills.
        arch = RADIUS + 0.061
        for a, b in ((-2.167, -AXLE - arch), (-AXLE + arch, AXLE - arch), (AXLE + arch, 2.15)):
            x, length = (a + b) / 2, b - a
            m.box((x, s * 0.805, 0.45), (length, 0.216, 0.58), GOLD)
            m.box((x, s * 0.828, 0.19), (length, 0.204, 0.075), NAVY)
            m.box((x, s * 0.913, 0.263), (length, 0.014, 0.023), NAVY)
        for x in (-AXLE, AXLE):
            points = [
                (x + arch * cos(a), s * 0.913, RADIUS + arch * sin(a))
                for a in np.linspace(0, pi, 17)
            ]
            for a, b in pairwise(points):
                m.face(GOLD, (a, b, (*b[:2], 0.74), (*a[:2], 0.74)), normals=[(0, s, 0)] * 4)
                m.face(BLACK, (a, b, (b[0], s * 0.62, b[2]), (a[0], s * 0.62, a[2])))
                m.rod(a, b, 0.015, INK, shine=0.12)
            for a in (points[0], points[-1]):
                m.rod(a, (*a[:2], 0.18), 0.015, INK)
        m.box((0, s * 0.915, 0.514), (1.89, 0.014, 0.291), NAVY)
        _text(m, "SAFETY CAR", (0, s * 0.928, 0.513), 1.733, 0.191, WHITE, (0, s, 0))
        m.box((0, s * 0.914, 0.321), (1.89, 0.015, 0.032), WHITE)
        m.box((0, s * 0.845, 0.629), (1.74, 0.079, 0.438), INK)
        m.box((-0.204, s * 0.792, 0.721), (0.324, 0.081, 0.049), METAL)
        m.box((-0.461, s * 0.929, 0.771), (0.192, 0.038, 0.032), BLACK)
        for x in (-0.65, 0.744):
            m.box((x, s * 0.915, 0.539), (0.011, 0.01, 0.619), INK)


def _deck(m):
    # Width, folded shoulder height and upper surface height at each bulkhead.
    rows = [
        (-2.165, 0.913, 0.838, 0.9),
        (-1.712, 0.913, 0.882, 0.94),
        (-0.84, 0.913, 0.862, 0.91),
        (0.824, 0.913, 0.818, 0.862),
        (1.143, 0.913, 0.8, 0.848),
        (2.079, 0.913, 0.762, 0.809),
        (2.15, 0.913, 0.745, 0.763),
    ]
    for a, b in pairwise(rows):
        x, w, h, z = a
        xx, ww, hh, zz = b
        for s in (-1, 1):
            side = [(x, s * w, 0.74), (xx, s * ww, 0.74), (xx, s * ww, hh), (x, s * w, h)]
            m.face(GOLD, side, normals=[(0, s, 0)] * 4)
            m.face(
                GOLD,
                (side[3], side[2], (xx, s * (ww - 0.081), zz), (x, s * (w - 0.081), z))[::-s],
            )
        if x != -0.84:
            m.face(
                BLACK if x == -1.712 else GOLD,
                (
                    (x, -w + 0.081, z),
                    (xx, -ww + 0.081, zz),
                    (xx, ww - 0.081, zz),
                    (x, w - 0.081, z),
                ),
            )
    for x, w, h, z in (rows[0], rows[-1]):
        pts = (
            (x, -w, 0.74),
            (x, w, 0.74),
            (x, w, h),
            (x, w - 0.081, z),
            (x, -w + 0.081, z),
            (x, -w, h),
        )
        m.face(GOLD, pts[:: 1 if x > 0 else -1])
    for s in (-1, 1):
        # Chequered rear wings.
        for j in range(2):
            for k in range(15):
                m.box(
                    (-2.087 + k * 0.082, s * 0.918, 0.737 + j * 0.082),
                    (0.082, 0.012, 0.082),
                    NAVY if (j + k) % 2 else WHITE,
                )
    hood = _Mesh()
    hood.box((0, 0, 0), (0.445, 1.447, 0.011), NAVY)
    _text(hood, "SAFETY CAR", (0, 0, 0.012), 1.333, 0.246, WHITE, (0, 0, 1))
    for s in (-1, 1):
        for j in range(6):
            hood.box((0.265 + j * 0.037, s * 0.515, 0.006), (0.019, 0.299, 0.014), INK)
    return move(hood.finish(), (1.612, 0, 0.83), rotation(pi, -0.04165)[:3, :3])


def _cabin(m):
    _cockpit(m, False)
    m.box((-0.612, 0, 0.677), (0.469, 1.61, 0.446), INK)
    m.box((0.805, 0, 0.715), (0.165, 1.62, 0.287), INK)
    m.box((-0.267, 0, 1.369), (1.18, 1.435, 0.045), GOLD)
    m.box((-0.267, 0, 1.345), (1.171, 1.426, 0.01), INK)
    m.box((-0.267, 0, 1.403), (1.085, 1.329, 0.031), GOLD)
    m.box((0.325, 0, 1.286), (0.067, 0.292, 0.064), INK)
    m.rod((0.283, 0, 1.361), (0.317, 0, 1.288), 0.016, BLACK)
    for s in (-1, 1):
        # Swept pillars, heated rear glass, opening quarterlights.
        a, b, c = (
            (0.891, s * 0.828, 0.859),
            (0.312, s * 0.704, 1.364),
            (-0.853, s * 0.705, 1.365),
        )
        d, e = (-1.689, s * 0.832, 0.944), (-0.647, s * 0.843, 0.903)
        m.rod(a, b, 0.042, GOLD, n=8)
        m.rod(b, c, 0.031, INK)
        m.rod(c, d, 0.043, GOLD, n=8)
        m.rod(e, (-0.51, s * 0.713, 1.364), 0.044, BLACK)
        m.rod(d, a, 0.022, INK)
        m.face(
            INK, (a, (0.47, s * 0.83, 0.871), (0.47, s * 0.75, 1.205)), normals=[(0, s, 0)] * 3
        )
        m.face(GLASS, (e, d, c, (-0.53, s * 0.715, 1.364)), 0.72, [(0, s, 0)] * 4)
        m.rod((0.962, s * 0.379, 0.857), (0.832, s * 0.562, 0.922), 0.012, INK)
        m.rod((0.833, s * 0.705, 0.923), (0.833, s * 0.132, 0.923), 0.013, INK)
        m.box((-0.267, s * 0.557, 1.423), (1.074, 0.069, 0.017), NAVY)
    m.face(
        GLASS,
        (
            (-1.69, -0.832, 0.944),
            (-0.854, -0.705, 1.368),
            (-0.854, 0.705, 1.368),
            (-1.69, 0.832, 0.944),
        ),
        0.83,
    )
    for j in range(1, 7):
        m.rod(
            (-1.69 + j * 0.119, -0.674, 0.949 + j * 0.06035),
            (-1.69 + j * 0.119, 0.674, 0.949 + j * 0.06035),
            0.005,
            INK,
        )


def _ends(m):
    m.box((2.054, 0, 0.475), (0.193, 1.808, 0.538), GOLD)
    m.box((2.145, 0, 0.608), (0.055, 1.742, 0.2), INK)
    m.box((2.154, 0, 0.445), (0.12, 1.854, 0.105), NAVY)
    m.box((2.119, 0, 0.19), (0.224, 1.858, 0.078), NAVY)
    m.box((2.147, 0, 0.304), (0.121, 0.763, 0.134), INK)
    for z in (0.275, 0.316, 0.561, 0.603, 0.645):
        m.box((2.211 if z < 0.4 else 2.178, 0, z), (0.015, 0.731, 0.012), METAL)
    m.box((2.19, 0, 0.604), (0.032, 0.098, 0.061), GOLD)
    m.box((-2.091, 0, 0.463), (0.15, 1.816, 0.562), GOLD)
    m.box((-2.164, 0, 0.416), (0.131, 1.861, 0.148), NAVY)
    m.box((-2.164, 0, 0.619), (0.075, 1.817, 0.213), BLACK)
    m.box((-2.203, 0, 0.618), (0.019, 0.89, 0.168), NAVY)
    _text(m, "SAFETY CAR", (-2.218, 0, 0.618), 0.843, 0.105, WHITE, (-1, 0, 0))
    m.box((-2.229, 0, 0.418), (0.029, 0.377, 0.114), IVORY)
    _text(m, "SC  1", (-2.247, 0, 0.418), 0.256, 0.081, INK, (-1, 0, 0))
    for s in (-1, 1):
        for y in (0.484, 0.686):
            m.box((2.182, s * y, 0.606), (0.031, 0.184, 0.151), 0xFFF7CA, 0.91)
        m.box((2.179, s * 0.821, 0.606), (0.037, 0.069, 0.152), AMBER)
        m.box((2.038, s * 0.914, 0.606), (0.176, 0.016, 0.086), INK)
        m.box((2.038, s * 0.923, 0.606), (0.151, 0.013, 0.067), AMBER)
        m.box((2.155, s * 0.646, 0.302), (0.051, 0.287, 0.111), INK)
        m.box((2.176, s * 0.646, 0.302), (0.027, 0.231, 0.081), WHITE, 0.91)
        m.box((-2.201, s * 0.675, 0.618), (0.018, 0.41, 0.174), RED, 0.91)
        m.box((-2.211, s * 0.729, 0.658), (0.017, 0.297, 0.064), AMBER)
        m.box((-2.211, s * 0.521, 0.658), (0.017, 0.099, 0.064), WHITE)
        m.box((-2.212, s * 0.677, 0.614), (0.015, 0.422, 0.014), INK)
        m.rod(
            (-2.191, s * 0.579, 0.21), (-2.287, s * 0.579, 0.21), 0.055, CHROME, n=12, caps=True
        )
        m.rod((-2.285, s * 0.579, 0.21), (-2.292, s * 0.579, 0.21), 0.043, INK, n=12, caps=True)
        m.rod((-1.945, s * 0.614, 0.899), (-2.043, s * 0.613, 1.022), 0.047, NAVY)
    m.box((-2.019, 0, 1.035), (0.19, 1.806, 0.054), NAVY)
    m.box((-2.113, 0, 1.045), (0.034, 1.806, 0.045), GOLD)


def _lightbar(m):
    m.box((BAR_X, 0, BAR_Z - 0.089), (0.283, 1.332, 0.05), INK)
    m.box((BAR_X, 0, BAR_Z), (0.253, 0.253, 0.137), NAVY)
    for s in (-1, 1):
        m.box((BAR_X, s * 0.546, BAR_Z - 0.12), (0.193, 0.098, 0.08), INK)
        _text(m, "SC", (BAR_X + s * 0.134, 0, BAR_Z), 0.18, 0.09, WHITE, (s, 0, 0))
    for y in BEACONS:
        m.rod(
            (BAR_X, y, BAR_Z - 0.066), (BAR_X, y, BAR_Z + 0.077), 0.124, AMBER, n=16, caps=True
        )
        m.rod(
            (BAR_X, y, BAR_Z + 0.076),
            (BAR_X, y, BAR_Z + 0.089),
            0.104,
            0xFF9012,
            n=16,
            caps=True,
        )
    m.rod((-0.669, 0.384, 1.414), (-0.955, 0.384, 1.99), 0.009, INK)


@lru_cache(maxsize=1)
def flash():
    """Amber reflector and its hot spot revolving inside each lens."""
    m = _Mesh()
    m.box((0.116, 0, 0), (0.034, 0.164, 0.127), 0xFF7F05)
    m.ball((0.134, 0, 0), (0.024, 0.049, 0.056), 0xFFF045, n=8, m=5)
    m.face(
        0xFF9E05,
        ((0, 0, 0.091), (0.066, -0.068, 0.091), (0.105, 0, 0.091), (0.066, 0.068, 0.091)),
    )
    data = m.finish().copy()
    data[:, 6:9] *= 2.8
    data.setflags(write=False)
    return data


@lru_cache(maxsize=1)
def body():
    m = _Mesh()
    _flanks(m)
    bonnet = _deck(m)
    _cabin(m)
    _ends(m)
    _lightbar(m)
    data = np.vstack((m.finish(), bonnet, _seated(False), _seated(True)))
    data.setflags(write=False)
    return data
