"""Adelaide's park lands and the Victoria Park racecourse in the GP years.

The old stand's southwest face and the gatehouse use surviving plan positions
from © OpenStreetMap contributors (ODbL), ways 266776897 and 1069796958.
The City of Adelaide heritage guide (1996) and SA Heritage Place 26393 inform
the elevations. The demolished facilities and running rails are indicative.
"""

import math
import random

import numpy as np
import pygame as pg

from .adelaide_pits import _fan, _panel
from .adelaide_trees import branch, crown
from .adelaide_tussocks import add_tussock
from .goldstone import _palm, _Site
from .spectators import sections

_CREAM = 0xFFEDCB
_RAIL = 0xFAF6EB
_CLARET = 0x923F2F
_BLUESTONE = 0x6F6963
_IRON = 0xC4C4B4
_SHADE = 0x403F38
_BRICK = 0xA45B41
_GLASS = 0x2C4349
_TIMBER = 0x39614B

# Local X follows the front of the stand to the southeast, Y crosses the turf
# towards the GP road. The Members' stand follows the Heritage frontage.
# Derby faces west across the bend, as on the 1995 spectator plan.
_CENTRE = (1140, 815)
_FRONT = (-0.76822, 0.64018)
STANDS = (_CENTRE, _Site(None, _CENTRE, _FRONT).p(60, 13, 0)[:2], (1173, 990))


def _course(x, offset):
    """An arc off each end of the home straight, in world metres."""
    a, b = _FRONT
    if x > 50:
        # Turn south beside the Derby stand. Concentric rails keep the turf
        # at its full width through the bend and clear both sets of steps.
        turn = math.atan2(b, -a)
        radius = 67
        angle = min(0, (x - 50) / radius - turn)
        u = _CENTRE[0] + 50 * b + (45 + radius) * a
        v = _CENTRE[1] - 50 * a + (45 + radius) * b
        return (
            u + (radius - offset) * math.cos(angle),
            v + (radius - offset) * math.sin(angle) + max(0, x - 50 - radius * turn),
        )
    y = 45 + offset + min(x + 70, 0) ** 2 / 310
    return _CENTRE[0] + b * x + a * y, _CENTRE[1] - a * x + b * y


def paint_park(image, ppm, *, border=0):
    """Bake broad dry patches and mown turf on both sides of the survey edge."""
    from .scenery import TURF

    # Retain any existing street paint when working on a populated map.
    lawn = pg.mask.from_threshold(image, TURF, (6, 6, 6, 255))
    grass = image.copy()
    grass.fill((79, 108, 61))
    rng = np.random.default_rng(1995)
    for spacing, amount in ((86, 61), (20.25, 31), (5.4, 23)):
        shape = tuple(max(2, round(side / (ppm * spacing))) for side in image.get_size())
        noise = rng.integers(0, amount, shape, dtype="u1")
        patch = pg.surfarray.make_surface(np.dstack((noise, noise // 2, noise // 4)))
        grass.blit(
            pg.transform.smoothscale(patch, image.get_size()),
            (0, 0),
            special_flags=pg.BLEND_RGB_ADD,
        )
    # Even the greener patches have some straw in the November grass.
    grass.fill((110, 0, 0), special_flags=pg.BLEND_RGB_MAX)
    for w in range(0, 36, 6):
        path = [_course(x, w) for x in range(-184, 225, 4)]
        path += [_course(x, w + 6) for x in range(224, -185, -4)]
        points = ((np.array(path) + border) * ppm).tolist()
        pg.draw.polygon(grass, (104 + w % 12, 136 + w % 12, 71), points)
    lawn.to_surface(surface=image, setsurface=grass, unsetcolor=None)


def _gum(site, rng):
    """Pale, leaning river red gums with twisted forks and ragged leaf clusters."""
    p, mesh = site.p, site.mesh
    h = rng.uniform(10, 21)
    bark = rng.choice((0xCFBFA3, 0xD6D0B9, 0xBBA28C))
    leaves = rng.choice(
        (
            (0x344C3D, 0x516F53, 0x839961),
            (0x364C43, 0x57735E, 0x869C79),
            (0x3D5134, 0x657949, 0x93A963),
        )
    )

    def limb(a, b, radius, tip, colour):
        branch(mesh, p(*a), p(*b), radius, tip, colour, 5 if radius > 0.3 else 4)

    # A darker rough stocking gives way to smooth wood below the first fork.
    elbow = (rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), h * 0.16)
    fork = (rng.uniform(-1.1, 1.1), rng.uniform(-1.1, 1.1), h * 0.32)
    limb((0, 0, 0), elbow, h * 0.032, 0.32, 0x88705B)
    limb(elbow, fork, 0.33, 0.26, bark)
    phase = rng.random() * math.tau
    for k in range(4):
        angle = phase + k * 2.4
        d = rng.uniform(2.6, 4.8) if k < 3 else rng.uniform(0.75, 2.3)
        x, y = d * math.cos(angle), d * math.sin(angle)
        z = h * (rng.uniform(0.69, 0.82) if k == 3 else rng.uniform(0.47, 0.69))
        knee = (x * 0.68 - y * 0.25, y * 0.68 + x * 0.25, z * 0.79)
        limb(fork, knee, 0.22, 0.16, bark)
        limb(knee, (x, y, z), 0.16, 0.07, bark)
        shoot = (x - 0.36 * y, y + 0.36 * x, z + 0.35)
        branch(mesh, p(*knee), p(*shoot), 0.092, 0.022, bark, 3)
        u, v, _ = p(x, y, 0)
        crown(
            mesh,
            rng,
            u,
            v,
            rng.uniform(2.7, 5.4),
            z - 0.08 * h,
            rng.uniform(0.21, 0.35) * h,
            leaves,
            gum=True,
        )


def _bottle(site, rng):
    """Queensland bottle trees in the avenue opposite the turnstiles."""
    p, mesh = site.p, site.mesh
    h = rng.uniform(9, 15)
    prev = None
    for z, radius in ((0, 0.65), (1.93, 0.97), (4.1, 0.52), (0.63 * h, 0.2)):
        ring = [
            p(math.cos(j * math.pi / 3) * radius, math.sin(j * math.pi / 3) * radius, z)
            for j in range(6)
        ]
        if prev is not None:
            mesh.bark(prev, ring, 0x908169)
        prev = ring
    crown(
        mesh,
        rng,
        site.ox,
        site.oy,
        rng.uniform(2.9, 3.9),
        h * 0.43,
        h * 0.57,
        (0x2C4933, 0x4E733D, 0x859E52),
    )


def _understorey(site, rng):
    """Low grey-green shrubs and the straw-coloured tips of native tussocks."""
    p, mesh = site.p, site.mesh
    for d in (-1.5, 0, 1.5):
        x, y, _ = p(d, rng.uniform(-0.65, 0.65), 0)
        size = rng.uniform(0.85, 1.4)
        crown(
            mesh,
            rng,
            x,
            y,
            1.3 * size,
            -0.18 * size,
            1.7 * size,
            (0x3C5037, 0x5B7344, 0x879954),
            distant=True,
        )
    for _ in range(6):
        x, y, _ = p(rng.uniform(-3, 3), rng.uniform(-2, 2), 0)
        add_tussock(mesh, rng, x, y, rng.uniform(1.3, 2.2), dry=True)


def _sash(site, x, y, z, width, height):
    """Timber mullion and transom within a brick opening."""
    _panel(site, x, y + 0.025, z - 0.1, width + 0.42, height + 0.32, _BRICK)
    _panel(site, x, y + 0.05, z, width, height, _GLASS)
    _panel(site, x, y + 0.08, z, 0.10, height, _CREAM)
    _panel(site, x, y + 0.08, z + height * 0.68, width, 0.09, _CREAM)
    _panel(site, x, y + 0.10, z - 0.11, width + 0.46, 0.13, _CREAM)


def _clubrooms(site, depth, bays):
    """Paired doors and sash windows on the Fullarton Road side."""
    rear = _Site(site.mesh, site.p(0, -depth, 0)[:2], (-site.vx, -site.vy))
    for x in bays:
        _sash(rear, x, 0, 4.23, 2.84, 1.9)
        if abs(x) < 6:
            _panel(rear, x, 0.04, 0, 2.35, 2.78, _TIMBER)
            _panel(rear, x, 0.07, 0, 0.08, 2.78, _CREAM)
            rear.box(x, 0.42, 2.78, 2.78, 0.86, 0.19, _CREAM)
        else:
            _sash(rear, x, 0, 0.8, 2.84, 1.72)


def _lace(site, start, end, count):
    """Open diamond panels follow the rake of each flight and the level landings."""
    x, y, z = start
    dx, dy, dz = ((a - b) / count for a, b in zip(end, start, strict=True))

    def at(t, h):
        return site.p(x + dx * t, y + dy * t, z + dz * t + h)

    quad = site.mesh.quad
    for h, thickness, colour in ((0.12, 0.1, _CREAM), (1.01, 0.14, _CLARET)):
        quad(at(0, h), at(count, h), at(count, h + thickness), at(0, h + thickness), colour)
    for i in range(count):
        for u in (i, i + 1):
            for h in (0.16, 0.96):
                quad(at(u, 0.55), at(i + 0.5, h), at(i + 0.5, h + 0.1), at(u, 0.65), _RAIL)


def _flight(site, x, y, z, width):
    """Dark treads between two red-brown stringers with white iron inserts."""
    p, q = site.p, site.mesh.quad
    a, b = x - width / 2, x + width / 2
    steps = 18
    for j in range(steps):
        u, v = y + j * 0.32, y + (j + 1) * 0.32
        h, k = z * (steps - j) / steps, z * (steps - j - 1) / steps
        q(p(a, u, h), p(b, u, h), p(b, v, h), p(a, v, h), 0x976F53)
        q(p(a, v, h), p(b, v, h), p(b, v, k), p(a, v, k), 0x664439)
    foot = y + steps * 0.32
    for d in (a, b):
        q(p(d, y, 0), p(d, y, z + 0.23), p(d, foot, 0.23), p(d, foot, 0), _CLARET)
        _lace(site, (d, y, z + 0.1), (d, foot, 0.1), 9)
        for j in range(4):
            site.box(d, y + j * 1.92, z * (3 - j) / 3, 0.12, 0.12, 1.31, _CREAM)


def _benches(site, spans, y, z, ink):
    """Break the benches at the aisles and distribute each row between them."""
    for left, right, seats in spans:
        width = right - left
        site.box((left + right) / 2, y, z, width, 0.43, 0.35, ink)
        _panel(site, (left + right) / 2, y - 0.21, z + 0.35, width, 0.32, ink)
        for i in range(seats):
            yield left + width * (i + 0.5) / seats


def _grandstand(site, rng):
    """Bluestone undercroft, raked timber seating and the iron arcade."""
    flags = sections(site, 5, [range(i, i + 11) for i in range(-32, 32, 16)], local=True)
    box, p, quad = site.box, site.p, site.mesh.quad
    box(0, 0, 0, 71.5, 15, 3.45, _BLUESTONE)
    box(0, -6.5, 3.45, 71.5, 2, 6, 0x9E8665)
    box(-3, -11, 0, 16, 8, 6.5, 0xA08467)
    box(-3, -11.25, 6.5, 16.45, 7.95, 0.24, _IRON)
    _clubrooms(site, 7.5, (-33, -27, -21, -15, -9, 15, 21, 27, 33))
    _clubrooms(site, 15, (-2, 3, 8))
    box(0, 0, 3.45, 72, 15.4, 0.28, _CREAM)
    stairs = (-27, -9, 9, 27)
    spans = (
        (-35.5, -27.7, 8),
        (-26.3, -9.7, 18),
        (-8.3, 8.3, 17),
        (9.7, 26.3, 18),
        (27.7, 35.5, 8),
    )
    for row in range(5):
        y, z = 4.4 - row * 2.2, 4.05 + row * 0.64
        box(0, y + 0.55, 3.73, 71.4, 2.2, z - 3.73, 0x83664B)
        for x in stairs:
            box(x, y + 1.22, z, 1.38, 0.82, 0.025, _CREAM)
            if row < 4:
                box(x, y - 0.29, z, 1.38, 0.52, 0.32, _CREAM)
        for seat, x in enumerate(_benches(site, spans, y, z, _TIMBER), -34):
            if rng.random() < 0.72:
                _fan(site, rng, x, y, z + 0.43, flag=flags.get((row, seat)))
    for edge in (-8, 8):
        a = 36 if edge > 0 else -36
        quad(p(a, edge, 9.5), p(-a, edge, 9.5), p(-a, 0, 11.9), p(a, 0, 11.9), _IRON)
        box(0, edge, 9.17, 72, 0.23, 0.34, _CREAM)
        for x in range(-35, 36, 2):
            quad(
                p(x, edge, 9.54),
                p(x - 0.085 * edge / 8, edge, 9.54),
                p(x - 0.085 * edge / 8, 0, 11.94),
                p(x, 0, 11.94),
                0xA8A89D,
            )
    box(0, 0, 11.83, 72.1, 0.34, 0.18, 0xDDDAC4)
    for x in (-36, 36):
        quad(p(x, -8, 9.5), p(x, -0.1, 11.9), p(x, 0.1, 11.9), p(x, 8, 9.5), _CREAM)

    def arch(x, i):
        t = i * math.pi / 12
        u, h = x + 3 - 3 * math.cos(t), 7.32 + 1.63 * math.sin(t)
        return p(u, 7.35, h), p(u, 7.35, h + 0.18)

    for x in range(-36, 37, 6):
        box(x, 7.35, 3.73, 0.21, 0.21, 5.65, _CREAM)
        box(x, 7.35, 3.73, 0.32, 0.32, 1.32, _CLARET)
        box(x, 7.35, 7.18, 0.39, 0.39, 0.19, _CLARET)
        box(x, 7.35, 7.37, 0.53, 0.53, 0.13, _CREAM)
        if x == 36:
            continue
        if x + 3 in stairs:
            _lace(site, (x, 7.4, 3.73), (x + 1.2, 7.4, 3.73), 2)
            _lace(site, (x + 4.8, 7.4, 3.73), (x + 6, 7.4, 3.73), 2)
            _flight(site, x + 3, 7.7, 3.73, 3.6)
        elif abs(x + 3) > 6:
            _sash(site, x + 3, 7.5, 0.65, 2.55, 1.88)
            _lace(site, (x, 7.4, 3.73), (x + 6, 7.4, 3.73), 9)
        for j in range(12):
            a, b = arch(x, j), arch(x, j + 1)
            quad(*a, *reversed(b), _CREAM)
            # Narrow open spandrels between each arch and the lintel.
            if min(j, 11 - j) % 2:
                quad(a[1], b[1], (*b[1][:2], 9.25), (*a[1][:2], 9.25), _RAIL)
        _sash(site, x + 3, -5.5, 6.94, 2.6, 1.75)

    # Projecting gable, matchboard fascia and the tower's central finial.
    quad(p(-6, 0, 11.88), p(-0.08, 0, 13.55), p(0.08, 0, 13.55), p(6, 0, 11.88), _CREAM)
    for x in (-6, 6):
        a, b = (0, 10) if x < 0 else (10, 0)
        quad(p(x, a, 11.88 - 0.176 * a), p(0, a, 13.55),
             p(0, b, 13.55), p(x, b, 11.88 - 0.176 * b), _IRON)
        quad(p(x, 0, 11.88), p(x, 10, 10.12), p(x, 10, 9.48), p(x, 0, 9.48), _CREAM)
        quad(p(x, 10, 10.12), p(0, 10, 13.55), p(0, 10, 9.48), p(x, 10, 9.48), _CREAM)
        quad(
            p(x, 10.05, 10.12),
            p(0, 10.05, 13.55),
            p(0, 10.05, 13.26),
            p(x, 10.05, 9.83),
            _CLARET,
        )
        box(x, 9.75, 3.73, 0.29, 0.29, 6.25, _CREAM)
    box(0, 9.8, 13.38, 0.16, 0.16, 3.3, _CREAM)
    box(0, 9.8, 16.53, 0.32, 0.32, 0.18, _CLARET)
    box(0, 8.8, 0, 12.3, 2.55, 3.73, _BLUESTONE)
    box(0, 10.15, 2.92, 12.4, 0.22, 0.62, _CREAM)
    box(0, 10.05, 9.47, 12.2, 0.25, 0.27, _CLARET)
    _lace(site, (-6, 9.8, 3.73), (6, 9.8, 3.73), 18)
    for x in (-6, 6):
        _lace(site, (x, 7.35, 3.73), (x, 9.8, 3.73), 4)
    for x in (-4.5, -1.5, 1.5, 4.5):
        _sash(site, x, 10.075, 0.8, 2.35, 1.84)
    for j in range(11):
        a, b = j * math.pi / 11, (j + 1) * math.pi / 11
        quad(
            *(
                p(math.cos(t) * r, 10.05, 10.18 + math.sin(t) * r)
                for t, r in ((a, 0.43), (a, 1.87), (b, 1.87), (b, 0.43))
            ),
            _CLARET if j % 2 else _CREAM,
        )


def _club_stand(site, rng, derby=False):
    """The later racecourse stands have simpler post-and-bracket canopies."""
    box, p, q = site.box, site.p, site.mesh.quad
    trim = _TIMBER if derby else _CLARET
    rows = 6 if derby else 4
    flags = sections(site, rows - 1, (range(2, 6), range(12, 29), range(35, 39)), local=True)
    eave = 8.8 if derby else 8.4
    ridge = eave + (1.35 if derby else 0.45)
    # The lower storey is enclosed. Upstairs, the club windows look out
    # over the benches and two gangways lead straight down to the lawn.
    box(0, 0, 0, 43, 17, 3.2, _BRICK if derby else _BLUESTONE)
    box(0, 0, 3.2, 43.2, 17.3, 0.36, _CREAM)
    box(0, -4.25, 3.56, 43, 8.5, eave - 3.56, 0xC8A378)
    _clubrooms(site, 8.5, range(-18, 19, 6))
    spans = ((-21.1, -14.1, 7), (-12.8, 12.8, 27), (14.1, 21.1, 7))
    tread = 6.9 / rows
    for row in range(rows):
        y, z = 7.7 - (row + 0.63) * tread, 3.56 + (row + 1) * 0.41
        box(0, y + 0.13 * tread, 3.56, 43, tread, z - 3.56, 0x866F5A)
        for x in (-13.45, 13.45):
            box(x, y + 0.63 * tread, z - 0.41, 1.28, 0.55, 0.205, _CREAM)
        for seat, x in enumerate(_benches(site, spans, y, z, trim)):
            _fan(site, rng, x, y, z + 0.43, flag=flags.get((row, seat)))
    for side in (-1, 1):
        edge = 9 * side
        x = 22 * side
        q(p(x, edge, eave), p(-x, edge, eave), p(-x, 0, ridge), p(x, 0, ridge), _IRON)
        x = 21.5 * side
        q(p(x, -9, eave), p(x, -0.08, ridge), p(x, 0.08, ridge), p(x, 9, eave), trim)
        _flight(site, 13.45 * side, 8.65, 3.56, 2.9)
    box(0, 0, ridge - 0.05, 44.1, 0.31, 0.16, _RAIL)
    box(0, 8.9, eave - 0.78, 44, 0.22, 0.79, trim)
    box(0, 8.91, eave - 0.82, 44, 0.27, 0.08, _CREAM)
    site.lettering("DERBY" if derby else "MEMBERS", (0, 9.05, eave - 0.39), 0.11, (0, -0.08), _RAIL)
    for i in range(-4, 5):
        x = i * 43 / 8
        box(x, 8.5, 0, 0.23, 0.23, eave, _CREAM)
        for d in (-1, 1):
            if abs(i + d) <= 4:
                a, b = x + d * 1.12, eave - 0.69
                q(p(x, 8.5, b - 1), p(a, 8.5, b), p(a, 8.5, b + 0.16), p(x, 8.5, b - 0.84), _CREAM)
        if i < 4:
            c = x + 43 / 16
            _sash(site, c, 0, eave - 2.14, 3.84, 1.52)
            if i not in (-3, 2):
                _sash(site, c, 8.5, 0.73, 3.4, 1.83)
    for a, b in ((-21.5, -14.9), (-12, 12), (14.9, 21.5)):
        for z in (3.69, 4.14, 4.62):
            box((a + b) / 2, 8.51, z, b - a, 0.12, 0.09, _RAIL)
        for x in (a, b):
            box(x, 8.51, 3.56, 0.1, 0.12, 1.15, trim)


def _precinct(grounds, rng):
    mesh = grounds.mesh
    heritage, members, derby = STANDS
    stand = _Site(mesh, heritage, _FRONT)
    if mesh.grandstands is not None:
        mesh.grandstands.extend(STANDS)

    def building(site, radius, draw, *args):
        start = len(mesh.faces)
        draw(site, *args)
        mesh.foundation(start, site.ox, site.oy)
        grounds.reserved.append((site.ox, site.oy, radius))

    building(stand, 39, _grandstand, rng)
    for x, y in ((1148, 768), (1135, 743), (1099, 792), (1138, 866)):
        building(_Site(mesh, (x, y), _FRONT), 5, _palm, rng)
    # Ornamental beds along the grandstand lawn. Keep the steps accessible.
    for x in (-34, -20, -14, 0, 14, 20, 34):
        hedge = _Site(mesh, stand.p(x, 16, 0)[:2], _FRONT)
        hedge.box(0, 0, 0, 5.75, 1.7, 0.66, 0x82943F)
        for j in range(6):
            hedge.box(
                j - 2.5,
                0,
                0.66,
                0.72,
                0.87,
                rng.uniform(0.11, 0.38),
                rng.choice((0xDC5C44, 0xC43E31, 0xFFDFB2)),
            )

    # Racing club office, turnstiles and red-brick gates on Fullarton Road.
    entrance = _Site(mesh, (1169.6, 752), (-0.998, 0.063))
    box = entrance.box
    start = len(mesh.faces)
    box(-11, 0, 0, 14, 10.5, 4.8, 0x994C36)
    box(7, 0, 0, 22, 9, 4.15, 0x93482E)
    box(7, 0, 4.15, 22.4, 9.5, 0.36, _CREAM)
    for i in range(10):
        box(i * 2.13 - 2.65, 4.52, 0, 1.68, 0.09, 2.9, 0x2F4A41)
    for x in (19, 27):
        box(x, -2.6, 0, 1.5, 3.5, 5.6, _CLARET)
    box(23, -2.6, 4.85, 7, 2.6, 0.56, _CREAM)
    mesh.foundation(start, entrance.ox, entrance.oy)
    for x in (-12, 0, 12, 23):
        grounds.reserved.append((*entrance.p(x, 0, 0)[:2], 7.8))

    # Two refreshment kiosks and the covered betting ring.
    for x, y, width, depth, height in (
        (-68, -22, 10, 6, 3.4),
        (-48, -26, 10, 6, 3.4),
        (-97, 9, 43, 20, 4.5),
    ):
        u, v, _ = stand.p(x, y, 0)
        block = _Site(mesh, (u, v), _FRONT)
        start = len(mesh.faces)
        block.box(0, -depth / 4, 0, width, depth / 2, height, 0xC8A378)
        block.box(0, 0, height, width + 1, depth + 1, 0.42, _IRON)
        block.box(0, depth / 2 + 0.35, height - 0.48, width + 1, 0.21, 0.68, _CLARET)
        for bay in np.linspace(-width / 2 + 2.5, width / 2 - 2.5, round(width / 5)):
            block.box(bay, 0.05, 1.1, 3.6, 0.15, 1.62, _SHADE)
            block.box(bay, 0.35, 0.94, 4, 0.7, 0.17, _CREAM)
        for post in np.linspace(-width / 2, width / 2, round(width / 5) + 1):
            block.box(post, depth / 2, 0, 0.23, 0.23, height, _CREAM)
        mesh.foundation(start, u, v)
        grounds.reserved.append((u, v, math.hypot(depth, width) / 2))

    building(_Site(mesh, members, _FRONT), 24, _club_stand, rng)
    building(_Site(mesh, derby, (-1, 0)), 24, _club_stand, random.Random(1934), True)

    # Leave a gap where the horse circuit crossed the temporary motor track.
    # Unanchored posts and rail sections follow the local height field.
    for offset in (0, 36):
        for x in range(-184, 224, 4):
            a, b = _course(x, offset), _course(x + 4, offset)
            mesh.quad((*a, 1.04), (*a, 1.22), (*b, 1.22), (*b, 1.04), _RAIL)
            mesh.quad(
                (*a, 0),
                (a[0] + 0.13, a[1] + 0.15, 0),
                (a[0] + 0.13, a[1] + 0.15, 1.1),
                (*a, 1.1),
                _RAIL,
            )


def victoria_park(grounds, road, normal):
    """Keep the racecourse open and the shade trees concentrated on its edges."""
    from .adelaide import wall_distances

    mesh, rng = grounds.mesh, random.Random(1882)
    _precinct(grounds, rng)
    left, right = wall_distances(grounds.track)
    walls = np.vstack((road - normal * left[:, None], road + normal * right[:, None]))[::3]
    placement = random.Random(1882)
    planted = []

    def tree(x, y, species=_gum, shrubs=False):
        if any(math.hypot(a - x, b - y) < r + 6 for a, b, r in grounds.reserved):
            return
        if np.min(np.sum((road[::8] - (x, y)) ** 2, axis=1)) < 21**2:
            return
        # Include the reach of the longest branch and the corners of its
        # leaf sprays even where the run-off pushes the wall outwards.
        if np.min(np.sum((walls - (x, y)) ** 2, axis=1)) < 15**2:
            return
        start = len(mesh.faces)
        site = _Site(mesh, (x, y), (0, 1))
        species(site, rng)
        mesh.foundation(start, x, y)
        planted.append((x, y, 6.5))
        if shrubs:
            _understorey(site, rng)

    for y in range(0, 704, 14):
        tree(placement.uniform(1155, 1208), y)
    for y in range(704, 852, 10):
        tree(1186 + (y - 710) * 0.063, y, _bottle)
    for y in range(861, 1200, 16):
        tree(1196 + (y - 710) * 0.063 + placement.uniform(-3, 3), y)
    for x in range(890, 1130, 15):
        tree(x, placement.uniform(1210, 1230))
    for i in range(250, 2950, 11):
        for side in (-1, 1):
            if side < 0 and (650 < i < 1440 or 2690 < i < 2950):
                continue
            tree(*(road[i] + normal[i] * side * placement.uniform(23, 58)), shrubs=i % 4 == 0)
    return planted
