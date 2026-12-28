"""Pit equipment in the crew's local frame, facing +y. Distances in metres."""

from itertools import pairwise
from math import hypot

import numpy as np

from .car_mesh import _circle, _unit
from .livery_1989 import lettering

JACK_PIVOT = (0, -0.51, 0.135)

_RED = 0xDA3524
_CREAM = 0xFFF4D6
_ALLOY = 0xC3C9C8
_STEEL = 0x6B767D
_DARK = 0x303941
_RUBBER = 0x171A20


def brake_disc(m, x, z):
    """A thin red plate, lettered only on the side the driver sees."""
    m.rod((x, -0.006, z), (x, 0.006, z), 0.169, _ALLOY, n=36, caps=True)
    m.rod((x, -0.007, z), (x, 0.007, z), 0.165, 0xFF201A, n=36, caps=True, shine=0.12)

    def line(word, height, width, centre):
        lettering(
            m,
            word,
            0x170F12,
            lambda u, v: (x + u * width, 0.009, z + centre + height * v),
            (0, 1, 0),
            slant=0,
        )

    line("BRAKES", 0.052, 0.257, 0.042)
    line("ON", 0.061, 0.102, -0.036)


def lollipop(m):
    """The workshop study stands the paddle upright on its ferrule."""
    m.rod((0, 0, 0.02), (0, 0, 1.63), 0.014, _CREAM, n=10)
    m.rod((0, 0, 0), (0, 0, 0.04), 0.018, _RUBBER, caps=True)
    m.rod((0, 0, 1.57), (0, 0, 1.618), 0.019, _STEEL, caps=True)
    brake_disc(m, 0, 1.78)
    m.box((0, 0, 1.62), (0.038, 0.026, 0.046), _ALLOY)
    for z in (1.61, 1.63):
        m.rod((0, -0.016, z), (0, 0.016, z), 0.005, _DARK, caps=True)


def _lathe(m, sections):
    """Turn the wrench around +Y. Equal-Y steps form the retaining rings."""
    circle = _circle(12)
    rings = [[(r * x, y, r * z) for x, z in circle] for y, r, _ in sections]
    m.face(sections[0][2], rings[0])
    for ((y, r, _), (end, radius, col)), (a, b) in zip(pairwise(sections), pairwise(rings)):
        normals = [_unit((x * (end - y), r - radius, z * (end - y))) for x, z in circle]
        for i, n in enumerate(normals):
            m.face(col, (a[i - 1], b[i - 1], b[i], a[i]), 0.8, (normals[i - 1],) * 2 + (n, n))
    return rings[-1]


def wheel_gun(m, socket=True):
    """Air wrench. The tip meets the nut at the origin, the hose starts 165 mm below."""
    sections = (
        (-0.350, 0.036, _DARK),
        (-0.340, 0.049, _STEEL),
        (-0.326, 0.049, _DARK),
        (-0.326, 0.054, _STEEL),
        (-0.315, 0.060, _ALLOY),
        (-0.250, 0.060, _ALLOY),
        (-0.250, 0.056, _DARK),
        (-0.243, 0.056, _STEEL),
        (-0.243, 0.058, _ALLOY),
        (-0.146, 0.054, _ALLOY),
        (-0.136, 0.049, _ALLOY),
        (-0.136, 0.040, _STEEL),
        (-0.114, 0.040, _STEEL),
        (-0.106, 0.034, _ALLOY),
        (-0.106, 0.019, _DARK),
    )
    m.face(_DARK, _lathe(m, sections)[::-1])
    # Blued exhaust slots, brass reversing pin and a rubber grip on the
    # cast alloy body. Keep the drive sleeve free to spin independently.
    for y in (-0.232, -0.217, -0.202):
        m.rod((0, y, 0), (0, y + 0.006, 0), 0.059, _DARK, n=12)
    m.rod((0, -0.354, 0), (0, -0.346, 0), 0.023, _STEEL, caps=True)
    m.rod((0, -0.363, 0), (0, -0.353, 0), 0.011, 0xC49748, n=6, caps=True)
    m.rod((0, -0.268, -0.067), (0, -0.283, -0.126), 0.032, _RUBBER, n=10)
    for side in (-1, 1):
        for z in (-0.026, 0.026):
            m.rod((side * 0.04, -0.290, z), (side * 0.056, -0.290, z), 0.007, _DARK, caps=True)
    # Trigger, swept handle, knurled collar and quick-release coupling.
    m.box((0, -0.235, -0.069), (0.026, 0.026, 0.039), _DARK)
    m.rod((0, -0.258, -0.03), (0, -0.285, -0.132), 0.031, _ALLOY, n=10, caps=True)
    m.rod((0, -0.285, -0.127), (0, -0.285, -0.143), 0.034, _STEEL, n=10, caps=True)
    m.rod((0, -0.285, -0.143), (0, -0.285, -0.156), 0.022, 0xC49748, caps=True)
    m.rod((0, -0.285, -0.156), (0, -0.285, -0.165), 0.016, _ALLOY, caps=True)
    if socket:
        gun_socket(m)


def gun_socket(m):
    """Rotating drive and socket, with a paint stripe to show rotation about +Y."""
    sections = (
        (-0.107, 0.019, _DARK),
        (-0.065, 0.019, _STEEL),
        (-0.065, 0.030, _DARK),
        (-0.057, 0.037, _ALLOY),
        (-0.010, 0.037, _STEEL),
        (-0.010, 0.038, _ALLOY),
        (0, 0.038, _ALLOY),
    )
    # The twelve-sided socket tapers to a recessed hexagon.
    rim = _lathe(m, sections)
    lip = [(0.028 * x, 0, 0.028 * z) for x, z in _circle(6)]
    recess = [(x, -0.026, z) for x, _, z in lip]
    for i in range(6):
        m.face(_ALLOY, (rim[2 * i], rim[2 * i - 1], rim[2 * i - 2], lip[i - 1], lip[i]))
        m.face(_DARK, (lip[i], lip[i - 1], recess[i - 1], recess[i]))
    m.face(_RUBBER, recess[::-1])
    m.box((0, -0.034, 0.036), (0.015, 0.042, 0.004), 0xFFCA1C)


# Coordinates across and along the line to the supply. At the second pass
# through (0.24, 0.09) the hose rides over the first strand on the concrete.
_LOOP = np.array(
    [
        (0.09, 0.043),
        (0.24, 0.09),
        (0.40, 0.106),
        (0.54, 0.072),
        (0.61, -0.007),
        (0.58, -0.106),
        (0.47, -0.16),
        (0.33, -0.15),
        (0.248, -0.092),
        (0.224, -0.006),
        (0.24, 0.09),
        (0.255, 0.205),
    ]
)
_LOOP_LENGTH = np.linalg.norm(np.diff(_LOOP, axis=0), axis=1).sum()


def hose_links(start, end, side):
    """World matrices for 16 unit +Z rods, from the gun to the air supply.

    Side is the sign of the world X offset of the loop. Only the axial
    scale changes, preserving the 11 mm radius as the wrench moves.
    """
    points = np.empty((17, 3))
    points[0], points[-1] = start, end
    dx, dy = points[-1, :2] - points[0, :2]
    length = hypot(dx, dy)
    along = np.array((dx / length, dy / length)) if length else np.array((0.0, 1.0))
    across = np.array((along[1], -along[0])) * (side if dy >= 0 else -side)
    floor = 0.014
    height = start[2] - floor
    points[1:-1, 2] = floor
    points[1, :2] = points[0, :2] + 0.001 * across
    points[1, 2] += height * 0.46
    points[2, 2] += height * 0.11
    points[12:15, 2] += (0.007, 0.025, 0.007)

    # Pay out a 2.5 m line. Estimate the slack from a vertical drop and
    # straight run, then correct once for the actual bends at both ends.
    loop = _LOOP @ np.array([across, along])
    slack = 2.5 - length - height
    for _ in range(2):
        scale = max(0.30, min(1.4, slack / _LOOP_LENGTH))
        points[2, :2] = points[0, :2] + scale * (0.025 * across + 0.012 * along)
        points[3:15, :2] = points[0, :2] + scale * loop
        points[15, :2] = (
            points[0, :2] + 0.15 * scale * across + (0.19 * scale + 0.4 * length) * along
        )
        span = np.diff(points, axis=0)
        lengths = np.linalg.norm(span, axis=1)
        slack += 2.5 - lengths.sum()

    # The cable always has a horizontal component, even on the nearly
    # vertical first link. Its horizontal perpendicular fixes roll over time.
    links = np.tile(np.eye(4), (16, 1, 1))
    radial = np.column_stack((-span[:, 1], span[:, 0], np.zeros(16)))
    radial /= np.linalg.norm(radial, axis=1)[:, None]
    links[:, :3, 0] = radial
    links[:, :3, 1] = np.cross(span / lengths[:, None], radial)
    links[:, :3, 2] = span
    links[:, :3, 3] = points[:-1]
    return links


def jack_saddle(m):
    """Piston with 55 mm travel inside the trolley, rubber face uppermost."""
    m.rod((0, 0, 0.018), (0, 0, 0.078), 0.032, _ALLOY, n=12, caps=True)
    m.rod((0, 0, 0.078), (0, 0, 0.087), 0.064, _STEEL, n=16, caps=True)
    m.rod((0, 0, 0.087), (0, 0, 0.095), 0.059, _RUBBER, n=16, caps=True)


def front_jack(m, handle=True):
    """Trolley with an optional lever. The saddle moves independently under the nose."""
    # Taper the two cheeks down towards the lifting pad to clear the wing.
    profile = (
        (-0.59, 0.033),
        (0.025, 0.033),
        (0.025, 0.051),
        (-0.045, 0.071),
        (-0.445, 0.142),
        (-0.56, 0.142),
        (-0.59, 0.115),
    )
    m.box((0, -0.275, 0.046), (0.176, 0.604, 0.036), _DARK)
    m.box((0, -0.517, 0.097), (0.166, 0.131, 0.079), _STEEL)
    m.rod((0, -0.505, 0.108), (0, -0.085, 0.064), 0.032, _ALLOY, n=8, caps=True)
    for side in (-1, 1):
        a = [(0.078 * side, y, z) for y, z in profile]
        b = [(0.102 * side, y, z) for y, z in profile]
        m.face(_DARK, b[::side])
        m.face(_DARK, a[::-side])
        for i in range(len(a)):
            m.face(_DARK, (a[i - 1], a[i], b[i], b[i - 1])[::side])
        for y, r in ((-0.061, 0.043), (-0.529, 0.049)):
            for start, end, radius, col, n in (
                (0.097, 0.134, r, _DARK, 12),
                (0.133, 0.139, r * 0.77, _ALLOY, 12),
                (0.138, 0.145, r * 0.36, _RUBBER, 8),
                (0.144, 0.149, r * 0.21, _ALLOY, 6),
            ):
                m.rod((side * start, y, r), (side * end, y, r), radius, col, n=n, caps=True)
    m.rod((0, 0, 0.056), (0, 0, 0.078), 0.044, _RED, n=12, caps=True)
    m.rod((-0.166, *JACK_PIVOT[1:]), (0.166, *JACK_PIVOT[1:]), 0.016, _ALLOY, caps=True)
    if handle:
        jack_handle(m)


def jack_handle(m):
    """Open tubular fork with both cheeks pinned to the same transverse axle."""
    m.rod((-0.207, -1.11, 0.86), (0.207, -1.11, 0.86), 0.016, _STEEL, n=8, caps=True)
    for side in (-1, 1):
        pivot = (side * 0.133, *JACK_PIVOT[1:])
        m.rod(
            (side * 0.107, *JACK_PIVOT[1:]),
            (side * 0.155, *JACK_PIVOT[1:]),
            0.032,
            _STEEL,
            n=10,
            caps=True,
        )
        m.rod(pivot, (side * 0.198, -1.11, 0.86), 0.018, 0x181D24, n=10, caps=True)
        m.rod(pivot, (side * 0.142, -0.594, 0.237), 0.023, _DARK, n=10, caps=True)
        m.rod(
            (side * 0.055, -1.11, 0.86), (side * 0.18, -1.11, 0.86), 0.022, _RUBBER, n=8, caps=True
        )
