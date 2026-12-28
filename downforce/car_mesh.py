"""Solid, metre-scale DF-01 and DF-89 parts for the race view.

Vertices are packed xyz, unit normal, sRGB and specular strength. The body
uses the simulation's axes (+x forward, +y right, +z above the road). Wheels
have a separate origin at the axle and turn about local y.
"""

from functools import lru_cache
from itertools import pairwise
from math import asin, cos, pi, sin, sqrt, tau

import numpy as np

from . import wheel_1989_mesh
from .aerodynamics import Wing
from .car_art import _HELMETS, CREAM, GOLD, INK, NICKEL, STEEL
from .paddock import insignia
from .scene3d import tyre_half_width

_PAINT = (0x087562, 0x8E44AB, 0xF9880D, 0x556774, 0xEB3924, 0x245DBB)
_BLACK = 0x0D1516
_CHROME = 0xD6DDD9
_BRASS = 0xCC9144
_GUNMETAL = 0x344449
_LEATHER = 0x8B4625


def _unit(v):
    size = sqrt(sum(a * a for a in v))
    return tuple(a / size for a in v)


@lru_cache(maxsize=16)
def _circle(n):
    return tuple((cos(tau * i / n), sin(tau * i / n)) for i in range(n))


class _Mesh:
    def __init__(self):
        self.vertices = []

    def face(self, colour, points, shine=0.34, normals=None):
        rgb = tuple(((colour >> i) & 255) / 255 for i in (16, 8, 0))
        if normals is None:
            normals = [(0, 0, 0)] * len(points)
        values = [(*p, *n, *rgb, shine) for p, n in zip(points, normals)]
        for i in range(2, len(values)):
            self.vertices.extend((values[0], values[i - 1], values[i]))

    def finish(self):
        # Calculate all flat face normals in one pass. Round surfaces supply
        # analytic vertex normals. Keep the winding consistent with those too.
        tri = np.asarray(self.vertices, dtype=np.float32).reshape(-1, 3, 10)
        a, b, c = tri[:, :, :3].transpose(1, 0, 2)
        flat = np.cross(b - a, c - a)
        flat /= np.linalg.norm(flat, axis=1)[:, None]
        normal = tri[:, :, 3:6]
        hard = (normal[:, 0, :] == 0).all(axis=1)
        normal[hard] = flat[hard, None, :]
        flip = np.einsum("ij,ij->i", flat, normal.mean(axis=1)) < 0
        tri[flip] = tri[flip, ::-1, :]
        data = tri.reshape(-1, 10)
        data.setflags(write=False)
        return data

    def box(self, centre, extent, colour, shine=0.3):
        x, y, z = centre
        a, b, c = (v * 0.5 for v in extent)
        p = [
            (x + i * a, y + j * b, z + k * c)
            for k in (-1, 1)
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]
        self.face(colour, p[4:], shine)
        self.face(colour, p[3::-1], shine)
        for i in range(4):
            j = (i + 1) % 4
            self.face(colour, (p[i], p[j], p[j + 4], p[i + 4]), shine)

    def rod(self, a, b, r, colour=NICKEL, *, n=6, shine=0.65, caps=False):
        # The transverse basis satisfies axis x tangent = outward normal.
        d = _unit(tuple(y - x for x, y in zip(a, b)))
        u = _unit((d[1], -d[0], 0) if abs(d[2]) < 0.99 else (0, d[2], -d[1]))
        v = (u[1] * d[2] - u[2] * d[1], u[2] * d[0] - u[0] * d[2], u[0] * d[1] - u[1] * d[0])
        normals = [tuple(c * x + s * y for x, y in zip(u, v)) for c, s in _circle(n)]
        start = [tuple(x + r * y for x, y in zip(a, t)) for t in normals]
        end = [tuple(x + r * y for x, y in zip(b, t)) for t in normals]
        for i in range(n):
            j = (i + 1) % n
            self.face(
                colour,
                (start[i], end[i], end[j], start[j]),
                shine,
                (normals[i], normals[i], normals[j], normals[j]),
            )
        if caps:
            self.face(colour, start, shine)
            self.face(colour, end[::-1], shine)

    def ball(self, centre, axes, colour, shine=0.45, n=12, m=7):
        x, y, z = centre
        a, b, c = axes
        prev, last = [], []
        for j in range(1, m):
            u = pi * j / m
            pts = [(x + a * i * sin(u), y + b * k * sin(u), z + c * cos(u)) for i, k in _circle(n)]
            normals = [_unit((i * sin(u) / a, k * sin(u) / b, cos(u) / c)) for i, k in _circle(n)]
            for i in range(n):
                k = (i + 1) % n
                if j == 1:
                    self.face(
                        colour,
                        ((x, y, z + c), pts[i], pts[k]),
                        shine,
                        ((0, 0, 1), normals[i], normals[k]),
                    )
                else:
                    self.face(
                        colour,
                        (prev[i], pts[i], pts[k], prev[k]),
                        shine,
                        (last[i], normals[i], normals[k], last[k]),
                    )
                if j == m - 1:
                    self.face(
                        colour,
                        ((x, y, z - c), pts[k], pts[i]),
                        shine,
                        ((0, 0, -1), normals[k], normals[i]),
                    )
            prev, last = pts, normals


def _df01_profile(wet, hot):
    # Start at the hub, move outwards around the sidewall, then onto the tread.
    # Each row describes lateral offset, radius and the finish of that band.
    return [
        (0.94, 0.09, _BLACK, 0.1),
        (0.98, 0.13, _BRASS, 0.8),
        (0.91, 0.17, _CHROME, 0.95),
        (0.68, 0.19, _GUNMETAL, 0.45),
        (0.68, 0.43, 0xFF5912 if hot else 0x242622, 0.15),
        (0.86, 0.49, _BRASS, 0.75),
        (0.93, 0.50, 0x594325, 0.45),
        (0.96, 0.54, _CHROME, 0.95),
        (0.88, 0.56, 0x746247, 0.5),
        (0.91, 0.62, _BLACK, 0.08),
        (0.999, 0.78, 0x222528, 0.15),
        (0.999, 0.86, 0x6DCCF6 if wet else 0x292D2F, 0.12),
        (0.95, 0.94, 0x242729, 0.09),
    ]


def wheel_mesh(
    front: bool, wet=False, punctured=False, hot=False, *, vintage=False, number=7, servicing=False
):
    """Lathed tyre and rim. A serviced DF-89 carries its centre lock separately."""
    rim = wheel_1989_mesh.rim_for(number) if vintage else None
    return _wheel_mesh(front, wet, punctured, hot, rim, servicing and vintage)


@lru_cache(maxsize=64)
def _wheel_mesh(front, wet, punctured, hot, rim, servicing):
    mesh = _Mesh()
    r = 0.306 if front else 0.344
    vintage = rim is not None
    w = tyre_half_width(front, vintage)
    if vintage:
        profile = wheel_1989_mesh.profile(r, hot, rim, servicing)
    else:
        profile = _df01_profile(wet, hot)
    if wet:
        # A darker, cut tread with two raised ribs and deep water channels.
        profile += [
            (0.81, 0.99, 0x303A3F, 0.22),
            (0.65, 1, 0x374046, 0.31),
            (0.59, 0.97, _BLACK, 0.05),
            (0.45, 0.97, _BLACK, 0.05),
            (0.40, 1, 0x17242B, 0.09),
            (0.08, 1, 0x344049, 0.26),
            (0.00, 0.965, _BLACK, 0.02),
        ]
    elif vintage:
        # Round the transition into the slick's contact face. This extra
        # section follows the lower sidewall as the tyre loads up.
        profile += [
            (0.895, 0.973, 0x23262A, 0.11),
            (0.81, 0.99, 0x292B2F, 0.12),
            (0.64, 1.00, 0x343639, 0.13),
            (0.00, 1.00, 0x303235, 0.10),
        ]
    else:
        profile += [
            (0.81, 0.99, 0x313436, 0.09),
            (0.64, 1.00, 0x393C3E, 0.10),
            (0.57, 0.988, 0x101618, 0.02),
            (0.50, 0.998, 0x101618, 0.02),
            (0.045, 0.998, 0x36393B, 0.10),
            (0.00, 0.986, 0x151A1A, 0.02),
        ]

    # A similar absolute bulge on both types of tyre when they lose air.
    flare = 0.28 if vintage else 0.33

    def point(y, radius, angle):
        if punctured and radius > 0.56:
            # Keep the magnesium wheel round. Crushed sidewalls flare out
            # either side of the narrow band of rubber left on the rim.
            y *= 1 + flare * sin(pi * (radius - 0.56) / 0.50) * (1 + 0.24 * cos(9 * angle))
            radius = 0.56 + 0.25 * (radius - 0.56)
        return sin(angle) * r * radius, w * y, cos(angle) * r * radius

    # Keep several points on the loaded patch even at low vertical load.
    sectors = 64 if vintage else 32
    for side in (-1, 1):
        for (y0, r0, _, _), (y1, r1, col, shine) in pairwise(profile):
            nr, ny = _unit(((y0 - y1) * w, side * (r1 - r0) * r))

            def normal(a, nr=nr, ny=ny):
                return (nr * sin(a), ny, nr * cos(a))

            for i in range(sectors):
                a, b = i * tau / sectors, (i + 1) * tau / sectors
                mesh.face(
                    col,
                    (
                        point(y0 * side, r0, a),
                        point(y1 * side, r1, a),
                        point(y1 * side, r1, b),
                        point(y0 * side, r0, b),
                    ),
                    shine,
                    (normal(a), normal(a), normal(b), normal(b)),
                )
        if vintage:
            wheel_1989_mesh.details(mesh, point, side, r, wet, rim, servicing)
            if not wet:
                continue
        else:
            _df01_details(mesh, point, side)
        cuts = 24 if wet else 18
        for i in range(cuts):
            a = i * tau / cuts
            if wet:
                # Offset the outer channels, leaving space for water to escape.
                for y0, y1, shift in ((0.08, 0.40, 0), (0.65, 0.81, 0.11)):
                    mesh.face(
                        0x060E11,
                        [
                            point(side * y, 1.001 if y < 0.81 else 0.991, a + shift + off)
                            for y, off in ((y0, 0), (y1, 0.084), (y1, 0.177), (y0, 0.093))
                        ],
                        0.01,
                        [(sin(a), 0, cos(a))] * 4,
                    )
                continue
            mesh.face(
                0x151919,
                [
                    point(side * y, rad, a + angle)
                    for y, rad, angle in (
                        (0.088, 1, 0),
                        (0.48, 1, 0.06),
                        (0.48, 1, 0.11),
                        (0.088, 1, 0.05),
                    )
                ],
                0.04,
                [(sin(a), 0, cos(a))] * 4,
            )
    if not vintage:
        mesh.rod((0, -0.96 * w, 0), (0, 0.96 * w, 0), 0.098 * r, STEEL, n=6, caps=True)
    return mesh.finish()


def _df01_details(mesh, point, side):
    # Five bronze spokes with bright turned edges and a pair of balance marks.
    for i in range(5):
        a = i * tau / 5
        for delta, col in ((0.24, _BRASS), (0.076, 0xF5CE87)):
            mesh.face(
                col,
                [
                    point((y + (0.004 if delta < 0.1 else 0)) * side, rad, a + off * delta)
                    for y, rad, off in (
                        (0.89, 0.15, -1),
                        (0.89, 0.15, 1),
                        (0.87, 0.47, 0.58),
                        (0.87, 0.47, -0.58),
                    )
                ],
                0.6,
                [(0, side, 0)] * 4,
            )
    for angle in (0, 0.12):
        mesh.face(
            0xEEC567,
            [
                point(side, radius, t + angle)
                for radius, t in ((0.782, 0), (0.782, 0.075), (0.85, 0.075), (0.85, 0))
            ],
            0.2,
            [(0, side, 0)] * 4,
        )


# Body stations (length from CG, half-width, half-height). The cowl wraps
# around an actual open driver's tub between the second and eighth stations.
_STATIONS = (
    (-0.31, 0.257, 0.21),
    (-0.19, 0.343, 0.28),
    (-0.11, 0.346, 0.28),
    (0.00, 0.350, 0.28),
    (0.30, 0.361, 0.28),
    (0.40, 0.367, 0.28),
    (0.54, 0.354, 0.268),
    (0.61, 0.348, 0.263),
    (0.76, 0.335, 0.25),
    (1.18, 0.302, 0.214),
    (1.62, 0.282, 0.193),
    (2.00, 0.258, 0.166),
    (2.22, 0.236, 0.15),
    (2.33, 0.193, 0.123),
    (2.40, 0.127, 0.091),
)
_OPENING = (0, 0.12, 0.195, 0.219, 0.219, 0.202, 0.154, 0.071)


def _shell(x, angle, clearance=0):
    for (x0, w0, h0), (x1, w1, h1) in pairwise(_STATIONS):
        if x <= x1:
            t = (x - x0) / (x1 - x0)
            w, h = w0 + t * (w1 - w0), h0 + t * (h1 - h0)
            s, c = sin(angle), cos(angle)
            n = _unit((-(s * s * (w1 - w0) / w + c * c * (h1 - h0) / h) / (x1 - x0), s / w, c / h))
            return (x, w * s, 0.32 + h * c + clearance), n
    raise ValueError("Outside nose")


def _body(mesh, number, colour):
    opening = []
    prev = {}
    for i, (x, w, _) in enumerate(_STATIONS):
        edge = asin(_OPENING[i] / w) if i < len(_OPENING) else 0
        # Split at the edge of the cockpit. Use independent meridians on
        # each side to keep the paintwork from bridging the driver's seat.
        ring = []
        for sign in (-1, 1):
            section = []
            for j in range(13):
                theta = sign * (edge + (pi - edge) * j / 12)
                section.append(_shell(x, theta))
            if i:
                for (p, n), (q, o), (r, s), (t, u) in zip(
                    prev[sign], prev[sign][1:], section, section[1:]
                ):
                    mesh.face(colour, (p, r, t, q), 0.65, (n, s, u, o))
            ring.append(section)
        # Dark internal returns where the tub ends.
        if i in (0, len(_STATIONS) - 1):
            cap = [p for p, _ in ring[1]] + [p for p, _ in ring[0][-2:0:-1]]
            mesh.face(INK if i else STEEL, cap if i == 0 else cap[::-1])
        if 1 <= i < len(_OPENING):
            opening.append((ring[0][0][0], ring[1][0][0]))
        prev = {-1: ring[0], 1: ring[1]}
    mesh.face(colour, [(-0.31, 0, 0.53), *opening[0]])
    mesh.face(colour, [(0.76, 0, 0.57), *reversed(opening[-1])])
    rim = [p for p, _ in opening] + [q for _, q in reversed(opening)]
    for p, q in pairwise(rim + [rim[0]]):
        mesh.face(_BLACK, (p, q, (*q[:2], 0.35), (*p[:2], 0.35)))
        mesh.rod(p, q, 0.022, _LEATHER)
    mesh.face(_BLACK, [(*p[:2], 0.35) for p in rim], 0.1)
    # Nose intake and grille vanes.
    for j in range(-3, 4):
        mesh.rod((2.401, 0.026 * j, 0.262), (2.401, 0.026 * j, 0.378), 0.005, STEEL, n=4)
    for sign in (-1, 1):
        for i in range(6):
            x = 1.49 + 0.049 * i
            for a, b in pairwise((0.43, 0.56, 0.70, 0.84)):
                verts = [
                    _shell(t, sign * v, 0.002)
                    for t, v in ((x, a), (x + 0.025, a), (x + 0.025, b), (x, b))
                ]
                mesh.face(INK, [v for v, _ in verts], 0.1, [n for _, n in verts])
    _paint(mesh, number)


def _skin_xy(x, y, z):
    for (x0, w0, _), (x1, w1, _) in pairwise(_STATIONS):
        if x <= x1:
            w = w0 + (w1 - w0) * (x - x0) / (x1 - x0)
            return _shell(x, asin(y / w), z)


def _paint(mesh, number):
    def decal(colour, corners):
        positions, normals = zip(*corners)
        mesh.face(colour, positions, 0.42, normals)

    if number in (9, 10):
        # The Vela chevrons wrap around the full upper shell.
        for a, b in ((1.87, 1.915), (1.945, 2.084)):
            for i in range(-12, 12):
                decal(
                    0xFFCE37 if number == 9 else CREAM,
                    [
                        _shell(x + 0.115 * (1 - abs(sin(t * pi / 24))), t * pi / 24, 0.003)
                        for x, t in ((a, i), (b, i), (b, i + 1), (a, i + 1))
                    ],
                )
    else:
        colours = {7: (CREAM, GOLD), 8: (GOLD, CREAM)}
        if number in colours:
            centre, edge = colours[number]
            bands = [(0, 0.064, centre), (0.083, 0.008, edge), (-0.083, 0.008, edge)]
        elif number == 11:
            bands = [(0, 0.074, CREAM)]
        else:
            bands = [(-0.052, 0.036, CREAM), (0.052, 0.036, CREAM)]
        for x, x1 in pairwise([0.63] + [v[0] for v in _STATIONS[8:]]):
            for centre, w, col in bands:
                steps = 6 if w > 0.03 else 1
                for i in range(steps):
                    a = centre - w + 2 * i * w / steps
                    b = a + 2 * w / steps
                    decal(col, [_skin_xy(u, v, 0.003) for u, v in ((x, a), (x1, a), (x1, b), (x, b))])

    _roundel(number, _skin_xy, decal)

    for side in (-1, 1):

        def flank(u, v, z, side=side):
            x = 0.236 + v * side * 0.82
            theta = side * (pi / 2 - 0.115 - asin((u - 1.033) * 0.79 / 0.28))
            (x, y, h), n = _shell(x, theta)
            return (x, y + side * z, h), n

        _roundel(number, flank, decal, small=True)


def _transfer(mesh, name, point, *, limit, curvature=(1, 1)):
    def face(colour, corners, layer):
        positions, normals = zip(*(point(u, v, 0.003 + 0.0015 * layer) for u, v in corners))
        mesh.face(colour, positions, 0.26, normals)

    insignia.transfer(name, face, limit=limit, curvature=curvature)


def _body_transfers(mesh, nose, flank, tail):
    if nose:
        # The transfer sits over the raised centre flash on the nose skin.
        _transfer(mesh, nose, lambda u, v, z: _skin_xy(*insignia.nose(u, v), z + 0.005),
                  limit=7, curvature=(9, 2))
    if flank:
        for side in (-1, 1):

            def shoulder(u, v, lift, side=side):
                point, normal = _shell(*insignia.flank(side, u, v))
                return tuple(x + lift * n for x, n in zip(point, normal)), normal

            _transfer(mesh, flank, shoulder, limit=7, curvature=(4, 9))
    if tail:
        # A small alloy transfer plate spans the gearbox cap and first rib.
        mesh.box((-1.487, 0, 0.423), (0.115, 0.25, 0.024), STEEL)
        _transfer(mesh, tail, lambda u, v, z: ((*insignia.tail(u, v), 0.435 + z), (0, 0, 1)),
                  limit=4)


def _roundel(number, on_skin, decal, small=False, *, flat=False):
    # Sample radial rings to wrap the digits around the body.
    def disk(colour, x, y, rx, ry, z):
        n = (22 if small else 30) if rx > 0.2 else 16
        prev = None
        rings = (6 if small else 8) if rx > 0.2 else 3
        if flat:
            rings = 1
        for j in range(1, rings + 1):
            row = [on_skin(x + rx * u * j / rings, y + ry * v * j / rings, z) for u, v in _circle(n)]
            for i in range(n):
                if prev:
                    decal(colour, [prev[i - 1], row[i - 1], row[i], prev[i]])
                else:
                    decal(colour, [on_skin(x, y, z), row[i - 1], row[i]])
            prev = row

    r = 0.24 if number >= 10 else 0.216
    disk(INK, 1.033, 0, r + 0.012, r + 0.012, 0.007)
    disk(CREAM, 1.033, 0, r, r, 0.010)

    def stroke(points):
        for (x, y), (u, v) in pairwise(points):
            a, b = _unit((v - y, x - u))
            steps = 1 + int(max(abs(u - x), abs(v - y)) / 0.044)
            for i in range(steps):
                decal(
                    INK,
                    [
                        on_skin(x + (u - x) * j / steps + a * t, y + (v - y) * j / steps + b * t, 0.015)
                        for j, t in ((i, -0.029), (i + 1, -0.029), (i + 1, 0.029), (i, 0.029))
                    ],
                )

    if number >= 10:
        for y in [-0.053, 0.071] if number == 11 else [-0.092]:
            stroke([(1.085, y - 0.048), (1.149, y), (0.895, y)])
    if number == 7:
        stroke([(1.14, -0.095), (1.14, 0.096)])
        stroke([(1.14, 0.067), (1.11, 0.067), (0.9, -0.046)])
    elif number == 8:
        for x in (0.969, 1.098):
            disk(INK, x, 0, 0.085, 0.101, 0.015)
            disk(CREAM, x, 0, 0.032, 0.039, 0.018)
    elif number == 9:
        disk(INK, 1.09, -0.005, 0.099, 0.101, 0.015)
        disk(CREAM, 1.09, -0.005, 0.045, 0.041, 0.018)
        stroke([(1.078, 0.064), (0.986, 0.05), (0.924, 0.004), (0.922, -0.075)])
    elif number == 10:
        disk(INK, 1.033, 0.06, 0.143, 0.087, 0.015)
        disk(CREAM, 1.033, 0.06, 0.086, 0.032, 0.018)
    elif number == 12:
        stroke(
            [
                (1.083, 0.002),
                (1.143, 0.044),
                (1.128, 0.094),
                (1.061, 0.107),
                (0.947, 0.014),
                (0.92, 0.014),
                (0.92, 0.134),
            ]
        )


class _GPArm:
    """Two short suit sleeves and a glove for the original six-car field."""

    def __init__(self, side):
        self._shoulder = np.array((0.046, 0.112 * side, 0.565))
        self._elbow = np.array((0.217, 0.152 * side, 0.509))
        self._hand = np.array((0.354, 0.111 * side, 0.618))
        self._pad = np.array((0.374, 0.083 * side, 0.640))
        self._lengths = (
            np.linalg.norm(self._elbow - self._shoulder), np.linalg.norm(self._hand - self._elbow),
        )
        mesh = _Mesh()
        mesh.rod(self._shoulder, self._elbow, 0.055, CREAM, n=7, caps=True)
        self._upper_end = len(mesh.vertices)
        mesh.rod(self._elbow, self._hand, 0.045, CREAM, n=7, caps=True)
        self._hand_start = len(mesh.vertices)
        mesh.ball(self._hand, (0.044, 0.038, 0.052), _LEATHER, n=8, m=5)
        self.rest = mesh.finish()

    def vertices(self, phase, contact, *, gesture=None):
        if gesture is None and not 0 < phase < 1:
            return self.rest
        from .crew_rig import _joint
        from .driver_gestures import raised_hand
        from .visor_hand import arm_frame, tearoff_hand

        a, b, c = self._shoulder, self._elbow, self._hand
        if gesture is None:
            hand = tearoff_hand(np.eye(4), self._pad, contact, phase)
        else:
            hand = raised_hand(np.eye(4), c, gesture, a, sum(self._lengths))
        wrist = hand[:3, :3] @ c + hand[:3, 3]
        lift = min(1, max(0, (wrist[2] - c[2]) / 0.095))
        pole = b - a + lift * np.array((-0.03, -0.15, 0.02))
        elbow = np.asarray(_joint(a, wrist, *self._lengths, pole))
        upper = arm_frame(a, elbow)[:3, :3] @ arm_frame(a, b)[:3, :3].T
        forearm = arm_frame(elbow, wrist)[:3, :3] @ arm_frame(b, c)[:3, :3].T

        posed = self.rest.copy()
        for vertices, pivot, target, turn in (
            (posed[: self._upper_end], a, a, upper),
            (posed[self._upper_end : self._hand_start], b, elbow, forearm),
            (posed[self._hand_start :], c, wrist, hand[:3, :3]),
        ):
            vertices[:, :3] = (vertices[:, :3] - pivot) @ turn.T + target
            vertices[:, 3:6] = vertices[:, 3:6] @ turn.T
        return posed


@lru_cache(maxsize=2)
def gp_arm(side):
    return _GPArm(side)


def _cockpit(mesh, vacant):
    for sign in (-1, 1):
        mesh.rod((0.49, 0.25 * sign, 0.488), (0.395, 0.434 * sign, 0.61), 0.014, _CHROME)
        mesh.ball((0.395, 0.43 * sign, 0.615), (0.049, 0.074, 0.04), _CHROME)
        mesh.ball((0.362, 0.43 * sign, 0.615), (0.02, 0.064, 0.032), 0x435D63)
        # Steel hoop behind the seat.
        mesh.rod((-0.21, 0.189 * sign, 0.44), (-0.19, 0.133 * sign, 0.811), 0.026)
        mesh.rod((-0.51, 0.073 * sign, 0.43), (-0.19, 0.133 * sign, 0.811), 0.018, STEEL)
        mesh.rod((-0.19, 0.133 * sign, 0.811), (-0.19, 0.064 * sign, 0.873), 0.026)
    mesh.rod((-0.19, -0.064, 0.873), (-0.19, 0.064, 0.873), 0.026)
    mesh.box((0.02, 0, 0.465), (0.23, 0.325, 0.20), 0x32231C)
    if not vacant:
        mesh.ball((0.05, 0, 0.541), (0.11, 0.163, 0.104), 0xF2E4CA)
    mesh.rod((0.58, 0, 0.46), (0.375, 0, 0.58), 0.024, STEEL)
    wheel = [(0.373 - 0.042 * c, 0.122 * s, 0.58 + 0.109 * c) for c, s in _circle(14)]
    for a, b in pairwise(wheel + [wheel[0]]):
        mesh.rod(a, b, 0.014, _LEATHER, n=5)
    mesh.rod((0.375, -0.12, 0.58), (0.375, 0.12, 0.58), 0.013)


def _gp_helmet(mesh, number):
    # Single-piece crown, lower trim and wraparound smoked goggles.
    _, paint, _, stripe = _HELMETS[number]
    mesh.ball((0.031, 0, 0.729), (0.144, 0.133, 0.15), paint, shine=0.75, n=20, m=12)
    mesh.ball((0.031, 0, 0.658), (0.14, 0.13, 0.039), CREAM, n=16, m=6)
    mesh.ball((0.122, 0, 0.747), (0.075, 0.123, 0.066), _BLACK, n=18, m=8)
    mesh.ball((0.144, 0, 0.748), (0.058, 0.112, 0.051), 0x335158, shine=0.95, n=16, m=7)
    if stripe:
        for i in range(-7, 5):
            mesh.face(
                stripe,
                [
                    (0.031 + 0.145 * sin(t * pi / 16), y, 0.729 + 0.151 * cos(t * pi / 16))
                    for t, y in ((i, -0.025), (i + 1, -0.025), (i + 1, 0.025), (i, 0.025))
                ],
                0.6,
            )


def _engine(mesh):
    mesh.box((-0.678, 0, 0.344), (0.821, 0.478, 0.362), _GUNMETAL)
    mesh.box((-0.658, 0, 0.53), (0.814, 0.108, 0.088), STEEL)
    mesh.box((-1.31, 0, 0.308), (0.464, 0.27, 0.208), STEEL)
    for j in range(5):
        mesh.box((-1.44 + 0.078 * j, 0, 0.323), (0.029, 0.304, 0.216), NICKEL)
    # Ribbed gearbox cover, fasteners and a recessed red rear lamp.
    mesh.box((-1.546, 0, 0.31), (0.033, 0.285, 0.224), _GUNMETAL)
    for y in (-0.107, 0.107):
        for z in (0.24, 0.377):
            mesh.rod((-1.57, y, z), (-1.55, y, z), 0.013, _CHROME, caps=True)
    for z in (0.24, 0.387):
        mesh.box((-1.57, 0, z), (0.015, 0.149, 0.015), NICKEL)
    mesh.rod((-1.588, 0, 0.314), (-1.55, 0, 0.314), 0.064, _CHROME, n=14, caps=True)
    mesh.rod((-1.59, 0, 0.314), (-1.583, 0, 0.314), 0.057, _BLACK, n=14, caps=True)
    mesh.ball((-1.59, 0, 0.314), (0.021, 0.049, 0.049), 0xDC3322, n=12, m=5)
    for sign in (-1, 1):
        mesh.box((-0.655, 0.152 * sign, 0.502), (0.76, 0.184, 0.082), INK)
        mesh.rod((-1, 0.239 * sign, 0.543), (-0.29, 0.239 * sign, 0.543), 0.012, GOLD)
        mesh.rod((-0.42, 0.29 * sign, 0.26), (-1.22, 0.16 * sign, 0.22), 0.035)
        for j in range(6):
            x, y = -0.36 - j * 0.118, sign * 0.151
            # Open intake trumpets with a flared lip and a recessed throat.
            for i, (u, v) in enumerate(_circle(10)):
                a, b = _circle(10)[i - 1]
                for z, r, h, t, col in [
                    (0.542, 0.034, 0.627, 0.055, _CHROME),
                    (0.627, 0.055, 0.636, 0.041, CREAM),
                    (0.636, 0.041, 0.578, 0.029, 0x342E22),
                ]:
                    mesh.face(
                        col,
                        [
                            (x + p * s, y + q * s, k)
                            for p, q, s, k in ((a, b, r, z), (u, v, r, z), (u, v, t, h), (a, b, t, h))
                        ],
                        0.67,
                    )
            mesh.rod((x, y, 0.54), (x, y, 0.581), 0.031, _BLACK, n=8, caps=True)
            mesh.rod((x, 0.115 * sign, 0.547), (-0.643, 0.015 * sign, 0.576), 0.008, 0xC45025, n=4)
            # Three into one exhausts on each side.
            elbow = (0.44 - j * 0.036) * sign
            path = [
                (x, 0.20 * sign, 0.481),
                (x - 0.031, elbow * 0.89, 0.437),
                (x - 0.08, elbow, 0.36),
                (x - 0.19, elbow, 0.35),
                (-1.19, sign * (0.368 if j < 3 else 0.274), 0.33),
            ]
            for p, q in pairwise(path):
                mesh.rod(p, q, 0.03, 0xD4C7B1, n=7)
        for y in (0.368 * sign, 0.274 * sign):
            mesh.rod((-1.698, y, 0.33), (-1.14, y, 0.33), 0.044, 0xC9C4B7, n=10, caps=True)
            mesh.rod((-1.7, y, 0.33), (-1.69, y, 0.33), 0.035, INK, n=10, caps=True)
    mesh.rod((-0.95, 0, 0.58), (-0.34, 0, 0.58), 0.014, _BRASS)


def _df01_corner(mesh, x, y, z, sign, centre, discs):
    # A 1989 championship can use the player's own chassis and uprights.
    if discs:
        mesh.box((x, y, z), (0.106, 0.070, 0.162), _GUNMETAL)
        mesh.rod((x, y - 0.034, z), (x, y + 0.034, z), 0.060, NICKEL, n=12, caps=True)
    else:
        mesh.box((x, y, z), (0.18, 0.070, 0.204), _GUNMETAL)
        mesh.rod((x, y - 0.034, z), (x, y + 0.034, z), 0.126, NICKEL, n=12, caps=True)
    mesh.box((x + 0.089, y, z), (0.061, 0.079, 0.108), _BRASS)
    mesh.rod((x, y, z), centre, 0.042, STEEL, caps=True)
    hub_end = len(mesh.vertices)
    links = []
    for off, h in ((-0.37, 0.18), (0.31, 0.18), (-0.16, 0.39), (0.21, 0.42)):
        a = (x + off, 0.18 * sign, h)
        b = (x, y - 0.028 * sign, z + (-0.089 if h < 0.3 else 0.089))
        mesh.rod(a, b, 0.016, _CHROME)
        links.append((len(mesh.vertices), a, b))
    a, b = (x - 0.23, 0.17 * sign, z), (x - 0.085, y, z)
    mesh.rod(a, b, 0.012, STEEL)
    links.append((len(mesh.vertices), a, b))
    # Rear drive shafts, front lower radius rods.
    a = (x, sign * 0.08, z) if x < 0 else (x - 0.54, sign * 0.21, z - 0.1)
    b = (x, y, z if x < 0 else z - 0.09)
    mesh.rod(a, b, 0.036 if x < 0 else 0.013, STEEL)
    links.append((len(mesh.vertices), a, b))
    # Telescoping damper with a short red coil between two collars.
    a = np.array([x, sign * 0.14, 0.473])
    b = np.array([x, y - 0.031 * sign, z - 0.083])
    axis = b - a
    mesh.rod(a, b, 0.019, _CHROME)
    mesh.rod(a, a + axis * 0.68, 0.032, STEEL, caps=True)
    for f in (0.23, 0.83):
        mesh.rod(a + axis * f, a + axis * (f + 0.04), 0.05, _GUNMETAL, caps=True)
    side = np.asarray(_unit((0, axis[2], -axis[1])))
    # Shared ring vertices keep the coil continuous at full droop.
    along = np.asarray(_unit(axis))
    ring = None
    for i in range(36):
        angle = i * tau / 7
        radial = np.array([cos(angle), 0, 0]) + side * sin(angle)
        p = a + axis * (0.27 + i * 0.56 / 35) + 0.04 * radial
        prev = ring
        ring = [p + 0.010 * d for d in (along, radial, -along, -radial)]
        if prev:
            for j in range(4):
                mesh.face(0xCE361B, [prev[j - 1], prev[j], ring[j], ring[j - 1]])
    links.append((len(mesh.vertices), a, b))
    return hub_end, links


@lru_cache(maxsize=10)
def _running_gear(pull_rods=None, servicing=False, discs=False):
    """Build four matching corners and their attachment points just once.

    The fourth coordinate in each attachment is the interpolation weight
    from the chassis to the upright. Spindles move rigidly with the upright.
    Wishbones, track rods, half-shafts and coil springs follow their two ends.
    """
    corners, centres, attachments, rotors, reflections = [], [], [], [], []
    vintage = pull_rods is not None
    for axle, (x, z) in enumerate(((1.42, 0.306), (-1.03, 0.344))):
        width = tyre_half_width(x > 0, vintage)
        for sign in (-1, 1):
            mesh = _Mesh()
            centre = np.array([x, sign * 0.72, z], dtype="f4")
            centres.append(centre)
            y = sign * (0.72 - width - 0.029)
            if discs:
                # Both working faces stay on the upright during a tyre change.
                middle = y + sign * 0.010
                mesh.rod(
                    (x, middle - 0.017, z), (x, middle + 0.017, z),
                    0.127, 0x383535, n=32, caps=True,
                )
                disc_end = len(mesh.vertices)
            if vintage:
                hub_end, links = wheel_1989_mesh.corner(
                    mesh, x, y, z, sign, centre, pull_rods[axle], width if servicing else None
                )
            else:
                hub_end, links = _df01_corner(mesh, x, y, z, sign, centre, discs)
            data = mesh.finish()
            if discs:
                local = data[:hub_end, :3] - np.array((x, middle, z), dtype="f4")
                rotors.append(local[:disc_end])
                # Precompute how much of the hot ring each nearby casting sees.
                # The caliper and duct keep their own finish under this warm fill.
                dx, dy, dz = local[disc_end:].T
                offset = np.hypot(dx, dz) - 0.104
                weight = np.exp(-((dy / 0.048) ** 2 + (offset / 0.042) ** 2))
                reflections.append(weight[:, None] * np.array((0.53, 0.105, 0.014), dtype="f4"))
            corners.append(data)
            anchor = np.ones((len(data), 4), dtype="f4")
            anchor[:hub_end, :3] = data[:hub_end, :3] - centre
            start = hub_end
            for stop, root, tip in links:
                link = np.asarray(tip) - root
                t = ((data[start:stop, :3] - root) @ link) / (link @ link)
                anchor[start:stop, :3] = np.outer(t, tip - centre)
                anchor[start:stop, 3] = t
                start = stop
            attachments.append(anchor)

    rotors = (np.stack(rotors), np.stack(reflections)) if discs else None
    return np.stack(corners), np.stack(centres), np.stack(attachments), hub_end, rotors


def _inverse_wheel_spin(angle):
    c, s = cos(angle), sin(angle)
    return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]], dtype="f4")


def suspension_mesh(
    body, wheels, spin, *, vintage=False, number=7, servicing=False, brake_glow=None,
    wheel_angles=(),
):
    """Move the suspension in chassis coordinates. Spin discs inside fixed calipers."""
    rods = wheel_1989_mesh.pull_rods(number) if vintage else None
    base, centres, anchors, hub_end, rotors = _running_gear(
        rods, servicing and vintage, vintage or brake_glow is not None
    )
    matrices = np.asarray(wheels)
    # Strip wheel rotation so the steering knuckle follows steer and camber.
    unspin = (
        np.stack([_inverse_wheel_spin(angle) for angle in wheel_angles])
        if wheel_angles
        else _inverse_wheel_spin(spin)
    )
    axes = body[:3, :3]
    upright = axes.T @ matrices[:, :3, :3] @ unspin
    delta = np.empty((4, 4, 3), dtype="f4")
    delta[:, :3] = upright.transpose(0, 2, 1) - np.eye(3, dtype="f4")
    delta[:, 3] = (matrices[:, :3, 3] - body[:3, 3]) @ axes - centres
    vertices = base.copy()
    vertices[:, :, :3] += anchors @ delta
    vertices[:, :hub_end, 3:6] = base[:, :hub_end, 3:6] @ upright.transpose(0, 2, 1)
    if brake_glow is not None:
        # Inverse spin gives each pixel its coordinates on the rotating disc.
        # The cylinder stays round. Its vents pass the stationary caliper.
        coords, reflections = rotors
        end = coords.shape[1]
        heat = np.asarray(brake_glow, dtype="f4")[:, None]
        vertices[:, :end, 6:9] = coords @ unspin.swapaxes(-2, -1)
        vertices[:, :end, 9] = 8.0 + heat
        if any(brake_glow):
            vertices[:, end:hub_end, 6:9] += reflections * (heat * heat)[:, :, None]
    return vertices.reshape(-1, 10)


def _foil(mesh, inner, tip, height, setting, colour, stripe, alloy=False, *, sponsor=""):
    angle = (0.08, 0.20, 0.34)[setting - 1]
    # Inverted profile from the sharp trailing edge around the nose.
    profile = (
        (0, 0),
        (0.30, 0.012),
        (0.75, 0.018),
        (0.94, 0.012),
        (1, -0.011),
        (0.95, -0.044),
        (0.75, -0.075),
        (0.52, -0.079),
        (0.21, -0.042),
    )

    def point(v, u, h):
        y, lead, chord = (a + v * (b - a) for a, b in zip(inner, tip))
        return (
            lead - chord * (0.25 + (0.75 - u) * cos(angle) - h * sin(angle)),
            y,
            height + chord * ((0.75 - u) * sin(angle) + h * cos(angle)),
        )

    def ring(v):
        return [point(v, u, h) for u, h in profile]

    a = ring(0)
    sign = 1 if tip[0] > 0 else -1
    if inner[0]:
        mesh.face(INK, a[::-1] if sign > 0 else a)
    for v, col in (
        (0.72, _CHROME if alloy else colour),
        (0.74, GOLD),
        (0.81, stripe),
        (0.958, colour),
        (0.975, _CHROME),
        (1, INK),
    ):
        b = ring(v)
        for i in range(len(a)):
            points = (a[i - 1], a[i], b[i], b[i - 1])
            mesh.face(col if i <= 5 else _GUNMETAL, points if sign > 0 else points[::-1], 0.62)
        a = b
    mesh.face(INK, a if sign > 0 else a[::-1])
    if sponsor:
        def surface(u, v, lift):
            span, chord = insignia.foil(sign, u, v)
            # The transfer lies between the two upper knots at .30 and .75.
            x, y, z = point(span, chord, 0.012 + (chord - 0.30) * (0.006 / 0.45))
            return (x, y, z + lift), (sin(angle), 0.0, cos(angle))

        _transfer(mesh, sponsor, surface, limit=10, curvature=(3, 2))


def _wings(mesh, wing, colour, stripe, sponsor=""):
    low = wing.stage == 3
    for s in (-1, 1):
        if wing.rear:
            z = 0.69 if low else 1.33
            tip = (-1.66, 0.272 * s, z) if low else (-1.56, 0.477 * s, z)
            mesh.rod((-1.18, 0.128 * s, 0.411), tip, 0.027)
            if low:
                mesh.rod((-1.45, 0.113 * s, 0.365), tip, 0.036, STEEL)
                mesh.box((-1.69, 0.77 * s, 0.713), (0.50, 0.021, 0.166), INK)
                _foil(mesh, (0, -1.45, 0.46), (0.765 * s, -1.49, 0.42),
                      z, wing.rear, colour, stripe, sponsor=sponsor)
            else:
                mesh.rod((-1.05, 0.536 * s, 0.34), tip, 0.027)
                mesh.rod((-1.27, 0.12 * s, 0.44), tip, 0.014, STEEL)
                _foil(
                    mesh,
                    (0, -1.415, 0.405),
                    (0.975 * s, -1.415, 0.405),
                    z,
                    wing.rear,
                    colour,
                    stripe,
                    wing.stage == 1,
                    sponsor=sponsor,
                )
        if wing.front:
            outer = (0.876 * s, 2.19, 0.34) if low else (0.804 * s, 2.115, 0.252)
            _foil(mesh, (0.248 * s, 2.278, 0.397), outer, 0.265, wing.front, colour, stripe)
            mesh.rod((1.90, 0.218 * s, 0.31), (2.238, 0.255 * s, 0.24), 0.022, STEEL)
            mesh.rod((1.83, 0.18 * s, 0.408), (2.02, 0.49 * s, 0.272), 0.014)


def _pigment(paint):
    if isinstance(paint, tuple):
        r, g, b = paint
        return (r << 16) | (g << 8) | b
    return _PAINT[paint]


def _livery(number, paint):
    return paint if isinstance(paint, tuple) or number < 9 else (4 if number < 11 else 5)


@lru_cache(maxsize=48)
def wing_mesh(number, paint, wing, sponsors=()):
    """The same contiguous block is used in the chassis and on the pit apron."""
    mesh = _Mesh()
    if getattr(wing, "year", None) == 1989:
        from .constructors_1989 import team_for
        from .wings_1989_mesh import wings

        team = team_for(number)
        wings(mesh, team.base, team.trim, number, team.ink)
    else:
        colour = _pigment(_livery(number, paint))
        stripe = GOLD if number in (8, 9) else CREAM
        _wings(mesh, wing, colour, stripe, insignia.panels(sponsors)[2])
    return mesh.finish()


def wing_start(pose, paint, paddles):
    """Vertex offset in the separate-head race mesh, before moving driver parts."""
    if pose.vintage:
        return 0
    livery = _livery(pose.number, paint)
    return len(_chassis(pose.number, livery, pose.vacant, paddles, True))


@lru_cache(maxsize=24)
def _chassis(number, paint, vacant=False, paddles=False, separate_head=False):
    mesh = _Mesh()
    _body(mesh, number, _pigment(paint))
    _cockpit(mesh, vacant)
    if not (vacant or separate_head):
        _gp_helmet(mesh, number)
    _engine(mesh)
    data = mesh.finish()
    if not (vacant or paddles):
        data = np.concatenate((data, gp_arm(-1).rest, gp_arm(1).rest))
        data.setflags(write=False)
    return data


@lru_cache(maxsize=32)
def body_mesh(
    number: int, paint: int | tuple[int, int, int], wing: Wing, skirt: str | None = None, vacant=False,
    *, paddles=False, sponsors=(), separate_head=False,
):
    """Chassis with optional wings and tunnel sidepods, independent of the wheels."""
    vintage = getattr(wing, "year", None) == 1989
    custom = (isinstance(paint, tuple) and len(paint) == 3 and
              all(type(x) is int and 0 <= x <= 255 for x in paint))
    if not 7 <= number <= (32 if vintage else 12) or not (custom or isinstance(paint, int) and 0 <= paint <= 3):
        raise ValueError("Unknown car number or paint")
    if vintage:
        from .car_1989_mesh import chassis

        return chassis(number, vacant=vacant, separate_head=separate_head)
    livery = _livery(number, paint)
    chassis = _chassis(number, livery, vacant, paddles, separate_head)
    if not wing.fitted and not skirt and not any(sponsors):
        return chassis
    nose, flank, tail = insignia.panels(sponsors)
    aero = _Mesh()
    _body_transfers(aero, nose, "" if skirt else flank, "" if wing.rear else tail)
    colour = _pigment(livery)
    stripe = GOLD if number in (8, 9) else CREAM
    if skirt:
        from .ground_art import sidepods

        sidepods(aero, number, colour, stripe, skirt, sponsor=flank)
    blocks = [chassis]
    if wing.fitted:
        blocks.append(wing_mesh(number, paint, wing, sponsors))
    if aero.vertices:
        blocks.append(aero.finish())
    data = np.concatenate(blocks)
    data.setflags(write=False)
    return data


def gp_left_arm_offset(number, paint):
    """Both arms follow the base chassis. Wings and skirts follow the arms."""
    base = body_mesh(number, paint, Wing(), separate_head=True)
    return base.nbytes - gp_arm(-1).rest.nbytes - gp_arm(1).rest.nbytes
