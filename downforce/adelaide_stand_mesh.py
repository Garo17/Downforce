"""Raked temporary stands, hospitality tents and the pit straight gallery."""

import math
import random
from itertools import pairwise

import numpy as np

from .adelaide import BLUE, GOLD, RED
from .adelaide_cranes import beam
from .adelaide_grandstands import (
    FRONT,
    GALLERY_GOLD,
    STAIR_RUN,
    TREAD,
    gallery_colour,
    plan,
    seat_colour,
    seats_per_block,
)
from .adelaide_hospitality import curtain, pavilion, viewing_rail
from .adelaide_pits import _fan, _panel
from .goldstone import _Site
from .spectators import sections

_RAIL = 0xFFF9E6
_STEEL = 0xA4B4BA
_FRAME = 0x62717B
_SHADE = 0x304251
_DECK = 0x8F999D
_RISE = 0.51
_FIRST = 1.53


def _brace(site, a, b):
    """Galvanised flats crossed between the scaffold uprights."""
    p = site.p
    x, y, z = a
    u, v, w = b
    site.mesh.quad(p(x, y, z), p(u, v, w), p(u, v, w + 0.12), p(x, y, z + 0.12), _STEEL, 0.2)


def _frame(site, bank, bays, top):
    box, rear = site.box, bank.rear
    mid = (FRONT + rear) / 2
    waist = (_FIRST + top) / 2 - 0.23
    # The main stand was hung on a denser scaffold than the smaller decks.
    divisions = 4 if bank.style == "pit" else 2
    posts = [a + (b - a) * j / divisions for a, b in pairwise(bays) for j in range(divisions)]
    posts.append(bays[-1])
    posts[0] += 0.09
    posts[-1] -= 0.09
    for x in posts:
        box(x, rear, 0, 0.16, 0.17, top + 1.13, _FRAME, 0.18)
        box(x, mid, 0, 0.15, 0.15, waist, _FRAME)
        box(x, FRONT - 0.09, 0, 0.15, 0.15, _FIRST, _FRAME)
        beam(site, (x, FRONT, _FIRST - 0.43), (x, rear, top - 0.14), 0.16, _FRAME, depth=0.24)
    for a, b in pairwise(posts):
        _brace(site, (a, rear, 0.24), (b, rear, top - 0.32))
        _brace(site, (b, rear - 0.055, 0.24), (a, rear - 0.055, top - 0.32))
    for height in (0.24, waist, top - 0.19):
        box(0, rear, height, bank.width, 0.14, 0.13, _STEEL)
    for height in (0.54, 1.08):
        box(0, rear, top + height, bank.width, 0.07, 0.07, _RAIL)
    for x in (posts[0], posts[-1]):
        for a, b, z, h in ((FRONT, mid, _FIRST, waist), (mid, rear, waist, top)):
            _brace(site, (x, a, 0.22), (x, b, h - 0.34))
            _brace(site, (x + 0.044, b, 0.22), (x + 0.044, a, z - 0.34))
        # Boxed stringer along the exposed ends of the stair treads.
        beam(site, (x, FRONT, _FIRST - 0.17), (x, rear, top + 0.18), 0.19, _STEEL, depth=0.39)


def _stairs(site, x, y, bottom, steps, run, rise, *, entrance=False):
    """The first riser of an entrance sits directly on the turf."""
    p, q = site.p, site.mesh.quad
    a, b = x - 0.54, x + 0.54
    for j in range(steps):
        v = y - run * j
        z = bottom + (j + 1) * rise
        q(p(a, v - run, z), p(b, v - run, z), p(b, v, z), p(a, v, z), 0xD2CBC0)
        foot = 0 if entrance and j == 0 else z - rise
        _panel(site, x, v, foot, 1.08, z - foot, _FRAME)
        _panel(site, x, v + 0.008, z - 0.044, 1.08, 0.044, GOLD)


def _entry_drops(site, first, bays, terrain):
    """Match the deck's highest footing to the ground at each stair landing."""
    if terrain is None:
        return dict.fromkeys(bays[1:-1], 0)
    xyz = np.asarray(site.mesh.faces[first:], dtype="f4").reshape(-1, 3)
    feet = xyz[xyz[:, 2] == 0, :2]
    landings = {x: terrain.sample(*site.p(x, FRONT + STAIR_RUN, 0)[:2]) for x in bays[1:-1]}
    level = max(terrain.sample(site.ox, site.oy), terrain.sample(*feet.T).max(), *landings.values())
    return {x: level - height for x, height in landings.items()}


def _gangways(site, bank, bays, top, drops):
    rear, box = bank.rear, site.box
    for i, x in enumerate(bays):
        end = i in (0, len(bays) - 1)
        if end:
            x *= 1 - 0.16 / bank.width
        else:
            # A short flight from the public walkway feeds each aisle.
            drop = drops[x]
            steps = round((_FIRST + drop) / 0.18)
            toe = FRONT + STAIR_RUN
            _stairs(
                site,
                x,
                toe,
                -drop,
                steps,
                STAIR_RUN / steps,
                (_FIRST + drop) / steps,
                entrance=True,
            )
            for edge in (x - 0.56, x + 0.56):
                beam(
                    site,
                    (edge, toe, 0.10 - drop),
                    (edge, FRONT, _FIRST - 0.06),
                    0.09,
                    _FRAME,
                    depth=0.18,
                )
                box(edge, toe - 0.05, 0, 0.065, 0.065, 1.14 - drop, _RAIL)
                beam(
                    site, (edge, toe - 0.05, 1.1 - drop), (edge, FRONT, _FIRST + 0.96), 0.065, _RAIL
                )
                box(edge, FRONT, _FIRST, 0.065, 0.065, 0.99, _RAIL)
            for row in range(bank.rows - 1):
                y = FRONT - TREAD * row
                _stairs(site, x, y - TREAD / 3, _FIRST + row * _RISE, 2, TREAD / 3, _RISE / 3)
        # The sloping rail runs along one side of each clear gangway.
        rail = x if end else x + 0.56
        for j in range(0 if end else 2, bank.rows, 2):
            box(rail, FRONT - j * TREAD, _FIRST + j * _RISE, 0.064, 0.064, 1.03, _RAIL)
        for h in (0.52, 1.0) if end else (1.0,):
            beam(site, (rail, FRONT, _FIRST + h), (rail, rear + TREAD, top + h), 0.066, _RAIL)
            box(rail, rear + TREAD / 2, top + h - 0.033, 0.066, TREAD, 0.066, _RAIL)
        if not end:
            box(rail, rear, top, 0.065, 0.065, 1.07, _RAIL)


def _seating(site, bank, bays, rng):
    p, q = site.p, site.mesh.quad
    span = bays[1] - bays[0]
    count = seats_per_block(span)
    centres = [(a + b) / 2 for a, b in pairwise(bays)]
    flags = sections(
        site,
        bank.rows - (2 if bank.roof else 0),
        [[(x, i) for i in range(2, count - 2)] for x in centres],
        local=True,
    )
    for row in range(bank.rows):
        y, z = FRONT - row * TREAD, _FIRST + row * _RISE
        a, b = bays[0], bays[-1]
        q(p(a, y - TREAD, z), p(b, y - TREAD, z), p(b, y, z), p(a, y, z), _DECK)
        if row:
            _panel(site, 0, y, z - _RISE, bank.width, _RISE, _SHADE)
        for bay, x in enumerate(centres):
            # Folded aluminium bench. A rolled front lip and a recessed
            # channel leave the floor visible underneath each row.
            a, b = x - span / 2 + 0.65, x + span / 2 - 0.65
            ink = seat_colour(bank, bay, row)
            q(
                p(a, y - 0.88, z + 0.35),
                p(b, y - 0.88, z + 0.35),
                p(b, y - 0.42, z + 0.35),
                p(a, y - 0.42, z + 0.35),
                ink,
            )
            _panel(site, x, y - 0.42, z + 0.24, span - 1.3, 0.11, ink)
            _panel(site, x, y - 0.67, z, span - 1.3, 0.35, _SHADE)
            individual = bank.style in ("pit", "gold", "chicane")
            if not individual and bank.style != "bronze":
                q(
                    p(a, y - 0.88, z + 0.34),
                    p(b, y - 0.88, z + 0.34),
                    p(b, y - 0.93, z + 0.69),
                    p(a, y - 0.93, z + 0.69),
                    ink,
                )
            for i in range(count):
                centre = x + (i - (count - 1) / 2) * 0.76
                if individual:
                    # Tapered moulded backs with daylight between seats.
                    q(
                        p(centre - 0.26, y - 0.94, z + 0.76),
                        p(centre + 0.26, y - 0.94, z + 0.76),
                        p(centre + 0.31, y - 0.87, z + 0.35),
                        p(centre - 0.31, y - 0.87, z + 0.35),
                        ink,
                    )
                if rng.random() < 0.96:
                    _fan(site, rng, centre, y - 0.64, z + 0.435, flag=flags.get((row, (x, i))))


def _front(site, bank, bays):
    box = site.box
    for a, b in pairwise(bays):
        x, w = (a + b) / 2, b - a - 1.12
        box(x, FRONT - 0.09, _FIRST - 0.27, w, 0.22, 0.27, _FRAME)
        for dx in (-w / 2, -w / 4, 0, w / 4, w / 2):
            box(x + dx, FRONT, _FIRST - 0.31, 0.065, 0.065, 1.31, _STEEL)
        for h in (0.33, 0.65, 0.95):
            box(x, FRONT, _FIRST + h, w, 0.07, 0.055, _RAIL)
        if bank.style == "pit":
            _panel(site, a + 1.22, FRONT + 0.04, _FIRST + 0.53, 0.82, 0.28, GALLERY_GOLD)
        if bank.style == "corporate":
            viewing_rail(site, x, w, _FIRST, bank.trim, a != bays[0])


def _roof(site, bank, bays, top):
    box, p, q = site.box, site.p, site.mesh.quad
    rear = bank.back_eave
    front = bank.eave
    h = top + 2.54
    for x in bays:
        end = x in (bays[0], bays[-1])
        right_end = x == bays[-1]
        x = x - math.copysign(0.09, x) if end else x + 0.56
        box(x, bank.rear, top, 0.15, 0.15, 2.54, _FRAME)
        y = front - 0.53
        base = _FIRST + int((FRONT - y) / TREAD) * _RISE
        box(x, y, base, 0.13, 0.13, h - base, _FRAME)
        if bank.style == "corporate":
            # Draw back towards the handrail, leaving the open aisle clear.
            curtain(site, x, y + 0.04, top + 0.53, h, -1 if right_end else 1, bank.trim)
        box(x, (rear + front) / 2, h - 0.17, 0.14, front - rear, 0.17, _STEEL)
        for v, d in ((y, -1), (bank.rear, 1)):
            beam(site, (x, v, h - 1.03), (x, v + d * 1.12, h - 0.11), 0.105, _STEEL)
    box(0, rear, h - 0.32, bank.width, 0.16, 0.32, _STEEL)
    if bank.style == "pit":
        # The archive shows broad blocks of green and amber across the shallow canopy.
        ridge = (front + rear) / 2
        rise = 0.22
        for bay, (left, right) in enumerate(pairwise(bays)):
            x = (left + right) / 2
            width = right - left
            colour = gallery_colour(bank, bay)
            for y, (a, b) in ((front, (right, left)), (rear, (left, right))):
                q(p(a, y, h), p(b, y, h), p(b, ridge, h + rise), p(a, ridge, h + rise), colour)
                box(x, y - 0.018, h - 0.16, width, 0.12, 0.16, colour)
                for j in range(1, 8):
                    seam = left + j * width / 8
                    beam(site, (seam, y, h), (seam, ridge, h + rise), 0.042, colour)
            box(x, ridge, h + rise - 0.04, width, 0.19, 0.08, colour)
            # Pale rail panels and narrow uprights below the roof leave views through the deck.
            for j in range(4):
                u = left + (j + 0.5) * width / 4
                box(u, rear + 0.05, top + 0.1, width / 4 - 0.12, 0.12, 0.64, _RAIL)
                box(u, rear + 0.06, top + 0.74, 0.09, 0.09, h - top - 0.74, _STEEL)
        box(0, front + 0.045, h - 0.20, bank.width, 0.045, 0.055, _STEEL)
    else:
        pavilion(site, bank, top, h)


def _rear_access(site, bank, top):
    """A pair of scaffold flights leading into the deck from behind."""
    rear = bank.rear
    cx, cy, _ = site.p(0, rear - 1.75, 0)
    # The stairs run along the stand and turn on a landing at mid-height.
    stairs = _Site(site.mesh, (cx, cy), (-site.vy, site.vx))
    steps = round(top / 0.37)
    tread = 0.29
    run = steps * tread
    for x, direction, z in ((-0.61, 1, 0), (0.61, -1, top / 2)):
        vx, vy = direction * stairs.vx, direction * stairs.vy
        flight = _Site(site.mesh, stairs.p(x, 0, 0)[:2], (vx, vy))
        _stairs(flight, 0, run / 2, z, steps, tread, top / (2 * steps), entrance=z == 0)
        for edge in (-0.55, 0.55):
            beam(flight, (edge, run / 2, z + 0.10), (edge, -run / 2, z + top / 2), 0.09, _FRAME)
            beam(flight, (edge, run / 2, z + 1.0), (edge, -run / 2, z + top / 2 + 1.0), 0.07, _RAIL)
            for j in (0, steps // 2, steps):
                flight.box(edge, run / 2 - j * tread, z + j * top / (2 * steps), 0.07, 0.07, 1, _RAIL)
    stairs.box(0, -run / 2 - 0.55, top / 2 - 0.16, 2.4, 1.1, 0.16, _DECK)
    stairs.box(0, -run / 2 - 1.03, top / 2 + 0.92, 2.4, 0.085, 0.07, _RAIL)
    sx = -run / 2 - 0.55
    site.box(sx, rear - 1.15, top - 0.16, 1.1, 2.3, 0.16, _DECK)
    for x in (-0.52, 0.52):
        site.box(sx + x, rear - 1.15, top + 0.92, 0.075, 2.3, 0.07, _RAIL)
    for x, h in ((-run / 2 - 1.03, top), (run / 2 + 1.03, top / 2)):
        for y in (rear - 0.63, rear - 2.87):
            site.box(x, y, 0, 0.13, 0.13, h, _FRAME)


def draw_bank(mesh, bank, terrain=None):
    """Lay out the deck and attach the crowd to the same level foundation."""
    site = _Site(mesh, (bank.x, bank.y), (bank.vx, bank.vy))
    first = len(mesh.faces)
    if mesh.grandstands is not None:
        mesh.grandstands.append((bank.x, bank.y))
    bays = bank.bays
    top = _FIRST + (bank.rows - 1) * _RISE
    _frame(site, bank, bays, top)
    _front(site, bank, bays)
    if bank.roof:
        _roof(site, bank, bays, top)
        if bank.style == "pit":
            _rear_access(site, bank, top)
    elif bank.style in ("gold", "chicane"):
        for i, x in enumerate(bays):
            site.flag(x * 0.91 - 1.05, bank.rear - 0.22, top + 4.65, (RED, BLUE, GOLD, BLUE)[i])
    drops = _entry_drops(site, first, bays, terrain)
    _gangways(site, bank, bays, top, drops)
    _seating(site, bank, bays, random.Random(bank.code))
    mesh.foundation(first, bank.x, bank.y)


def build_grandstands(grounds, terrain=None):
    for bank in plan(grounds.track):
        draw_bank(grounds.mesh, bank, terrain)
        # Cover the footprint in short sections, including a pedestrian
        # aisle around the entrance stairs. This also leaves room for the
        # spread of the gums beside the back row.
        depth = FRONT - bank.rear
        count = math.ceil(bank.width / 8)
        span = bank.width / count
        radius = math.hypot(span, depth) / 2 + STAIR_RUN + 1
        site = _Site(grounds.mesh, (bank.x, bank.y), (bank.vx, bank.vy))
        for i in range(count):
            u, v, _ = site.p((i + 0.5) * span - bank.width / 2, FRONT - depth / 2, 0)
            grounds.reserved.append((u, v, radius))
