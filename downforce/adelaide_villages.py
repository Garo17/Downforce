"""Temporary showgrounds and spectator concourses for the Adelaide GP."""

import itertools
import math
import random

import pygame as pg

from .adelaide_ads import WELCOME, panel
from .goldstone import PENNANT_DROP, PENNANT_WIDTH, STEEL, _parasol, _Site

_WHITE = 0xFFF8E7
_COLOURS = (0xC53329, 0x184E96, 0xE99A1D, 0x137862)
_CARS = (0xE9E5D5, 0xCECBC0, 0x852C25, 0x2B414F, 0x255045, 0xB78A5F, 0x577486, 0xFAF6E8)
_AISLES = (8, 88, 178, 269, 357)
_GATE = (178, -9)


def kent_grid(mesh):
    # Origin at the blocked cross street at 2,132 m on Brabham Straight.
    return _Site(mesh, (658.4, 250.9), (-0.65533, 0.75534))


def _concourses(mesh):
    """Local X follows the straight. Negative Y is behind the seating."""
    # Rundle Road at 1,650 m and the diagonal street grid at 2,132 m.
    jones = _Site(mesh, (252.71, 46.41), (0.06978, 0.99756))
    yield jones, -35, (-119, -27, 75)
    yield kent_grid(mesh), -40, (-140, 15, 131, 352, 434)


def paint_concourses(plan):
    """Worn paths around the ends of the stands, out to the adjoining streets."""

    def walk(site, *points, width=4):
        path = [site.p(x, y, 0)[:2] for x, y in points]
        plan.line(path, width + 2, (155, 143, 100))
        plan.line(path, width, (201, 181, 142))

    jones, brabham = _concourses(None)
    for site, rear, stalls in (jones, brabham):
        for x in stalls:
            walk(site, (x - 6, rear - 3), (x + 6, rear - 3), width=11)

    # Leave the creek open. The two paths continue north into the park.
    site, rear, _ = jones
    walk(site, (-182, rear), (-83, rear))
    walk(site, (-50, rear), (145, rear))
    for x in (-182, -139, -83, -50, 4, 56, 105, 145):
        walk(site, (x, rear), (x, -16), width=3)
    walk(site, (-139, rear), (-134, -49))
    walk(site, (105, rear), (125, -54))

    # Run closer to the open seats, stepping out behind the four shop lots.
    site, rear, _ = brabham
    walk(
        site,
        (-227, -35),
        (-122, -35),
        (-104, rear),
        (-67, rear),
        (-52, -35),
        (45, -35),
        (61, rear),
        (88, rear),
        (101, -35),
        (211, -35),
        (223, rear),
        (309, rear),
        (321, -36),
        (562, -36),
    )
    for x in (-227, -171, -104, -59, 0, 54, 105, 158, 213, 317, 562):
        walk(site, (x, rear if x in (-104, -59) else -36), (x, -16), width=3)
    for x in (-171, 0, 105, 213, 317, 475):
        walk(site, (x, -36), (x, -62))


def _pennant(site, x, trim):
    """A hanging race-colour banner, striped at the free edge."""
    site.box(x, 0, 0, 0.13, 0.13, 11.5, STEEL)
    site.box(x + 0.97, 0, 11.28, 2.2, 0.13, 0.12, STEEL)

    def hem(v, drop):
        return site.p(x + 0.09 + PENNANT_WIDTH * v, 0.065, 11.28 - drop)

    panels = ((0, 3.4, 12, trim), (3.4, 3.9, 2, _WHITE), (3.9, PENNANT_DROP, 2, 0xEEAB24))
    for start, end, strips, ink in panels:
        for i in range(strips):
            a = start + (end - start) * i / strips
            b = start + (end - start) * (i + 1) / strips
            site.mesh.flexible(
                hem(0, a),
                hem(0, b),
                hem(1, b),
                hem(1, a),
                ink,
                a / PENNANT_DROP,
                b / PENNANT_DROP,
                cloth=(-site.vy, site.vx, 0, 1),
                hanging=True,
            )


def build_concourses(grounds):
    """Refreshment booths facing the walkways behind Jones and Brabham."""
    from .adelaide_pits import _fan, _panel

    mesh, rng = grounds.mesh, random.Random(1987)
    # The two closed cross streets continue across the park planting strip.
    kent = kent_grid(mesh)
    for x in (0, 213):
        grounds.reserved.append((*kent.p(x, -50, 0)[:2], 5))
    for road, rear, stalls in _concourses(mesh):
        for j, x in enumerate(stalls):
            centre = road.p(x, rear - 6, 0)[:2]
            site = _Site(mesh, centre, (road.vx, road.vy))
            grounds.reserved.append((*centre, 6))
            trim = _COLOURS[j % len(_COLOURS)]
            first = len(mesh.faces)
            site.box(0, 0, 0, 8, 4, 2.94, _WHITE)
            _panel(site, 0, 2.04, 1.04, 7.25, 1.42, 0x303A39)
            site.box(0, 2.2, 0.93, 7.6, 0.61, 0.14, trim)
            p = site.p
            for side in (-4.43, 4.43):
                mesh.quad(
                    p(side, -2.43, 2.94),
                    p(side, 0, 4.3),
                    p(side, 0, 4.3),
                    p(side, 3.14, 2.94),
                    trim,
                )
            for i in range(12):
                a = i * 0.74 - 4.44
                ink = trim if i % 2 else _WHITE
                for y in (-2.43, 3.14):
                    mesh.quad(
                        p(a, 0, 4.3), p(a + 0.74, 0, 4.3), p(a + 0.74, y, 2.94), p(a, y, 2.94), ink
                    )
                _panel(site, a + 0.37, 3.14, 2.72, 0.74, 0.23, ink)
            for side in (-1, 1):
                _pennant(site, 5.5 * side - 1, trim)
            mesh.foundation(first, *centre)
            for dx in (-2.7, -1.1, 1.6, 2.9):
                for dy in (3, 4, 5):
                    _fan(site, rng, dx + rng.uniform(-0.25, 0.25), dy, 0, standing=True)


def _lawns(mesh):
    # Local X follows each straight to the southeast. The smaller fair starts
    # 65 m inside the centre line at the brewery end of Brabham Straight.
    return (
        _Site(mesh, (669, 761), (-0.79741, 0.60344)),
        _Site(mesh, (467, 171), (-0.65533, 0.75534)),
    )


def _cars():
    rng = random.Random(1978)
    for a, b in itertools.pairwise(_AISLES):
        for row in (89, 101, 107, 119):
            for spot in range(a + 7, b - 5, 3):
                if rng.random() < 0.15:
                    continue
                x, y = spot + rng.uniform(-0.24, 0.24), row + rng.uniform(-0.33, 0.33)
                yield x, y, rng.uniform(1.94, 2.32), rng.choice(_CARS)


def _stalls(pits, park):
    """Location, frontage, canvas depth and trim for each run of stalls."""
    rng = random.Random(1985)
    for site, y, depth, runs in (
        (pits, 11, 8, ((18, 5), (112, 5), (202, 4), (284, 7))),
        (pits, 37, 7, ((49, 4), (99, 3), (145, 3), (240, 3), (308, 3))),
        (pits, 61, 15, ((24, 3), (109, 2), (291, 3))),
        (park, 8, 9, ((12, 5), (76, 3), (122, 5))),
        (park, 29, 8, ((35, 4), (106, 4))),
    ):
        for start, count in runs:
            trim = rng.choice(_COLOURS)
            for i in range(count):
                yield site, start + i * (depth + 0.5), y, depth, trim


def _rect(site, x, y, w, d, z):
    return tuple(site.p(x + a, y + b, z) for a, b in ((-w, -d), (w, -d), (w, d), (-w, d)))


def paint_villages(image, ppm, classic):
    """Trampled aisles and tyre ruts on turf. Classic gets the roofs in plan."""
    pits, park = _lawns(None)

    def patch(site, x, y, w, d, colour):
        corners = _rect(site, x, y, w / 2, d / 2, 0)
        pixels = [(u * ppm, v * ppm) for u, v, _ in corners]
        pg.draw.polygon(image, pg.Color((colour << 8) | 255), pixels)

    for site, length, y in ((pits, 366, 23), (park, 175, 18.5)):
        patch(site, length / 2, y, length, 8.5, 0xAC9F71)
        patch(site, length / 2, y, length, 6, 0xC6B691)
    # Keep one continuous concourse behind the last row of the stands.
    patch(pits, 206, -42, 400, 8, 0xAF9F79)
    patch(pits, 206, -42, 400, 5, 0xC5B597)
    for x in _AISLES:
        patch(pits, x, 21, 4, 126, 0xBDAC84)
        patch(pits, x, 105, 6, 46, 0xA89F77)
    for y in (95, 113, 127):
        patch(pits, 183, y, 354, 5, 0xA89F77)
        for offset in (-0.83, 0.83):
            patch(pits, 183, y + offset, 354, 0.6, 0x938C65)
    patch(pits, 360, 129, 11, 6, 0xA89F77)
    patch(pits, 218, 46, 37, 32, 0xB6A578)
    if classic:
        patch(pits, *_GATE, 10.8, 2.1, int(WELCOME.paper, 16))
        for site, rear, stalls in _concourses(None):
            for j, x in enumerate(stalls):
                patch(site, x, rear - 6, 9, 5.6, _WHITE)
                for dx in (-3, -1, 1, 3):
                    patch(site, x + dx, rear - 6, 1, 5.6, _COLOURS[j % len(_COLOURS)])
        for x, y, length, colour in _cars():
            patch(pits, x, y, 1.82, length * 2, colour)
            for k in (-1, 1):
                patch(pits, x, y + k, 1.64, 0.6, 0x354856)
        for site, x, y, size, trim in _stalls(pits, park):
            patch(site, x, y, size, size, _WHITE)
            patch(site, x, y, size * 0.27, size, trim)
        patch(pits, 218, 46, 22, 3.2, _COLOURS[0])


def _wheel(site):
    """A travelling Ferris wheel with spoke pairs and suspended gondolas."""
    p, quad = site.p, site.mesh.quad
    site.box(0, 0, 0, 24, 9, 0.36, 0x60717C)
    site.box(0, 0, 11.4, 1.3, 6, 1.3, _COLOURS[0])
    for side in (-1, 1):
        for x in (-6, 6):
            y = side * 3.6
            quad(
                p(x - 0.5, y, 0),
                p(x + 0.5, y, 0),
                p(0.4, y * 0.65, 12),
                p(-0.4, y * 0.65, 12),
                _WHITE,
            )

    def rim(i, y, radius):
        a = i * math.tau / 16
        return p(radius * math.sin(a), y, 12 - radius * math.cos(a))

    for i in range(16):
        for y in (-1.3, 1.3):
            quad(
                rim(i, y, 9.55),
                rim(i + 1, y, 9.55),
                rim(i + 1, y, 10),
                rim(i, y, 10),
                _COLOURS[0] if i % 2 else _WHITE,
            )
            for j in (i, i + 0.5):
                quad(
                    rim(j - 0.65, y, 0.32),
                    rim(j + 0.65, y, 0.32),
                    rim(j + 0.025, y, 9.8),
                    rim(j - 0.025, y, 9.8),
                    STEEL,
                )
        a = i * math.tau / 16
        x, z = 10 * math.sin(a), 12 - 10 * math.cos(a)
        site.box(x, 0, z - 1.38, 1.65, 2.08, 0.73, _COLOURS[i % 4])
        site.box(x, 0, z - 0.65, 1.49, 1.92, 0.59, 0x273B47)
        site.box(x, 0, z - 0.06, 1.74, 2.65, 0.17, _WHITE)


def _entrance(site):
    """The blue gateway photographed looking towards the back of the gallery."""
    p, q = site.p, site.mesh.quad
    blue = int(WELCOME.paper, 16)
    for sign in (-1, 1):
        x = sign * 4.17
        site.box(x, 0, 0, 2.38, 1.78, 4.84, 0x1D2034)
        site.box(x, 0, 3.73, 2.38, 1.81, 1.11, _WHITE)
        # Chequered reveals, visible walking through the arch.
        for i in range(4):
            for j in range(8):
                if (i+j) % 2:
                    site.box(sign * 2.976, (i-1.5)*0.44, j*0.46, 0.02, 0.44, 0.46, _WHITE)
        for i, colour in enumerate((_WHITE, 0x184E96, 0xEDB331)):
            z = 1.46 + i*0.24
            q(p(x-1.18,0.91,z),p(x+1.18,0.91,z+0.46),
              p(x+1.18,0.91,z+0.63),p(x-1.18,0.91,z+0.17),colour)
    site.box(0, 0, 4.84, 10.70, 1.87, 2.08, blue)
    for l, r, a, b in ((-5.35,-3,6.92,7.60), (-3,0,7.60,7.89),
                        (0,3,7.89,7.60), (3,5.35,7.60,6.92)):
        q(p(l,-0.935,a), p(r,-0.935,b), p(r,0.935,b), p(l,0.935,a),blue)
        for y in (-0.935,0.935):
            q(p(l,y,6.92), p(r,y,6.92), p(r,y,b), p(l,y,a),blue)
    panel(site, WELCOME, 10.58, 4.92, 6.91, 0.955)


def build_villages(grounds):
    from .adelaide_pits import _fan, _panel

    mesh = grounds.mesh
    pits, park = _lawns(mesh)
    entrance = _Site(mesh, pits.p(*_GATE, 0)[:2], (pits.vx, pits.vy))
    start = len(mesh.faces)
    _entrance(entrance)
    mesh.foundation(start, entrance.ox, entrance.oy)
    for x, y, length, colour in _cars():
        # Only the silhouettes, glazing and horizontal panels read from here.
        belt = _rect(pits, x, y, 0.9, length, 0.81)
        glass = _rect(pits, x, y, 0.9, length - 0.76, 0.81)
        roof = _rect(pits, x, y, 0.73, length - 1.35, 1.41)
        mesh.rings(_rect(pits, x, y, 0.84, length, 0), belt, colour)
        mesh.rings(glass, roof, 0x314657)
        mesh.quad(*roof, colour)
        for j in (0, 2):
            mesh.quad(belt[j], belt[j + 1], glass[j + 1], glass[j], colour)

    rng = random.Random(1995)
    for lawn, x, y, size, trim in _stalls(pits, park):
        face = 1 if y < 15 else -1
        site = _Site(mesh, lawn.p(x, y, 0)[:2], (face * lawn.vx, face * lawn.vy))
        start = len(mesh.faces)
        r = size / 2
        eaves = _rect(site, 0, 0, r, r, 3)
        mesh.rings(_rect(site, 0, 0, r - 0.2, r - 0.2, 0), eaves, _WHITE)
        peak = _rect(site, 0, 0, 0.06, 0.06, 3 + r * 0.59)
        mesh.rings(eaves, peak, trim if rng.random() < 0.25 else _WHITE)
        _panel(site, 0, r, 1, size * 0.81, 1.4, 0x39464D)
        _panel(site, 0, r + 0.01, 2.51, size, 0.48, trim)
        mesh.foundation(start, site.ox, site.oy)
        for j in range(9):
            x0 = rng.uniform(-r + 0.5, r - 0.5)
            y0 = r + 0.9 + j * 0.57
            _fan(site, rng, x0, y0, 0, standing=True)

    for lawn, y, stops in ((pits, 29, (30, 133, 212, 286)), (park, 24, (18, 83, 151))):
        for x in stops:
            lawn.flag(x, y, 7, rng.choice(_COLOURS))
            for dx in (-6, -3, 3, 6):
                _parasol(lawn, x + dx, y + rng.uniform(-1, 1), 0, rng.choice(_COLOURS))
    wheel = _Site(mesh, pits.p(218, 46, 0)[:2], (pits.vx, pits.vy))
    start = len(mesh.faces)
    _wheel(wheel)
    mesh.foundation(start, wheel.ox, wheel.oy)
