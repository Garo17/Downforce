"""A parked #07 for the walk-up film, in the game's metre-scale body coordinates.

The usual race mesh closes off the footwell and models tensioned shoulder
belts around an already seated driver. Here the bucket is empty, the belts
rest against the bolsters and the steering wheel can be drawn independently.
"""

from functools import lru_cache
from itertools import pairwise

import numpy as np

from downforce import car_1989_mesh as df89
from downforce.adelaide_1989 import Car1989
from downforce.car_mesh import _Mesh, suspension_mesh, wheel_mesh
from downforce.constructors_1989 import team_for
from downforce.driver_1989_mesh import _HUB, SIGMA_NUMBER, steering_mesh
from downforce.livery_1989 import paint_for
from downforce.scene3d import Pose, loaded_wheels, transforms
from downforce.wings_1989_mesh import wings

__all__ = ["car_mesh", "steering_mesh"]


class _EntryBody(_Mesh):
    """Replace only the filler block under the driver with a low floor."""

    def box(self, centre, extent, colour, shine=0.3):
        if centre == (0.14, 0, 0.195) and extent == (0.78, 0.565, 0.225):
            centre, extent = (0.14, 0, 0.091), (0.78, 0.565, 0.032)
        super().box(centre, extent, colour, shine)


def _bucket(m):
    # A sloping, fluted seat with raised hip and shoulder supports. Each
    # station gives the distance forward, cushion height and half width.
    stations = (
        (-0.122, 0.681, 0.126),
        (-0.055, 0.643, 0.142),
        (-0.018, 0.538, 0.159),
        (0.019, 0.408, 0.160),
        (0.038, 0.316, 0.156),
        (0.074, 0.263, 0.154),
        (0.140, 0.247, 0.153),
        (0.240, 0.256, 0.157),
        (0.300, 0.243, 0.154),
        (0.325, 0.112, 0.150),
    )
    m.ball((-0.155, 0, 0.620), (0.041, 0.142, 0.134), 0x24262A, 0.11, n=20, m=12)
    m.box((-0.11, 0, 0.232), (0.18, 0.34, 0.29), 0x11151D, 0.10)
    for s in (-1, 1):
        rows = []
        for x, z, width in stations:
            # Curve the seat forwards at the shoulder and up at the thigh.
            p = np.clip((z - 0.258) / 0.153, 0, 1)

            def pad(fraction, lift, x=x, z=z, width=width, p=p, s=s):
                return (x + p * lift, s * width * fraction, z + (1 - p) * lift)

            rows.append(
                [
                    pad(0, 0),
                    pad(0.50, 0.003),
                    pad(0.70, 0.012),
                    pad(0.85, 0.029),
                    pad(0.95, 0.058),
                    pad(1.02, 0.060),
                    pad(1.15, 0.018),
                    pad(1.19, -0.085),
                ]
            )
        colours = (0x272B34, 0x252932, 0x222630, 0x323641, 0x454B54, 0x1F232A, 0x141820)
        for a, b in pairwise(rows):
            for i, col in enumerate(colours):
                m.face(col, (a[i], b[i], b[i + 1], a[i + 1])[::s], 0.09)
            # Piping along the edge of the moulding.
            m.rod(a[4], b[4], 0.0023, 0x575F66, shine=0.17)

        # Unlatched harness draped to either side of the empty backrest.
        belt = [row[3] for row in rows[:7]]
        for a, b in pairwise(belt):
            for lo, hi, col in ((-0.019, -0.016, 0x50BCBE), (-0.016, 0.012, 0x161A21)):
                m.face(
                    col,
                    [
                        (x + 0.011, y + s * offset, z + 0.011)
                        for (x, y, z), offset in ((a, lo), (b, lo), (b, hi), (a, hi))
                    ][::s],
                    0.13,
                )
        m.box((0.020, s * 0.134, 0.547), (0.012, 0.043, 0.018), 0xA9B0B4, 0.72)
        m.box((0.028, s * 0.134, 0.547), (0.005, 0.036, 0.009), 0x252732, 0.14)
        m.box((0.155, s * 0.125, 0.289), (0.033, 0.029, 0.006), 0x8A9198, 0.61)


def _column(m):
    # Shaft, quick-release collar and the fixed instrument cluster.
    m.rod((0.535, 0, 0.499), _HUB, 0.021, 0x10161E, n=14, caps=True)
    m.rod((0.397, 0, 0.564), (0.382, 0, 0.571), 0.028, 0xBDA260, n=14, caps=True)
    m.box((0.452, 0, 0.492), (0.014, 0.209, 0.112), 0x343942)
    m.box((0.443, 0, 0.492), (0.008, 0.202, 0.106), 0x11161B)
    m.box((0.438, 0, 0.480), (0.003, 0.175, 0.061), 0x6C735C, 0.32)
    for y, col in ((-0.067, 0x7B2720), (0, 0x956132), (0.067, 0x7B2720)):
        m.rod((0.440, y, 0.527), (0.435, y, 0.527), 0.009, 0x545C61, n=12, caps=True)
        m.rod((0.435, y, 0.527), (0.433, y, 0.527), 0.006, col, n=12, caps=True)
    for s in (-1, 1):
        for z, col in ((0.495, 0xDC4A2B), (0.443, 0xFFB22B)):
            y = 0.128 * s
            m.rod((0.46, y, z), (0.45, y, z), 0.014, 0x697581, n=12, caps=True)
            m.rod((0.45, y, z), (0.44, y, z), 0.010, col, n=12, caps=True)


def _chassis():
    m = _EntryBody()
    team = team_for(SIGMA_NUMBER)
    paint = paint_for(team)
    df89._nose(m, team, paint, SIGMA_NUMBER)
    df89._tub(m, team, paint)
    _bucket(m)
    _column(m)
    df89._engine_cover(m, team, paint)
    df89._floor(m, team.pods)
    df89._transaxle(m)
    for side in (-1, 1):
        df89._sidepod(m, side, team, paint)
    wings(m, team.base, team.trim, SIGMA_NUMBER, team.ink)
    return m.finish()


def _wheels():
    pose = Pose.sample(SIGMA_NUMBER - 7, Car1989(0, 0, 0))
    body, *axles = transforms(pose)
    loaded_wheels(pose, axles)
    yield suspension_mesh(
        body, axles, pose.wheel_spin, vintage=True, number=SIGMA_NUMBER
    )
    for i, axle in enumerate(axles):
        wheel = wheel_mesh(i < 2, vintage=True, number=SIGMA_NUMBER).copy()
        # Bake the race shader's contact patch for the stationary wheels.
        radius, drop = axle[3, 2:]
        height = wheel[:, 2] + radius
        f = np.clip((height / radius - 0.15) / 0.24, 0, 1)
        wheel[:, 1] *= 1 + 1.65 * drop / radius * (1 - f * f * (3 - 2 * f))
        wheel[:, :3] += axle[:3, 3]
        wheel[:, 2] = np.maximum(wheel[:, 2], 0)
        yield wheel


@lru_cache(maxsize=2)
def car_mesh(*, steering=True):
    """Return expanded float32 triangles (position, normal, sRGB, gloss).

    With steering=False, draw steering_mesh() separately in the same space.
    Both arrays are read-only and the origin is on the road under the driver.
    """
    parts = [_chassis(), *_wheels()]
    if steering:
        parts.append(steering_mesh())
    vertices = np.concatenate(parts)
    vertices.setflags(write=False)
    return vertices
