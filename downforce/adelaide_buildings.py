"""East End and Kent Town landmarks in their Grand Prix era.

Compressed frontages for the roadside mesh. Local +Y is the street and
the driver approaches the East Terrace buildings from their -X end.
"""

import math

from .goldstone import INK, IVORY, RED, _parasol, _Site, _spectator

_GLASS = 0x27414B
_TILE = 0xAA4D32
_BRICK = 0x98432E
_STONE = 0xE0C498


def _panel(site, x, y, z, width, height, colour):
    """Flush detail on the street face, without hidden sides or backs."""
    a, b = x - width * 0.5, x + width * 0.5
    p = site.p
    site.mesh.quad(p(a, y, z + height), p(b, y, z + height), p(b, y, z), p(a, y, z), colour)


def _gable(site, x, front, back, z, half, rise, wall, roof):
    """A shallow ridge with a contrasting bargeboard above the window."""
    p = site.p
    q = site.mesh.quad
    a, b = x - half, x + half
    top = z + rise
    y = front - 0.03
    q(p(a, y, z), p(x - 0.06, y, top), p(x + 0.06, y, top), p(b, y, z), wall)
    for l, h, r, k in ((a, z, x, top), (x, top, b, z)):
        q(p(l, back, h), p(r, back, k), p(r, front, k), p(l, front, h), roof)
        q(p(l, front, h), p(r, front, k), p(r, front, k - 0.13), p(l, front, h - 0.13), IVORY)


def _verandah(site, width, bays, label, rng):
    """Cast iron railings, timber sash windows and the first-floor spectators."""
    box = site.box
    dx = width / bays
    box(0, 1.47, 3.84, width, 2.98, 0.31, _STONE)
    box(0, 2.24, 4.15, width - 0.6, 0.65, 0.45, 0x77513A)
    box(0, 2.9, 5.08, width, 0.1, 0.1, INK)
    box(0, 2.9, 4.29, width, 0.08, 0.07, IVORY)
    # The first-floor gallery sits in shade under the deep cornice. Thin
    # cast-iron brackets flank the red and white umbrellas in the road view.
    box(0, 1.53, 7.29, width + 0.42, 3.27, 0.22, 0x69352C)
    box(0, 1.52, 7.51, width + 0.64, 3.42, 0.27, IVORY)
    box(0, 1.44, 7.81, width + 0.45, 3.32, 0.17, _STONE)
    box(0, 1.46, 7.98, width + 0.58, 3.39, 0.11, IVORY)
    p = site.p
    for i in range(bays + 1):
        x = i * dx - width * 0.5
        box(x, 2.82, 0, 0.14, 0.14, 7.3, 0x592B25)
        for z in (3.02, 7.27):
            box(x, 2.82, z - 0.13, 0.31, 0.31, 0.13, IVORY)
            for sign in (-1, 1):
                if not 0 <= i + sign <= bays:
                    continue
                site.mesh.quad(p(x, 2.92, z-0.68), p(x+sign*0.6, 2.92, z-0.10),
                               p(x+sign*0.6, 2.92, z), p(x, 2.92, z-0.52), IVORY)
        if i == bays:
            continue
        for j in range(1, 10):
            _panel(site, x + j * dx * 0.1, 2.9, 4.14, 0.055, 0.96, INK)
        x += dx / 2
        _panel(site, x, 0.03, 0.25, dx * 0.8, 3.22, _GLASS)
        _panel(site, x, 0.03, 4.25, 1.85, 2.99, IVORY)
        _panel(site, x, 0.05, 4.25, 1.5, 2.77, _GLASS)
        _panel(site, x, 0.08, 6.18, 1.55, 0.09, _STONE)
        for shift in (-0.46, 0.46):
            _spectator(
                site,
                x + shift,
                2.37,
                4.6,
                rng.choice((INK, IVORY, RED, 0x3880B1)),
                0xCD9264,
                rng.choice((IVORY, RED, 0x533527)),
                rng,
            )
        box(x, 1.88, 4.15, 0.04, 0.04, 0.85, INK)
        _parasol(site, x, 1.88, 5.0, 0xC83230)
    box(0, 2.86, 3.07, width, 0.2, 1.0, 0x7C2423)
    site.lettering(
        label, (0, 2.99, 3.57), min((width - 0.5) / (6 * len(label)), 0.23), (0, -0.112), IVORY
    )


def stag_hotel(site, rng):
    """The Stag's tiled roof, dormers, corner turret and return balcony."""
    box, p = site.box, site.p
    box(1.5, -1.5, 0, 24.6, 9, 8.25, 0xE8CEAD)
    box(1.5, -1.4, 7.56, 24.85, 9.2, 0.29, _BRICK)
    box(1.5, -1.3, 8.05, 24.95, 9.4, 0.29, IVORY)
    front = _Site(site.mesh, p(1.5, 3, 0)[:2], (site.vx, site.vy))
    end = _Site(site.mesh, p(-10.8, -1.5, 0)[:2], (-site.vy, site.vx))
    _verandah(front, 24.6, 6, "THE STAG HOTEL", rng)
    _verandah(end, 8.8, 2, "STAG", rng)
    box(-12.27, 4.47, 3.84, 2.94, 2.94, 0.31, _STONE)
    box(-13.61, 5.81, 0, 0.15, 0.15, 5.23, INK)
    for z in (4.26, 5.08):
        box(-13.65, 4.47, z, 0.1, 2.94, 0.09, INK)
        box(-12.27, 5.83, z, 2.94, 0.1, 0.09, INK)

    def eaves(x, y, z):
        return [p(1.5 + i * x, -1.3 + j * y, z) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    ridge = eaves(10.6, 2.55, 11.1)
    site.mesh.rings(eaves(12.45, 4.7, 8.34), ridge, _TILE)
    site.mesh.quad(*ridge, 0x853728)
    for face, centres in ((front, (-10, -5, 0, 5)), (end, (0,))):
        for x in centres:
            face.box(x, -0.84, 8.16, 2.15, 2.16, 1.78, IVORY)
            _panel(face, x, 0.27, 8.4, 1.46, 1.34, _GLASS)
            _panel(face, x, 0.29, 8.4, 0.095, 1.34, IVORY)
            _gable(face, x, 0.33, -1.92, 9.94, 1.25, 0.87, _STONE, _BRICK)
    for x in (-7.6, 5.35):
        box(x, -2.4, 10.7, 1.11, 1.34, 1.81, _BRICK)
        box(x, -2.4, 12.36, 1.41, 1.64, 0.26, IVORY)
        box(x, -2.4, 12.62, 0.84, 1.09, 0.29, _BRICK)

    def octagon(r, z):
        return [
            p(11 + r * math.cos(i * math.pi / 4), 1.1 + r * math.sin(i * math.pi / 4), z)
            for i in range(8)
        ]

    site.mesh.rings(octagon(2.26, 8.29), octagon(2.26, 10.4), IVORY)
    site.mesh.rings(octagon(2.26, 10.4), octagon(2.42, 10.8), _STONE)
    site.mesh.rings(octagon(2.42, 10.8), octagon(0.25, 12.78), _BRICK)
    for a in (math.pi / 8, 3 * math.pi / 8, 5 * math.pi / 8, 7 * math.pi / 8):
        x, y = math.cos(a), math.sin(a)
        window = _Site(
            site.mesh,
            p(11 + 2.11 * x, 1.1 + 2.11 * y, 0)[:2],
            (x * site.vy + y * site.vx, -x * site.vx + y * site.vy),
        )
        _panel(window, 0, 0, 8.64, 1.16, 1.54, _BRICK)
        _panel(window, 0, 0.02, 8.74, 0.95, 1.34, _GLASS)
    box(11, 1.1, 12.72, 0.47, 0.47, 0.27, IVORY)


def _arch(site, x, y, z, radius, trim, colour, steps=6):
    """Semicircular head above a window or entrance, with a stone surround."""
    p = site.p
    for i in range(steps):
        a, b = math.pi * i / steps, math.pi * (i + 1) / steps
        l, r = math.cos(b), math.cos(a)
        u, v = max(0.01, math.sin(b)), max(0.01, math.sin(a))
        outer = radius + trim
        left = p(x + radius * l, y, z + radius * u)
        right = p(x + radius * r, y, z + radius * v)
        site.mesh.quad(left, right, p(x + radius * r, y, z), p(x + radius * l, y, z), colour)
        site.mesh.quad(
            p(x + outer * l, y, z + outer * u),
            p(x + outer * r, y, z + outer * v),
            right,
            left,
            IVORY,
        )


def market(site, rng):
    """Former Adelaide Fruit and Produce Exchange, East Terrace entrance."""
    box = site.box
    box(0, -1.5, 0, 27.8, 9, 7.63, _BRICK)
    box(0, -1.32, 7.51, 27.98, 9.36, 0.26, _STONE)
    box(0, 3.28, 0, 7.8, 0.68, 8.11, _BRICK)
    end = _Site(site.mesh, site.p(-13.9, -1.5, 0)[:2], (-site.vy, site.vx))
    for x in (-2.83, 0, 2.83):
        _panel(end, x, 0.03, 0.16, 2.26, 3.14, _GLASS)
        _panel(end, x, 0.03, 4.65, 1.8, 1.48, _GLASS)
        _arch(end, x, 0.03, 6.13, 0.9, 0.16, _GLASS)
    _panel(end, 0, 0.03, 3.52, 9, 0.96, _STONE)
    end.lettering("EXCHANGE", (0, 0.06, 4), 0.167, (0, -0.098), _BRICK)
    _gable(site, 0, 3.74, -5.74, 8.11, 4.14, 1.77, _STONE, _TILE)
    _panel(site, 0, 3.65, 0, 5.9, 4.38, 0x302B28)
    _arch(site, 0, 3.65, 4.38, 2.95, 0.48, 0x302B28, 12)
    box(0, 3.76, 7.02, 0.62, 0.28, 1, IVORY)
    for side, name in ((-1, "FRUIT AND"), (1, "PRODUCE")):
        x = side * 8.9
        box(x, 3.14, 3.52, 9.94, 0.44, 0.96, _STONE)
        site.lettering(name, (x, 3.39, 4), 0.163, (0, -0.097), _BRICK)
        box(x, 4.4, 3.3, 9.95, 2.95, 0.25, _TILE)
        for dx in (-4.65, 0, 4.65):
            box(x + dx, 5.62, 0, 0.12, 0.12, 3.3, INK)
        for dx in (-3, 0, 3):
            window = rng.choice((_GLASS, 0x3D5960))
            _panel(site, x + dx, 3.04, 0.16, 2.83, 3.14, window)
            _panel(site, x + dx, 3.04, 4.65, 1.8, 1.48, window)
            _arch(site, x + dx, 3.04, 6.13, 0.9, 0.16, window)
            _panel(site, x + dx, 3.06, 4.65, 0.08, 1.48, IVORY)
        for dx in (3.33, 13.3):
            box(side * dx, 3.36, 0, 0.63, 0.9, 8.28, _STONE)
            box(side * dx, 3.56, 7.92, 0.98, 0.8, 0.31, IVORY)
            box(side * dx, 3.56, 8.28, 0.42, 0.42, 0.58, _STONE)
        _panel(site, side * 1.57, 3.7, 0, 0.11, 4.9, 0x5B5045)


def brewery(site, rng):
    """Kent Town's stone frontage and malt silos before the residential conversion."""
    box, p = site.box, site.p
    box(0, 2.45, 0, 27.8, 6.6, 5.63, 0x71564D)
    _gable(site, 0, 5.83, -0.84, 5.63, 13.95, 2.39, 0x79584D, 0x92887C)
    # Pick out the stonework on the shaded face, especially the pier caps
    # and the sills that pass just above the driver's eye line at the bend.
    for x in (-13.73, -11.3, -8.3, -5.3, 5.3, 8.3, 11.3, 13.73):
        box(x, 5.8, 0, 0.32, 0.29, 5.38, 0xA28069)
        box(x, 5.87, 5.16, 0.5, 0.37, 0.26, _STONE)
    box(0, 5.84, 5.38, 28, 0.36, 0.24, _STONE)
    for side in (-1, 1):
        box(side * 8.37, 5.91, 0.61, 11.1, 0.34, 0.21, _STONE)
        box(side * 13.95, 2.46, 5.38, 0.29, 6.82, 0.24, _STONE)
    end = _Site(site.mesh, p(-13.9, 2.45, 0)[:2], (-site.vy, site.vx))
    for x in (-1.49, 1.49):
        _panel(end, x, 0.03, 0.8, 1.54, 2.99, _GLASS)
        _arch(end, x, 0.03, 3.79, 0.77, 0.17, _GLASS)
        _panel(end, x, 0.05, 0.8, 0.08, 3.73, _STONE)
    for x in (-12.8, -9.8, -6.8, -3.8, 3.8, 6.8, 9.8, 12.8):
        window = rng.choice((_GLASS, 0x313534))
        _panel(site, x, 5.79, 0.8, 1.54, 2.99, window)
        _arch(site, x, 5.79, 3.79, 0.77, 0.17, window)
        _panel(site, x, 5.81, 0.8, 0.08, 3.73, _STONE)
    _panel(site, 0, 5.79, 0, 3.18, 4.18, 0x342D2A)
    for x in (-2.24, 2.24):
        box(x, 5.68, 0, 0.64, 0.49, 5.03, _STONE)
    box(0, 5.69, 4.87, 5.73, 0.6, 0.54, IVORY)
    _gable(site, 0, 5.97, 5.27, 5.41, 2.88, 1.37, _STONE, _BRICK)
    for x in (-8.64, -4.32, 0, 4.32, 8.64):
        base = [
            p(x + math.cos(j * math.pi / 6) * 2.15, -3.35 + math.sin(j * math.pi / 6) * 2.15, 0)
            for j in range(12)
        ]
        rim = [(a, b, 13.86) for a, b, _ in base]
        # The brewery faces away from the sun. A darker return between the
        # vessels preserves the round profile even in the broad shadow.
        for j in range(12):
            colour = (0x7E6656, 0x9A8372, 0xBDA693, 0xBDA693, 0x9A8372, 0x7E6656)[j % 6]
            site.mesh.quad(base[j], base[(j + 1) % 12], rim[(j + 1) % 12], rim[j], colour)
    box(0, -3.36, 13.86, 21.86, 4.75, 0.38, _STONE)
    box(0, -3.36, 14.24, 19.6, 3.16, 1.49, 0x746154)
    for x in range(-8, 9, 2):
        _panel(site, x, -1.74, 14.59, 1.5, 0.67, _GLASS)
    box(0, -3.36, 15.73, 20.02, 3.66, 0.25, 0xB0AAA2)
    box(0, -1.06, 9.91, 21.78, 0.34, 2.88, 0x6F5242)
    site.lettering("KENT TOWN", (0, -0.86, 11.39), 0.343, (0, -0.304), IVORY)
    for z in (9.8, 12.76):
        box(0, -1.01, z, 22, 0.55, 0.16, _STONE)
