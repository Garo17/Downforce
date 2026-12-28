"""Isometric monocoque and fixture for the chassis torsion bench."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, pi, sin, tanh

import pygame as pg

from .research_art import _SCALE, _Plate

SIZE = (540, 258)
_BG = (10, 30, 35)
_GRID = (15, 39, 44)
_MAJOR = (21, 48, 54)
_GUIDE = (51, 88, 95)
_BENCH = (28, 53, 60)
_EDGE = (84, 120, 125)
_METAL = ((57, 91, 99), (36, 62, 72), (25, 46, 54), (101, 143, 145))
_BRASS = (247, 194, 100)
_CYAN = (115, 202, 198)
_STRESS = ((68, 185, 173), (240, 186, 83), (241, 101, 77))

# Each station gives length, outer half-width, cockpit half-width and deck height.
_STATIONS = (
    (68, 29, 0, 49),
    (89, 36, 0, 55),
    (118, 47, 0, 63),
    (145, 56, 12, 68),
    (168, 60, 24, 68),
    (197, 63, 27, 68),
    (234, 65, 28, 69),
    (258, 64, 25, 70),
    (281, 61, 13, 71),
    (298, 56, 0, 70),
    (324, 54, 0, 65),
    (349, 48, 0, 58),
)

# Deck, shell wall, interior wall and cut edge, in material order.
_SHELLS = (
    ((91, 124, 133), (56, 86, 98), (42, 69, 79), (177, 206, 205)),
    ((92, 109, 105), (60, 84, 83), (38, 67, 69), (184, 195, 158)),
    ((71, 111, 90), (38, 77, 69), (31, 64, 59), (174, 203, 158)),
    ((42, 60, 69), (24, 43, 51), (23, 38, 44), (128, 164, 173)),
)


def _mix(first, second, fraction):
    return tuple(round(a + (b - a) * fraction) for a, b in zip(first, second))


def _stress_color(value):
    if value <= 0.5:
        return _mix(_STRESS[0], _STRESS[1], value * 2)
    return _mix(_STRESS[1], _STRESS[2], value * 2 - 1)


def _project(u, v, z):
    return 80 + u + 0.62 * v, 202 - 0.265 * u + 0.45 * v - z


def _flex(u, v, z, twist):
    # The fixed bulkhead is the origin of deflection. Magnify test angles for the plate.
    share = min(1, max(0, (349 - u) / 300)) ** 1.25
    angle = twist * share
    height = z - 46
    return v * cos(angle) - height * sin(angle), 46 + v * sin(angle) + height * cos(angle)


def _bolt(p, point, bright=_EDGE, radius=2.0):
    x, y = point
    p.oval((x - radius, y - radius * 0.58, 2 * radius, 1.3 * radius), (19, 38, 43), bright)
    p.line((x - radius * 0.42, y), (x + radius * 0.42, y), bright, 0.6)


class _Rig(_Plate):
    def __init__(self, material, torque, stress):
        self.surface = _background().copy()
        self.material = material
        self.twist = 0.59 * tanh(torque * 0.55)
        self.stress = stress

    def at(self, u, v, z):
        return _project(u, *_flex(u, v, z, self.twist))

    def tint(self, u):
        front, cockpit, rear = self.stress
        if u < 205:
            value = front + (cockpit - front) * max(0, (u - 70) / 135)
        else:
            value = cockpit + (rear - cockpit) * min(1, (u - 205) / 125)
        return _stress_color(value)

    def box(self, left, right, far, near, low, high, palette=_METAL, *, flex=False):
        at = self.at if flex else _project
        top, wall, end, edge = palette
        a, b = at(left, far, high), at(right, far, high)
        c, d = at(right, near, high), at(left, near, high)
        e, f = at(left, far, low), at(left, near, low)
        self.shape([d, c, at(right, near, low), f], wall, edge, 0.7)
        self.shape([a, d, f, e], end, edge, 0.7)
        self.shape([a, b, c, d], top, edge, 0.8)

    def panel(self, points, base, edge, u, *, top=False, inner=False):
        tint = self.tint(u)
        corners = [self.at(*point) for point in points]
        self.shape(corners, _mix(base, tint, 0.30 if top else 0.15), edge, 0.72)
        self.texture(corners, base, tint, top, inner)

    def texture(self, corners, base, tint, top, inner):
        a, b, c, d = corners

        def at(u, v):
            return tuple(
                (x + (y - x) * u) * (1 - v) + (w + (z - w) * u) * v
                for x, y, z, w in zip(a, b, c, d)
            )

        light = _mix(base, (203, 224, 208), 0.32)
        dark = _mix(base, _BG, 0.3)
        self.line(at(0.03, 0.18), at(0.97, 0.18), _mix(tint, light, 0.27), 1.15)
        if inner:
            return
        if self.material <= 1 and top:
            for lane in (0.35, 0.52, 0.74):
                self.line(at(0.08, lane), at(0.93, lane - 0.03), light, 0.5)
        if self.material == 0:
            for row in (0.22, 0.8):
                for col in (0.1, 0.37, 0.64, 0.91):
                    _bolt(self, at(col, row), light, 1.05)
        elif self.material == 1:
            # Half cells at the lower lap joint expose the bonded core.
            if not top:
                self.line(at(0.03, 0.61), at(0.97, 0.61), dark, 0.85)
                for col in range(1, 6):
                    self.path(
                        [at(col / 7 + x, y) for x, y in
                         ((0, 0.63), (0.035, 0.69), (0.09, 0.69), (0.12, 0.63))],
                        light, 0.7,
                    )
                self.line(at(0.03, 0.73), at(0.97, 0.73), light, 0.75)
        else:
            for col in range(1, 7):
                for row in range(1, 4):
                    repeat = 2 if self.material == 3 else 1
                    rising = (col + row) % (2 * repeat) < repeat
                    left = col / 8
                    high = row / 5
                    start = at(left, high)
                    end = at(left + 0.095, high - 0.14 if rising else high + 0.14)
                    self.line(start, end, light if rising else dark, 0.85)

    def bench(self):
        self.box(13, 380, -91, 91, -8, 0, (_BENCH, (22, 42, 49), (18, 35, 43), _EDGE))
        for v in (-75, -43, 43, 75):
            self.line(_project(19, v, 0), _project(372, v, 0), (39, 68, 75), 1.05)
            self.line(_project(19, v + 2, 0), _project(372, v + 2, 0), (20, 43, 51))
        self.shape(
            [_project(52, -28, 1), _project(340, -39, 1),
             _project(367, 43, 1), _project(69, 57, 1)],
            (19, 42, 47), (27, 53, 58), 0.8,
        )
        for u in range(25, 375, 13):
            length = 5 if (u - 25) % 39 == 0 else 2.8
            self.line(_project(u, 88, 0), _project(u, 88 - length, 0), _EDGE, 0.65)
        for u in (21, 370):
            for v in (-84, 84):
                _bolt(self, _project(u, v, 0), _EDGE, 2.9)
        self.dash(_project(0, 0, 1), _project(386, 0, 1), (64, 102, 103))

    def tower(self, v):
        self.box(335, 370, v - 12, v + 12, 0, 6)
        self.box(349, 366, v - 7, v + 7, 6, 70)
        self.box(345, 367, v - 9, v + 9, 62, 70)
        for u in (341, 366):
            for offset in (-8, 8):
                _bolt(self, _project(u, v + offset, 6))
        self.path(
            [_project(345, v + 7, 66), _project(345, v + 7, 61),
             _project(349, v + 7, 57), _project(349, v + 7, 22)],
            (125, 167, 164), 0.9,
        )
        for z in (61, 47, 18):
            _bolt(self, _project(349, v + 7, z), _BRASS, 2.35)

    def rear_fixture(self):
        self.tower(-63)
        self.box(346, 364, -66, 65, 39, 49)
        self.box(344, 354, -43, 43, 28, 60)
        for v in (-45, 45):
            self.box(337, 350, v - 6, v + 6, 36, 58,
                     ((144, 119, 72), (103, 77, 51), (68, 55, 46), _BRASS))
            _bolt(self, _project(341, v, 58), _BRASS, 2.4)

    def cylinder(self, v):
        self.box(38, 64, v - 10, v + 10, 0, 5)
        x, y = _project(51, v, 5)
        tip_x, tip_y = self.at(51, v, 42)
        # The lower actuator body stays bolted to the bench as the joint follows the beam.
        h = min(16, (y - tip_y) * 0.47)
        self.path([(x, y), (x, y - h), (tip_x, tip_y)], (22, 43, 49), 7)
        self.line((x, y - h), (tip_x, tip_y), (169, 190, 181), 2.65)
        self.line((x - 1, y - h), (tip_x - 1, tip_y), (85, 119, 126))
        self.shape(
            [(x - 5, y), (x - 5, y - h), (x + 6, y - h), (x + 6, y)],
            (57, 88, 93), _EDGE, 0.85,
        )
        self.oval((x - 5, y - h - 2.7, 11, 5), (98, 125, 123), _EDGE)
        self.line((x - 3, y - 2), (x - 3, y - h), (109, 149, 150), 0.8)
        for offset in (-7, 7):
            _bolt(self, _project(57, v + offset, 5), _EDGE, 1.7)

    def load_beam(self):
        self.box(45, 59, -84, 84, 42, 50, flex=True)
        self.box(54, 79, -23, 23, 40, 48, flex=True)
        for v in (-76, 76):
            self.box(42, 60, v - 6, v + 6, 42, 52,
                     ((122, 103, 60), (87, 68, 45), (58, 48, 39), _BRASS), flex=True)
            _bolt(self, self.at(50, v, 52), _BRASS, 2.8)
        for v in range(-60, 61, 12):
            self.line(self.at(47, v, 50), self.at(50, v + 2, 50), _EDGE, 0.7)

    def load_indicators(self):
        direction = 1 if self.twist >= 0 else -1
        for sign in (-1, 1):
            v = sign * 76
            joint_x, y = self.at(50, v, 52)
            _, base_y = _project(50, v, 52)
            x = joint_x + (-14 if sign == -1 else 19)
            self.line((x - 4, base_y), (x + 4, base_y), _GUIDE, 0.9)
            self.line((x - 5, y), (x + 4, y), _CYAN, 0.75)
            self.dash((x, base_y), (x, y), _CYAN)
            if self.twist:
                x = joint_x - 27
                tip_y = y - sign * direction * 30
                self.line((x, y), (x, tip_y), _BRASS, 1.65)
                self.shape(
                    [(x, tip_y), (x - 3.6, tip_y + sign * direction * 7),
                     (x + 3.6, tip_y + sign * direction * 7)], _BRASS, _BRASS, 0.6,
                )

    def cockpit(self):
        opening = _STATIONS[2:-2]
        outline = [self.at(u, -inner, 40) for u, _, inner, _ in opening]
        outline += [self.at(u, inner, 40) for u, _, inner, _ in reversed(opening)]
        self.shape(outline, (13, 26, 30), (50, 83, 86), 0.9)
        wall, edge = _SHELLS[self.material][2:]
        for first, second in pairwise(opening):
            u, _, a, z = first
            v, _, b, top = second
            self.panel([(u, -a, z), (v, -b, top), (v, -b, 40), (u, -a, 40)],
                       wall, _mix(edge, _BG, 0.6), (u + v) / 2, inner=True)
        seat = [(193, -14, 43), (233, -19, 47), (250, -21, 59), (259, -17, 64),
                (259, 17, 64), (250, 21, 59), (233, 19, 47), (193, 14, 43)]
        self.shape([self.at(*point) for point in seat], (25, 44, 48), (90, 123, 119), 0.85)
        for u, width, z in ((205, 14, 45), (218, 16, 46), (232, 18, 48), (245, 19, 56)):
            self.line(self.at(u, -width, z), self.at(u, width, z), (48, 69, 69), 0.8)
        for v in (-11, 11):
            self.path([self.at(217, v, 46), self.at(238, v, 51), self.at(256, v, 63)],
                      (119, 100, 61), 1.45)
        for first, second in pairwise(opening):
            u, _, a, z = first
            v, _, b, top = second
            self.panel([(u, a, z), (v, b, top), (v, b, 40), (u, a, 40)],
                       _mix(wall, _BG, 0.4), _mix(edge, _BG, 0.6), (u + v) / 2, inner=True)

    def shell(self):
        deck, wall, interior, edge = _SHELLS[self.material]
        self.cockpit()
        for first, second in pairwise(_STATIONS):
            u, a, inside_a, z = first
            v, b, inside_b, top = second
            center = (u + v) * 0.5
            self.panel([(u, a, z), (v, b, top), (v, b - 8, 29), (u, a - 8, 29)],
                       wall, _mix(edge, _BG, 0.46), center)
            self.panel([(u, -a, z), (v, -b, top), (v, -inside_b, top), (u, -inside_a, z)],
                       _mix(deck, edge, 0.08), edge, center, top=True)
            self.panel([(u, a, z), (v, b, top), (v, inside_b, top), (u, inside_a, z)],
                       deck, edge, center, top=True)
            tint = self.tint(center)
            self.shape(
                [self.at(u, a - 1.3, z - 3), self.at(v, b - 1.3, top - 3),
                 self.at(v, b - 2.3, top - 8), self.at(u, a - 2.3, z - 8)],
                _mix(wall, tint, 0.47), _mix(wall, tint, 0.63), 0.65,
            )
        u, width, _, z = _STATIONS[0]
        self.panel([(u, -width, z), (u, width, z), (u, width - 8, 29), (u, 8 - width, 29)],
                   interior, edge, u, inner=True)
        self.shape(
            [self.at(69, -16, 46), self.at(69, 16, 46),
             self.at(69, 14, 34), self.at(69, -14, 34)],
            (17, 37, 42), edge, 0.75,
        )
        for v in (-23, 23):
            _bolt(self, self.at(69, v, 43), edge, 1.75)
        for sign in (-1, 1):
            # A continuous lip makes the opening readable across the panel breaks.
            rim = [self.at(u, sign * inner, z) for u, _, inner, z in _STATIONS[2:-2]]
            self.path(rim, _mix(_BG, edge, 0.7), 1.1)
            self.path([self.at(u, sign * (width - 1), z + 0.4)
                       for u, width, _, z in _STATIONS], edge, 0.87)
        for u, v, z in ((108, 39, 61), (209, 57, 68), (323, 48, 65)):
            anchor = self.at(u, v, z)
            self.circle(anchor, 3.0, _BG)
            self.circle(anchor, 1.8, self.tint(u))

    def inset(self):
        # End elevation and original datum, at the same exaggerated test angle.
        cx, cy, radius = 463, 210, 31
        self.shape([(410, 178), (509, 178), (516, 185), (516, 242), (410, 242)],
                   (11, 33, 38), _GUIDE, 0.8)
        for x in range(416, 515, 8):
            self.line((x, 181), (x, 240), _GRID, 0.7)
        for y in range(183, 242, 8):
            self.line((412, y), (513, y), _GRID, 0.7)
        self.line((415, cy), (511, cy), _GUIDE, 0.7)
        self.line((cx, 182), (cx, 238), _GUIDE, 0.7)
        self.dash((cx - radius - 7, cy), (cx + radius + 7, cy), _CYAN)
        sx, sy = radius * cos(self.twist), -radius * sin(self.twist)
        for x, y in ((cx - sx, cy - sy), (cx + sx, cy + sy)):
            self.line((x, y), (x, cy), _GUIDE, 0.85)
            self.circle((x, y), 2.7, _BRASS)
        self.line((cx - sx, cy - sy), (cx + sx, cy + sy), _BRASS, 1.5)
        self.circle((cx, cy), 3.0, _BG, _CYAN)
        self.path([(411, 185), (411, 179), (422, 179)], _CYAN, 0.85)


@lru_cache(maxsize=1)
def _background():
    p = _Plate.__new__(_Plate)
    width, height = SIZE
    p.surface = pg.Surface((width * _SCALE, height * _SCALE))
    p.surface.fill(_BG)
    for x in range(12, width, 12):
        p.line((x, 0), (x, height), _GRID if x % 48 else _MAJOR, 0.65)
    for y in range(12, height, 12):
        p.line((0, y), (width, y), _GRID if y % 48 else _MAJOR, 0.65)
    p.path([(6, 6), (533, 6), (533, 251), (6, 251)], _MAJOR, 0.85, closed=True)
    for x, dx in ((6, 1), (533, -1)):
        for y, dy in ((6, 1), (251, -1)):
            p.path([(x, y + dy * 8), (x, y), (x + dx * 12, y)], _GUIDE)
    a, b = (175, 65), (475, 25)
    p.dash(a, b, _GUIDE)
    direction = atan2(b[1] - a[1], b[0] - a[0])
    p.arrow(a, direction + pi, _GUIDE, 4)
    p.arrow(b, direction, _GUIDE, 4)
    for x, y in (a, b):
        p.path([(x, y - 6), (x, y + 7)], _GUIDE, 0.85)
    return p.surface


@lru_cache(maxsize=16)
def _render(material, twist, stress):
    rig = _Rig(material, twist, stress)
    rig.bench()
    rig.inset()
    rig.rear_fixture()
    rig.cylinder(-76)
    rig.shell()
    rig.cylinder(76)
    rig.load_beam()
    rig.tower(63)
    rig.load_indicators()
    return pg.transform.smoothscale(rig.surface, SIZE)


def draw_rig(dst: pg.Surface, rect: pg.Rect, material: int, twist: float,
             stress: tuple[float, float, float]) -> None:
    """Draw the torsion fixture and its exaggerated deflection in the panel."""
    if rect.width <= 0 or rect.height <= 0:
        return
    loads = tuple(round(max(0, min(1, value)), 3) for value in stress)
    panel = _render(material, round(twist, 3), loads)
    if rect.size != SIZE:
        panel = pg.transform.smoothscale(panel, rect.size)
    dst.blit(panel, rect)
