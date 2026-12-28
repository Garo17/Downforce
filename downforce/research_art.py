"""Original engineering plates for the research desk."""

from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, tau

import pygame as pg

SIZE = (360, 174)
_BG = (24, 54, 75)
_GRID = (29, 63, 85)
_MAJOR = (34, 73, 96)
_DARK = (17, 40, 59)
_SHELL = (35, 76, 97)
_SECTION = (49, 93, 112)
_DIMENSION = (104, 159, 181)
_CYAN = (124, 211, 222)
_IVORY = (223, 232, 218)
_BRASS = (255, 210, 120)
_BRONZE = (134, 107, 73)
_SCALE = 3


class _Plate:
    """Draw in panel coordinates and downsample once per department."""

    def __init__(self):
        width, height = SIZE
        self.surface = pg.Surface((width * _SCALE, height * _SCALE))
        self.surface.fill(_BG)
        for x in range(12, width, 12):
            self.line((x, 0), (x, height - 1), _GRID if x % 48 else _MAJOR)
        for y in range(12, height, 12):
            self.line((0, y), (width - 1, y), _GRID if y % 48 else _MAJOR)
        self.path([(5, 5), (354, 5), (354, 168), (5, 168)], _MAJOR, closed=True)
        for x, dx in [(5, 1), (354, -1)]:
            for y, dy in [(5, 1), (168, -1)]:
                self.path([(x, y + 8 * dy), (x, y), (x + 13 * dx, y)], _DIMENSION)

    @staticmethod
    def _point(point):
        return tuple(round(v * _SCALE) for v in point)

    def line(self, start, end, color=_DIMENSION, width=1):
        pg.draw.line(
            self.surface,
            color,
            self._point(start),
            self._point(end),
            round(width * _SCALE),
        )

    def path(self, points, color=_DIMENSION, width=1, closed=False):
        pg.draw.lines(
            self.surface,
            color,
            closed,
            [self._point(p) for p in points],
            round(width * _SCALE),
        )

    def shape(self, points, fill=_SHELL, edge=_CYAN, width=1):
        pg.draw.polygon(self.surface, fill, [self._point(p) for p in points])
        self.path(points, edge, width, closed=True)

    def circle(self, center, radius, fill, edge=None):
        center = self._point(center)
        radius = round(radius * _SCALE)
        pg.draw.circle(self.surface, fill, center, radius)
        if edge is not None:
            pg.draw.circle(self.surface, edge, center, radius, _SCALE)

    def oval(self, rect, fill, edge):
        rect = self._point(rect)
        pg.draw.ellipse(self.surface, fill, rect)
        pg.draw.ellipse(self.surface, edge, rect, _SCALE)

    def dash(self, start, end, color=_DIMENSION):
        dx, dy = end[0] - start[0], end[1] - start[1]
        distance = hypot(dx, dy)
        for offset in range(0, int(distance), 10):
            limit = min(offset + 5, distance)
            self.line(
                (start[0] + dx * offset / distance, start[1] + dy * offset / distance),
                (start[0] + dx * limit / distance, start[1] + dy * limit / distance),
                color,
            )

    def arrow(self, tip, angle, color=_DIMENSION, size=5):
        x, y = tip
        self.path(
            [
                (x - size * cos(angle + 0.49), y - size * sin(angle + 0.49)),
                tip,
                (x - size * cos(angle - 0.49), y - size * sin(angle - 0.49)),
            ],
            color,
        )

    def dimension(self, start, end):
        x, y = start
        angle = atan2(end[1] - y, end[0] - x)
        self.line(start, end)
        self.arrow(start, angle + pi)
        self.arrow(end, angle)

    def leader(self, start, elbow, end):
        self.path([start, elbow, end])
        self.circle(start, 2, _BRASS)


def _bodywork(p):
    # Side elevation of a low, rear-engined single-seater with open wheels.
    p.dash((27, 93), (337, 93), _MAJOR)
    p.line((35, 110), (324, 110), _MAJOR)
    for cx, cy, radius in [(91, 91, 18), (281, 86, 23)]:
        p.circle((cx, cy), radius, _DARK, _DIMENSION)
    p.shape(
        [
            (33, 83),
            (43, 78),
            (73, 73),
            (116, 68),
            (141, 64),
            (155, 59),
            (164, 52),
            (190, 52),
            (201, 61),
            (224, 59),
            (255, 61),
            (288, 62),
            (317, 66),
            (328, 73),
            (310, 81),
            (268, 87),
            (219, 90),
            (153, 91),
            (98, 90),
            (61, 91),
            (38, 88),
        ],
        _SHELL,
        _IVORY,
    )
    p.shape(
        [
            (46, 84),
            (112, 77),
            (143, 74),
            (182, 67),
            (206, 67),
            (241, 69),
            (289, 68),
            (321, 73),
            (295, 79),
            (235, 84),
            (172, 87),
            (105, 85),
            (46, 88),
        ],
        _SECTION,
        _CYAN,
    )
    p.path(
        [(36, 83), (73, 73), (116, 68), (141, 64), (155, 59), (164, 52)], _BRASS, 1.4
    )
    p.path(
        [(194, 54), (201, 61), (224, 59), (255, 61), (288, 62), (317, 66)], _BRASS, 1.4
    )
    p.shape(
        [(162, 60), (171, 55), (189, 55), (192, 58), (184, 63), (167, 63)], _DARK, _CYAN
    )
    p.path([(165, 54), (161, 47), (156, 46)], _IVORY, 1.2)
    p.path([(194, 56), (194, 44), (201, 42), (206, 44), (206, 61)], _IVORY)
    p.path([(226, 76), (251, 74), (266, 76)], _DIMENSION)
    for x in range(227, 251, 5):
        p.line((x, 72), (x + 4, 77), _DARK)
    for cx, cy, radius in [(91, 91, 18), (281, 86, 23)]:
        p.circle((cx, cy), radius, _DARK, _IVORY)
        p.circle((cx, cy), radius - 4, _SHELL, _DIMENSION)
        p.circle((cx, cy), radius - 8, _DARK, _CYAN)
        p.circle((cx, cy), 3, _SECTION, _BRASS)
        for a in range(0, 360, 72):
            angle = a * pi / 180
            p.line(
                (cx + 5 * cos(angle), cy + 5 * sin(angle)),
                (cx + (radius - 9) * cos(angle), cy + (radius - 9) * sin(angle)),
                _DIMENSION,
            )

    # Streamlines indicate the nose and cockpit regions; the inset shows plan symmetry.
    flow = [(29, 42), (52, 42), (86, 44), (124, 43), (154, 33), (190, 27), (218, 31)]
    p.path(flow, _CYAN)
    p.arrow(flow[-1], 0.14, _CYAN)
    flow = [(29, 58), (55, 58), (90, 57), (122, 56), (143, 49)]
    p.path(flow)
    p.arrow(flow[-1], -0.32)
    p.leader((258, 63), (275, 39), (315, 39))
    for x in (91, 281):
        p.line((x, 110), (x, 123))
    p.dimension((91, 118), (281, 118))
    p.shape(
        [
            (76, 146),
            (92, 140),
            (135, 139),
            (176, 131),
            (207, 133),
            (249, 139),
            (281, 143),
            (285, 146),
            (281, 149),
            (249, 153),
            (207, 159),
            (176, 161),
            (135, 153),
            (92, 152),
        ],
        _SHELL,
        _CYAN,
    )
    p.shape(
        [(168, 146), (176, 139), (196, 139), (206, 146), (196, 153), (176, 153)],
        _DARK,
        _IVORY,
    )
    for x, width in [(102, 15), (253, 19)]:
        p.path([(x + 3, 136), (x + 11, 146), (x + 3, 155)], _DIMENSION)
        for y in (130, 154):
            p.shape(
                [(x, y), (x + width, y), (x + width, y + 7), (x, y + 7)],
                _DARK,
                _DIMENSION,
            )
    p.dash((65, 146), (297, 146), _DIMENSION)


def _monocoque(p):
    # Riveted folded-sheet tub in oblique view. Open cockpit and fuel bay reveal the inner skins.
    p.dash((39, 105), (309, 105), _MAJOR)
    p.shape(
        [
            (47, 85),
            (94, 104),
            (242, 104),
            (296, 75),
            (289, 108),
            (240, 134),
            (101, 134),
            (56, 118),
        ],
        _SHELL,
        _CYAN,
        1.3,
    )
    p.shape(
        [
            (47, 85),
            (74, 57),
            (200, 41),
            (246, 47),
            (296, 75),
            (242, 104),
            (94, 104),
        ],
        _SECTION,
        _IVORY,
        1.3,
    )
    p.shape(
        [(102, 77), (133, 60), (192, 56), (222, 73), (202, 93), (125, 95)],
        _DARK,
        _IVORY,
        1.2,
    )
    p.shape(
        [(217, 59), (238, 52), (279, 73), (249, 93), (217, 94), (234, 74)], _DARK, _CYAN
    )
    p.shape(
        [(112, 84), (134, 72), (179, 69), (196, 80), (182, 93), (125, 95)],
        _SHELL,
        _DIMENSION,
    )
    p.shape(
        [(179, 69), (192, 56), (222, 73), (202, 93), (182, 93), (196, 80)],
        _SECTION,
        _DIMENSION,
    )
    p.path([(69, 65), (55, 85), (97, 100), (242, 100), (291, 74)], _BRASS, 1.25)
    p.path([(82, 59), (200, 44), (246, 50)], _BRASS, 1.15)
    p.path([(57, 113), (102, 129), (238, 129), (289, 103)], _DIMENSION)
    p.path([(94, 104), (101, 134), (134, 129), (146, 105)], _CYAN)
    p.path([(197, 105), (206, 128), (237, 131), (242, 104)], _CYAN)
    p.shape([(150, 111), (188, 111), (195, 121), (146, 121)], _DARK, _DIMENSION)
    p.path([(62, 96), (66, 111), (90, 119), (86, 103)], _DIMENSION)
    p.path([(252, 109), (272, 98), (281, 91), (277, 103), (254, 115)], _DIMENSION)
    p.path([(134, 72), (134, 87), (169, 87), (179, 69)], _CYAN)
    for x in range(108, 241, 8):
        p.circle((x, 102), 1, _IVORY)
        p.circle((x, 130), 1, _DIMENSION)
    for k in range(7):
        p.circle((71 + 3 * k, 62 - 0.45 * k), 1, _BRASS)
        p.circle((248 + 6 * k, 98 - 3.45 * k), 1, _IVORY)
    for x, y in [(57, 89), (76, 57), (194, 42), (241, 48), (289, 77), (238, 127)]:
        p.circle((x, y), 2.2, _DARK, _CYAN)

    p.dash((233, 28), (233, 142), _DIMENSION)
    p.leader((149, 62), (134, 32), (101, 32))
    p.leader((249, 93), (308, 113), (333, 113))
    p.line((47, 91), (47, 156))
    p.line((296, 82), (296, 156))
    p.dimension((47, 150), (296, 150))
    p.line((297, 75), (324, 61))
    p.line((243, 104), (270, 91))
    p.dimension((270, 91), (324, 61))


def _engine(p):
    # Section across the two inclined valves and piston in one cylinder.
    p.dash((164, 18), (164, 155), _DIMENSION)
    p.shape(
        [
            (91, 54),
            (108, 45),
            (114, 29),
            (134, 24),
            (145, 38),
            (183, 38),
            (194, 24),
            (214, 29),
            (220, 45),
            (240, 54),
            (234, 69),
            (214, 74),
            (214, 116),
            (224, 128),
            (223, 146),
            (111, 146),
            (103, 131),
            (114, 116),
            (114, 74),
            (97, 69),
        ],
        _SHELL,
        _IVORY,
        1.25,
    )
    p.shape(
        [
            (127, 75),
            (139, 62),
            (151, 57),
            (177, 57),
            (189, 62),
            (201, 75),
            (201, 116),
            (212, 132),
            (210, 145),
            (119, 145),
            (117, 132),
            (127, 116),
        ],
        _DARK,
        _CYAN,
    )
    p.shape(
        [(96, 55), (112, 52), (123, 40), (132, 42), (129, 51), (108, 65), (99, 65)],
        _DARK,
        _CYAN,
    )
    p.shape(
        [(231, 55), (216, 52), (205, 40), (196, 42), (199, 51), (220, 65), (229, 65)],
        _DARK,
        _CYAN,
    )
    for y in range(77, 111, 5):
        p.line((115, y + 6), (126, y), _DIMENSION)
        p.line((203, y + 6), (213, y), _DIMENSION)
    p.line((115, 74), (127, 74), _IVORY)
    p.line((201, 74), (213, 74), _IVORY)
    p.path([(109, 123), (117, 129), (128, 129)], _DIMENSION)
    p.path([(200, 129), (211, 129), (220, 123)], _DIMENSION)

    for side in (-1, 1):
        # Offset lobe, spring seat, valve stem and valve head.
        cx = 164 + side * 39
        p.oval((cx - 9, 24, 18, 20), _SECTION, _IVORY)
        p.circle((cx, 33), 4, _DARK, _BRASS)
        x = 164 + side * 19
        p.line((cx, 39), (x, 61), _IVORY, 1.5)
        p.line((x - 5, 64 + side * 2), (x + 5, 64 - side * 2), _BRASS, 2)
        spring = [(cx - side * i * 2.2 + (-1) ** i * 5, 41 + i * 2.3) for i in range(8)]
        p.path(spring, _BRASS, 1.1)

    p.shape(
        [(157, 99), (168, 97), (187, 126), (179, 136), (170, 131)],
        _SECTION,
        _IVORY,
        1.2,
    )
    p.line((166, 105), (178, 124), _CYAN, 1.15)
    p.circle((182, 133), 12, _SHELL, _IVORY)
    p.circle((182, 133), 7, _DARK, _BRASS)
    p.circle((182, 133), 2, _CYAN)
    p.shape(
        [
            (129, 84),
            (136, 80),
            (192, 80),
            (199, 84),
            (198, 106),
            (187, 109),
            (178, 101),
            (150, 101),
            (141, 109),
            (130, 106),
        ],
        _BRONZE,
        _BRASS,
        1.4,
    )
    for y in (87, 91, 95):
        p.line((131, y), (197, y), _DARK, 1.15)
    p.circle((164, 98), 6, _SECTION, _IVORY)
    p.circle((164, 98), 2.5, _DARK)

    p.line((70, 29), (107, 29))
    p.line((70, 146), (107, 146))
    p.dimension((75, 29), (75, 146))
    p.leader((199, 88), (248, 108), (266, 108))
    p.leader((204, 50), (249, 31), (267, 31))

    # Inset looks along the crankshaft at the web and two journals.
    p.dash((278, 85), (336, 85), _MAJOR)
    p.dash((307, 55), (307, 116), _MAJOR)
    p.oval((284, 63, 46, 45), _DARK, _DIMENSION)
    p.oval((288, 68, 38, 34), _SHELL, _CYAN)
    p.shape(
        [(291, 83), (306, 74), (319, 78), (321, 90), (307, 98), (294, 92)],
        _SECTION,
        _IVORY,
    )
    p.circle((302, 88), 7, _DARK, _DIMENSION)
    p.circle((312, 81), 6, _DARK, _BRASS)
    p.circle((312, 81), 2, _CYAN)


def _coilover(p):
    # All spring and damper dimensions are in the plane of the shock axis.
    origin = (80, 129)
    angle = -0.40
    ux, uy = cos(angle), sin(angle)

    def point(x, y):
        return origin[0] + x * ux - y * uy, origin[1] + x * uy + y * ux

    def outline(coords, fill, edge, width=1):
        p.shape([point(x, y) for x, y in coords], fill, edge, width)

    p.dash(point(-38, 0), point(244, 0), _DIMENSION)
    # Far side of the coil, then the tube and rod, then the near turns.
    spring = [point(25 + j / 2, 23 * cos(tau * j / 36)) for j in range(291)]
    p.path(spring, _BRONZE, 3)
    outline([(132, -4), (194, -4), (194, 4), (132, 4)], _CYAN, _IVORY)
    outline(
        [
            (11, -7),
            (31, -16),
            (137, -16),
            (146, -11),
            (146, 11),
            (137, 16),
            (31, 16),
            (11, 7),
        ],
        _SHELL,
        _IVORY,
        1.2,
    )
    outline(
        [(39, -9), (125, -9), (136, -6), (136, 7), (122, 10), (39, 10)], _SECTION, _CYAN
    )
    p.path([point(46, -5), point(119, -5), point(128, -3)], _DIMENSION)
    p.path([point(47, 4), point(117, 4), point(131, 6)], _DIMENSION)
    for k in range(8):
        p.line(point(30 + k * 2, -12), point(30 + k * 2, 12), _DIMENSION)
    for j in range(0, len(spring) - 18, 36):
        p.path(spring[j : j + 19], _BRASS, 3)
        p.path(
            [point(25 + i / 2, 23 * cos(tau * i / 36) - 1) for i in range(j, j + 19)],
            _IVORY,
            0.85,
        )
    outline([(20, -23), (28, -25), (28, 25), (20, 23)], _SECTION, _CYAN, 1.3)
    outline(
        [(168, -23), (176, -25), (183, -16), (183, 16), (176, 25), (168, 23)],
        _SECTION,
        _CYAN,
        1.3,
    )
    p.line(point(171, -22), point(171, 22), _BRASS, 1.2)
    for x in (0, 205):
        p.circle(point(x, 0), 14, _SHELL, _IVORY)
        p.circle(point(x, 0), 10, _SECTION, _CYAN)
        p.circle(point(x, 0), 6, _DARK, _DIMENSION)
        p.line(point(x - 8, 0), point(x + 8, 0), _DIMENSION)
        p.line(point(x, -8), point(x, 8), _DIMENSION)
        p.line(point(x, 14), point(x, 37))

    p.dimension(point(0, 32), point(205, 32))
    p.leader(point(73, -21), (92, 52), (58, 52))
    p.leader(point(153, -4), (236, 31), (272, 31))
    p.leader(point(139, 12), (260, 112), (282, 112))
    p.circle((308, 119), 23, _DARK, _DIMENSION)
    p.circle((308, 119), 19, _SHELL, _CYAN)
    p.circle((308, 119), 14, _SECTION, _BRASS)
    p.circle((308, 119), 8, _DARK, _IVORY)
    p.dash((280, 119), (337, 119))
    p.dash((308, 90), (308, 148))


def _gear(p, cx, cy, start):
    teeth = []
    for i in range(12):
        for offset, radius in [(-0.21, 21), (-0.14, 27), (0.14, 27), (0.21, 21)]:
            angle = start + i * tau / 12 + offset
            teeth.append((cx + radius * cos(angle), cy + radius * sin(angle)))
    p.shape(teeth, _BRONZE, _BRASS, 1.2)
    p.circle((cx, cy), 17, _SECTION, _IVORY)
    p.circle((cx, cy), 11, _SHELL, _BRASS)
    p.circle((cx, cy), 5, _DARK, _CYAN)
    p.line((cx - 8, cy), (cx + 8, cy), _IVORY)
    p.line((cx, cy - 8), (cx, cy + 8), _IVORY)


def _oil_pump(p):
    # Face view of an external gear stage and profile of a tandem dry-sump pump.
    inlet = [(38, 130), (53, 130), (69, 118), (81, 102), (81, 87)]
    outlet = [(202, 86), (202, 68), (216, 43), (227, 36), (248, 36)]
    for pipe in (inlet, outlet):
        p.path(pipe, _CYAN, 11)
        p.path(pipe, _DARK, 8.5)
        p.path(pipe, _DIMENSION)
    p.shape(
        [
            (66, 65),
            (78, 50),
            (99, 43),
            (190, 43),
            (212, 52),
            (223, 70),
            (223, 99),
            (211, 119),
            (191, 128),
            (96, 128),
            (76, 118),
            (66, 101),
        ],
        _SHELL,
        _IVORY,
        1.3,
    )
    p.shape(
        [
            (79, 68),
            (90, 55),
            (110, 51),
            (179, 51),
            (201, 56),
            (210, 70),
            (210, 103),
            (195, 116),
            (178, 120),
            (110, 120),
            (88, 115),
            (79, 101),
        ],
        _SECTION,
        _CYAN,
    )
    p.shape(
        [
            (84, 75),
            (93, 60),
            (108, 56),
            (125, 56),
            (144, 63),
            (161, 56),
            (179, 56),
            (196, 65),
            (202, 78),
            (202, 95),
            (194, 111),
            (177, 116),
            (163, 116),
            (144, 108),
            (127, 116),
            (111, 116),
            (94, 111),
            (84, 97),
        ],
        _DARK,
        _DIMENSION,
    )
    for x, y in [(81, 62), (205, 61), (206, 111), (83, 111), (144, 47), (144, 124)]:
        p.circle((x, y), 2.5, _DARK, _CYAN)
        p.line((x - 1, y + 1), (x + 1, y - 1), _IVORY)

    _gear(p, 120, 86, 0)
    _gear(p, 168, 86, tau / 24)
    p.arrow((62, 124), -0.67, _CYAN, 6)
    p.arrow((243, 36), 0, _CYAN, 6)
    p.dash((70, 86), (221, 86), _DIMENSION)
    p.leader((120, 62), (103, 28), (73, 28))

    p.dash((250, 86), (335, 86), _DIMENSION)
    p.shape([(251, 81), (335, 81), (335, 91), (251, 91)], _SECTION, _IVORY)
    for x, width, height in [
        (261, 14, 48),
        (275, 23, 62),
        (298, 18, 55),
        (316, 10, 42),
    ]:
        y = 86 - height // 2
        p.shape(
            [
                (x, y + 4),
                (x + 4, y),
                (x + width - 3, y),
                (x + width, y + 3),
                (x + width, y + height - 3),
                (x + width - 3, y + height),
                (x + 4, y + height),
                (x, y + height - 4),
            ],
            _SHELL,
            _CYAN,
        )
        p.line((x + 4, y + 5), (x + 4, y + height - 5), _DIMENSION)
        p.line((x + 2, 83), (x + width - 2, 83), _BRASS)
        p.line((x + 2, 89), (x + width - 2, 89), _DIMENSION)
    p.path([(279, 54), (279, 43), (292, 43), (292, 55)], _IVORY)
    p.path([(300, 59), (300, 48), (312, 48), (312, 58)], _IVORY)
    for x in (66, 223, 261, 326):
        p.line((x, 125), (x, 155))
    p.dimension((66, 149), (223, 149))
    p.dimension((261, 149), (326, 149))


_DEPARTMENTS = (_bodywork, _monocoque, _engine, _coilover, _oil_pump)


@lru_cache(maxsize=len(_DEPARTMENTS))
def _render(department):
    plate = _Plate()
    _DEPARTMENTS[department](plate)
    return pg.transform.smoothscale(plate.surface, SIZE)


def draw(dst: pg.Surface, x: int, y: int, department: int) -> None:
    """Draw the 360 × 174 plate for the selected research department."""
    dst.blit(_render(department), (x, y))
