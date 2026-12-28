"""Component inspection plates for the production desk."""

from functools import lru_cache
from math import cos, sin, tau

import pygame as pg

from .research_art import _BRASS, _CYAN, _IVORY, _SCALE, _Plate

SIZE = (320, 148)
_BG = (16, 32, 46)
_GRID = (21, 41, 56)
_MAJOR = (26, 51, 68)
_MEASURE = (68, 116, 138)
_DARK = (17, 37, 51)
_SHADOW = (29, 58, 73)
_STEEL = (58, 97, 113)
_FACE = (86, 130, 144)
_MACHINED = (95, 158, 178)
_BRONZE = (115, 93, 66)
_SCORCH = (165, 102, 71)
_DAMAGE = (240, 147, 92)
_WEAR_LEVELS = 4


class _InspectionPlate(_Plate):
    def __init__(self):
        width, height = SIZE
        self.surface = pg.Surface((width * _SCALE, height * _SCALE))
        self.surface.fill(_BG)
        for x in range(10, width, 10):
            self.line((x, 0), (x, height - 1), _GRID if x % 40 else _MAJOR)
        for y in range(10, height, 10):
            self.line((0, y), (width - 1, y), _GRID if y % 40 else _MAJOR)
        self.path([(5, 5), (314, 5), (314, 142), (5, 142)], _MAJOR, closed=True)
        for x, dx in ((5, 1), (314, -1)):
            for y, dy in ((5, 1), (142, -1)):
                self.path([(x, y + 7 * dy), (x, y), (x + 11 * dx, y)], _MEASURE)

    def span(self, left, right, y):
        for x, top in (left, right):
            self.line((x, top), (x, y + 4), _MEASURE)
        self.line((left[0], y), (right[0], y), _MEASURE)
        self.arrow((left[0], y), tau / 2, _MEASURE)
        self.arrow((right[0], y), 0, _MEASURE)

    def pointer(self, start, elbow, end):
        self.path([start, elbow, end], _MEASURE)
        self.circle(start, 1.3, _BRASS)


def _polar(center, radius, angle, aspect=1, lean=0):
    x, y = center
    dy = radius * sin(angle)
    return x + aspect * radius * cos(angle) + lean * dy, y + dy


def _arc(center, radius, start, end, aspect=1, lean=0):
    sweep = end - start
    segments = max(4, round(abs(sweep) * 10))
    return [
        _polar(center, radius, start + sweep * step / segments, aspect, lean)
        for step in range(segments + 1)
    ]


def _lathe(p, left, right, radius, fill=_STEEL):
    """A turned section viewed from the splined end of the shaft."""
    # Connect the tangent points of the near and far elliptical faces.
    skew = 0.14 * radius
    p.shape(
        [
            (left[0] - skew, left[1] - radius),
            (right[0] - skew, right[1] - radius),
            (right[0] + skew, right[1] + radius),
            (left[0] + skew, left[1] + radius),
        ],
        fill,
        _CYAN,
    )
    p.shape(_arc(left, radius, 0, tau, 0.44, 0.14), _SHADOW, _IVORY)
    p.line(
        (left[0] - skew, left[1] - radius + 3),
        (right[0] - skew, right[1] - radius + 3),
        _FACE,
    )


def _spur(p, center, radius, thickness, teeth, wear=0):
    """Straight-cut gear with near-side dog ring and milled web."""
    outline = []
    pitch = tau / teeth
    chipped_tooth = teeth * 3 // 5
    for tooth in range(teeth):
        angle = (tooth + 0.35) * pitch
        tip = radius
        if tooth == chipped_tooth and wear >= 2:
            tip -= 3 if wear == 2 else 5.8
        for offset, height in (
            (-0.42, radius - 5),
            (-0.26, tip),
            (0.26, tip),
            (0.42, radius - 5),
        ):
            outline.append(_polar(center, height, angle + offset * pitch, 0.44, 0.14))

    back = [(x + thickness, y - 1) for x, y in outline]
    p.shape(back, _SHADOW, _MACHINED)
    for index, (start, end) in enumerate(zip(outline, outline[1:] + outline[:1])):
        if end[1] > start[1]:
            p.shape(
                [start, back[index], back[(index + 1) % len(back)], end],
                _FACE if index % 4 == 1 else _SHADOW,
                _MACHINED,
                0.65,
            )
    p.shape(outline, _STEEL, _IVORY)
    for rim, fill, edge in (
        (radius - 7, _SHADOW, _CYAN),
        (radius - 10, _STEEL, _MACHINED),
        (radius * 0.43, _BRONZE, _BRASS),
        (radius * 0.28, _DARK, _IVORY),
    ):
        p.shape(_arc(center, rim, 0, tau, 0.44, 0.14), fill, edge)

    for k in range(5):
        x, y = _polar(center, (radius - 8) * 0.76, (k + 0.2) * tau / 5, 0.44, 0.14)
        p.oval((x - 1.7, y - 3, 3.4, 6), _DARK, _MACHINED)

    if wear:
        edge = outline[4 * chipped_tooth + 1]
        angle = (chipped_tooth + 0.35) * pitch
        p.path(
            [
                edge,
                _polar(center, radius - 7, angle + 0.13, 0.44, 0.14),
                _polar(center, radius - 11, angle + 0.08, 0.44, 0.14),
            ],
            _DAMAGE if wear >= 2 else _BRASS,
            1.6,
        )
    if wear == 3:
        p.path(_arc(center, radius - 12, 3.6, 4.4, 0.44, 0.14), _SCORCH, 2.2)
        p.path(_arc(center, radius - 7, 3.5, 4.35, 0.44, 0.14), _DAMAGE, 1.65)


def _gearbox(p, wear):
    p.dash((34, 88), (283, 60), _MEASURE)
    _lathe(p, (72, 84), (263, 62), 8)
    _lathe(p, (239, 65), (252, 64), 18)
    _lathe(p, (237, 65), (239, 65), 13, _BRONZE)
    for x, y, radius, thickness, teeth in (
        (213, 68, 28, 11, 17),
        (183, 72, 32, 11, 19),
        (152, 76, 36, 12, 21),
        (120, 80, 40, 13, 23),
        (85, 84, 43, 14, 25),
    ):
        _lathe(p, (x + 10, y - 1), (x + 23, y - 3), 10, _BRONZE)
        _spur(p, (x, y), radius, thickness, teeth, wear if x == 85 else 0)
    _lathe(p, (76, 85), (85, 84), 12, _BRONZE)
    _lathe(p, (46, 88), (76, 85), 8)
    for dy in (-5, -2, 2, 5):
        p.line((46 + dy * 0.14, 88 + dy), (75 + dy * 0.14, 85 + dy), _IVORY, 0.75)
    p.pointer((218, 40), (242, 25), (270, 25))
    p.span((46, 101), (253, 87), 134)


def _link(p, near, far, width, fill=_STEEL):
    """A tapered tube with the machined web highlighted along its length."""
    ux, uy = pg.Vector2(far[0] - near[0], far[1] - near[1]).normalize()
    nx, ny = -uy * width, ux * width

    def at(end, inset):
        return end[0] + nx * inset, end[1] + ny * inset

    p.shape([at(near, -1), at(far, -0.63), at(far, 0.63), at(near, 1)], fill, _IVORY)
    p.line(at(near, -0.52), at(far, -0.34), _CYAN)
    p.line(at(near, 0.55), at(far, 0.38), _SHADOW, 1.4)


def _eye(p, center, radius):
    x, y = center
    p.circle((x + 3, y + 2), radius, _SHADOW, _CYAN)
    p.circle(center, radius, _FACE, _IVORY)
    p.circle(center, radius * 0.68, _BRONZE, _BRASS)
    p.circle(center, radius * 0.38, _DARK, _MEASURE)


def _suspension(p, wear):
    p.dash((33, 30), (83, 124), _MEASURE)
    p.dash((187, 87), (285, 64), _MEASURE)

    # Two tubular arms share an outboard ball joint under the cast upright.
    _link(p, (70, 33), (205, 99), 7)
    _link(p, (52, 109), (205, 99), 9)
    p.shape([(165, 85), (205, 90), (218, 100), (205, 111), (167, 108)], _STEEL, _IVORY)
    p.path([(171, 91), (194, 94), (201, 103), (174, 104)], _CYAN)
    _eye(p, (70, 33), 10)
    _eye(p, (52, 109), 11)

    # Steering arm and the mounting ears on the back of the upright.
    _link(p, (112, 35), (206, 59), 3.5, _SHADOW)
    _eye(p, (112, 35), 5.5)
    p.shape(
        [
            (200, 47),
            (209, 39),
            (225, 44),
            (239, 72),
            (227, 100),
            (215, 109),
            (209, 100),
            (220, 76),
        ],
        _SHADOW,
        _CYAN,
    )
    p.shape(
        [
            (190, 49),
            (201, 42),
            (214, 46),
            (229, 70),
            (229, 79),
            (217, 104),
            (205, 108),
            (196, 102),
            (208, 77),
            (205, 66),
        ],
        _FACE,
        _IVORY,
        1.1,
    )
    p.shape(
        [
            (199, 54),
            (205, 50),
            (213, 54),
            (222, 72),
            (221, 81),
            (211, 99),
            (204, 101),
            (213, 80),
            (212, 70),
        ],
        _STEEL,
        _CYAN,
    )
    _eye(p, (199, 52), 5.5)
    _eye(p, (205, 102), 6)
    _lathe(p, (217, 76), (235, 74), 13)
    _lathe(p, (232, 74), (245, 72), 9, _BRONZE)
    _lathe(p, (242, 72), (263, 69), 5.5)
    p.shape(_arc((253, 71), 6, 0, tau, 0.44, 0.14), _STEEL, _IVORY)

    p.pointer((210, 46), (234, 24), (273, 24))
    p.span((52, 122), (263, 81), 135)
    if wear:
        p.path([(178, 103), (185, 101), (192, 101), (196, 98)], _BRASS, 1.35)
        p.line((176, 105), (188, 105), _SCORCH, 1.3)
    if wear >= 2:
        p.path(
            [(153, 96), (155, 100), (159, 101), (157, 104), (161, 109)], _DAMAGE, 1.5
        )
    if wear == 3:
        p.path([(158, 101), (163, 100), (166, 102)], _DAMAGE)
        p.path([(204, 47), (202, 51), (205, 55), (202, 58)], _DAMAGE, 1.5)


def _brake(p, wear):
    center = (139, 72)
    back = (146, 75)
    aspect = 0.94
    p.dash((51, 72), (232, 72), _MEASURE)
    p.dash((139, 12), (139, 130), _MEASURE)
    p.shape(_arc(back, 52, 0, tau, aspect), _SHADOW, _CYAN)
    for index in range(19):
        angle = -0.55 + index * 0.115
        p.line(
            _polar(center, 51, angle, aspect),
            _polar(back, 51, angle, aspect),
            _FACE,
            1.45,
        )
    p.shape(_arc(center, 52, 0, tau, aspect), _STEEL, _IVORY, 1.25)
    p.path(_arc(center, 49, 0, tau, aspect), _CYAN)
    p.path(_arc(center, 45, 0, tau, aspect), _FACE)
    p.path(_arc(center, 36, 0, tau, aspect), _MEASURE)

    # Cast bell with drive pins around the inner friction ring.
    p.shape(_arc(center, 31, 0, tau, aspect), _BRONZE, _BRASS)
    for index in range(10):
        angle = (index + 0.5) * tau / 10
        p.line(
            _polar(center, 33, angle, aspect),
            _polar(center, 29, angle, aspect),
            _DARK,
            2,
        )
        p.circle(_polar(center, 27, angle, aspect), 1.6, _DARK, _IVORY)
        p.path(
            [
                _polar(center, 35 + k, angle - 0.25 + k * 0.024, aspect)
                for k in range(10)
            ],
            _SHADOW,
            1.35,
        )
    p.shape(_arc(center, 20, 0, tau, aspect), _SHADOW, _IVORY)
    p.shape(_arc(center, 14, 0, tau, aspect), _FACE, _CYAN)
    p.shape(_arc(center, 9, 0, tau, aspect), _DARK, _MEASURE)
    for index in range(5):
        p.circle(_polar(center, 17, index * tau / 5, aspect), 1.7, _DARK, _IVORY)

    # Outboard view of a split opposed-piston caliper.
    p.shape(
        [
            (181, 32),
            (192, 31),
            (205, 39),
            (214, 55),
            (219, 74),
            (216, 91),
            (202, 103),
            (190, 102),
            (202, 86),
            (204, 73),
            (199, 61),
            (190, 48),
        ],
        _SHADOW,
        _CYAN,
    )
    p.shape(
        [
            (176, 37),
            (187, 35),
            (198, 43),
            (205, 58),
            (209, 73),
            (207, 89),
            (195, 100),
            (183, 100),
            (185, 91),
            (191, 83),
            (191, 71),
            (187, 59),
            (178, 49),
        ],
        _STEEL,
        _IVORY,
        1.15,
    )
    p.shape(
        [
            (184, 41),
            (194, 46),
            (201, 60),
            (205, 73),
            (203, 85),
            (195, 93),
            (190, 93),
            (196, 82),
            (196, 69),
            (193, 59),
        ],
        _FACE,
        _CYAN,
    )
    p.path(
        [(190, 34), (200, 28), (211, 34), (224, 59), (224, 72), (217, 80)], _BRASS, 1.15
    )
    for center_bolt in ((183, 42), (197, 61), (201, 76), (191, 94)):
        p.circle(center_bolt, 2.6, _DARK, _IVORY)

    # Small section of the two friction plates and internal vane.
    p.dash((253, 76), (293, 76), _MEASURE)
    for x in (259, 278):
        p.shape([(x, 57), (x + 6, 57), (x + 6, 97), (x, 97)], _STEEL, _CYAN)
        for y in (66, 74, 82, 90):
            p.line((x + 1, y), (x + 5, y - 4), _SHADOW)
    p.shape([(265, 74), (278, 70), (278, 77), (265, 81)], _BRONZE, _BRASS)
    p.pointer((203, 85), (225, 109), (249, 109))
    p.span((91, 94), (211, 107), 135)
    if wear:
        p.path(_arc(center, 42, 2.0, 4.0, aspect), _SCORCH, 1.65)
        p.path(_arc(center, 47, 2.6, 4.5, aspect), _BRASS, 0.8)
    if wear >= 2:
        p.path(_arc(center, 46, 1.3, 4.6, aspect), _SCORCH, 2.2)
        p.path(_arc(center, 38, 1.4, 3.5, aspect), _DAMAGE, 1.1)
    if wear == 3:
        p.path([(108, 33), (108, 40), (113, 44), (112, 50), (116, 55)], _DAMAGE, 1.5)
        p.path([(90, 72), (99, 73), (103, 77), (108, 77)], _DAMAGE, 1.5)
        p.path([(108, 40), (115, 40), (118, 43)], _DAMAGE)


def _wing(p, wear):
    # Front-left view of a two-element rear wing, with open slot and twin mounts.
    p.dash((36, 96), (288, 71), _MEASURE)
    for offset in (0, 66):
        p.shape(
            [
                (122 + offset, 80),
                (134 + offset, 78),
                (144 + offset, 117),
                (130 + offset, 121),
            ],
            _SHADOW,
            _CYAN,
        )
        p.shape(
            [
                (130 + offset, 121),
                (144 + offset, 117),
                (157 + offset, 118),
                (143 + offset, 124),
                (127 + offset, 124),
            ],
            _STEEL,
            _IVORY,
        )
        p.line((133 + offset, 85), (141 + offset, 116), _FACE)
        p.circle((137 + offset, 121), 1.3, _BRASS)
        p.circle((147 + offset, 120), 1.1, _DARK)

    p.shape(
        [
            (241, 29),
            (263, 18),
            (278, 20),
            (284, 30),
            (283, 55),
            (278, 73),
            (257, 79),
            (240, 75),
        ],
        _SHADOW,
        _CYAN,
    )
    p.path([(277, 23), (280, 33), (279, 55), (274, 70), (258, 75)], _STEEL, 1.4)
    p.shape(
        [(53, 83), (70, 67), (253, 48), (275, 54), (268, 66), (85, 94), (62, 95)],
        _STEEL,
        _IVORY,
        1.15,
    )
    p.shape(
        [(53, 83), (70, 67), (253, 48), (275, 54), (90, 80), (65, 85)], _FACE, _CYAN
    )
    p.shape(
        [(53, 83), (65, 85), (90, 80), (275, 54), (268, 66), (85, 94), (62, 95)],
        _SHADOW,
        _CYAN,
    )
    p.path([(65, 91), (87, 90), (267, 62)], _FACE, 1.15)
    p.path([(70, 73), (92, 72), (260, 51)], _IVORY, 0.8)
    for index in range(15):
        p.circle((82 + 12 * index, 86 - 1.65 * index), 0.85, _CYAN)

    # Elevated upper element and its short stay near the tip.
    p.shape([(238, 38), (244, 36), (248, 53), (241, 54)], _STEEL, _CYAN)
    p.shape(
        [
            (75, 58),
            (88, 47),
            (261, 28),
            (273, 31),
            (273, 38),
            (260, 45),
            (88, 66),
            (77, 63),
        ],
        _STEEL,
        _IVORY,
        1.15,
    )
    p.shape(
        [(75, 58), (88, 47), (261, 28), (273, 31), (99, 53), (85, 58)], _FACE, _CYAN
    )
    p.path([(88, 62), (259, 40), (272, 34)], _CYAN)
    p.path([(90, 50), (262, 31)], _IVORY, 0.8)

    p.shape(
        [
            (45, 63),
            (59, 49),
            (82, 44),
            (99, 48),
            (98, 75),
            (92, 97),
            (67, 107),
            (48, 104),
            (44, 93),
        ],
        _STEEL,
        _IVORY,
        1.15,
    )
    p.shape(
        [
            (50, 65),
            (62, 54),
            (82, 50),
            (93, 52),
            (92, 75),
            (87, 93),
            (66, 102),
            (52, 99),
            (50, 91),
        ],
        _SHADOW,
        _CYAN,
    )
    p.path([(52, 86), (61, 76), (76, 69), (92, 67)], _FACE, 1.25)
    p.path([(55, 95), (67, 95), (86, 88)], _FACE)
    for center in (
        (56, 66),
        (85, 54),
        (88, 78),
        (58, 96),
        (80, 95),
        (276, 29),
        (276, 66),
    ):
        p.circle(center, 1.5, _BRASS)
    p.pointer((168, 45), (149, 23), (122, 23))
    p.span((45, 108), (283, 82), 135)

    if wear:
        p.path([(72, 90), (76, 84), (79, 85), (83, 79)], _BRASS, 1.5)
        p.line((71, 86), (76, 81), _SCORCH)
    if wear >= 2:
        p.path([(209, 74), (214, 69), (217, 72), (225, 65), (229, 65)], _DAMAGE, 1.45)
        p.line((209, 70), (215, 66), _SCORCH, 1.3)
    if wear == 3:
        p.shape(
            [(44, 93), (55, 95), (52, 99), (64, 105), (52, 107), (44, 104)], _BG, _BG
        )
        p.path([(44, 93), (55, 95), (52, 99), (64, 105)], _DAMAGE, 1.5)
        p.path([(219, 70), (219, 64), (222, 61), (221, 57)], _DAMAGE)


_FAMILIES = (_gearbox, _suspension, _brake, _wing)


@lru_cache(maxsize=len(_FAMILIES) * _WEAR_LEVELS)
def _render(family, wear):
    plate = _InspectionPlate()
    _FAMILIES[family](plate, wear)
    return pg.transform.smoothscale(plate.surface, SIZE)


def draw(dst: pg.Surface, x: int, y: int, family: int, condition: int) -> None:
    """Draw a 320 × 148 inspection plate for a component in 0–100% condition."""
    wear = (
        0 if condition >= 80 else 1 if condition >= 55 else 2 if condition >= 30 else 3
    )
    dst.blit(_render(family, wear), (x, y))
