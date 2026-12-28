"""Mario Raceway scenery built from the supplied Peardian plan.

Model in map pixels, then register the mesh to the same half-metre grid as
the trace. The software camera gets a roofless plan of the same landmarks.
"""

import itertools
from math import cos, pi, sin, tau
from random import Random

import numpy as np
import pygame as pg

from .goldstone import _Mesh, _Site
from .raceway_map import DIVIDER, INFIELD, ITEM_ROWS, PERIMETER, SAND, SIGN
from .spectators import fan, sections
from .track import PX_PER_M, ROAD

RED, GOLD, WHITE = 0xFD2920, 0xFFDE12, 0xFFFEF1
INK, BLUE = 0x192456, 0x245BEE
BRICK = (0xCF582F, 0xDB663B, 0xE37544, 0xD86035)
BERRIES = (RED, GOLD, BLUE, WHITE, 0xF66099, 0x2FC460)
# The collision polygon closes along the foot of the hill. The painted
# barrier ends at its shoulders, then resumes on the far side of the bend.
_WEST = PERIMETER.index((663, 73))
_EAST = PERIMETER.index((2340, 738))
CHECKS = [(2340, 275), *PERIMETER[_EAST:], *PERIMETER[: _WEST + 1]]
SLOPE = PERIMETER[_WEST : _EAST + 1]
RIDGE = [
    (696, 4),
    (739, 67),
    (785, 83),
    (832, 77),
    (951, 103),
    (1046, 181),
    (1115, 274),
    (1163, 406),
    (1133, 536),
    (1081, 627),
    (1084, 631),
    (1092, 638),
    (1162, 666),
    (1351, 764),
    (1461, 765),
    (1480, 751),
    (1713, 449),
    (1861, 353),
    (2020, 332),
    (2173, 394),
    (2295, 553),
    (2306, 691),
    (2306, 703),
    (2311, 709),
    (2340, 668),
]
# Tree symbols around the grandstand, mushroom turn and back straight.
TREES = [
    (464, 225),
    (571, 241),
    (797, 942),
    (904, 957),
    (2129, 955),
    (2045, 1039),
    (2077, 1142),
    (1936, 1283),
    (1762, 1527),
    (1703, 1858),
    (1674, 1925),
    (1733, 1961),
    (2153, 1483),
    *((1990, y) for y in range(1490, 1861, 74)),
    (167, 1173),
    (118, 1221),
    (162, 1250),
    (213, 1238),
    (152, 1304),
    (214, 1313),
    (200, 1408),
]
# The eight red-centred markers on the verges face the nearest bend.
PLANTS = [
    (247, 1210),
    (349, 1334),
    (1917, 669),
    (1912, 727),
    (1575, 1416),
    (1646, 1660),
    (2017, 1366),
    (2112, 1651),
]
FLOWERS = [
    (1240, 1022),
    (1066, 960),
    (729, 425),
    (388, 295),
    (2220, 1220),
    (614, 1542),
    (1148, 1530),
]


def ground(track, plan, flat):
    """The sandy runoff, mown slopes and radial asphalt at the mushroom."""
    h, w = track.cells.shape
    y, x = np.ogrid[:h, :w]
    x = (x + 0.5 - plan.offset[0]) / plan.scale
    y = (y + 0.5 - plan.offset[1]) / plan.scale
    bands = ((x + y * 0.42) // 64 % 2).astype("u1")
    rgb = np.array([113, 186, 46], "u1") + bands[..., None] * np.array([7, 5, 4], "u1")
    bank = ((x - 1370) / 534) ** 2 + ((y - 384) / 470) ** 2
    rgb[bank < 1] = (70, 171, 50)
    rgb[bank < 0.65] = (65, 161, 47)
    sand = pg.Surface((w, h))
    pg.draw.polygon(sand, "white", [pg.Vector2(plan.world(*pt)) * PX_PER_M for pt in SAND])
    rgb[pg.surfarray.array_red(sand).T > 0] = (244, 200, 143)
    road = track.cells == ROAD
    rgb[road] = (102, 101, 105)
    theta = np.arctan2(y - 694, x - 1976)
    hairpin = road & (x > 1810) & (y < 831) & (theta > -2.52) & (theta < 0.62)
    rgb[hairpin & (np.floor(theta * 15 / pi) % 2 == 0)] = (73, 71, 77)
    if not flat:
        from .scenery import _edge

        rgb[_edge(~road) & road] = (242, 238, 216)
    ppm = 8
    image = pg.transform.smoothscale(
        pg.surfarray.make_surface(rgb.transpose(1, 0, 2)),
        (w * ppm // PX_PER_M, h * ppm // PX_PER_M),
    )
    rng = np.random.default_rng(64)
    px = pg.surfarray.pixels3d(image)
    for i in range(0, px.shape[0], 128):
        sub = px[i : i + 128]
        noise = rng.integers(-9, 10, (*sub.shape[:2], 1), dtype="i2")
        sub[:] = np.clip(sub + noise, 0, 255)
    del px, sub
    pg.draw.line(
        image,
        GOLD,
        pg.Vector2(plan.world(262, 829)) * ppm,
        pg.Vector2(plan.world(331, 829)) * ppm,
        max(1, round(2 * ppm * plan.scale / PX_PER_M)),
    )
    if not flat:
        _plan_view(image, plan, ppm)
    return image, ppm


def _plan_view(image, plan, ppm):
    def p(x, y):
        return pg.Vector2(plan.world(x, y)) * ppm

    def disk(x, y, r, colour):
        pg.draw.circle(image, colour, p(x, y), r * scale)

    def box(x, y, w, h, colour):
        pg.draw.rect(image, colour, (*p(x, y), round(w * scale), round(h * scale)))

    scale = ppm * plan.scale / PX_PER_M
    for points in (INFIELD, DIVIDER):
        path = [p(*pt) for pt in points]
        pg.draw.lines(image, 0xA64426, False, path, round(36 * scale))
        pg.draw.lines(image, 0xEB8553, False, path, round(31 * scale))
        pg.draw.lines(image, 0xFFD8A8, False, path, max(1, round(2 * scale)))
    for a, b, c, d in zip(SLOPE[:-1], SLOPE[1:], RIDGE[:-1], RIDGE[1:], strict=True):
        pg.draw.polygon(image, 0x439C28, [p(*v) for v in (a, b, d, c)])
    pg.draw.lines(image, 0x357C25, False, [p(*v) for v in SLOPE], max(1, round(14 * scale)))
    for a, b in itertools.pairwise(CHECKS):
        start, end = p(*a), p(*b)
        d = end - start
        side = d.normalize().rotate(90) * scale * 16
        count = max(1, round(d.length() / (16 * scale)))
        for i in range(count):
            u, v = start + d * i / count, start + d * (i + 1) / count
            for j in (-1, 1):
                pg.draw.polygon(
                    image, RED if (i + (j > 0)) % 2 else GOLD, [u, v, v + j * side, u + j * side]
                )
    box(48, 680, 139, 439, INK)
    for y in range(688, 1112, 29):
        box(54, y, 126, 17, RED if y % 2 else WHITE)
    for x, r, colour in [(146, 58, 0xA91A1A), (144, 55, RED), (96, 76, 0xB81717), (94, 73, RED)]:
        disk(x, 900, r, colour)
    disk(151, 900, 16, WHITE)
    disk(94, 900, 7, 0xC10F16)
    box(2077, 1918, 154, 14, 0x6440E1)
    box(329, 47, 154, 14, 0x6440E1)
    for x, y in PLANTS:
        disk(x, y, 10, 0x258928)
        disk(x, y, 8.5, WHITE)
        disk(x, y, 7, RED)
        disk(x - 2, y - 2, 2.5, WHITE)
    for row in ITEM_ROWS:
        for i, (x, y) in enumerate(row):
            for r, c in [(5, WHITE), (3.9, (0x21DCE8, 0xFF82D0, 0xFFCC24, 0x83FC87, 0x9985FF)[i])]:
                pg.draw.polygon(image, c, [p(x - r, y), p(x, y - r), p(x + r, y), p(x, y + r)])
    for y in (1385, 1491):
        box(666, y, 366, 32, 0x097939)
        box(666, y + 6, 366, 8, 0x41D659)
        for x in (666, 989):
            box(x, y - 4, 43, 40, 0x13B947)
    for x, y in TREES:
        disk(x + 6, y + 8, 23, 0x496A28)
        disk(x, y, 20, 0x14722E)
        disk(x - 3, y - 3, 16, 0x32AE33)
        disk(x - 7, y - 7, 10, 0x87DB32)
    for x, y in FLOWERS:
        disk(x, y, 6, RED)
        disk(x, y, 3, GOLD)
    disk(2002, 672, 55, 0xA82617)
    disk(2002, 669, 53, RED)
    for i in range(6):
        disk(2002 + 41 * cos(i * tau / 6), 669 + 41 * sin(i * tau / 6), 10, WHITE)
    disk(2002, 667, 15, WHITE)


class _MapMesh(_Mesh):
    """Keep the regular scenery mesh format, including sloping foundations."""

    def __init__(self, plan, spectators=None):
        super().__init__(spectators=spectators)
        self.plan = plan
        self.unit = plan.scale / PX_PER_M

    def world(self, x, y, z):
        return (*self.plan.world(x, y), z * self.unit)

    def quad(self, a, b, c, d, paint, shine=0):
        world = self.world
        super().quad(world(*a), world(*b), world(*c), world(*d), paint, shine)

    def anchor(self, start, x, y):
        self.foundation(start, *self.plan.world(x, y))


def _embankment(mesh):
    """Round out the shoulder above the fork and the mushroom hairpin."""
    profile = [(0, -3), (0.05, 9), (0.23, 24), (0.49, 37), (0.76, 46), (1, 48), (1.14, -8)]
    colours = [0x267724, 0x328D29, 0x39A32C, 0x4BB533, 0x61C139, 0x51B533]
    last = None
    for foot, top in zip(SLOPE, RIDGE, strict=True):
        a, b = pg.Vector2(foot), pg.Vector2(top)
        # Sink the near edge into the grass in front of the collision line.
        factor = 0.20 if foot in (SLOPE[0], SLOPE[-1]) else 1
        slope = [(*(a + (b - a) * t - (b - a).normalize() * 13), z * factor) for t, z in profile]
        if last:
            for j, c in enumerate(colours):
                mesh.quad(last[j], last[j + 1], slope[j + 1], slope[j], c)
        last = slope


def _wall(mesh, line, half, checks):
    """Mitred corners keep the checked cap and both faces continuous."""
    pts = [pg.Vector2(pt) for pt in line]
    normals = [(b - a).normalize().rotate(90) for a, b in itertools.pairwise(pts)]
    ends = [normals[0], *normals, normals[-1]]
    corners = [(a + b) * half / (1 + a.dot(b)) for a, b in itertools.pairwise(ends)]
    rng = Random(39)
    for i, (a, b) in enumerate(itertools.pairwise(pts)):

        def point(t, side, z, a=a, b=b, i=i):
            return (*(a.lerp(b, t) + corners[i].lerp(corners[i + 1], t) * side), z)

        def face(u, v, side, low, high, colour):
            if side > 0:
                u, v = v, u
            mesh.quad(
                point(u, side, low),
                point(v, side, low),
                point(v, side, high),
                point(u, side, high),
                colour,
            )

        def cap(u, v, r, s, z, colour):
            mesh.quad(point(u, r, z), point(v, r, z), point(v, s, z), point(u, s, z), colour)

        if checks:
            count = max(1, round(a.distance_to(b) / 14))
            for j in range(count):
                u, v = j / count, (j + 1) / count
                for s in (-1, 1):
                    light, dark = (GOLD, RED) if (j + (s > 0)) % 2 else (RED, GOLD)
                    face(u, v, s, -1, 7, light)
                    face(u, v, s, 7, 14, dark)
                    cap(u, v, (s - 1) / 2, (s + 1) / 2, 14, dark)
            if i == 0 or i == len(normals) - 1:
                t = int(i != 0)
                mesh.quad(point(t, -1, 0), point(t, 1, 0), point(t, 1, 14), point(t, -1, 14), RED)
        else:
            count = max(1, round(a.distance_to(b) / 13))
            for j in range(count):
                u, v = j / count, (j + 1) / count
                cap(u, v, -1, 1, 19, 0xFBB080)
                for s in (-1, 1):
                    face(u, v, s, -1, 19, 0xFFD29F)
                for row in range(3):
                    off = 0.5 if row == 1 else 0
                    k = (j + off) / count
                    l = min(1, (j + 1 + off) / count)
                    for s in (-1, 1):
                        face(
                            k + 0.025 / count,
                            l - 0.025 / count,
                            s * 1.008,
                            6 * row,
                            6 * row + 5.4,
                            rng.choice(BRICK),
                        )
                        if j == 0 and off:
                            face(0, k - 0.025 / count, s * 1.008, 6 * row, 6 * row + 5.4, BRICK[1])
                    cap(
                        u + 0.018 / count,
                        v - 0.018 / count,
                        -1 + row * 2 / 3,
                        -0.36 + row * 2 / 3,
                        19.12,
                        rng.choice(BRICK),
                    )
            if i == 0 or i == len(normals) - 1:
                t = 0 if i == 0 else 1
                mesh.quad(
                    point(t, -1, 0), point(t, 1, 0), point(t, 1, 19), point(t, -1, 19), BRICK[1]
                )


def _pipe(mesh):
    """A hollow green half-pipe. The inside faces meet the painted rail edges."""
    steps = 24

    def ring(x, r):
        return [
            (x, 1454 + r * cos(i * pi / steps), r * sin(i * pi / steps)) for i in range(steps + 1)
        ]

    def band(x, r, y, s, colours, shine=0.12):
        a, b = ring(x, r), ring(y, s)
        for j in range(steps):
            mesh.quad(a[j], b[j], b[j + 1], a[j + 1], colours[j % len(colours)], shine)

    # Shell, returned lips and bevels. Wind around the inside in the reverse
    # direction to the outer shell so their lighting normals face the roadway.
    band(991, 64, 707, 64, [0x0BC448], 0.35)
    for end, side in ((666, 1), (1032, -1)):
        path = [(0, 55), (0, 69), (3, 72), (39, 72), (42, 69), (42, 64), (47, 64)]
        palette = [0x14C746, 0x6FF578, 0x10DE4E, 0x079A37, 0x046129, 0x08752F]
        if side < 0:
            path.reverse()
            palette.reverse()
        for ((x, r), (y, s)), colour in zip(itertools.pairwise(path), palette):
            band(end + side * y, s, end + side * x, r, [colour], 0.24)
    for j in range(8):
        x = 666 + j * 45.75
        band(x, 55, x + 45.75, 55, [0x075731, 0x096639, 0x0B703B, 0x0C7742])
        band(x, 54.9, x + 1.4, 54.9, [0x043922])
        for side in (-1, 1):
            # Recessed amber reflectors and a continuous guide stripe.
            y = 1454 + side * 54.1
            mesh.quad((x, y, 6), (x + 45.75, y, 6), (x + 45.75, y, 9), (x, y, 9), 0x8DF76C)
            y = 1454 + side * 50.7
            mesh.quad(
                (x + 8, y, 16),
                (x + 24, y, 16),
                (x + 24, y - side, 19),
                (x + 8, y - side, 19),
                0xFFF6AF,
            )


def _lathe(mesh, x, y, profile, colours, segments=10, ratio=1, shine=0):
    """A stack of rings, including annular undersides and domed tops."""
    last = None
    for index, (r, z) in enumerate(profile):
        ring = [
            (x + r * cos(a * tau / segments), y + r * ratio * sin(a * tau / segments), z)
            for a in range(segments)
        ]
        if last is not None:
            for j in range(segments):
                mesh.quad(last[j - 1], last[j], ring[j], ring[j - 1], colours[index - 1], shine)
        last = ring


def _mushroom(mesh):
    x, y = 2002, 672
    start = len(mesh.faces)
    _lathe(
        mesh,
        x,
        y,
        [(25, 0), (24, 12), (17, 42), (23, 59), (39, 64)],
        [0xE69953, 0xFFF1BA, 0xF8C680, 0xF6D18B],
        16,
    )
    _lathe(mesh, x, y, [(20, 53), (46, 55), (54, 61), (57, 68)], [0xF4B45F, 0xFFE3A3, 0xDF2D1A], 32)

    def point(a, b, lift=0):
        r = (57 + lift) * cos(b)
        return (x + r * cos(a), y + r * sin(a), 68 + (49 + lift) * sin(b))

    # Keep each white medallion flush to the crown, even seen edge-on.
    for k in range(9):
        for j in range(32):
            a, b = j * tau / 32, k * pi / 18
            c, d = a + tau / 32, b + pi / 18
            mesh.quad(point(a, b), point(c, b), point(c, d), point(a, d), 0xFC191D, 0.12)
    for i in range(7):
        a = i * tau / 7

        def dot(t, r, a=a):
            return point(a + cos(t) * 0.33 * r, 0.53 + sin(t) * 0.315 * r, 0.82)

        for j in range(16):
            t, u = j * tau / 16, (j + 1) * tau / 16
            mesh.quad(dot(t, 0), dot(t, 0.55), dot(u, 0.55), dot(u, 0), WHITE)
            mesh.quad(dot(t, 0.55), dot(t, 1), dot(u, 1), dot(u, 0.55), WHITE)
    _lathe(mesh, x, y, [(19, 114.9), (10, 117.1), (0, 117.8)], [WHITE, WHITE], 24)
    mesh.anchor(start, x, y)


def _gardens(mesh, rng):
    # The central mound rises out of the terrain layer. Rounded hills behind
    # the boundary provide a continuous green horizon from the low cameras.
    for x, y, r, h, ratio in [
        (1355, 405, 325, 155, 1.23),
        (1105, 170, 170, 126, 1.2),
        (1690, 212, 205, 186, 1.03),
        (2210, 170, 232, 140, 1.25),
    ]:
        _lathe(
            mesh,
            x,
            y,
            [(r, -10), (r * 0.83, h * 0.36), (r * 0.61, h * 0.73), (r * 0.35, h * 0.95), (0, h)],
            [0x41A82D, 0x4BBC30, 0x5ED238, 0x78DE39],
            18,
            ratio,
        )
    for j in range(38):
        a = (j + rng.random() * 0.36) * tau / 38
        dist = 1370 / max(abs(cos(a)), abs(sin(a))) + rng.uniform(40, 330)
        x, y = 1200 + dist * cos(a), 1200 + dist * sin(a)
        r, h = rng.uniform(169, 356), rng.uniform(116, 345)
        greens = rng.choice(
            [
                (0x216C4B, 0x258B51, 0x35A953, 0x6AC651),
                (0x237538, 0x40AB38, 0x65C53C, 0x8ADB40),
                (0x178672, 0x279D70, 0x41BB71, 0x62D478),
            ]
        )
        _lathe(
            mesh,
            x,
            y,
            [(r, -32), (0.85 * r, 0.56 * h), (0.64 * r, 0.84 * h), (0.38 * r, 0.96 * h), (0, h)],
            greens,
            14,
        )
    plants = list(TREES)
    # Small groves behind the walls, leaving the open pasture in the centre.
    for x, y, n in [
        (738, 1040, 6),
        (1180, 1150, 4),
        (1332, 102, 8),
        (1425, 1810, 5),
        (324, 1730, 6),
        (808, 1790, 8),
        (102, 428, 5),
        (2307, 572, 5),
        (377, 215, 3),
        (2160, 2290, 5),
        (90, 1240, 4),
        (2400, 1454, 7),
    ]:
        for j in range(n):
            a, b = x + rng.uniform(-115, 115), y + rng.uniform(-77, 77)
            if x == 1425 and a > 1350:
                a -= 196
            plants.append((a, b))
    for x, y in plants:
        start = len(mesh.faces)
        h = rng.uniform(53, 88)
        radius = h * 0.29
        _lathe(mesh, x, y, [(h * 0.071, 0), (h * 0.044, h * 0.52)], [0x9E512B], 7)
        palette = rng.choice(
            [
                (0x087A39, 0x0BAA3E, 0x4DD032, 0xA2E338),
                (0x116935, 0x129B40, 0x39C441, 0x7DDE46),
                (0x297424, 0x5BB620, 0x80D02A, 0xC2EB39),
            ]
        )
        _lathe(
            mesh,
            x,
            y,
            [
                (radius * 0.53, 0.3 * h),
                (radius, 0.43 * h),
                (radius * 0.91, 0.68 * h),
                (radius * 0.54, 0.90 * h),
                (0, h),
            ],
            palette,
            10,
        )
        mesh.anchor(start, x, y)
    for x, y in FLOWERS:
        for j in range(5):
            a, b = x + rng.uniform(-9, 9), y + rng.uniform(-8, 8)
            h = rng.uniform(5, 9)
            _lathe(mesh, a, b, [(1, 0), (0.6, h)], [0x358018], 4)
            _lathe(
                mesh,
                a,
                b,
                [(1, h - 2), (3.1, h), (1.4, h + 1.5), (0, h + 1.9)],
                [0xC33514, rng.choice([GOLD, WHITE, RED, 0xFE6D93]), GOLD],
                7,
            )


def _banner(mesh):
    # Place the supports deep in the two start-straight barriers.
    for x in (204, 389):
        _lathe(
            mesh, x, 817, [(9, 0), (9, 26), (6, 27), (6, 70), (0, 70)], [BLUE, GOLD, RED, GOLD], 12
        )
    for side in (1, -1):
        site = _Site(mesh, (296.5, 817), (0, side))
        if side == 1:
            site.box(0, 0, 43, 201, 10, 29, INK)
            site.box(0, 0, 71, 203, 11, 2, GOLD)
            site.box(0, 0, 42, 203, 11, 2, RED)
        site.box(0, 5.2, 45, 154, 1, 25, 0x2159D9)
        site.lettering("MARIO RACEWAY", (0.8, 6, 56.3), 1.78, (0, -2.17), INK)
        site.lettering("MARIO RACEWAY", (0, 6.55, 57.7), 1.78, (0, -2.17), WHITE)
        for s in (-1, 1):
            for i in range(3):
                for j in range(4):
                    if (i + j) % 2 == 0:
                        site.box(s * (81.5 + 6.7 * i), 5.4, 44 + 6.75 * j, 6.7, 1, 6.75, WHITE)


def _grandstand(mesh, rng):
    site = _Site(mesh, (182, 900), (1, 0))
    flags = sections(site, 11, [range(i + 2, i + 9) for i in range(-33, 33, 11)])
    site.box(0, -52, 0, 438, 104, 12, BLUE)
    for k in range(11):
        y, z = -6 - 8 * k, 11 + 3.7 * k
        site.box(0, y, 0, 430, 8, z, 0xE6BF86 if k % 2 else 0xFFDB99)
        site.box(0, y, z, 428, 3.6, 3.1, BLUE)
        for j in range(-32, 33):
            if j % 11 == 0 or rng.random() < 0.12:
                continue
            x = 6.52 * j + rng.uniform(-0.7, 0.7)
            size = rng.uniform(8.6, 10.1)
            shirt = rng.choice(BERRIES)
            skin = rng.choice((0xFFC292, 0xC47841, 0xFFDDAB))
            fan(site, x, y, z + 3.1, shirt, skin, rng.choice(BERRIES), sin(x) * 0.25, size,
                flag=flags.get((k, j)))
    site.box(0, -93, 0, 440, 9, 55, INK)
    for x in range(-210, 211, 70):
        site.box(x, -87, 50, 3.3, 4.7, 33, RED)
        site.box(x, -48, 75, 3, 85, 2.7, INK)
    for j in range(22):
        site.box(-210 + 20 * j, -50, 77, 20, 108, 4, RED if j % 2 == 0 else WHITE)
    site.box(0, 5, 72, 442, 3, 6, RED)
    site.box(0, 5, 70, 442, 3, 2, GOLD)
    # Enamel sponsor boards sit just above the front wall, below the crowd.
    for x, label, bg, fg in [
        (-144, "LUIGI S", 0x078441, WHITE),
        (-46, "SHOT", 0xFFCE0D, INK),
        (157, "MARIO STAR", 0x1143BC, WHITE),
    ]:
        site.box(x, 34, 14, 95, 3, 15, WHITE)
        site.box(x, 35.6, 15, 93, 0.6, 13, bg)
        dx = min(1.72, 85 / (6 * len(label) - 1))
        site.lettering(label, (x - (4 if label == "SHOT" else 0), 36.3, 21.5), dx, (0, -1.41), fg)
        if label == "LUIGI S":
            site.box(x + 12 * dx, 36.3, 23.2, 1.9, 0.4, 3.4, fg)
        if label == "SHOT":
            site.box(x + 20, 36.3, 20.1, 2.7, 0.4, 6.3, fg)
            site.box(x + 20, 36.3, 16.5, 2.7, 0.4, 2, fg)
    for j in range(11):
        x = (j - 5) * 41
        if abs(x) < 90:
            continue
        site.box(x, -60, 81, 1.1, 1.1, 25, WHITE)
        for k in range(3):
            p = site.p
            y = -60 + sin(k * 2) * 2
            end = -60 + sin((k + 1) * 2) * 2
            mesh.quad(
                p(x + k * 7, y, 95 - k),
                p(x + k * 7 + 7, end, 94 - k),
                p(x + k * 7 + 7, end, 105 - k),
                p(x + k * 7, y, 106 - k),
                BERRIES[j % 4],
            )


def _cap(mesh):
    """Oversized red cap on the stand, with a curved visor and inset badge."""
    start = len(mesh.faces)
    _lathe(
        mesh,
        106,
        900,
        [
            (0, 81),
            (55, 81),
            (59, 94),
            (70, 107),
            (73, 122),
            (67, 137),
            (48, 149),
            (26, 154),
            (0, 156),
        ],
        [0x89131C, 0xA70D1C, 0xDB0E15, 0xEE1918, 0xFA2020, 0xFF3022, 0xFF392A, RED],
        40,
        1.14,
        0.07,
    )
    _lathe(mesh, 106, 900, [(7, 155), (6, 158), (0, 159)], [0xB40A15, RED], 12)
    p = _Site(mesh, (106, 900), (1, 0)).p

    def bill(t, edge, z):
        return p(64 * sin(t), 16 + (31 + 59 * edge) * cos(t), 90 + 9 * cos(t) - 3 * edge + z)

    for i in range(32):
        t, u = pi * (i / 32 - 0.5), pi * ((i + 1) / 32 - 0.5)
        mesh.quad(bill(t, 0, 0), bill(u, 0, 0), bill(u, 1, 0), bill(t, 1, 0), RED)
        mesh.quad(bill(u, 0, -5), bill(t, 0, -5), bill(t, 1, -5), bill(u, 1, -5), 0x921320)
        mesh.quad(bill(u, 1, 0), bill(t, 1, 0), bill(t, 1, -5), bill(u, 1, -5), 0xC50D17)

    # The medallion leans back with the crown.
    def badge(x, z, d=0):
        return p(x, 74 - 0.13 * z + d, 122 + z)

    for i in range(32):
        t, u = tau * i / 32, tau * (i + 1) / 32
        mesh.quad(
            badge(0, 0),
            badge(23 * sin(t), 21 * cos(t)),
            badge(23 * sin(u), 21 * cos(u)),
            badge(0, 0),
            WHITE,
        )
    for sign in (-1, 1):
        for points in [
            [(0, -4), (0, 5), (10, 14), (8, 1)],
            [(8, 1), (10, 14), (16, -10), (9, -10)],
        ]:
            pts = [badge(sign * x, z, 0.65) for x, z in points]
            mesh.quad(*(pts if sign == 1 else reversed(pts)), 0xE10A13)
    mesh.anchor(start, 106, 900)


def _plant(mesh, pt, front):
    """Open spotted jaws and paired leaves. These stay rooted in the grass."""
    start = len(mesh.faces)
    p = _Site(mesh, pt, pg.Vector2(front).normalize()).p
    _lathe(mesh, *pt, [(2.2, 0), (1.8, 10), (2.1, 16)], [0x11963C, 0x2ECF42], 8)
    _lathe(
        mesh, *pt, [(2.2, 18), (4.5, 22), (4.5, 24), (2.2, 28)], [0x74122A, 0x5C1027, 0x671129], 10
    )
    for s in (-1, 1):
        tip, root, mid = p(12 * s, 0, 15), p(0, 0, 4), p(6 * s, 0, 12)
        for side, c in [(-4, 0x069941), (4, 0x59D731)]:
            mesh.quad(root, p(6 * s, side, 8.5), tip, mid, c)

        # Pull back the jaw pivots so the two hemispheres meet at the stem.
        def jaw(x, y, h, s=s):
            return p(x, 0.89 * y - 0.456 * h, 23 + s * (0.456 * y + 0.89 * h + 2.45))

        def shell(a, b, lift=0, jaw=jaw):
            r = 7.8 + lift
            return jaw(r * cos(a) * cos(b), r * sin(a) * cos(b), r * sin(b))

        for i in range(20):
            a, b = tau * i / 20, tau * (i + 1) / 20
            for k in range(5):
                v, w = pi * k / 10, pi * (k + 1) / 10
                verts = (shell(a, v), shell(b, v), shell(b, w), shell(a, w))
                mesh.quad(*(verts if s == 1 else reversed(verts)), 0xFA151B)
            mesh.quad(jaw(0, 0, 0), shell(b, 0), shell(a, 0), jaw(0, 0, 0), 0x601631)
            for (r, h), (rr, hh) in itertools.pairwise(
                [(6.6, 0), (7.6, -1), (8.6, -0.4), (8.5, 0.75), (7.5, 1.2)]
            ):
                mesh.quad(
                    jaw(r * cos(a), r * sin(a), h),
                    jaw(r * cos(b), r * sin(b), h),
                    jaw(rr * cos(b), rr * sin(b), hh),
                    jaw(rr * cos(a), rr * sin(a), hh),
                    WHITE,
                )
            if i in (1, 3, 5, 7, 9):
                middle = (a + b) * 0.5
                tooth = jaw(6.3 * cos(middle), 6.3 * sin(middle), -2.8)
                mesh.quad(
                    jaw(7 * cos(a), 7 * sin(a), 0),
                    jaw(7 * cos(b), 7 * sin(b), 0),
                    tooth,
                    tooth,
                    0xFFF4CC,
                )
        for k in range(6):
            a = k * tau / 6
            for j in range(10):
                t, u = tau * j / 10, tau * (j + 1) / 10
                centre = shell(a, 0.65, 0.18)
                mesh.quad(
                    centre,
                    shell(a + 0.29 * cos(t), 0.65 + 0.25 * sin(t), 0.19),
                    shell(a + 0.29 * cos(u), 0.65 + 0.25 * sin(u), 0.19),
                    centre,
                    WHITE,
                )
    mesh.anchor(start, *pt)


def _boards(mesh):
    # The rotating board rides on a fixed pedestal along the back straight.
    _lathe(mesh, *SIGN, [(10, 0), (10, 6), (5, 9), (5, 36), (0, 36)], [INK, BLUE, GOLD, INK], 12)
    for x, y, front, name in [
        (406, 54, (-0.04, 1), "MARIO STAR"),
        (1200, 1270, (0, 1), "KOOPA AIR"),
        (2316, 1150, (-1, 0), "YOSHI"),
    ]:
        start = len(mesh.faces)
        site = _Site(mesh, (x, y), pg.Vector2(front).normalize())
        for side in (-1, 1):
            site.box(side * 60, 0, 0, 5, 4, 43, INK)
        site.box(0, 0, 32, 156, 6, 56, 0x5036B9)
        site.box(0, 3.2, 34, 151, 1, 52, GOLD)
        site.box(0, 4, 36, 147, 1, 48, 0x3C53DF)
        for s in (-1, 1):
            # Five-point stars with a warm outer bevel.
            for r, col, y0 in [(18, 0xEE7113, 5), (15.5, GOLD, 5.45)]:
                p = site.p

                def tip(j, r=r, s=s, p=p, y0=y0):
                    a = j * pi / 5
                    radius = r if j % 2 == 0 else r * 0.48
                    return p(53 * s + radius * sin(a), y0, 60 + radius * cos(a))

                for j in range(0, 10, 2):
                    mesh.quad(tip(j - 1), tip(j), tip(j + 1), p(53 * s, y0, 60), col)
        dx = min(3, 66 / (6 * len(name) - 1))
        site.lettering(name, (1, 5, 58), dx, (0, -2.8), INK)
        site.lettering(name, (0, 5.8, 60), dx, (0, -2.8), WHITE)
        mesh.anchor(start, x, y)


def build(plan, terrain, *, spectators=None):
    mesh = _MapMesh(plan, spectators)
    rng = Random(64)
    _wall(mesh, CHECKS, 16.5, True)
    _embankment(mesh)
    for line in (INFIELD, DIVIDER):
        _wall(mesh, line, 18, False)
    _pipe(mesh)
    _mushroom(mesh)
    _gardens(mesh, rng)
    _grandstand(mesh, rng)
    _cap(mesh)
    for pt, front in zip(
        PLANTS,
        [
            (1, -0.15),
            (-1, 0.2),
            (-0.78, -0.63),
            (-1, -0.4),
            (-0.1, 1),
            (1, 0.1),
            (1, -0.4),
            (-1, -0.4),
        ],
        strict=True,
    ):
        _plant(mesh, pt, front)
    _banner(mesh)
    _boards(mesh)
    return mesh.vertices(terrain)
