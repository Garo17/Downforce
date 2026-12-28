"""Exploded material specimens for the laboratory desk."""

from dataclasses import dataclass
from functools import lru_cache
from math import pi, sqrt

import pygame as pg

from .research_art import _SCALE, _Plate

SIZE = (360, 174)
_BG = (13, 37, 43)
_GRID = (18, 47, 51)
_MAJOR = (25, 59, 63)
_GUIDE = (57, 100, 105)
_BRASS = (244, 197, 110)
_LENGTH = 170
_DEPTH = 62

# Top, front and end faces followed by their shared cut-edge highlight.
_ALUMINIUM = ((69, 115, 131), (38, 75, 92), (29, 58, 69), (170, 218, 223))
_GLASS = ((99, 146, 130), (51, 106, 92), (38, 76, 72), (195, 224, 178))
_CARBON = ((34, 55, 63), (26, 45, 51), (20, 34, 42), (134, 185, 189))
_ALLOY_CORE = ((94, 108, 95), (64, 73, 65), (36, 62, 59), (204, 198, 145))
_FOAM = ((128, 132, 93), (98, 99, 67), (78, 86, 61), (219, 210, 156))
_ARAMID = ((107, 79, 47), (87, 62, 40), (59, 53, 39), (202, 160, 95))


class _SamplePlate(_Plate):
    def __init__(self):
        width, height = SIZE
        self.surface = pg.Surface((width * _SCALE, height * _SCALE))
        self.surface.fill(_BG)
        for x in range(12, width, 12):
            self.line((x, 0), (x, height - 1), _GRID if x % 48 else _MAJOR)
        for y in range(12, height, 12):
            self.line((0, y), (width - 1, y), _GRID if y % 48 else _MAJOR)

        self.path([(5, 5), (354, 5), (354, 168), (5, 168)], _MAJOR, closed=True)
        for x, dx in ((5, 1), (354, -1)):
            for y, dy in ((5, 1), (168, -1)):
                self.path([(x, y + 7 * dy), (x, y), (x + 11 * dx, y)], _GUIDE)

    def construction_lines(self, top):
        base = _sample_face(0)
        for u, v in ((0, 0), (_LENGTH, 0), (_LENGTH, _DEPTH), (0, _DEPTH)):
            self.dash(base.at(u, v, 8), top.at(u, v, -5), _GUIDE)

        start, end = (41, 155), (252, 155)
        self.line(start, end, _GUIDE)
        self.arrow(start, pi, _GUIDE, 4)
        self.arrow(end, 0, _GUIDE, 4)
        for x in (41, 94, 147, 200, 252):
            self.line((x, 152), (x, 158), _GUIDE)


@dataclass(frozen=True)
class _Face:
    origin: tuple[float, float]
    width: int
    depth: int
    u_axis: tuple[float, float] = (1, -0.29)
    v_axis: tuple[float, float] = (0.65, 0.55)

    def at(self, u, v, drop=0):
        return (
            self.origin[0] + u * self.u_axis[0] + v * self.v_axis[0],
            self.origin[1] + u * self.u_axis[1] + v * self.v_axis[1] + drop,
        )

    def quad(self, left, back, right, front):
        return [
            self.at(left, back),
            self.at(right, back),
            self.at(right, front),
            self.at(left, front),
        ]


def _sample_face(height, depth=_DEPTH):
    return _Face((41, 108 - height), _LENGTH, depth)


def _slab(p, face, thickness, colors):
    top, near, end, edge = colors
    a, b, c, d = face.quad(0, 0, face.width, face.depth)
    lower_c = face.at(face.width, face.depth, thickness)
    p.shape([b, face.at(face.width, 0, thickness), lower_c, c], end, edge, 0.65)
    p.shape([d, c, lower_c, face.at(0, face.depth, thickness)], near, edge, 0.65)
    p.shape([a, b, c, d], top, edge, 0.85)


def _brushed(p, face, start=0, stop=None):
    stop = face.depth if stop is None else stop
    for row, v in enumerate(range(start + 2, stop - 1, 3)):
        u = 3 + (row * 23) % 32
        color = (110, 151, 162) if row % 3 == 0 else (80, 129, 144)
        p.line(face.at(u, v), face.at(face.width - 4 - (row * 19) % 37, v), color, 0.65)


def _rivet(p, face, u, v, scale=1):
    x, y = face.at(u, v)
    p.oval(
        (x - 3.6 * scale, y - 1.95 * scale, 7.2 * scale, 3.9 * scale),
        (31, 64, 78),
        (105, 159, 172),
    )
    p.oval(
        (x - 2.35 * scale, y - 1.75 * scale, 4.7 * scale, 2.3 * scale),
        (140, 186, 193),
        (201, 227, 223),
    )


def _riveted_skin(p, face, coarse=False):
    seam = face.depth * 0.58
    seam_int = round(seam)
    _brushed(p, face, 0, seam_int)
    _brushed(p, face, seam_int, face.depth)
    p.shape(
        face.quad(0.8, seam - 5, face.width - 0.8, seam + 4),
        (63, 105, 122),
        (128, 186, 199),
        0.7,
    )
    p.line(face.at(1, seam + 4.8), face.at(face.width - 1, seam + 4.8), (36, 70, 82))
    pitch = 19 if coarse else 13
    for row, v in enumerate((seam - 2.5, seam + 1)):
        for u in range(8 + row * 5, round(face.width) - 5, pitch):
            _rivet(p, face, u, v, 1.45 if coarse else 1)


def _riveted(p, layup):
    base = _sample_face(0)
    top = _sample_face(40 + layup * 2)
    p.construction_lines(top)
    _slab(p, base, 2 + layup, _ALUMINIUM)
    _brushed(p, base)
    channels = ((50,), (45, 55), (42, 50, 58))[layup]
    for v in channels:
        # Open folded channels space the riveted sheet from the backing skin.
        web = _Face(base.at(4, v, -17), _LENGTH - 8, 4)
        _slab(p, web, 5 + layup * 2, _ALUMINIUM)
        for u in range(9, _LENGTH - 16, 16):
            p.line(web.at(u, 4, 2), web.at(u + 5, 4, 4 + layup), (57, 94, 104))
    _slab(p, top, 2 + layup, _ALUMINIUM)
    _riveted_skin(p, top)
    return top.at(158, top.depth * 0.58 + 2)


def _hexagons(p, face, radius, core_colors):
    top, front, end, edge = core_colors
    half_height = radius * sqrt(3) / 2
    vertices = (
        (-radius, 0),
        (-radius / 2, -half_height),
        (radius / 2, -half_height),
        (radius, 0),
        (radius / 2, half_height),
        (-radius / 2, half_height),
    )
    column = 0
    u = radius + 1
    while u + radius < face.width:
        v = half_height + 1 + half_height * (column % 2)
        while v + half_height < face.depth:
            lip = [face.at(u + du * 0.94, v + dv * 0.94) for du, dv in vertices]
            p.shape(lip, end, edge, 0.7)
            p.shape(
                [lip[0], lip[1], lip[2], lip[3], face.at(u, v, 1.2)],
                front,
                top,
                0.55,
            )
            v += 2 * half_height
        u += 1.5 * radius
        column += 1


def _core_edge(p, face, thickness, radius, colors):
    top, front, end, edge = colors
    pitch = radius * 1.5
    for index in range(int(face.width / pitch)):
        u = index * pitch + 1
        points = [
            face.at(u, face.depth, 0.9),
            face.at(u + pitch * 0.76, face.depth, 1.2),
            face.at(u + pitch * 0.64, face.depth, thickness - 1.1),
            face.at(u + pitch * 0.18, face.depth, thickness - 1.1),
        ]
        p.shape(points, end, top, 0.65)
        p.line(points[0], points[3], edge, 0.85)

    for v in range(4, round(face.depth), 9):
        p.line(face.at(face.width, v, 1), face.at(face.width, v - 2, thickness - 1), front)


def _foam(p, face, spacing):
    for row, v in enumerate(range(2, round(face.depth) - 1, spacing)):
        for n, u in enumerate(range(3 + row % 3, round(face.width) - 2, spacing)):
            radius = (0.45 + (row * 13 + n) % 4 * 0.26) * spacing / 4
            color = (89, 106, 76) if (row + n) % 4 else (160, 158, 108)
            p.circle(face.at(u, v), radius, color)


def _weave(p, face, pitch, palette, *, twill):
    warp, weft, sheen, shadow = palette
    for row, v in enumerate(range(2, round(face.depth) - 3, pitch)):
        for column, u in enumerate(range(2, round(face.width) - 3, pitch)):
            right = min(u + pitch - 0.6, face.width - 1.4)
            front = min(v + pitch - 0.5, face.depth - 1.4)
            along_u = ((row + column) % 4 < 2) if twill else ((row + column) % 2 == 0)
            p.shape(
                face.quad(u, v, right, front),
                warp if along_u else weft,
                shadow,
                0.6,
            )
            for fraction in (0.25, 0.53, 0.79):
                if along_u:
                    cross = v + fraction * (front - v)
                    start, end = face.at(u + 0.6, cross), face.at(right - 0.4, cross)
                else:
                    cross = u + fraction * (right - u)
                    start, end = face.at(cross, v + 0.6), face.at(cross, front - 0.4)
                p.line(start, end, sheen, 0.55)


_GLASS_WEAVE = ((128, 166, 140), (106, 151, 124), (171, 195, 152), (83, 130, 112))
_CARBON_WEAVE = ((58, 82, 90), (36, 57, 67), (94, 114, 117), (25, 43, 51))
_SKINS = (_ALUMINIUM, _GLASS, _CARBON)
_CORES = (_ALLOY_CORE, _FOAM, _ARAMID)


def _sandwich(p, material, layup):
    skin = _SKINS[material - 1]
    core_colors = _CORES[material - 1]
    thickness = 8 + layup * 3
    base = _sample_face(0)
    core = _sample_face(thickness + 8)
    cover = _sample_face(40 + layup * 3, 52 if material == 1 else 56)
    p.construction_lines(cover)

    _slab(p, base, 1.8 + layup * 0.7, skin)
    _slab(p, core, thickness, core_colors)
    if material == 2:
        _foam(p, core, 4)
        for row in range(2, thickness - 1, 3):
            for u in range(3 + row % 4, _LENGTH - 2, 4):
                p.circle(core.at(u, _DEPTH, row), 0.7, core_colors[2])
    else:
        radius = 6.8 if material == 1 else 5.3
        _hexagons(p, core, radius, core_colors)
        _core_edge(p, core, thickness, radius, core_colors)

    ply = 2.6 + layup
    _slab(p, cover, ply, skin)
    if material == 1:
        _brushed(p, cover)
        strip = cover.quad(1.1, cover.depth - 4, cover.width - 1.1, cover.depth - 1.0)
        p.shape(strip, (110, 123, 111), core_colors[3], 0.65)
    else:
        glass = material == 2
        weave = _GLASS_WEAVE if glass else _CARBON_WEAVE
        _weave(p, cover, 8 if glass else 5, weave, twill=not glass)
        for layer in range(layup + 1):
            p.line(
                cover.at(0, cover.depth, 1.2 + layer),
                cover.at(_LENGTH, cover.depth, 1.2 + layer),
                weave[2],
                0.55,
            )

    if material == 1:
        return core.at(162, 59)
    return cover.at(162, cover.depth - 5)


def _detail(p, material, anchor):
    p.path([anchor, (259, anchor[1]), (273, 82)], _GUIDE, 1.0)
    p.circle(anchor, 2.0, _BRASS)
    frame = [(271, 60), (338, 60), (345, 67), (345, 117), (277, 117), (271, 111)]
    p.shape(frame, (19, 51, 54), _GUIDE)
    p.path([(271, 68), (271, 60), (282, 60)], _BRASS, 0.8)
    p.path([(337, 117), (345, 117), (345, 109)], _BRASS, 0.8)

    face = _Face((249, 73), 106, 58, (1, -0.17), (0.25, 1))
    old_clip = p.surface.get_clip()
    p.surface.set_clip(p._point((277, 66, 62, 45)))
    points = face.quad(0, 0, face.width, face.depth)
    if material == 0:
        p.shape(points, _ALUMINIUM[0], _ALUMINIUM[3])
        _riveted_skin(p, face, coarse=True)
    elif material == 1:
        p.shape(points, _ALLOY_CORE[0], _ALLOY_CORE[3])
        _hexagons(p, face, 10, _ALLOY_CORE)
    else:
        face_color = _GLASS[0] if material == 2 else _CARBON[0]
        weave = _GLASS_WEAVE if material == 2 else _CARBON_WEAVE
        p.shape(points, face_color, _GUIDE)
        _weave(p, face, 10 if material == 2 else 8, weave, twill=material == 3)
    p.surface.set_clip(old_clip)

    p.path([(277, 111), (277, 66), (339, 66), (339, 111)], _GUIDE, 0.65)
    for x in range(277, 340, 8):
        p.line((x, 123), (x, 120 if x % 16 == 5 else 121), _GUIDE, 0.7)


@lru_cache(maxsize=12)
def _render(material, layup):
    p = _SamplePlate()
    anchor = _riveted(p, layup) if material == 0 else _sandwich(p, material, layup)
    _detail(p, material, anchor)
    return pg.transform.smoothscale(p.surface, SIZE)


def draw_sample(dst: pg.Surface, rect: pg.Rect, material: int, layup: int) -> None:
    """Fill the panel with an exploded specimen for the selected material and layup."""
    if rect.width <= 0 or rect.height <= 0:
        return
    panel = _render(material, layup)
    if rect.size != SIZE:
        panel = pg.transform.smoothscale(panel, rect.size)
    dst.blit(panel, rect)
