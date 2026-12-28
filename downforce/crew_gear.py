"""Pit-only gloves, kneeling pads and footwear, built in the bone frames."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

import numpy as np

from .car_mesh import _circle, _Mesh, _unit
from .crew_cloth import limb, loft
from .human_mesh import INK, IVORY, LEATHER, METAL, SEAM, cloth_shade


def _finger(m, path, colour):
    """Sweep a padded finger around the handle, tapering beyond the last joint."""
    points = np.asarray(path)
    rings = []
    for row, tangent in zip(points, np.gradient(points[:, :3], axis=0), strict=True):
        axis = _unit(tangent)
        u = np.asarray(_unit((axis[1], -axis[0], 0)))
        v = np.cross(axis, u)
        rings.append([row[:3] + row[3] * (x * u + y * v) for x, y in _circle(8)])
    loft(m, rings, [colour] * (len(path) - 1), 0.14)


@lru_cache(maxsize=64)
def glove(role, sign, colour):
    """The grip is at the origin. +X faces out of the back of the right hand."""
    m = _Mesh()
    signal = role == "chief" and sign > 0
    spread = signal or role == "carrier"
    dark = cloth_shade(colour, 0.60)
    # Heel, palm, then the sloped row of knuckles. The heel meets the flexible
    # cuff even when the wrist is folded back against the chief's earpiece.
    rings = []
    for y, width, depth, offset in (
        (-0.046, 0.033, 0.030, 0.000),
        (-0.031, 0.041, 0.035, 0.001),
        (-0.012, 0.052, 0.034, 0.003),
        (0.009, 0.054, 0.031, 0.005),
        (0.024, 0.049, 0.026, 0.007),
        (0.034, 0.041, 0.016, 0.009),
    ):
        rings.append(
            [(offset + depth * x, y - 0.003 * z, -width * z) for x, z in _circle(12)]
        )
    loft(m, rings, [dark, colour, colour, colour, dark], 0.15)
    if role == "carrier":
        # Reinforced palm rests against the crown of the slick and the sidepod.
        m.ball((-0.039, 0.014, 0.003), (0.018, 0.023, 0.031), dark, 0.11, 12, 6)
    for j, length in enumerate((0.057, 0.073, 0.081, 0.073)):
        z = (j - 1.5) * 0.023
        r = (0.011, 0.012, 0.0125, 0.012)[j]
        path = [(0.013, 0.012, z, r * 1.1), (0.016, 0.032, z, r)]
        if spread:
            # The carrier cups a sidewall. The stop signal fans the digits.
            curl, fan = (0.008, 1.44) if signal else (0.055, 1.18)
            tip = 0.028 + length - 0.49 * curl
            path += [
                (0.013 - curl * 0.24, 0.032 + (tip - 0.032) * 0.39, z * 1.06, r),
                (0.008 - curl * 0.62, tip - 0.009, z * (fan - 0.05), r * 0.92),
                (0.005 - curl, tip, z * fan, r * 0.78),
                (0.003 - curl, tip + 0.004, z * fan, r * 0.39),
            ]
        else:
            reach = 0.034 + 0.25 * length
            path += [
                (0.010, reach, z, r),
                (-0.009, reach + 0.003, z, r * 0.98),
                (-0.027, reach - 0.006, z, r * 0.94),
                (-0.038, 0.055 - length * 0.53, z * 0.98, r * 0.82),
                (-0.036, 0.050 - length * 0.53, z * 0.96, r * 0.43),
            ]
        _finger(m, path, colour)
    _finger(
        m,
        [
            (-0.014, -0.026, 0.015, 0.020),
            (-0.025, -0.014, 0.032, 0.018),
            (-0.035, 0.003, 0.047, 0.017),
            (-0.043, 0.021, 0.068 if signal else 0.043, 0.015),
            (-0.044, 0.033, 0.075 if signal else 0.027, 0.012),
            (-0.041, 0.037, 0.078 if signal else 0.023, 0.006),
        ],
        colour,
    )
    # A curved leather reinforcement with two sewn flashes. The stripes sit
    # on the reinforcement's surface, clear of both the seam and the fingers.
    for a, b in pairwise((-1, -0.65, -0.3, 0.0, 0.3, 0.65, 1)):
        for y0, y1, tint in (
            (-0.019, -0.012, dark),
            (-0.012, -0.007, IVORY),
            (-0.007, 0.004, dark),
            (0.004, 0.007, IVORY),
            (0.007, 0.019, dark),
        ):
            corners = ((a, y0), (a, y1), (b, y1), (b, y0))
            m.face(
                tint if abs(a + b) < 1.5 else dark,
                [(0.039 - 0.014 * u**2, y + 0.006 * u, u * 0.042) for u, y in corners],
                0.13,
                [_unit((1, 0, 0.67 * u)) for u, _ in corners],
            )
    data = m.finish().copy()
    if role == "jack":
        # Pronate both palms over the transverse jack grip.
        data[:, [0, 2, 3, 5]] = data[:, [2, 0, 5, 3]] * (-1, 1, -1, 1)
    if sign < 0:
        data[:, (0, 3)] *= -1
        data = data.reshape(-1, 3, 10)[:, ::-1].copy().reshape(-1, 10)
    data.setflags(write=False)
    return data


@lru_cache(maxsize=1)
def knee_pad():
    """Wrap a two-piece protector around the top of the gunner's right shin."""
    m = _Mesh()
    limb(
        m,
        [
            (0.035, 0.081, INK),
            (0.040, 0.085, LEATHER),
            (0.074, 0.083, INK),
            (0.078, 0.080, SEAM),
        ],
        1,
        sides=14,
    )
    m.ball((0, 0, 0.015), (0.084, 0.082, 0.078), LEATHER, 0.09, 14, 7)
    # The crown of the rubber shield lies just inside the 103 mm contact
    # radius used by the kneel solve. Taper the face towards the ankle.
    rings = []
    for z, w, h in (
        (0.034, 0.080, 0.075),
        (0.061, 0.078, 0.072),
        (0.079, 0.066, 0.061),
        (0.085, 0.058, 0.053),
        (0.092, 0.036, 0.034),
        (0.097, 0.015, 0.012),
    ):
        rings.append([(w * x * (1 - 0.13 * y), h * y, z) for x, y in _circle(14)])
    loft(m, rings, [INK, SEAM, INK, 0x242936, INK], 0.18)
    for sign in (-1, 1):
        m.rod(
            (sign * 0.065, 0, 0.048), (sign * 0.078, 0, 0.059), 0.006, METAL, caps=True
        )
    return m.finish()


# Toe and heel share the shoe-base plane. Keep the 212 mm pivot used by
# crew_motion._shoe on the outsole, including on the small fitted shoes.
# Each station gives forward distance, half breadth, sole height and instep.
_LAST = (
    (-0.080, 0.018, 0.036, 0.090),
    (-0.074, 0.039, 0.036, 0.111),
    (-0.055, 0.053, 0.036, 0.124),
    (-0.026, 0.056, 0.035, 0.132),
    (0.011, 0.055, 0.032, 0.139),
    (0.040, 0.056, 0.029, 0.138),
    (0.067, 0.060, 0.027, 0.122),
    (0.100, 0.065, 0.026, 0.101),
    (0.132, 0.066, 0.026, 0.084),
    (0.161, 0.064, 0.027, 0.074),
    (0.186, 0.056, 0.028, 0.067),
    (0.204, 0.038, 0.029, 0.058),
    (0.212, 0.014, 0.030, 0.046),
)


def _upper(row, angle, lift=0):
    y, w, base, top = row
    return (
        (w * 0.96 + lift) * cos(angle),
        y,
        base - 0.003 + (top - base + lift) * sin(angle) ** 0.65,
    )


@lru_cache(maxsize=32)
def shoe(style, buckle=None):
    """A low court shoe, or a strapped work shoe with an inset metal buckle."""
    m = _Mesh()
    edge = cloth_shade(style.upper, 0.68)
    rubber = 0x1D2027
    outline = [
        (sign * w, y, sole) for sign in (1, -1) for y, w, sole, _ in _LAST[::sign]
    ]
    rows = []
    for width, top, dz, tint in (
        (0.94, 0, 0, rubber),
        (1.0, 0, 0.007, rubber),
        (1.0, 0, 0.011, rubber),
        (0.99, 1, -0.004, style.sole),
        (0.96, 1, 0, style.sole),
    ):
        rows.append(([(x * width, y, top * z + dz) for x, y, z in outline], tint))
    # A fan from the centre avoids collinear triangles on the long flat sole.
    for (a, _), (b, colour) in pairwise(rows):
        for j in range(len(a)):
            m.face(colour, (a[j - 1], a[j], b[j], b[j - 1]), 0.085)
    for i, z in ((0, 0), (-1, 0.026)):
        rim = rows[i][0]
        for j in range(len(rim)):
            m.face(
                rubber,
                ((0, 0.059, z), rim[j - 1], rim[j]),
                0.07,
                [(0, 0, -1 if i == 0 else 1)] * 3,
            )
    angles = np.linspace(0, pi, 13)
    vamp = np.asarray([[_upper(row, a) for a in angles] for row in _LAST])
    n = np.cross(*np.gradient(vamp, axis=(0, 1)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    for i in range(len(_LAST) - 1):
        for j in range(len(angles) - 1):
            tint = style.upper
            if i < 3:
                tint = style.heel
            elif 4 <= i <= 7 and 4 <= j <= 7:
                tint = edge
            elif i == 9 or j in (0, 11):
                tint = cloth_shade(style.upper, 0.82)
            corners = (i, i + 1, i + 1, i), (j, j, j + 1, j + 1)
            m.face(tint, vamp[corners], 0.29 if buckle else 0.14, n[corners])
    m.face(style.heel, vamp[0], 0.12)
    m.face(style.upper, vamp[-1, ::-1], 0.12)
    # A rolled heel collar follows the sock, with a contrasting pull tab.
    m.ball((0, -0.014, 0.111), (0.055, 0.054, 0.021), edge, 0.11, 12, 5)
    m.box((0, -0.078, 0.093), (0.031, 0.009, 0.021), style.stripe, 0.1)
    if buckle:
        for a, b in pairwise(angles):
            pts = [
                _upper(_LAST[i], t, 0.004) for i, t in ((5, a), (6, a), (6, b), (5, b))
            ]
            m.face(style.stripe, pts, 0.17)
        for x in (-0.018, 0.018):
            m.rod((x, 0.040, 0.139), (x, 0.067, 0.123), 0.003, buckle, caps=True)
        for y, z in ((0.040, 0.139), (0.067, 0.123), (0.054, 0.134)):
            m.rod(
                (-0.018 if y != 0.054 else -0.003, y, z),
                (0.018, y, z),
                0.003,
                buckle,
                caps=True,
            )
    else:
        # Both inset stripes and eyelets follow the arch. Interpolate along
        # the last so the laces lie on the toe box, even on a side view.
        def on_upper(y, a, lift):
            i = next(i for i, row in enumerate(_LAST) if row[0] >= y)
            lo, hi = np.asarray(_LAST[i - 1]), np.asarray(_LAST[i])
            return _upper(lo + (hi - lo) * ((y - lo[0]) / (hi[0] - lo[0])), a, lift)

        for sign in (-1, 1):
            for start in (0.005, 0.041):
                last = None
                for j in range(5):
                    a = pi / 2 - sign * (pi / 2 - j * pi / 12)
                    row = [
                        on_upper(start + j * 0.009 + dy, a, 0.0025) for dy in (0, 0.018)
                    ]
                    if last:
                        m.face(
                            style.stripe,
                            (*last, *row[::-1]),
                            0.10,
                            [_unit((sign, 0.18, j * 0.25))] * 4,
                        )
                    last = row
            for i in range(4):
                y = 0.048 + i * 0.019
                a = pi / 2 - sign * pi / 6
                end = on_upper(y, a, 0.004)
                m.ball(end, (0.005, 0.005, 0.004), LEATHER, 0.13, 6, 4)
                if i < 3:
                    mid = on_upper(y + 0.0095, pi / 2, 0.005 + sign * 0.0015)
                    for point in (end, on_upper(y + 0.019, pi - a, 0.004)):
                        m.rod(point, mid, 0.003, style.laces, n=5, shine=0.07)
    return m.finish()
