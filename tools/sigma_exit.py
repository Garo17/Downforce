"""Adelaide pit exit and the first section of the straight, in car coordinates."""

from random import Random

import numpy as np

from downforce.car_mesh import _Mesh
from downforce.livery_1989 import lettering
from downforce.pit_apron import _paint
from tools.sigma_paddock import (
    ALLOY,
    CONCRETE,
    GOLD,
    INK,
    NAVY,
    PAINT,
    RED,
    STEEL,
    WHITE,
    _word,
    paddock,
)


def _ground(m):
    # The start of the pit box and its shadow are retained from the preceding shot.
    _paint(m, 0, 0, 260, 90, 0x545A60, -0.008)
    _paint(m, -27.5, 5.54, 103, 4.75, 0x606469, -0.001)
    for y in (3.22, 3.48, 6.95):
        _paint(m, -27.5, y, 103, 0.084, PAINT, 0.003)
    _paint(m, 22.4, 1.15, 3.2, 4.13, 0xA6A49F, -0.002)
    _paint(m, 63.5, 14.04, 125, 9.15, 0x555A60, -0.0016)
    _paint(m, 75, 9.74, 102, 16.63, 0x54595C, -0.0001)
    for i in range(10):
        for y in (10.45, 14.26):
            _paint(m, 7 + 12 * i, y, 5.12, 0.11, PAINT, 0.002)
    for y in (3.21, 17.51):
        _paint(m, 75, y, 102, 0.123, PAINT, 0.002)
    for y in (3.92, 5.53, 11.96, 13.36, 15.9):
        _paint(m, 75, y, 102, 0.293, 0x505559, 0.0003)
    _paint(m, 23.87, 5.14, 0.19, 3.71, PAINT, 0.005)
    for x in (18.2, 28.7, 37.76):
        _paint(m, x, 5.07, 1.45, 0.174, PAINT, 0.003)
        m.face(
            PAINT,
            [(x + 0.53, 4.64, 0.003), (x + 1.55, 5.07, 0.003), (x + 0.53, 5.5, 0.003)],
            0.12,
        )
    # A solid white line keeps exiting drivers separate until the merge.
    _paint(m, 36, 6.95, 24, 0.151, PAINT, 0.003)
    for i in range(7):
        _paint(m, 49 + 4 * i, 6.95, 2.0, 0.151, PAINT, 0.003)
    for i in range(22):
        _paint(m, 25.6 + 3.2 * i, 2.78, 3.2, 0.66, WHITE if i % 2 else RED, 0.002)
    _paint(m, 75, 1.74, 102, 1.37, 0x727B47, 0.001)
    _paint(m, 75, -12.5, 102, 27, 0x8B914E, -0.004)
    _paint(m, 63.5, 18.21, 125, 0.96, 0x8B914E, 0.001)


def _gate(m):
    # The projector's screen-right vector is +Y from the trailing car.
    def label(text, y, w):
        lettering(
            m,
            text,
            WHITE,
            lambda u, v: (23.765, y + w * u, 2.99 + 0.46 * v),
            (-1, 0, 0),
            0.0,
        )

    m.box((24, 5.07, 2.99), (0.44, 6.50, 0.87), NAVY)
    m.box((24, 5.07, 3.46), (0.47, 6.56, 0.075), ALLOY)
    m.box((23.773, 5.07, 2.62), (0.034, 6.50, 0.083), GOLD)
    label("PIT", 3.98, 1.38)
    label("E", 5.267, 0.435)
    for s in (-1, 1):
        points = [
            (23.76, 5.868 + dy + s * dz * 0.73, 2.99 + dz)
            for dy, dz in (
                (-0.077, -0.23),
                (0.077, -0.23),
                (0.077, 0.23),
                (-0.077, 0.23),
            )
        ]
        m.face(WHITE, points, 0.24)
    label("IT", 6.59, 0.729)
    for s in (-1, 1):
        y = 5.07 + 2.97 * s
        m.box((24, y, 1.28), (0.36, 0.28, 2.56), STEEL)
        m.box((24, y, 0.419), (0.65, 0.61, 0.841), CONCRETE)
        m.box((23.975, y, 1.79), (0.38, 0.553, 1.175), INK)
        # Green lamp with a polished outer bezel and a short rain hood.
        for z, lit in ((2.029, False), (1.54, True)):
            for back, front, r, c, shine in (
                (23.79, 23.751, 0.228, STEEL, 0.65),
                (23.75, 23.739, 0.194, 0x141A22, 0.08),
                (23.736, 23.724, 0.169, 0x16EF7A if lit else 0x641C1C, 0.18),
                (23.723, 23.718, 0.121, 0x56FF9D if lit else 0x782528, 0.15),
            ):
                m.rod((back, y, z), (front, y, z), r, c, n=18, shine=shine, caps=True)
            m.box((23.65, y, z + 0.221), (0.26, 0.422, 0.023), INK)
        for j in range(3):
            m.box((23.667, y, 0.23 + j * 0.21), (0.022, 0.55, 0.10), RED)
        for j in range(2):
            a = 5.07 + s * (2.3 + j * 0.39)
            m.face(
                GOLD,
                [
                    (23.76, a + s * dy, 2.99 + dz)
                    for dy, dz in (
                        (0, -0.232),
                        (0.2, -0.232),
                        (0.47, 0.232),
                        (0.27, 0.232),
                    )
                ],
                0.2,
            )
    # Three soft traffic cones mark the nose of the pit wall.
    for i in range(3):
        x, y = 21.26 + 0.81 * i, 7.62
        m.box((x, y, 0.038), (0.336, 0.336, 0.076), INK)
        for j in range(6):
            m.rod(
                (x, y, 0.071 + j * 0.065),
                (x, y, 0.136 + j * 0.065),
                0.12 - 0.017 * j,
                WHITE if j in (2, 3) else 0xF15719,
                n=10,
                caps=True,
            )


def _barriers(m):
    m.box((19.875, -8.21, 1.425), (0.125, 4.25, 2.85), CONCRETE)
    # The pit opening widens onto the straight. The main circuit runs on
    # the far side of the wall, with a common track surface after the lights.
    for side in (-1, 1):
        y = 1.04 if side == -1 else 18.76
        for i in range(16):
            x = 26 + 6 * i
            m.box((x, y, 0.52), (5.98, 0.32, 1.04), CONCRETE)
            m.box((x, y, 0.978), (5.99, 0.34, 0.107), STEEL)
            colour, ink, name = (
                (NAVY, WHITE, "ADELAIDE"),
                (WHITE, RED, "SONITEC"),
                (0x196247, WHITE, "TORO"),
                (GOLD, NAVY, "SLICK"),
            )[i % 4]
            m.box((x, y - side * 0.17, 0.525), (5.93, 0.033, 0.754), colour)
            _word(m, name, x, y - side * 0.205, 0.528, 3.65, 0.49, ink, -side)
            for dx in (-3, 0):
                m.box((x + dx, y, 1.917), (0.07, 0.075, 1.88), STEEL)
                m.rod((x + dx, y, 2.84), (x + dx, y - side * 0.38, 3.15), 0.03, STEEL)
            for z in (1.34, 2.099, 2.815, 3.15):
                m.rod(
                    (x - 3, y - (0.38 * side if z > 3 else 0), z),
                    (x + 3, y - (0.38 * side if z > 3 else 0), z),
                    0.017,
                    STEEL,
                )


def _gallery(m, rng, side):
    """Raked seating in 12 m bays with gangways, fans and steel sunshades."""
    front = 19.82 if side > 0 else -0.31
    start = 30 if side > 0 else 38
    rows = 8
    for j in range(4):
        x = start + j * 12
        m.box((x, front + side * 3.4, 6.35), (12.02, 8.6, 0.24), 0x738595)
        m.box((x, front - side * 0.87, 6.34), (12, 0.12, 0.42), NAVY)
        m.box((x, front - side * 0.932, 6.198), (12, 0.06, 0.09), GOLD)
        for off in (-5.92, 0, 5.92):
            m.box((x + off, front + side * 6.28, 3.14), (0.12, 0.12, 6.28), STEEL)
            m.rod(
                (x + off, front + side * 6.28, 4.4),
                (x + off, front + side * 2.0, 6.21),
                0.065,
                STEEL,
            )
        for row in range(rows):
            depth = front + side * 0.81 * row
            high = 1.27 + row * 0.445
            m.box((x, depth, high - 0.192), (12, 0.81, 0.384), 0x798087)
            m.box(
                (x, depth, high + 0.145),
                (10.95, 0.5, 0.291),
                NAVY if row % 2 else 0x395071,
            )
            for k in range(17):
                if rng.random() < 0.13:
                    continue
                xx = x + (k - 8) * 0.63 + rng.uniform(-0.038, 0.038)
                zz = high + rng.uniform(0.39, 0.52)
                shirt = rng.choice(
                    (NAVY, WHITE, 0x4C8391, RED, GOLD, 0xDBE8E5, 0x4B6CAB, 0x823741)
                )
                skin = rng.choice((0xDAAC8C, 0xE4BEA1, 0x815B41, 0xBE936E))
                m.box((xx, depth, zz), (0.41, 0.31, 0.41), shirt)
                m.ball(
                    (xx, depth - side * 0.03, zz + 0.302),
                    (0.124, 0.127, 0.146),
                    skin,
                    0.06,
                    5,
                    3,
                )
                m.box(
                    (xx, depth, zz + 0.404),
                    (0.24, 0.258, 0.108),
                    rng.choice((INK, 0x503C2F, WHITE, NAVY)),
                )


def _horizon(m, rng):
    # Vegetation behind the far bend closes the gaps under the tree
    # canopy. Keep the straight clear on both sides of the footbridge.
    m.box((124, 6, 1.54), (2.1, 79, 3.3), 0x415440, 0.02)
    shrub = Random(1989)
    for j in range(37):
        m.ball(
            (shrub.uniform(116, 122), -30 + j * 2.1, shrub.uniform(0.25, 1.8)),
            (3.25, 2.98, 2.28),
            shrub.choice((0x415940, 0x586F48, 0x6D804A)),
            0.04,
            7,
            4,
        )
    for y in (0.54, 19.88):
        for j in range(9):
            m.ball(
                (90 + 3.3 * j, y, 0.84),
                (2.76, 2.19, shrub.uniform(1.44, 3.1)),
                shrub.choice((0x526845, 0x68804F, 0x3A543D)),
                0.04,
                7,
                4,
            )
    for i in range(30):
        x, y = rng.uniform(97, 120), rng.uniform(-23, 35)
        h = rng.uniform(4, 11)
        m.rod((x, y, 0), (x, y, h), 0.36, 0x473E32)
        for j in range(4):
            p = (
                x + rng.uniform(-2, 2),
                y + rng.uniform(-2, 2),
                h + rng.uniform(-2.6, 0.4),
            )
            m.ball(
                p,
                (3.68, 3.32, 3.41),
                rng.choice((0x395438, 0x5A7049, 0x61794B)),
                0.03,
                7,
                4,
            )
    for y in (0.51, 19.22):
        m.box((85, y, 2.41), (1.11, 0.72, 4.82), STEEL)
    m.box((85, 9.86, 5.65), (1.36, 20.1, 2.17), NAVY)
    m.box((84.28, 9.86, 4.67), (0.13, 20.1, 0.206), GOLD)
    lettering(
        m,
        "ADELAIDE",
        WHITE,
        lambda u, v: (84.29, 9.86 + 11.87 * u, 5.74 + 1.32 * v),
        (-1, 0, 0),
    )


def circuit():
    """World-space xyz, normals, sRGB and gloss. Launch point stays at zero."""
    tri = paddock().reshape(-1, 3, 10)
    x, y, z = tri[:, :, :3].max(axis=1).T
    # End the garage block at the last full bay and the wall at its next joint.
    old = tri[(x <= np.where(y < -3, 19.945, 21.001)) | ((y > 22) & (z > 1))].reshape(
        -1, 10
    )
    m = _Mesh()
    rng = Random(198907)
    _ground(m)
    _gate(m)
    _barriers(m)
    for side in (-1, 1):
        _gallery(m, rng, side)
    _horizon(m, rng)
    return np.concatenate((old, m.finish()))
