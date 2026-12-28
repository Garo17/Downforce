"""Adelaide's surrounding street grids and parklands in circuit metres.

A one-metre plan spans the edge of the high-resolution survey. Both renderers
use the same plan, including the exact plots for the low-rise building mesh.
Street alignments are indicative, based on the existing circuit and city grid.
"""

import math
import random
from functools import lru_cache
from itertools import pairwise

import numpy as np
import pygame as pg

from .adelaide_lakeside import build_lakeside, paint_lakeside
from .adelaide_park import paint_park
from .adelaide_streets import brabham_frontages
from .adelaide_suburbs import building, paint_building
from .adelaide_trees import branch, crown
from .adelaide_tussocks import RUSH
from .adelaide_villages import kent_grid, paint_concourses
from .goldstone import _Grounds, _Mesh, _Site

# Leave an overlap with the regional terrain on all four sides.
BORDER = 1000
_SIZE = 3200
_PAVING = (177, 162, 141)
_PATH = (194, 176, 136)
_BANK = (73, 96, 65)
_RUSHES = (76, 111, 68)
_ISLAND = (119, 150, 71)
_WALLS = (0xB98364, 0xCEA979, 0xC8BAA6, 0xAB6D57, 0xDECEAB)
_ROOFS = (0xA55B45, 0xBC7650, 0x9A5A48, 0xA19785, 0x848480, 0xBCC1B6, 0x6B747A)
_LEAVES = (
    (0x304B37, 0x577446, 0x839450),
    (0x384D3B, 0x4C6950, 0x738F67),
    (0x435536, 0x677B42, 0x90A55E),
    (0x314D41, 0x557158, 0x839F78),
    (0x594961, 0x867395, 0xB196B8),
)


def _xy(x, y):
    return round(x) + BORDER, round(y) + BORDER


class _Plan:
    def __init__(self):
        from .scenery import TURF

        self.ground = pg.Surface((_SIZE, _SIZE), depth=24)
        self.ground.fill(TURF)
        paint_park(self.ground, 1, border=BORDER)
        self.houses = []
        self.trees = []
        self.bank_plants = []
        self.roads = []

    def line(self, path, width, ink):
        points = [_xy(*p) for p in path]
        pg.draw.lines(self.ground, ink, False, points, width)
        for point in points[1:-1]:
            pg.draw.circle(self.ground, ink, point, width // 2)

    def polygon(self, path, ink):
        pg.draw.polygon(self.ground, ink, [_xy(*p) for p in path])

    def avenue(self, path, width=9):
        self.roads.append((path, width))

    def streets(self):
        # Exclude plots where a side lane cuts through a block. Draw all
        # footways first so the junctions remain open.
        kerbs = pg.Surface(self.ground.get_size(), depth=8)
        for path, w in self.roads:
            self.line(path, w + 6, _PAVING)
            pg.draw.lines(kerbs, 1, False, [_xy(*p) for p in path], w + 3)
        self.trees = [t for t in self.trees if not kerbs.get_at_mapped(_xy(*t[:2]))]
        self.houses = [h for h in self.houses if self._off_street(kerbs, *h[:4])]
        for (x, y), front, w, d, h, *_ in self.houses:
            site = _Site(None, (x, y), front)
            corners = [
                site.p(a * w / 2, b * d / 2, 0)[:2] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ]
            if not (0 < x < 1123 and 0 < y < 1161):
                self.polygon([(u + h * 0.62, v + h * 0.88) for u, v in corners], (97, 93, 79))
            self.polygon(corners, (116, 106, 92))
        for x, y, r, _ in self.trees:
            # Bake distant canopy shadows outside the near-field shadow map.
            if not (0 < x < 1123 and 0 < y < 1161):
                pg.draw.circle(self.ground, (79, 95, 62), _xy(x + r, y + 1.6 * r), round(r * 1.14))
        for path, w in self.roads:
            self.line(path, w, (108, 105, 98) if w < 10 else (97, 97, 94))
        for path, w in self.roads:
            if w >= 11:
                for p, q in pairwise(path):
                    a, b = pg.Vector2(p), pg.Vector2(q)
                    step = (b - a).normalize()
                    for i in range(8, int(a.distance_to(b)) - 8, 14):
                        self.line((a + step * i, a + step * (i + 4)), 1, (158, 153, 137))

    @staticmethod
    def _off_street(kerbs, centre, front, w, d):
        site = _Site(None, centre, front)
        return all(
            not kerbs.get_at_mapped(_xy(*site.p(i * w / 2, j * d / 2, 0)[:2]))
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
        )

    def tree(self, x, y, r, shade):
        self.trees.append((x, y, r, shade))


def _blocks(plan):
    """Rows of shops, iron-roof cottages and the larger Kent Town sheds."""
    rng = random.Random(1891)
    # Each grid has its own bearing. The cross streets on the far side of
    # Brabham continue the blocked approaches at 2132 and 2345 metres.
    city = _Site(None, (0, 0), (0.060, 0.9982))
    kent = kent_grid(None)
    east = _Site(None, (1205, 640), (0.060, 0.9982))

    def road(grid, a, b, w=9):
        plan.avenue((grid.p(*a, 0)[:2], grid.p(*b, 0)[:2]), w)

    def block(grid, left, top, right, bottom, industrial=False):
        def pt(x, y):
            return grid.p(x, y, 0)[:2]

        lot = 35 if industrial else 22
        for side in (-1, 1):
            y = top + 10 if side == -1 else bottom - 10
            front = grid.vx * side, grid.vy * side
            x = left + 10
            while right - x > 24:
                pitch = min(right - x - 10, rng.uniform(lot * 0.71, lot * 1.33))
                if right - x - pitch < 25:
                    pitch = right - x - 10
                end = x + pitch
                back = (bottom + top) * 0.5 + side
                yard = rng.choice(
                    ((157, 135, 108), (131, 139, 90), (154, 147, 116), (145, 133, 110))
                )
                if industrial:
                    yard = rng.choice(((156, 151, 140), (141, 135, 122), (162, 147, 128)))
                plan.polygon((pt(x, y), pt(end, y), pt(end, back), pt(x, back)), yard)
                u = (x + end) / 2
                w = pitch * rng.uniform(0.65, 0.9)
                d = min(
                    abs(back - y) - 6,
                    rng.uniform(17, 32) if industrial else rng.uniform(11, 20),
                )
                v = y - side * (d / 2 + rng.uniform(2, 5))
                h = rng.uniform(5, 10) if industrial else rng.choice((3.5, 4, 4.5, 6.5))
                if rng.random() < 0.94:
                    roof = rng.choice(_ROOFS[3:] if industrial else _ROOFS)
                    plan.houses.append(
                        (
                            pt(u, v),
                            front,
                            w,
                            d,
                            h,
                            rng.choice(_WALLS),
                            roof,
                            not industrial,
                        )
                    )
                    # Connect the front of each lot to the kerb. The paving
                    # pass below trims these ends flush with the street.
                    kerb = y + side * 6
                    if industrial:
                        apron = (173, 165, 146) if roof == _ROOFS[3] else (137, 136, 126)
                        plan.polygon(
                            (pt(x + 1, kerb), pt(end - 1, kerb), pt(end - 1, v), pt(x + 1, v)),
                            apron,
                        )
                        # Service alleys and a dusty strip along the rear fence.
                        plan.line((pt(end - 2, v), pt(end - 2, back)), 3, apron)
                        plan.line((pt(x, back), pt(end, back)), 1, (109, 103, 90))
                    else:
                        hedge = (84, 106, 58) if roof in _ROOFS[:3] else (107, 119, 70)
                        plan.line((pt(x, kerb), pt(x, back), pt(end, back)), 1, hedge)
                        plan.line((pt(x, y), pt(u - 1, y)), 2, hedge)
                        plan.line((pt(u + 1, y), pt(end - 3, y)), 2, hedge)
                        plan.line((pt(u, kerb), pt(u, v)), 2, (198, 176, 144))
                        plan.line((pt(end - 1, kerb), pt(end - 1, v)), 2, (180, 167, 143))
                    if rng.random() < 0.61:
                        plan.tree(
                            *pt(x + 2, y),
                            rng.uniform(3.2, 5.7),
                            rng.choice((0, 1, 2, 3, 3, 4)),
                        )
                if abs(back - v) > d / 2 + 7 and rng.random() < 0.84:
                    plan.tree(*pt(u, back + side * 4), rng.uniform(4, 7.5), rng.randrange(4))
                x = end

    # Allow for the deeper blocks in the city model. Bend the cross streets
    # into the gaps between them beyond the detailed shopfronts.
    inner = (-90, 77, 217, 372, 509, 650, 787, 931, 1060)
    meridians = (-933, -792, -697, -600, -512, -420, -331, -251, -182, -111)
    for i, (north, south) in enumerate(pairwise(inner)):
        for west, east_edge in pairwise(meridians):
            if west == -512 and i in (1, 2):
                continue  # Hindmarsh Square
            plan.polygon(
                [
                    city.p(u, v, 0)[:2]
                    for u, v in (
                        (west, north),
                        (east_edge, north),
                        (east_edge, south),
                        (west, south),
                    )
                ],
                (142, 132, 119) if i % 3 else (152, 144, 130),
            )
    for x in meridians:
        road(city, (x, -90), (x, 1060), 10 if x in (-933, -420, -111) else 7)
    for y in inner:
        road(city, (-1100, y), (-111, y), 11)
    for x in (-330, -510, -420, -183):
        for y in range(-56, 1000, 20):
            if min(abs(y - k) for k in inner) > 11 and rng.random() < 0.67:
                plan.tree(*city.p(x + 9, y, 0)[:2], rng.uniform(3.8, 6.4), rng.randrange(4))
    # The existing CBD and detailed East Terrace frontages occupy the gaps
    # between these blocks. The east edge steps out again below Wakefield.
    streets = (-90, 66, 225, 375, 530, 689, 855, 1015, 1170, 1330, 1490, 1650)
    for i, y in enumerate(streets):
        end = (24, 30, 30, 93, 90, 253, 393, 509, 511, 514, 514, 514)[i]
        if i < 8:
            plan.avenue(
                [city.p(x, v, 0)[:2] for x, v in ((-111, inner[i]), (-72, y), (end, y))],
                15 if i in (0, 5) else 11,
            )
        else:
            road(city, (-1100, y), (end, y), 11)
    for x in (-800, -645, -510, -380, -230, -111):
        road(city, (x, 1060), (x, 1650), 9)
    road(city, (-47, -90), (-47, 1650), 7)
    for x, y in ((20, 689), (98, 534), (204, 689), (254, 689), (393, 855), (514, 1015)):
        road(city, (x, y), (x, 1650), 12 if x in (98, 514) else 7)
    for i, (top, bottom) in enumerate(pairwise(streets)):
        west = -111 if i < 7 else -800
        east_edge = (0, 0, 0, 81, 81, 244, 254, 504, 504, 504, 504)[i]
        cuts = (
            [west]
            + [
                x
                for x in (-645, -510, -380, -230, -111, -47, 20, 98, 204, 254, 393)
                if west < x < east_edge - 32
            ]
            + [east_edge]
        )
        for a, b in pairwise(cuts):
            if b - a > 37:
                start = top + (44 if i < 6 or (a < -110 and i == 7) else 0)
                finish = bottom - (37 if i < 5 else 0)
                if finish - start > 144 and a >= -111:
                    mid = (finish + start) * 0.5
                    road(city, (a, mid), (b, mid), 6)
                    block(city, a, start, b, mid)
                    block(city, a, mid, b, finish)
                else:
                    block(city, a, start, b, finish, i < 3 or a < -110)
    block(city, 100, 576, 184, 634)
    # Narrow lanes between the public buildings and the old Hutt Street grid.
    for y in (452, 602):
        road(city, (-111, y), (95, y), 6)

    # Kent Town follows the diagonal, with the first row facing the terraces.
    cross = (-425, -299, -169, 0, 112, 213, 331, 467, 576)
    for x in cross:
        road(
            kent,
            (x, -36 if x in (0, 213) else -63),
            (x, -770),
            12 if x in (0, 213) else 8,
        )
    rows = (-63, -167, -274, -408, -534, -655, -770)
    for y in rows:
        road(kent, (-425, y), (576, y), 12 if y in (-63, -408) else 8)
    for a, b in pairwise(cross):
        for i, (top, bottom) in enumerate(pairwise(rows)):
            block(kent, a, bottom, b, top, i < 2 or (a < 213 and i == 2))

    # The malthouse sits between the bend and the first diagonal street.
    # A paved forecourt leads round the end wall to the service entrance.
    def yard(*points):
        return [kent.p(x, y, 0)[:2] for x, y in points]

    plan.polygon(yard((-293, -55), (-255, -55), (-255, -23), (-293, -23)), (161, 146, 127))
    plan.polygon(yard((-292, -51), (-256, -51), (-256, -25), (-292, -25)), (131, 121, 108))
    plan.line(yard((-289, -63), (-289, -29), (-272, -29)), 6, (144, 137, 124))
    plan.line(yard((-272, -31), (-272, -22)), 4, _PAVING)
    for x in range(-284, -258, 3):
        plan.line(yard((x, -53), (x, -49)), 1, (189, 177, 151))

    # The wide road past the gatehouse and the opposite Rose Park gardens.
    cross = (0, 125, 249, 381, 523, 660, 806)
    rows_east = (-37, 105, 225, 349, 472, 607, 725, 866, 1000, 1120)
    for x in cross:
        road(east, (x, -37), (x, 1120), 16 if x == 0 else 9)
    for y in rows_east:
        road(east, (0, y), (806, y), 11)
    for a, b in pairwise(cross):
        for top, bottom in pairwise(rows_east):
            if a or top != 472:
                block(east, a, top, b, bottom)
    # Join the eastern edge of the diagonal street grid to the radial roads.
    joining = _Site(None, (0, 0), (0, 1))
    ends = [kent.p(576, y, 0)[:2] for y in rows]
    for x, y in ends:
        plan.avenue(((x, y), (x, 603 - 0.060 * (x - 1203))), 9)
    for (left, y), (right, _) in pairwise(ends):
        bottom = 603 - 0.060 * (right - 1203)
        top = y + 3
        if bottom - top < 70:
            continue
        depth = (bottom - top) / max(1, round((bottom - top) / 98))
        while top < bottom - 1:
            road(joining, (left, top), (right, top), 7)
            block(joining, left, top, right, top + depth)
            top += depth
    plan.avenue(((1098, 626), (1140, 621), (1203, 603)), 14)
    plan.avenue(((295, 688), (298, 798), (442, 835), (459, 919), (570, 982), (612, 1654)), 11)
    plan.avenue(((582, 1202), (783, 1192), (950, 1184), (1238, 1167)), 11)
    plan.avenue(((783, 1192), (783, 1133)), 7)
    plan.avenue(((28, -89), (146, -113), (273, -157), (408, -224), (532, -298)), 16)
    plan.avenue(((28, -89), (34, 50)), 12)


@lru_cache(maxsize=1)
def _district(route):
    plan = _Plan()
    _blocks(plan)
    _parks(plan, route)
    paint_concourses(plan)
    plan.streets()
    return plan


def district(track):
    # Never retain a Track or its physics layers in the scenery cache.
    return _district(tuple(map(tuple, track._base[::6].round().tolist())))


def _smooth(path, closed=False):
    """Round the bends in a footpath or a shore without moving its ends."""
    points = np.array(path, float)
    for _ in range(3):
        a = points if closed else points[:-1]
        b = np.roll(points, -1, axis=0) if closed else points[1:]
        inner = np.stack((0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b), axis=1).reshape(-1, 2)
        points = inner if closed else np.vstack((points[0], inner, points[-1]))
    return points


def _parks(plan, route):
    """Follow the low ground from Rundle Road south to Wakefield Road."""
    creek = (
        (128, -205),
        (155, -120),
        (159, 17),
        (170, 86),
        (186, 143),
        (159, 188),
        (136, 227),
        (201, 237),
        (263, 279),
        (292, 339),
        (278, 389),
        (332, 461),
        (386, 509),
        (455, 534),
        (529, 600),
        (614, 607),
        (653, 633),
        (623, 694),
        (565, 754),
        (527, 848),
        (566, 911),
        (613, 1038),
        (615, 1193),
        (722, 1462),
        (910, 1680),
    )
    water = _smooth(creek)
    for width, ink in (
        (25, (109, 131, 75)),
        (13, _RUSHES),
        (7, _BANK),
        (4, (69, 112, 114)),
    ):
        plan.line(water, width, ink)
    # Rymill Park's island, stone edging and twinned footbridges.
    lake = _smooth(
        (
            (145, 198),
            (180, 181),
            (212, 164),
            (248, 137),
            (282, 142),
            (308, 172),
            (295, 212),
            (337, 253),
            (330, 294),
            (297, 311),
            (272, 270),
            (235, 245),
            (197, 220),
            (150, 229),
        ),
        True,
    )
    island = _smooth(
        (
            (214, 202),
            (258, 165),
            (287, 174),
            (269, 206),
            (300, 243),
            (277, 243),
            (243, 218),
        ),
        True,
    )
    for factor, ink in (
        (1.16, (97, 128, 69)),
        (1.05, _PATH),
        (1.015, _BANK),
        (1, (74, 128, 130)),
    ):
        plan.polygon((lake - (251, 222)) * factor + (251, 222), ink)
    plan.polygon(island, _BANK)
    plan.polygon((island - (254, 202)) * 0.91 + (254, 202), _ISLAND)
    for p, q in _BRIDGES:
        plan.line((p, q), 5, (112, 91, 64))
        plan.line((p, q), 3, (220, 196, 156))
    plan.line(_smooth(((252, 176), (262, 191), (269, 202))), 3, _PATH)
    plan.line(((329, 250), (342, 252), (358, 281), (396, 287)), 4, _PATH)
    plan.polygon(((333, 234), (348, 234), (348, 267), (333, 267)), _PAVING)
    plan.line(((621, 1093), (607, 1093), (580, 1095)), 3, _PATH)
    # A paved crossing from Pirie Street, the old Bartels Road alignment.
    path = ((136, 366), (219, 361), (473, 360), (676, 357), (744, 353), (760, 358))
    for w, ink in ((17, _PAVING), (11, (108, 105, 98))):
        plan.line(path, w, ink)
    for i in range(156, 747, 13):
        y = 362 - max(0, i - 250) * 0.013
        plan.line(((i, y), (i + 4, y)), 1, (176, 164, 136))
    for points in (
        (
            (58, 141),
            (106, 136),
            (172, 152),
            (215, 137),
            (260, 105),
            (330, 103),
            (413, 123),
            (455, 185),
        ),
        ((173, 152), (131, 201), (153, 245), (222, 258), (261, 306), (258, 359)),
        ((260, 105), (250, 146)),
        ((296, 206), (337, 187), (413, 123)),
        (
            (645, 261),
            (597, 307),
            (518, 328),
            (468, 302),
            (405, 209),
            (337, 187),
            (347, 280),
            (315, 359),
        ),
        ((170, 361), (210, 305), (262, 305)),
        ((413, 123), (399, 197), (413, 265), (398, 360)),
        ((478, 359), (496, 317), (474, 251), (455, 185)),
        (
            (281, 361),
            (246, 397),
            (235, 460),
            (270, 480),
            (312, 462),
            (356, 434),
            (403, 360),
        ),
        ((161, 402), (246, 397)),
        ((316, 523), (356, 434), (429, 465), (496, 460), (529, 359)),
        (
            (316, 523),
            (332, 574),
            (389, 604),
            (475, 609),
            (526, 586),
            (578, 546),
            (598, 462),
            (675, 356),
        ),
        ((475, 609), (433, 537), (429, 465)),
        ((314, 583), (385, 575), (433, 537), (526, 586)),
        ((657, 623), (578, 546), (544, 490), (494, 460)),
        ((795, 418), (739, 393), (676, 357)),
        ((795, 418), (831, 496), (828, 553), (774, 617), (657, 623)),
        ((831, 496), (865, 483)),
        ((828, 553), (898, 550), (942, 587)),
        ((637, 680), (661, 648), (657, 623)),
        ((889, 571), (829, 650), (824, 709), (790, 707)),
        ((530, 692), (525, 753), (576, 763), (651, 775)),
        ((441, 836), (510, 827), (553, 833), (578, 851)),
        ((298, 777), (386, 751), (525, 753)),
        ((386, 751), (411, 709)),
        ((556, 988), (617, 944), (673, 983)),
        ((618, 944), (569, 857), (553, 833)),
        ((783, 1192), (724, 1172), (668, 1165), (615, 1199)),
        ((871, 1066), (974, 1192)),
        ((983, 1141), (851, 1163), (783, 1133)),
        ((208, 361), (227, 420), (241, 481), (259, 501)),
        ((656, 687), (700, 644), (764, 611)),
        ((588, 299), (603, 329), (661, 356)),
        ((945, 700), (1034, 705), (1145, 763), (1197, 757)),
        ((1124, 1115), (1166, 1058), (1191, 970), (1150, 865), (1145, 763)),
        ((116, 7), (118, -56), (191, -125)),
        ((375, -15), (328, -99), (260, -149)),
        ((34, -21), (118, -56), (242, -32), (328, -99), (434, -129)),
        ((112, -212), (60, -279), (29, -458), (-215, -505), (-481, -309)),
    ):
        plan.line(_smooth(points), 3, _PATH)
    # Members' enclosure alongside the grandstand.
    plan.polygon(
        ((1090, 727), (1170, 743), (1179, 854), (1166, 895), (1057, 756)),
        (157, 151, 120),
    )
    plan.line(((1177, 745), (1209, 745)), 9, _PAVING)
    # Club cricket ovals, mown in runs, with a central strip and boundary.
    for x, y, rx, ry in _OVALS:
        for margin, ink in (
            (6, (119, 144, 74)),
            (1, (196, 188, 134)),
            (0, (106, 139, 69)),
        ):
            x0, y0 = _xy(x - rx - margin, y - ry - margin)
            pg.draw.ellipse(plan.ground, ink, (x0, y0, 2 * (rx + margin), 2 * (ry + margin)))
        for i in range(-rx + 2, rx - 1):
            if (i // 9) % 2:
                h = (ry - 1) * math.sqrt(1 - (i / (rx - 1)) ** 2)
                plan.line(((x + i, y - h), (x + i, y + h)), 1, (112, 145, 73))
        x0, y0 = _xy(x - 7, y - 13)
        pg.draw.rect(plan.ground, (170, 155, 98), (x0, y0, 14, 26))
        pg.draw.rect(plan.ground, (197, 172, 111), (x0 + 5, y0, 4, 26))
        for j in (3, 23):
            pg.draw.rect(plan.ground, (239, 228, 203), (x0 + 4, y0 + j, 6, 1))
    # Tennis courts by the lake and the southern playing fields.
    for x, y in _COURTS:
        x, y = _xy(x, y)
        pg.draw.rect(plan.ground, (97, 109, 73), (x - 3, y - 3, 52, 42))
        for i in range(3):
            a = x + 15 * i
            pg.draw.rect(plan.ground, (158, 97, 70), (a, y, 15, 36))
            pg.draw.rect(plan.ground, (222, 207, 170), (a + 2, y + 6, 11, 25), 1)
            pg.draw.rect(plan.ground, (217, 190, 151), (a + 3, y + 12, 9, 13), 1)
            pg.draw.line(plan.ground, (239, 219, 186), (a + 7, y + 12), (a + 7, y + 24))
            pg.draw.line(plan.ground, (58, 67, 57), (a + 1, y + 18), (a + 14, y + 18))
    _groves(plan, route, water, lake, island)
    paint_lakeside(plan, lake, island, BORDER)


_COURTS = ((351, 230), (632, 1074))
_BRIDGES = (((250, 145), (252, 177)), ((269, 202), (304, 205)))
_OVALS = ((710, 493, 98, 91), (383, 917, 60, 52), (867, 1347, 122, 99))


def _groves(plan, route, creek, lake, island):
    """Mature avenues, creek-side clumps and groves with open grass between."""
    vacant = pg.Surface(plan.ground.get_size(), depth=8)
    vacant.fill(1)
    pg.draw.lines(vacant, 0, True, [_xy(*p) for p in route], 107)
    for u, v in route[::3]:
        pg.draw.circle(vacant, 0, _xy(u, v), 56)
    for x, y, rx, ry in _OVALS:
        pg.draw.ellipse(vacant, 0, (*_xy(x - rx - 5, y - ry - 5), 2 * rx + 10, 2 * ry + 10))
    for points in (
        ((550, 837), (676, 750), (902, 1051), (778, 1147)),
        ((427, 200), (466, 161), (606, 284), (574, 323)),
        ((903, 710), (1205, 684), (1212, 1130), (1082, 1055)),
        ((315, 222), (403, 222), (403, 279), (315, 279)),
        ((627, 1068), (684, 1068), (684, 1116), (627, 1116)),
        ((63, 268), (109, 253), (145, 664), (42, 692)),
    ):
        pg.draw.polygon(vacant, 0, [_xy(*p) for p in points])
    # Scatter short patches along the painted banks. Paths, bridges, open
    # water and the reserved strips beside the track break up the planting.
    rng = random.Random(1928)
    for shore in (creek, lake, island):
        for x, y in shore[::2]:
            if not 0 < y < 1150 or rng.random() < 0.35:
                continue
            for _ in range(14):
                a, b = x + rng.gauss(0, 4), y + rng.gauss(0, 4)
                pos = _xy(a, b)
                if not vacant.get_at_mapped(pos):
                    continue
                ink = plan.ground.get_at(pos)[:3]
                if ink in (_BANK, _RUSHES, _ISLAND):
                    plan.bank_plants.append((a, b, rng.uniform(0.65, 1.35), ink == _BANK))

    rng = random.Random(1901)

    def plant(x, y):
        pos = _xy(x, y)
        if not vacant.get_at_mapped(pos):
            return
        r, g, b = plan.ground.get_at(pos)[:3]
        if g <= b + 32 or r > g + 18:
            return
        radius = rng.uniform(3.4, 8.8)
        plan.tree(x, y, radius, rng.randrange(4))
        pg.draw.circle(vacant, 0, pos, round(radius * 1.55))

    for a, b, count, spread in (
        ((195, 352), (727, 342), 66, 6),
        ((199, 379), (736, 372), 68, 6),
        ((149, 152), (424, 110), 52, 17),
        ((99, 176), (202, 335), 46, 22),
        ((274, 129), (387, 322), 60, 25),
        ((438, 137), (584, 337), 47, 24),
        ((330, 461), (388, 380), 23, 18),
        ((256, 395), (267, 500), 25, 17),
        ((398, 401), (530, 596), 80, 31),
        ((336, 560), (533, 594), 40, 19),
        ((566, 388), (584, 518), 38, 15),
        ((598, 581), (821, 607), 47, 10),
        ((812, 454), (919, 582), 62, 16),
        ((569, 735), (737, 633), 48, 15),
        ((311, 713), (326, 814), 28, 12),
        ((360, 545), (369, 605), 33, 26),
        ((444, 203), (513, 301), 47, 23),
        ((319, 733), (623, 726), 79, 15),
        ((395, 777), (448, 812), 19, 20),
        ((467, 858), (557, 946), 40, 27),
        ((582, 1004), (610, 1350), 59, 15),
        ((592, 1019), (753, 1166), 43, 20),
        ((790, 1178), (1219, 1153), 71, 9),
        ((921, 715), (1170, 694), 32, 14),
        ((1146, 1023), (1181, 1157), 18, 13),
        ((80, -65), (435, -176), 110, 40),
        ((50, -2), (430, -40), 95, 24),
        ((-446, -385), (530, -286), 275, 92),
        ((370, -270), (769, -627), 140, 90),
        ((615, 1472), (1246, 1549), 131, 45),
        ((1245, 1270), (1272, 1666), 83, 24),
    ):
        for _ in range(count):
            u = rng.random()
            plant(*(p + (q - p) * u + rng.gauss(0, spread) for p, q in zip(a, b)))
    for x, y in creek:
        for _ in range(2):
            plant(x + rng.gauss(0, 14), y + rng.gauss(0, 14))
    # Trees along the village concourse, well behind the pit stands.
    fair = _Site(None, (669, 761), (-0.79741, 0.60344))
    for i in (
        *range(21, 80, 14),
        *range(104, 171, 15),
        *range(192, 265, 15),
        *range(283, 350, 15),
    ):
        x, y, _ = fair.p(i, rng.uniform(-24, -15), 0)
        plan.tree(x, y, rng.uniform(3.9, 6.3), rng.randrange(4))
    for x, y in ((229, 199), (252, 189), (277, 223)):
        plan.tree(x, y, 6, 1)


def _bank_plant(mesh, x, y, size, reed, rng):
    if not reed:
        leaves = rng.choice(_LEAVES[:4])
        crown(
            mesh, rng, x, y, size * 1.25, -0.22 * size, 1.8 * size, leaves, distant=True
        )
        return
    phase = 1.37 * x + 0.87 * y
    for j in range(7):
        angle = phase + j * 2.4
        u, v = math.cos(angle), math.sin(angle)
        span = rng.uniform(0.21, 0.73) * size
        a, b = x + u * span, y + v * span
        h = size * (1.13 - span * 0.41 + 0.19 * math.sin(phase + angle))
        mesh.spray(
            (x + v * 0.13, y - u * 0.13, 0),
            (x - v * 0.13, y + u * 0.13, 0),
            (a - v * 0.31, b + u * 0.31, h),
            (a + v * 0.31, b - u * 0.31, h),
            rng.choice((0x627C3C, 0x96904A, 0x738943)),
            RUSH,
        )


def _tree_mesh(mesh, x, y, r, shade, rng):
    """Split the park canopies into overlapping sprays on tapered forks."""
    h = r * rng.uniform(1.65, 2.55)
    bark = rng.choice((0x907961, 0x887561, 0xA6947C))
    leaves = _LEAVES[shade]
    angle = rng.random() * math.tau
    u = x + r * 0.13 * math.cos(angle)
    v = y + r * 0.13 * math.sin(angle)

    fork = (u, v, h * 0.29)
    if not (0 < x < 1123 and 0 < y < 1161):
        # Keep the outlying street trees to a single crown.
        branch(mesh, (x, y, 0), (u, v, h * 0.57), r * 0.075, r * 0.021, bark, 3)
        crown(mesh, rng, u, v, r, h * 0.24, h * 0.76, leaves, distant=True)
        return
    # The leader rises above the lower branches. Leave some sky between
    # the lower sprays, especially on the wider trees alongside the creek.
    branch(mesh, (x, y, 0), fork, r * 0.075, r * 0.053, bark, 5)
    branch(mesh, fork, (u, v, 0.68 * h), r * 0.05, r * 0.012, bark)
    crown(mesh, rng, u, v, r * rng.uniform(0.65, 0.84), 0.40 * h, 0.60 * h, leaves)
    count = 4 if r >= 5.5 else 3
    for _ in range(count):
        angle += math.tau / count + rng.uniform(-0.28, 0.28)
        reach = r * rng.uniform(0.45, 0.7)
        a, b = x + reach * math.cos(angle), y + reach * math.sin(angle)
        z = h * rng.uniform(0.26, 0.44)
        tip = (a, b, z + 0.23 * h)
        branch(mesh, fork, tip, r * 0.039, r * 0.01, bark, 3)
        if r >= 4.5:
            # A finer fork disappears into the near side of the crown.
            joint = tuple(
                0.38 * start + 0.62 * end for start, end in zip(fork, tip, strict=True)
            )
            shoot = (a + 0.34 * (b - v), b - 0.34 * (a - u), z + 0.13 * h)
            branch(mesh, joint, shoot, r * 0.017, 0.014, bark, 3)
        crown(
            mesh,
            rng,
            a,
            b,
            r * rng.uniform(0.47, 0.66),
            z,
            rng.uniform(0.35, 0.53) * h,
            leaves,
        )


def _tennis_nets(mesh):
    for x, y in _COURTS:
        net = _Site(mesh, (x, y + 18), (0, 1))
        for i in range(3):
            a = i * 15 + 1
            net.box(a + 6, 0, 0.1, 12, 0.07, 0.87, 0x38443B)
            net.box(a + 6, 0, 0.97, 12, 0.08, 0.07, 0xECE9D3)
            for j in (a, a + 12):
                net.box(j, 0, 0, 0.13, 0.13, 1.15, 0x4C5247)


def build_surrounds(grounds):
    plan = district(grounds.track)
    mesh = grounds.mesh
    for house in plan.houses:
        start = len(mesh.faces)
        building(mesh, *house)
        mesh.foundation(start, *house[0])
    rng = random.Random(1948)
    for tree in plan.trees:
        start = len(mesh.faces)
        _tree_mesh(mesh, *tree, rng)
        mesh.foundation(start, *tree[:2])
    for plant in plan.bank_plants:
        _bank_plant(mesh, *plant, rng)
    build_lakeside(mesh)
    _tennis_nets(mesh)
    for a, b in _BRIDGES:
        along = pg.Vector2(b) - a
        d = along.length()
        site = _Site(mesh, (pg.Vector2(a) + b) * 0.5, along / d)
        start = len(mesh.faces)
        site.box(0, 0, 0.43, 3.8, d, 0.32, 0xB99570)
        for sign in (-1, 1):
            site.box(sign * 1.76, 0, 1.75, 0.15, d, 0.15, 0xEFE6CC)
            for j in range(-14, 15, 2):
                site.box(sign * 1.76, j, 0, 0.16, 0.16, 1.8, 0xEFE6CC)
        mesh.foundation(start, site.ox, site.oy)


def base_image(track, size):
    """Sample at the collision layer's half-metre centres, including a half row."""
    w, h = size
    rect = pg.Rect(BORDER, BORDER, (w + 1) // 2, (h + 1) // 2)
    patch = district(track).ground.subsurface(rect)
    return pg.transform.smoothscale_by(patch, 2).subsurface((0, 0, w, h))


def classic_details(image, track, ppm):
    from .adelaide import cross_sections
    from .adelaide_canopy import paint_tree

    plan = district(track)
    # Project the small landmark models onto the map, from ground to roof.
    mesh = _Mesh()
    build_lakeside(mesh)
    road, normal, _ = cross_sections(track)
    brabham_frontages(_Grounds(track, mesh), road, normal)
    for face, ink in sorted(
        zip(mesh.faces, mesh.colours, strict=True), key=lambda item: item[0][0][2]
    ):
        pg.draw.polygon(image, pg.Color(ink << 8 | 255), [(x * ppm, y * ppm) for x, y, _ in face])
    for house in plan.houses:
        x, y = house[0]
        if -22 < x < track.width + 22 and -22 < y < track.height + 22:
            paint_building(image, ppm, *house)
    for x, y, size, reed in plan.bank_plants:
        pos = x * ppm, y * ppm
        pg.draw.circle(image, (64, 85, 49), pos, size * ppm)
        pg.draw.circle(image, (156, 159, 76) if reed else (113, 138, 79), pos, size * ppm * 0.7)
    rng = random.Random(1948)
    for x, y, r, shade in plan.trees:
        if -10 < x < track.width + 10 and -10 < y < track.height + 10:
            paint_tree(rng, image, x * ppm, y * ppm, r * ppm, _LEAVES[shade])
