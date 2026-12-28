"""Pose the four Wren maids, complete with silver wheel-nut service."""

import os
import sys
from itertools import pairwise
from math import cos, pi, sin, tau
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from downforce import human_mesh, maid_rig, wheel_1989_mesh
from downforce.car_mesh import _circle, _Mesh, _wheel_mesh
from downforce.crew_motion import _at
from downforce.scene3d import rotation
from tools.crew_glb import write_glb
from tools.preview_catgirl_crew import (
    _chief,
    _gunner,
    _jack,
    _place,
    _study,
    photograph,
)

OUTPUT = ROOT / "output/Adelaide 1995/1989/Maids"
STEM = "Wren DF-89 - Maid Service"


def _tray():
    m = _Mesh()
    # Reflective spun lip, raised foot and an inset gold line.
    human_mesh._loft(
        m,
        [
            ([(r * x, r * y, z) for x, y in _circle(56)], tint)
            for r, z, tint in (
                (0.077, 0.000, 0x35394A),
                (0.081, 0.005, 0x9A9CA7),
                (0.143, 0.008, 0x676E7B),
                (0.177, 0.019, 0xACB5C0),
                (0.187, 0.025, 0x565C72),
                (0.187, 0.030, 0xF5F7FB),
                (0.183, 0.032, 0xCACAD0),
                (0.178, 0.031, 0xC69244),
                (0.174, 0.029, 0xFFFFFF),
                (0.151, 0.014, 0x8F96AD),
                (0.145, 0.013, 0xDCE1EC),
                (0.138, 0.013, 0xAAF0FF),
            )
        ],
    )
    return m.finish()


def _napkin():
    m = _Mesh()
    for z, width, tint in (
        (0.019, 0.209, 0xD2CDE2),
        (0.024, 0.206, 0xFFBF44),
        (0.028, 0.205, 0xFFF8EC),
    ):
        m.box((0, 0, z), (width, width, 0.005), tint, 0.08)
    return m.finish()


def _nut():
    # A bored, chamfered hexagon over a captive washer. The top annulus
    # and the internal thread can both be seen on the turning model.
    m = _Mesh()

    def ring(radius, z, hexagonal=False):
        points = []
        for i in range(48):
            a = tau * i / 48
            r = radius / cos((a % (pi / 3)) - pi / 6) if hexagonal else radius
            points.append((r * cos(a), r * sin(a), z))
        return points

    layers = [
        (ring(0.029, 0), 0x47485A),
        (ring(0.070, 0), 0x737584),
        (ring(0.070, 0.008), 0xAAAAB8),
        (ring(0.065, 0.011), 0xF0EDF1),
        (ring(0.052, 0.011, True), 0x827F90),
        (ring(0.057, 0.017, True), 0xE7DEF1),
        (ring(0.057, 0.063, True), 0x9E9AA4),
        (ring(0.049, 0.072, True), 0xDDD8DF),
        (ring(0.045, 0.073), 0xFFF5EE),
        (ring(0.033, 0.073), 0xC5BBC0),
        (ring(0.029, 0.068), 0x777783),
    ]
    for i in range(7):
        layers.append((ring(0.029, 0.065 - i * 0.009), 0x333240))
        layers.append((ring(0.026, 0.060 - i * 0.009), 0x686672))
    layers.append(layers[0])
    for (a, _), (b, tint) in pairwise(layers):
        for j in range(len(a)):
            m.face(tint, (a[j - 1], a[j], b[j], b[j - 1]), 0.86)
    return m.finish()


def _service(build, size):
    rim = wheel_1989_mesh.rim_for(7)._replace(lip=0xE3AD54, face=0xAE702B)
    wheel = _wheel_mesh(False, False, False, False, rim, False)
    tyre = _at(0.083, 0.456, 0.344, -0.51)
    palm = (-0.238, 0.356, 1.141)
    salver = _at(palm[0], palm[1] + 0.023, palm[2] + 0.029, -0.25)
    return _study(
        build,
        size,
        "carrier",
        {
            "Rear slick": _place(wheel, tyre),
            "Silver tray": _place(_tray(), salver),
            "Linen napkin": _place(_napkin(), salver @ rotation(-0.46)),
            "Centre nut": _place(_nut(), salver @ _at(0, 0, 0.031, 0.15)),
        },
        (palm, (0.144, 0.383, 0.716)),
        height=0.895,
        lean=0.093,
        yaw=0.27,
        pitch=-0.012,
        bank=0.097,
        wrists=(rotation(0.30, y=-pi / 2)[:3, :3], rotation(0.32, y=-pi / 2)[:3, :3]),
    )


def lineup():
    return {
        name: (model, pose(maid_rig.rig, maid_rig.SIZE))
        for name, model, pose in (
            ("Wheel gunner", _at(-1.223, 0, 0, -0.22), _gunner),
            ("Crew chief", _at(-0.409, -0.085), _chief),
            ("Tyre carrier", _at(0.477, 0.013), _service),
            ("Front jack", _at(1.272, 0.0, 0, 0.251), _jack),
        )
    }


if __name__ == "__main__":
    import pygame as pg

    OUTPUT.mkdir(exist_ok=True, parents=True)
    groups = lineup()
    write_glb(OUTPUT / f"{STEM}.glb", groups)
    pg.image.save(photograph(groups), OUTPUT / f"{STEM}.png")
    print(OUTPUT)
