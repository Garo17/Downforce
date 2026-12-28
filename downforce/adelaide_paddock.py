"""Temporary hospitality, support vehicles and television compound at Victoria Park.

Local X is station along the original pit straight. Y runs out from the
garages towards the return kinks. The service lane sits behind the existing
row of work awnings and transporters, entirely inside the race barriers.
"""

import math
import random

import pygame as pg

from . import spectators
from .adelaide_cranes import beam
from .adelaide_hospitality import curtain, valance, windbreak
from .adelaide_pits import _DARK, _STEEL, _WHITE, _fan, _panel
from .adelaide_streets import _car
from .goldstone import _Mesh, _parasol, _Site

_TEAMS = (0x015866, 0xC94333, 0x23408A, 0xE9A621)
_BAYS = range(-184, 18, 32)
_GLASS = 0x283949
_TYRE = 0x24282B
_TIMBER = 0xA67852
_FLOOR = 0.12


def _bottle(site, x, y, z, ink):
    """Foil neck, sloping shoulders and a paper label."""
    p = site.p

    def ring(w, h):
        return [p(x + a * w, y + b * w, z + h) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    base, body = ring(0.05, 0), ring(0.05, 0.21)
    site.mesh.rings(base, body, ink)
    site.mesh.rings(body, ring(0.019, 0.25), ink)
    site.box(x, y, z + 0.25, 0.038, 0.038, 0.095, 0xE7BB61)
    _panel(site, x, y - 0.053, z + 0.055, 0.09, 0.105, _WHITE)


def _table(site, x, y, trim):
    """Tall round tables with a gathered cloth, a sash and two drinks."""
    mesh, p = site.mesh, site.p

    def ring(radius, z):
        return [
            p(x + radius * math.cos(i * math.pi / 4), y + radius * math.sin(i * math.pi / 4), z)
            for i in range(8)
        ]

    waist, knot = ring(0.19, 0.50), ring(0.18, 0.61)
    top = ring(0.54, 1.19)
    mesh.rings(ring(0.40, _FLOOR), waist, 0xD5CEC1)
    mesh.rings(waist, knot, trim)
    mesh.rings(knot, top, _WHITE)
    for i in (1, 3, 5):
        mesh.quad(top[0], top[i], top[i + 1], top[i + 2], _WHITE)
    _bottle(site, x, y + 0.14, 1.19, 0x215843)
    for side in (-1, 1):
        site.box(x + side * 0.31, y, 1.19, 0.08, 0.08, 0.13, _WHITE)


def _reception(site, x, y, trim):
    """Open the last bay onto a timber floor, with a bar facing the service lane."""
    box = site.box
    box(0, 0, 0, 2 * x - 0.14, 2 * y, _FLOOR, 0xB18D65)
    # Leave a clear walk-in entrance between the end post and the bar.
    left, right = -x + 0.46, x - 3.05
    mid, width = (left + right) / 2, right - left
    box(mid, -y + 0.80, _FLOOR, width, 0.84, 0.94, trim)
    box(mid, -y + 0.80, 1.06, width + 0.14, 0.99, 0.095, _TIMBER)
    box(mid, -y + 0.80, 1.155, width + 0.16, 1.01, 0.04, _WHITE)
    for z in (0.22, 0.96):
        _panel(site, mid, -y + 0.37, z, width, 0.043, 0xE4BF80)
    for i in range(6):
        _panel(site, left + (i + 0.5) * width / 6, -y + 0.36, 0.33, width / 6 - 0.16, 0.54, _DARK)
        _panel(site, left + (i + 0.5) * width / 6, -y + 0.35, 0.36, width / 6 - 0.22, 0.48, trim)
    box(right - 1.02, -y + 0.31, 0.36, 1.62, 0.09, 0.48, _GLASS)
    site.lettering("VIP", (right - 1.02, -y + 0.25, 0.60), -0.069, (0, -0.047), _WHITE)
    # Kitchen pass and shelves, visible through the open front.
    box(0, y - 0.30, 1.04, 2 * x - 1, 0.10, 1.37, _GLASS)
    for z in (1.02, 1.67, 2.41):
        box(0, y - 0.45, z, 2 * x - 0.8, 0.42, 0.072, _TIMBER)
    for i in range(-2, 3):
        divider = i * x / 2.25
        box(divider, y - 0.41, 1.08, 0.085, 0.33, 1.33, _WHITE)
        if i < 2:
            for j, ink in enumerate((0x225B49, 0x9C5438, 0x225B49)):
                _bottle(site, divider + 0.36 + j * 0.17, y - 0.51, 1.742, ink)
            for j in range(3):
                box(divider + 1.15, y - 0.47, 1.092 + j * 0.05, 0.54, 0.32, 0.045, _WHITE)
    for side in (-1, 1):
        curtain(site, side * (x - 0.08), -y - 0.05, _FLOOR, 3.10, -side, trim)
        # Stainless urn, tap and stacks of cups on the serving counter.
        u, v = mid + side * width * 0.32, -y + 0.83
        box(u, v, 1.195, 0.41, 0.38, 0.52, _STEEL, 0.32)
        box(u, v, 1.715, 0.44, 0.40, 0.065, _DARK)
        box(u, v - 0.23, 1.37, 0.07, 0.12, 0.06, _DARK)
        for j in range(3):
            box(u + 0.34 + j * 0.13, v, 1.195, 0.095, 0.095, 0.16 + j * 0.042, _WHITE)

    # Keep the tent's occupants on its foundation, independent of the random
    # sequence used for the existing queues, cars and transporters outside.
    for i, u in enumerate((mid - 1.18, mid + 1.18)):
        spectators.fan(site, u, -y + 1.88, _FLOOR, _WHITE, (0xBF8056, 0xEBBE8F)[i],
                       trim, math.pi + (i - 0.5) * 0.62, 0.96 + 0.05 * i, standing=True, quiet=True)
    for i, u in enumerate((-x * 0.63, -0.48, x * 0.47)):
        v = 0.46 if i != 1 else 1.75
        _table(site, u, v, trim)
        for side in (-1, 1):
            shirt = (_WHITE, 0x7FAECC, trim)[(i + side) % 3]
            spectators.fan(site, u + side * 0.99, v + side * 0.26, _FLOOR, shirt,
                           0xDFAB80 if i != side else 0xAB714E, _WHITE,
                           side * math.pi / 2 + 0.26, 1 + 0.035 * side, standing=True)


def _marquee(site, width, depth, trim, hospitality=False):
    """Twin-pitch canvas, coloured end caps, open front and a serving counter."""
    x, y = width / 2, depth / 2
    p, q, box = site.p, site.mesh.quad, site.box
    box(0, y - 0.15, 0, width, 0.2, 3, 0xDDD9CA)
    box(0, y - 0.04, 1.25, width - 1.1, 0.08, 1.2, _GLASS)
    if hospitality:
        _reception(site, x, y, trim)
        valance(site, -x, x, -y - 0.076, 3.10, trim)
        box(0, 0, 3.1 + 0.33 * y - 0.05, width, 0.16, 0.10, _WHITE)
    else:
        box(0, -y + 0.8, 0, width - 1.8, 0.9, 1.1, trim)
        box(0, -y + 0.8, 1.1, width - 1.6, 1.1, 0.12, _WHITE)
    bays = round(width / 3)
    for side in (-1, 1):
        a, b = -side * x, side * x
        h = 3.1 + 0.33 * y
        for left, right, ink in (
            (a, a * 0.8, trim),
            (a * 0.8, b * 0.8, _WHITE),
            (b * 0.8, b, trim),
        ):
            q(
                p(left, 0, h),
                p(right, 0, h),
                p(right, side * y, 3.1),
                p(left, side * y, 3.1),
                ink,
            )
        q(p(b, side * y, 3.1), p(b, 0, h), p(b, -side * 0.05, h), p(b, -side * y, 3.1), _WHITE)
        if hospitality:
            end = _Site(site.mesh, p(b, 0, 0)[:2], (side * site.vy, -side * site.vx))
            box(b, 0, 0, 0.14, depth, 0.42, 0xF0EBDE)
            windbreak(end, -y, 0, 0, 0.56, trim)
            windbreak(end, 0, y, 0, 0.56, trim)
            # A shaded lining and light rafters beneath the stitched roof.
            q(p(b, 0, h - 0.04), p(a, 0, h - 0.04),
              p(a, side * y, 3.06), p(b, side * y, 3.06), 0xDEDACB)
            for i in range(1, bays):
                u = -x + i * width / bays
                beam(site, (u, 0, h - 0.09), (u, side * y, 3.01), 0.10, _STEEL)
                left, right = u - side * 0.028, u + side * 0.028
                q(p(left, 0, h + 0.015), p(right, 0, h + 0.015),
                  p(right, side * y, 3.115), p(left, side * y, 3.115), 0xA8A99E)
            box(0, side * y, 2.89, width, 0.13, 0.21, trim)
        else:
            box(b, 0, 0, 0.14, depth, 3.1, 0xF0EBDE)
            box(0, side * y, 2.75, width, 0.13, 0.35, trim)
    for i in range(1, bays):
        u = -x + i * width / bays
        box(u, -y, 0, 0.09, 0.09, 2.91 if hospitality else 2.75, _STEEL)
        box(u, y, 1.2, 0.14, 0.06, 1.3, _WHITE)


def _lorry(site, trim, broadcast=False):
    """Square-nosed team support lorry, or an outside broadcast unit."""
    box = site.box
    for y in (-4, 2.5, 3.8):
        box(0, y, 0, 2.52, 0.98, 0.99, _TYRE)
    box(0, 0, 0.46, 2.38, 10.4, 0.48, _DARK)
    box(0, -4.27, 0.74, 2.5, 2.27, 2.45, trim)
    box(0, -4.27, 1.82, 2.54, 2.31, 0.94, _GLASS, 0.21)
    box(0, -5.43, 0.95, 1.66, 0.08, 0.58, _TYRE)
    box(0, 1.22, 0.94, 2.53, 8.36, 2.87, _WHITE)
    box(0, 1.22, 2.61, 2.56, 8.38, 0.57, trim)
    box(0, 3.46, 3.81, 1.8, 1.6, 0.28, _STEEL)
    if not broadcast:
        return

    # A tilted aluminium bowl, raised lip and feed on the truck roof.
    box(0, 0, 3.81, 0.42, 0.46, 1.55, _DARK)

    def rim(radius, z):
        ring = []
        for i in range(12):
            angle = i * math.pi / 6
            x, y = radius * math.cos(angle), radius * math.sin(angle)
            ring.append(site.p(x, 0.8 * y - 0.6 * z, 5.36 + 0.6 * y + 0.8 * z))
        return ring

    dish = rim(2.05, 0.69)
    site.mesh.rings(rim(2.05, 0.52), dish, _DARK)
    site.mesh.rings(dish, rim(0.12, 0), _WHITE)
    site.mesh.rings(rim(0.09, 0), rim(0.09, 2.08), _DARK)
    box(0, -1.25, 6.99, 0.34, 0.34, 0.3, _DARK)


def _cabin(site, siding):
    """Low demountable offices of the kind by the 1995 entrance arch."""
    box = site.box
    for x in (-3.44, 3.44):
        box(x, 0, 0, 0.39, 5.08, 0.28, _DARK)
    box(0, 0, 0.24, 8.3, 5.5, 2.57, siding)
    box(0, 0, 2.76, 8.48, 5.65, 0.15, 0xD0CEC3)
    for x in (-4.09, 4.09):
        for y in (-2.71, 2.71):
            box(x, y, 0.26, 0.13, 0.13, 2.53, 0xCDCAC0)
    for x in (-2.85, -1.14, 2.14):
        box(x, -2.768, 1.29, 1.12, 0.05, 0.70, 0xCBC6B8)
        box(x, -2.798, 1.36, 0.97, 0.024, 0.56, _GLASS)
    box(0.44, -2.77, 0.25, 0.94, 0.06, 2.10, 0xB7B5A6)
    box(0.76, -2.83, 1.21, 0.10, 0.075, 0.045, _DARK)
    box(0.44, -3.04, 0, 1.13, 0.58, 0.23, 0x838279)


def _assembly(mesh, road, normal):
    """Use the same footprints for the 3D scene and the software overhead view."""
    base = _Site(mesh, road[0], normal[0])
    rng = random.Random(9511)

    def place(x, y, draw, *args):
        u, v, _ = base.p(x, y, 0)
        first = len(mesh.faces)
        draw(_Site(mesh, (u, v), normal[0]), *args)
        mesh.foundation(first, u, v)

    def group(x, y, count):
        for j in range(count):
            u, v = x + 0.77 * j, y + rng.uniform(-0.85, 0.85)
            _fan(base, rng, u, v, 0, standing=True)

    for i, x in enumerate(_BAYS):
        trim = _TEAMS[i % 4]
        side = 1 if i % 2 else -1
        place(x + 4 * side, 62, _marquee, 17, 10, trim, True)
        place(x - 10 * side, 61.7, _lorry, trim)
        if i in (0, 2, 5):
            place(x - 6.3 * side, 61.7, _lorry, trim)
        base.flag(x + 12 * side, 56, 6.1, trim)
        group(x + 4 * side - 3, 55.3, rng.randint(4, 8))
    # TV compound near the staircase to the footbridge at 3202 m.
    for x in (-186, -170, -153, -144, -135):
        place(x, 81, _lorry, 0x376597, x in (-170, -144))
    for x in (-96, -89, -82):
        place(x, 76, _lorry, 0xA63724, x == -89)
    group(-158, 74, 5)
    group(-182, 79, 5)
    group(-115, 84, 6)
    # Calistemon's second 1995 photograph shows low portable cabins and
    # pale railings beside the access arch. Their arrangement is approximate.
    place(-218, 62, _cabin, 0xA3A090)
    place(-208.55, 62, _cabin, 0xB9B6A8)
    for x in (-223, -220, -217, -214, -212, -209, -206, -203):
        base.box(x, 56.9, 0, 0.078, 0.078, 0.98, _WHITE)
    for x in (-218.5, -207.5):
        for z in (0.43, 0.83):
            base.box(x, 56.9, z, 9, 0.066, 0.059, _WHITE)
    for x in (-231, -223, -215):
        place(x, 34, _lorry, 0x9C332B)
    place(-252, 34, _marquee, 19, 11, 0x285E54, True)
    group(-256, 26, 7)
    # Refreshment stalls and striped sunshades between the two open stands.
    for j, x in enumerate((44, 58, 72, 92, 106, 120, 134)):
        ink = _TEAMS[(j + 1) % 4]
        place(x, 58, _marquee, 12, 7, ink)
        group(x - 4, 52, rng.randint(5, 10))
        for k in (-3, 3):
            base.box(x + k, 45, 0, 0.06, 0.06, 1.05, _STEEL)
            _parasol(base, x + k, 45, 1.05, ink)
            group(x + k - 1, 43, 3)
    for i in (38, 60, 78, 102, 128):
        base.flag(i, 41, 6.5, _TEAMS[i // 20 % 4])
    # Staff cars tucked behind the start gantry and along the access road.
    for i, x in enumerate((39, 45, 52, 58, 72, 79, -230, -217)):
        place(
            x,
            33 if x > 0 else 44,
            _car,
            rng.choice((_WHITE, 0x234568, 0x974337, _STEEL)),
            i % 3 == 0,
        )


def build_paddock(grounds, road, normal):
    _assembly(grounds.mesh, road, normal)


def paint_paddock(image, ppm, road, normal, classic):
    """Hardstands, service lane, loading bays and a footway to the grandstands."""
    base = _Site(None, road[0], normal[0])

    def points(*path):
        return [(u * ppm, v * ppm) for u, v, _ in (base.p(x, y, 0) for x, y in path)]

    def block(x1, y1, x2, y2, colour):
        pg.draw.polygon(image, colour, points((x1, y1), (x2, y1), (x2, y2), (x1, y2)))

    concrete = (151, 144, 127)
    block(-263, 24, -203, 44, concrete)
    block(-224, 54, 24, 69, concrete)
    block(-197, 69, -126, 91, concrete)
    block(-100, 69, -77, 82, concrete)
    block(-244, 42, -203, 47, concrete)
    block(26, 30, 84, 36, concrete)
    block(26, 36, 32, 49, concrete)
    block(-244, 47, 31, 55, (103, 103, 100))
    block(31, 48, 148, 51, (182, 168, 141))
    block(110, 39, 114, 48, (182, 168, 141))
    block(81, 51, 84, 71, (182, 168, 141))
    # Approaches to the footbridge and the staff car park.
    block(-106, 67, -102, 85, (182, 168, 141))
    block(-115, 85, -102, 87, (182, 168, 141))
    block(64, 36, 68, 48, (182, 168, 141))
    for x in range(-242, 29, 7):
        block(x, 50.9, x + 2.5, 51.1, (214, 204, 173))
    for x in _BAYS:
        block(x - 15, 55, x + 15, 68, (134, 130, 117))
        for y in (47.6, 54.4):
            block(x - 13, y, x + 13, y + 0.26, (223, 183, 91))
    if classic:
        for x in _BAYS:
            block(x - 15, 21.5, x + 15, 30, (215, 218, 210))
            block(x - 15, 21.5, x + 15, 22, (31, 65, 135))
            block(x - 14.5, 36, x + 1.5, 44, (242, 241, 231))
            block(x + 6.4, 34.5, x + 9.6, 46, (215, 218, 210))
        mesh = _Mesh()
        _assembly(mesh, road, normal)
        for face, ink in sorted(
            zip(mesh.faces, mesh.colours, strict=True), key=lambda pair: pair[0][0][2]
        ):
            pg.draw.polygon(
                image,
                pg.Color(ink << 8 | 255),
                [(x * ppm, y * ppm) for x, y, _ in face],
            )
