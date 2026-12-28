"""Handoff glove, switch panel, and practical lamps for the cockpit insert."""

from math import cos, sin, tau

from downforce.car_mesh import _Mesh
from downforce.livery_1989 import lettering

INK = 0x141725
NAVY = 0x233358
ALLOY = 0xB5B7BB
IVORY = 0xF7EDD7
YELLOW = 0xF8B921


def handoff():
    m = _Mesh()
    # The marshal's palm cups the underside of the chin guard.
    m.ball((0.026, -0.013, -0.141), (0.057, 0.081, 0.022), 0x33333D, 0.17, n=24, m=14)
    m.ball((0.041, -0.076, -0.138), (0.042, 0.064, 0.036), 0x292A36, 0.15, n=24, m=14)
    for i in range(4):
        x = -0.015 + 0.026 * i
        y = 0.081 - 0.005 * abs(i - 1)
        a = (x, 0.029, -0.14)
        b = (x, y, -0.13)
        c = (x + 0.006, y + 0.021, -0.096 + 0.006 * (i == 1))
        for p, q in ((a, b), (b, c)):
            m.rod(p, q, 0.012, 0x35353E, n=12)
            m.ball(q, (0.012, 0.012, 0.012), 0x35353E, 0.18, n=12, m=6)
    m.rod((0.059, -0.064, -0.145), (0.096, -0.043, -0.125), 0.017, INK, n=12, caps=True)
    m.rod((0.096, -0.043, -0.125), (0.126, -0.031, -0.091), 0.015, INK, n=12, caps=True)
    # Tapered fireproof gauntlet and the striped Wren overalls continue
    # out of the shot on the far side of the car.
    prev = None
    for j, (d, w, col) in enumerate(
        (
            (0.047, 0.035, INK),
            (0.075, 0.042, INK),
            (0.093, 0.043, 0x646678),
            (0.096, 0.043, INK),
            (0.132, 0.050, INK),
            (0.139, 0.054, INK),
            (0.149, 0.054, NAVY),
            (0.165, 0.070, NAVY),
            (0.188, 0.069, IVORY),
            (0.199, 0.066, YELLOW),
            (0.235, 0.072, IVORY),
            (0.249, 0.072, NAVY),
            (0.276, 0.066, NAVY),
            (0.298, 0.072, NAVY),
            (0.321, 0.069, NAVY),
            (0.388, 0.079, NAVY),
            (0.495, 0.082, NAVY),
            (0.65, 0.081, NAVY),
            (0.85, 0.086, NAVY),
        )
    ):
        ring = []
        for i in range(28):
            a = i * tau / 28
            r = w * (1 + 0.035 * sin(6 * a + 2 * j))
            ring.append(
                (
                    0.026 + 0.22 * d + cos(a) * r,
                    -d,
                    -0.153 + 0.21 * d + sin(a) * r * 0.91,
                )
            )
        if prev:
            for i in range(28):
                m.face(col, (prev[i - 1], prev[i], ring[i], ring[i - 1]), 0.12)
        prev = ring
    return m.finish()


def panel():
    m = _Mesh()
    # Horizontal switch plate, tucked into the top of the right-hand rail.
    m.box((0.265, 0.238, 0.551), (0.141, 0.077, 0.024), 0x202536, 0.22)
    m.box((0.265, 0.238, 0.564), (0.134, 0.072, 0.002), 0x393E49, 0.38)
    for x in (0.205, 0.323):
        for y in (0.21, 0.267):
            m.rod((x, y, 0.565), (x, y, 0.567), 0.003, ALLOY, n=8, caps=True)
    for r, z, col in ((0.021, 0.568, INK), (0.018, 0.570, ALLOY), (0.016, 0.572, INK)):
        m.rod((0.286, 0.229, z - 0.004), (0.286, 0.229, z), r, col, n=24, caps=True)
    lettering(
        m,
        "START",
        IVORY,
        lambda u, v: (0.318 + v * 0.011, 0.235 + u * 0.052, 0.5656),
        (0, 0, 1),
        0.0,
    )
    for y, c in ((0.251, YELLOW), (0.231, 0xD93617), (0.211, 0x3BD796)):
        m.rod((0.227, y, 0.565), (0.227, y, 0.571), 0.008, INK, n=16, caps=True)
        m.rod((0.227, y, 0.571), (0.227, y, 0.573), 0.006, c, n=16, caps=True)
    # Fuel pressure, oil, and alternator tell-tales above the steering boss.
    m.box((0.433, 0, 0.56), (0.032, 0.23, 0.033), INK, 0.14)
    m.box((0.416, 0, 0.56), (0.004, 0.219, 0.026), 0x383B41, 0.21)
    for i in range(-5, 6):
        m.rod(
            (0.415, i * 0.018, 0.559),
            (0.411, i * 0.018, 0.559),
            0.007,
            0x191D1D,
            n=16,
            caps=True,
        )
    return m.finish()


def starter():
    m = _Mesh()
    m.rod(
        (0.286, 0.229, 0.565), (0.286, 0.229, 0.583), 0.014, 0xAA1812, n=32, caps=True
    )
    m.ball((0.286, 0.229, 0.583), (0.014, 0.014, 0.003), 0xFA3D24, 0.54, n=28, m=10)
    return m.finish()


def lamps():
    m = _Mesh()
    for i in range(-5, 6):
        col = 0x25F591 if i < 0 else (0xFF9C0C if i < 3 else 0xFF2710)
        m.rod(
            (0.411, i * 0.018, 0.559),
            (0.409, i * 0.018, 0.559),
            0.0055,
            col,
            n=16,
            caps=True,
            shine=1.6,
        )
    for y, c in ((0.251, 0xFFAB10), (0.231, 0xF5120B), (0.211, 0x17FF85)):
        m.rod(
            (0.227, y, 0.573), (0.227, y, 0.575), 0.006, c, n=16, caps=True, shine=1.6
        )
    return m.finish()


def tail_light():
    m = _Mesh()
    for i in range(4):
        m.box((-1.560, 0, 0.225 + i * 0.027), (0.005, 0.108, 0.019), 0xFD1F09, 1.6)
    return m.finish()
