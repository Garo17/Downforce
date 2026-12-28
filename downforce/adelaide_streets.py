"""Low-rise streets between Wakefield and Rundle in the 1995 circuit frame.

The street lines and principal sites use the local east/south coordinates
of the city model (© OpenStreetMap contributors, ODbL). The smaller shop
lots, furnishings and cars are illustrative.
Buildings sit level on the surveyed ground. Footpaths follow the slope.
"""

import math
import random
from itertools import pairwise

from .adelaide_buildings import (
    _BRICK,
    _GLASS,
    _STONE,
    _TILE,
    _arch,
    _gable,
    _panel,
    brewery,
)
from .adelaide_markings import CROSS_STREETS
from .adelaide_trees import branch, crown
from .goldstone import INK, IVORY, _Site

_EAST = (0.9982, -0.06)
_SOUTH = (0.06, 0.9982)
_NORTH = (-0.06, -0.9982)
_SLATE = 0x526068
_CREAM = 0xEFDBB7
_TRIMS = (INK, 0x602E2A, 0x334D68, 0x655D47)
_STONEWORK = (0xB08A70, 0xB56242, 0xDFC69C, 0x9C6C51, 0xC29D7D, 0xA14632)
_SIGNAL_METAL = 0x666D69
_SIGNAL_CASE = 0x292A26
_SIGNAL_LENSES = (0x263B32, 0x473B2B, 0x482C29)
_STREET_BLADE = 0x1F5352
_INTERSECTIONS = (
    (652, 17.8, ""),  # Wakefield
    (801, 14.0, "FLINDERS ST"),  # East Terrace
    (955, 17.4, ""),  # Hutt
    (1099, 12.2, "PIRIE ST"),  # Bartels
    (1269, 13.1, "GRENFELL ST"),
    (1429, 17.2, ""),  # Rundle
)


def _return(site, x, y):
    """Side wall on the approach to a building."""
    return _Site(site.mesh, site.p(x, y, 0)[:2], (-site.vy, site.vx))


def _roof(site, w, d, z, rise, iron):
    def ring(a, b, h):
        return [site.p(i * a, j * b, h) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    ridge = ring(max(0.3, w * 0.5 - d * 0.34), 0.16, z + rise)
    site.mesh.rings(ring(w / 2 + 0.39, d / 2 + 0.39, z), ridge, iron)
    site.mesh.quad(*ridge, iron)


def _sash(site, x, y, z, arched=False):
    _panel(site, x, y + 0.04, z, 1.54, 2.06, _CREAM)
    _panel(site, x, y + 0.07, z + 0.12, 1.23, 1.81, _GLASS)
    _panel(site, x, y + 0.09, z + 1.04, 1.32, 0.09, _CREAM)
    if arched:
        _arch(site, x, y + 0.08, z + 1.93, 0.615, 0.16, _GLASS)


def _residence(site, rymill):
    """Dimora's projecting bay and the four dressed elevations of Rymill House."""
    w = 22 if rymill else 25
    stone = 0x925F43 if rymill else 0xC6A080
    box = site.box
    box(0, 0, 0, w, 16, 8.73, stone)
    for h in (0.8, 4.39, 8.43):
        box(0, 0, h, w + 0.38, 16.38, 0.25, _CREAM)
    _roof(site, w, 16, 8.73, 4.1, _SLATE)
    for x in (-7, 7):
        box(x, -1, 9.4, 1.66, 1.33, 4.1, _BRICK)
        box(x, -1, 13.35, 1.88, 1.55, 0.26, _CREAM)
        for i in (-0.46, 0.46):
            box(x + i, -1, 13.61, 0.38, 0.38, 0.62, _BRICK)
    end = _return(site, -w / 2, 0)
    for x in (-6, -3, 0, 3, 6):
        for z in (1.12, 5.03):
            _sash(end, x, 0, z, True)
    # Projecting, gabled end bays and the two levels of the verandah.
    for x in (-7.5, 7.5) if rymill else (8.5,):
        box(x, 9.25, 0, 6.78, 2.6, 8.74, stone)
        _gable(site, x, 10.66, 0, 8.74, 3.64, 3.11, stone, _SLATE)
        for dx in (-2, 0, 2):
            for h in (1.13, 5.07):
                _sash(site, x + dx, 10.55, h, True)
        for z in (0.8, 4.39, 8.43):
            box(x, 10.6, z, 7.02, 0.24, 0.25, _CREAM)
    left, bays = (-4, 3) if rymill else (-12, 6)
    step = (4 - left) / bays
    for i in range(bays + 1):
        x = left + step * i
        box(x, 10.31, 0, 0.19, 0.19, 8.22, _CREAM)
        if i < bays:
            for z in (1.12, 5.05):
                _sash(site, x + step / 2, 8, z)
            _panel(site, x + step / 2, 10.35, 5.21, step, 0.12, INK)
            for k in range(1, 8):
                _panel(site, x + k * step / 8, 10.32, 4.57, 0.073, 0.65, INK)
    for z in (4.26, 8.01):
        box(0.5 * (left + 4), 9.35, z, 4.1 - left, 3.02, 0.33, _CREAM)


def _power_house(site, bays, height):
    """The former power and converter stations on the south side of Grenfell."""
    w, box = bays * 4, site.box
    box(0, 0, 0, w, 22, height, 0x9A4B36)
    box(0, 0, 0, w + 0.32, 22.32, 3.25, 0xC5B8A4)
    box(0, 0, height, w + 0.55, 22.55, 0.35, 0xC99D75)
    box(1, -2, height + 0.35, w - 5, 15, 0.76, _SLATE)
    for i in range(bays + 1):
        x = i * 4 - w / 2
        box(x, 11.12, 3.25, 0.53, 0.52, height - 2.36, _BRICK)
        box(x, 11.12, height + 0.86, 0.66, 0.7, 0.22, _STONE)
        if i == bays:
            continue
        x += 2
        _panel(site, x, 11.21, 0.25, 2.45, 2.72, _SLATE)
        _panel(site, x, 11.04, 3.91, 2.34, height - 5.99, _GLASS)
        _arch(site, x, 11.04, height - 2.08, 1.17, 0.27, _GLASS)
        _panel(site, x, 11.09, 3.84, 0.13, height - 4.8, _STONE)
        _panel(site, x, 11.09, height - 2.15, 2.5, 0.14, _STONE)
    for h in (3.28, 3.6, height - 0.42):
        _panel(site, 0, 11.39, h, w + 0.56, 0.16, _STONE)
    end = _return(site, -w / 2, 0)
    for x in (-8, -4, 0, 4, 8):
        _sash(end, x, 0, 4.91, True)


def _frontage(site, width, style, label=""):
    """Mix single-storey cottages, narrow shops and parapeted terraces."""
    stone = _STONEWORK[style % len(_STONEWORK)]
    trim = _TRIMS[style % len(_TRIMS)]
    cottage = style % 4 == 0
    h = 3.78 if cottage else 7.68 + (style % 3) * 0.47
    box, p, q = site.box, site.p, site.mesh.quad
    box(0, 0, 0, width, 13, h, stone)
    if cottage or style % 4 == 1:
        _roof(site, width, 13, h, 2.52, _SLATE if style % 3 else _TILE)
        box(-width * 0.26, -0.25, h + 1, 0.89, 1.13, 2.31, _BRICK)
    else:
        box(0, 0, h, width + 0.24, 13.4, 0.24, _CREAM)
        box(0, 6.41, h + 0.24, width * 0.43, 0.55, 0.7, stone)
        box(0, 6.41, h + 0.94, width * 0.45, 0.74, 0.18, _CREAM)
        _panel(site, 0, 6.55, h - 0.35, width, 0.12, _CREAM)
    end = _return(site, -width / 2, 0)
    for dx in (-3, 0, 3):
        _sash(end, dx, 0, 0.83 if cottage else 4.67)
    bays = round(width / 3.64)
    step = width / bays
    for i in range(bays + 1):
        x = i * step - width / 2
        box(x, 8.86, 0, 0.13, 0.13, 3.04, trim)
        if i == bays:
            continue
        x += step / 2
        if cottage:
            _sash(site, x, 6.5, 0.7)
        else:
            _sash(site, x, 6.5, 4.65, style % 4 == 1)
            _panel(site, x, 6.55, 0.21, step - 0.36, 2.71, _GLASS)
            _panel(site, x, 6.59, 2.3, step - 0.38, 0.08, _CREAM)
            _panel(site, x - 0.61, 6.59, 0.21, 0.085, 2.71, _CREAM)
        # Individual canvas stripes on a sloping awning.
        for j in range(4):
            a = x + (j - 2) * step / 4
            b = a + step / 4
            ink = _CREAM if style % 4 == 2 and j % 2 else trim
            q(p(a, 6.51, 3.61), p(b, 6.51, 3.61), p(b, 9, 3.07), p(a, 9, 3.07), ink)
    _panel(site, 0, 9, 2.68, width, 0.4, trim)
    if label:
        _panel(site, 0, 6.56, 3.62, width, 0.91, trim)
        site.lettering(
            label, (0, 6.61, 4.08), min(0.17, (width - 1) / (6 * len(label))), (0, -0.099), IVORY
        )


def brabham_frontages(grounds, road, normal):
    """Use the same sites for the classic map and the 3D street."""

    def site(i, setback):
        return _Site(grounds.mesh, road[i] - setback * normal[i], normal[i])

    # Allow the full projection of the silos over the outside of Brewery Bend.
    grounds.place(site(1860, 37), 28, 12, 16, brewery, random.Random(1860))
    for i, style, name in (
        (2042, 2, "PRINT WORKS"),
        (2207, 7, "MALT STORE"),
        (2372, 4, "BAKERY"),
        (2405, 3, "CYCLES"),
    ):
        grounds.place(site(i, 30), 21, 16, 10, _brabham_shop, style, name)


def _brabham_shop(site, style, name):
    """The exposed end walls between the Brabham stands face approaching cars."""
    _frontage(site, 20, style, name)
    if style % 4 == 0:
        return  # Single storey, with sash windows in the end wall.
    end = _return(site, -10, 0)
    trim = _TRIMS[style % len(_TRIMS)]
    z = 2.35
    _panel(end, 0, 0.15, z - 1.03, 10.68, 2.06, _CREAM)
    _panel(end, 0, 0.19, z - 0.89, 10.4, 1.78, trim)
    end.lettering(name, (0, 0.23, z), min(0.235, 9.8 / (6 * len(name))), (0, -0.18), IVORY)


def _botanic(site):
    """Three-storey corner hotel with its tiered iron balconies."""
    plan = ((-17, -12), (17, -12), (17, 8), (13, 12), (-17, 12))
    bottom = [site.p(x, y, 0) for x, y in plan]
    top = [site.p(x, y, 13.3) for x, y in plan]
    site.mesh.rings(bottom, top, 0xCDAC84)
    site.mesh.quad(top[0], top[1], top[2], top[4], _SLATE)
    site.mesh.quad(top[2], top[3], top[4], top[4], _SLATE)
    for a, b in pairwise(plan[1:]):
        width = math.dist(a, b)
        dx, dy = (b[0] - a[0]) / width, (b[1] - a[1]) / width
        face = _Site(
            site.mesh,
            site.p((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0)[:2],
            (site.vy * dy - site.vx * dx, -site.vx * dy - site.vy * dx),
        )
        bays = round(width / 3.6)
        for level in (0, 4, 8):
            face.box(0, 1, 4 + level, width, 2.2, 0.23, _CREAM)
            _panel(face, 0, 2.15, 4.3 + level, width, 0.66, INK)
            for i in range(bays):
                x = width * ((i + 0.5) / bays - 0.5)
                _sash(face, x, 0, level + 0.76, True)
                face.box(x - width / (2 * bays), 1.93, level, 0.15, 0.15, 4, INK)


def _car(site, colour, wagon):
    """Boxy saloons and estates in the closed side streets."""
    box, p = site.box, site.p
    box(0, 0, 0.19, 4.53, 1.77, 0.64, colour, 0.26)
    end = 2.03 if wagon else 0.88
    outline = [(-1.7, 0.82), (-0.94, 1.39), (end, 1.39), (2.13 if wagon else 1.63, 0.82)]
    for side in (-1, 1):
        site.mesh.quad(*(p(x, side * 0.78, z) for x, z in outline), _GLASS, 0.16)
        box(0.18, side * 0.79, 0.82, 0.105, 0.055, 0.57, colour)
        box(side * 2.27, 0, 0.29, 0.13, 1.82, 0.17, 0x282A29)
        for offset in (-0.68, 0.68):
            box(side * 2.27, offset, 0.54, 0.055, 0.36, 0.17, 0xC73424 if side > 0 else IVORY)
        for x in (-1.45, 1.42):
            for radius, depth, paint in ((0.31, 0.9, 0x26272A), (0.175, 0.915, 0xA2A6A4)):
                rim = [
                    p(
                        x + radius * math.sin(i * math.pi / 4),
                        side * depth,
                        0.31 + radius * math.cos(i * math.pi / 4),
                    )
                    for i in range(8)
                ]
                for j in range(1, 7, 2):
                    site.mesh.quad(rim[0], rim[j], rim[j + 1], rim[j + 2], paint)
    for i, ((x, z), (u, h)) in enumerate(pairwise(outline)):
        site.mesh.quad(
            p(x, -0.78, z),
            p(u, -0.78, h),
            p(u, 0.78, h),
            p(x, 0.78, z),
            colour if i == 1 else _GLASS,
            0.16,
        )


def _stobie_line(site, count):
    """Short runs of Adelaide's steel and concrete poles behind the barriers."""
    box, p = site.box, site.p
    for i in range(count):
        x = i * 29
        box(x, 0, 0, 0.22, 0.32, 8.7, 0xB9AC94)
        for side in (-1, 1):
            box(x, 0.186 * side, 0, 0.26, 0.06, 8.7, _SLATE)
        box(x, 0, 8.25, 0.15, 2.66, 0.15, 0x655341)
        for offset in (-1.15, -0.57, 0.57, 1.15):
            box(x, offset, 8.4, 0.13, 0.13, 0.19, 0x384539)
            if i:
                for j in range(6):
                    u, v = x - 29 * j / 6, x - 29 * (j + 1) / 6
                    a = 8.57 - 0.055 * j * (6 - j)
                    b = 8.57 - 0.055 * (j + 1) * (5 - j)
                    site.mesh.quad(
                        p(u, offset, a),
                        p(v, offset, b),
                        p(v, offset, b - 0.024),
                        p(u, offset, a - 0.024),
                        0x383F42,
                    )


def _signal_head(site, base):
    """A metal backplate and three unlit, individually hooded lenses."""
    box, p, quad = site.box, site.p, site.mesh.quad
    box(0, 0, base, 0.72, 0.11, 1.61, 0xD4CBB1)
    box(0, 0.12, base + 0.05, 0.61, 0.16, 1.51, _SIGNAL_CASE)
    angles = [i * math.tau / 12 for i in range(12)]
    for j, lens in enumerate(_SIGNAL_LENSES):
        z = base + 0.34 + 0.465 * j
        rim = [p(0.166 * math.sin(a), 0.204, z + 0.166 * math.cos(a)) for a in angles]
        for i in range(1, 11, 2):
            quad(rim[0], rim[i], rim[i + 1], rim[i + 2], lens)

        # The sides of the open hood taper back towards the housing.
        hood = []
        for i in range(9):
            a = (i - 4) * 0.46
            x, h = 0.195 * math.sin(a), math.cos(a)
            height = z + 0.195 * h
            hood.append((p(x, 0.20, height), p(x, 0.28 + 0.20 * max(0, h), height)))
        for (back, lip), (next_back, next_lip) in pairwise(hood):
            quad(back, next_back, next_lip, lip, _SIGNAL_CASE)


def _street_blade(site, approach, name):
    """Double-sided enamel name blade clamped to the top of the mast."""
    width = 0.052 * (6 * len(name) - 1) + 0.24
    x, y = approach
    front = _Site(site.mesh, (site.ox, site.oy), approach)
    back = _Site(site.mesh, (site.ox, site.oy), (-x, -y))
    front.box(0, 0, 6.68, width, 0.065, 0.48, 0xB5AF98)
    for face in (front, back):
        _panel(face, 0, 0.035, 6.708, width - 0.055, 0.424, _STREET_BLADE)
        face.lettering(name, (0, 0.038, 6.92), 0.052, (0, -0.043), IVORY)


def _intersection(site, approach, name):
    """Keep the outreach behind the catch fencing on the city-side footpath."""
    box = site.box
    box(0, 0, 0, 0.25, 0.25, 6.75, _SIGNAL_METAL, 0.16)
    box(0, 0, 0, 0.35, 0.35, 0.39, _SLATE)
    box(0, 1.07, 6.45, 0.14, 2.29, 0.12, _SIGNAL_METAL, 0.16)
    box(0, 2.14, 6.15, 0.14, 0.14, 0.42, _SIGNAL_METAL, 0.16)
    head = _Site(site.mesh, site.p(0, 2.14, 0)[:2], approach)
    _signal_head(head, 5.03)
    if name:
        _street_blade(site, approach, name)
        west = (-_EAST[0], -_EAST[1])
        corner = (site.ox + 0.19 * west[0], site.oy + 0.19 * west[1])
        _signal_head(_Site(site.mesh, corner, west), 4.42)
    box(1.30, -0.7, 0, 0.82, 0.52, 1.31, 0x839489)
    for x in (-1.43, 1.43):
        box(x, 0.53, 0, 0.15, 0.15, 1.16, IVORY)
        box(x, 0.53, 0.86, 0.16, 0.16, 0.2, 0xB53426)


def _trestle(site, notice):
    """A pair of folding steel legs and the striped timber road block."""
    p, q = site.p, site.mesh.quad
    for x in (-1.12, 1.12):
        for y in (-0.54, 0.54):
            section = ((-0.05, -0.04), (0.05, -0.04), (0.05, 0.04), (-0.05, 0.04))
            foot = [p(x + u, y + v, 0) for u, v in section]
            hinge = [p(x + u, v, 0.96) for u, v in section]
            site.mesh.rings(foot, hinge, _SLATE)
            site.box(x, y, 0, 0.34, 0.17, 0.12, INK)
    site.box(0, 0, 0.94, 3.02, 0.095, 0.34, IVORY)
    if notice:
        site.box(0, 0, 1.28, 2.64, 0.144, 0.61, 0x352D23)
    for side in (-1, 1):
        face = _Site(site.mesh, (site.ox, site.oy), (side * site.vx, side * site.vy))
        at = face.p
        for j in range(5):
            x = 0.58 * j - 1.42
            q(
                at(x + 0.25, 0.052, 1.28),
                at(x + 0.54, 0.052, 1.28),
                at(x + 0.29, 0.052, 0.94),
                at(x, 0.052, 0.94),
                0xC74223,
            )
        if notice:
            _panel(face, 0, 0.079, 1.32, 2.56, 0.53, 0xF0A331)
            face.lettering("ROAD CLOSED", (0, 0.087, 1.58), 0.036, (0, -0.045), 0x211E1C)


def _cross_street(mesh, y, begin, end, half_width):
    """Lay out kerbs, lane paint and footpaths along the closed approaches."""
    p = _Site(mesh, (0, y), _SOUTH).p
    w = half_width
    for a in range(begin, end, 4):
        b = min(a + 4, end)
        mesh.quad(p(a, -w, 0.06), p(b, -w, 0.06), p(b, w, 0.06), p(a, w, 0.06), 0x696866)
        if (a - begin) % 12 == 0:
            mesh.quad(
                p(a, -0.09, 0.076),
                p(b, -0.09, 0.076),
                p(b, 0.09, 0.076),
                p(a, 0.09, 0.076),
                0xD8D5C5,
            )
        for side in (-1, 1):
            u, v = side * w, side * (w + 3.6)
            mesh.quad(p(a, u, 0.18), p(b, u, 0.18), p(b, v, 0.18), p(a, v, 0.18), 0xB6A18D)
            mesh.quad(p(a, u, 0.04), p(b, u, 0.04), p(b, u, 0.18), p(a, u, 0.18), 0xCEC8B6)

    # Leave a gap for officials. Bring the notice just above the concrete
    # on the major streets without blocking the view down the shop fronts.
    offset = 1.08 if y == 689 else 0  # Clear the Wakefield advertising supports.
    for i in (-1, 0, 1) if w >= 5 else (0,):
        x, v = p(end - 3.1 - 0.45 * abs(i), 3.19 * i + offset, 0)[:2]
        first = len(mesh.faces)
        _trestle(_Site(mesh, (x, v), _EAST), i == 0 and w >= 5)
        mesh.foundation(first, x, v)


def streetscape(grounds, road, normal):
    """Build in geographic order, independently of the grandstand crowd seed."""
    mesh = grounds.mesh
    rng = random.Random(1995)

    def build(x, y, front, reserve, draw, *args):
        site = _Site(mesh, (x, y), front)
        first = len(mesh.faces)
        draw(site, *args)
        mesh.foundation(first, x, y)
        grounds.reserved.append((x, y, reserve))

    # Several groups are beyond the terrain apron. These continue the streets
    # into the low-rise city without closing the views towards King William St.
    for y, first, last, radius in CROSS_STREETS:
        _cross_street(mesh, y, first, last, radius)

    # The front lawns and boundary walls of the larger residential lots
    # separate the buildings from the race barriers.
    build(256, 598, _EAST, 16, _residence, False)
    build(178, 466, _SOUTH, 14, _residence, True)
    for i, length in ((724, 34), (905, 40)):
        wall = _Site(mesh, road[i] - normal[i] * 16.8, normal[i])
        for sign in (-1, 1):
            w = length / 2 - 2.5
            wall.box(sign * (length / 2 - w / 2), 0, 0, w, 0.44, 1.47, 0x955C46)
            for dx in (2.5, length / 2):
                wall.box(sign * dx, 0, 0, 0.85, 0.85, 1.97, _BRICK)
                wall.box(sign * dx, 0, 1.97, 0.97, 0.97, 0.2, _STONE)

    # The converter stations run along the old continuation of East Terrace,
    # west of the road at Banana Bend. Keep the Grenfell frontage set back.
    for x, y, bays, height in ((24, 334, 11, 11.7), (21, 292, 8, 13.5), (18, 255, 9, 10.5)):
        build(x, y, _EAST, 17, _power_house, bays, height)
    build(1, -65, _EAST, 19, _botanic)

    # Cottages along Nil, East Terrace and Flinders. Opposite these, shops
    # on the west side of Hutt face the approach to the left/right turns.
    for x, y, front, width, style, name in (
        (251, 654, _SOUTH, 29, 3, ""),
        (218, 656, _SOUTH, 28, 4, ""),
        (272, 548, _EAST, 19, 4, ""),
        (265, 570, _EAST, 15, 8, ""),
        (235, 544, _NORTH, 23, 8, ""),
        (208, 545, _NORTH, 21, 5, ""),
        (175, 550, _NORTH, 23, 4, ""),
        (101, 496, _EAST, 22, 8, ""),
        (99, 472, _EAST, 21, 6, "CHEMIST"),
        (96, 425, _EAST, 20, 1, ""),
        (95, 401, _EAST, 24, 3, "DELI"),
        (87, 348, _EAST, 18, 5, ""),
        (85, 325, _EAST, 25, 1, ""),
        (83, 298, _EAST, 21, 3, ""),
        (16, 185, _EAST, 24, 6, ""),
        (8, 43, _EAST, 19, 1, ""),
        (6, 20, _EAST, 22, 2, "BOOKS"),
        (4, -6, _EAST, 24, 3, ""),
        (2, -31, _EAST, 24, 5, ""),
    ):
        build(x, y, front, width / 2, _frontage, width, style, name)
    # Back streets, seen across the barriers at Wakefield, Flinders, Pirie,
    # Grenfell and Rundle. Start each row at the street corner.
    for y, end, styles in (
        (689, 274, (5, 4, 1, 2, 8, 4)),
        (689, 114, (8, 2, 3, 4, 1, 5, 2, 4)),
        (530, 111, (4, 4, 8, 5, 1, 2, 4, 3)),
        (375, 74, (1, 5, 3, 2, 4, 6, 1)),
        (225, -1, (1, 3, 5, 4, 2)),
        (66, 0, (2, 1, 3, 6)),
    ):
        edge = end
        for j, style in enumerate(styles):
            w = rng.randint(17, 25)
            x = edge - w / 2
            side = 1 if y in (689, 530) or (y == 375 and x > 0) or j % 2 else -1
            if y == 225 and x > -31:
                side = -1
            label = "CAFE" if j == 1 and y == 66 else ""
            build(
                x,
                y - x * 0.06 + 20 * side,
                _NORTH if side > 0 else _SOUTH,
                w / 2,
                _frontage,
                w,
                style,
                label,
            )
            edge -= w + rng.uniform(0.65, 2.1)
    # Signature steel/concrete poles and period service traffic on the other
    # side of the catch fence. The direction of the cars follows left traffic.
    _stobie_line(_Site(mesh, (156, 639), _SOUTH), 5)
    _stobie_line(_Site(mesh, (-5, 445), _SOUTH), 5)
    _stobie_line(_Site(mesh, (-86, 238), _SOUTH), 4)
    for x, street, offset, wagon in (
        (256, 689, -5, False),
        (237, 689, -5, True),
        (190, 689, 5, False),
        (86, 530, -3.6, True),
        (77, 530, -3.6, False),
        (41, 530, 3.6, False),
        (71, 375, 4.6, True),
        (62, 375, 4.6, False),
        (49, 225, -4.6, True),
        (23, 225, -4.6, False),
        (-14, 66, 3.6, False),
        (-22, 66, 3.6, True),
    ):
        paint = rng.choice((0xE6E2D6, 0xC4BDAA, 0x973329, 0x2C5066, 0x2E5348))
        build(
            x, street - 0.06 * x + offset, _SOUTH if offset > 0 else _NORTH, 2.6, _car, paint, wagon
        )
    for i, setback, name in _INTERSECTIONS:
        position = road[i] - setback * normal[i]
        front = road[i - 31] - position
        front /= math.hypot(*front)
        build(*position, normal[i], 2.1, _intersection, front, name)
    # Private gardens and scattered street trees. Blossom is in season for
    # the November race, with the larger public parklands across the road.
    for x, y in (
        (251, 712),
        (197, 658),
        (219, 599),
        (276, 585),
        (159, 482),
        (202, 450),
        (77, 490),
        (53, 479),
        (47, 408),
        (61, 352),
        (57, 322),
        (65, 280),
        (-14, 132),
        (-31, 185),
        (-53, 321),
        (-45, 426),
        (-55, 557),
        (-46, 655),
    ):
        first = len(mesh.faces)
        fork = (x + 0.21, y + 0.12, 3.5)
        branch(mesh, (x, y, 0), fork, 0.36, 0.24, 0x736451, 5)
        colours = (
            (0x524261, 0x846C9B, 0xA791BA) if x in (219, 53, 61) else (0x364936, 0x4D6839, 0x7B9147)
        )
        for dx, dy in ((-1.3, -1.4), (1.4, -0.8), (0, 1.54)):
            branch(mesh, fork, (x + dx, y + dy, 6.2), 0.16, 0.06, 0x736451)
            crown(
                mesh,
                rng,
                x + dx,
                y + dy,
                rng.uniform(2.6, 3.7),
                rng.uniform(3.3, 4.5),
                rng.uniform(4.6, 7.8),
                colours,
            )
        mesh.foundation(first, x, y)
        grounds.reserved.append((x, y, 4))
