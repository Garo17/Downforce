"""Animated overhead pit camera. All positions are in the 914 x 434 view.

The animation is sampled from the actual pit clock, so changing simulation
speed, pausing, or switching between cars never advances a separate timeline.
"""

from functools import lru_cache
from itertools import pairwise
from math import pi, radians, sin
from random import Random
from typing import NamedTuple

import numpy as np
import pygame as pg

from . import graphics, wheel_jam
from .car_art import FRONT_WING_CENTRE, REAR_WING_CENTRE, draw_car, draw_wing_assembly
from .catgirl_faces import PORTRAITS as CATGIRLS
from .crew_rig import PETITE, STANDARD
from .damage import (
    ENGINE_JOBS,
    HYDRAULIC_JOBS,
    IGNITION_JOBS,
    REPAIR_TIME,
    STEERING_JOBS,
    WING_JOBS,
)
from .draw import DARK, GOLD, WHITE, flag, text
from .identity import current
from .maid_heads import PORTRAITS as MAIDS
from .schoolgirl_heads import PORTRAITS as SCHOOLGIRLS
from .stint import TYRES, WET
from .strategy import service_time, tyre_seconds

V = pg.Vector2
W, H = 914, 434
CX, CY, SCALE = 411, 211, 100
CREAM = (245, 236, 206)
DUST = (117, 110, 88)
JADE = (122, 231, 185)
INK = (26, 32, 32)
STEEL = (149, 160, 151)
BRASS = (221, 156, 67)
PAINTS = (
    ((9, 55, 49), (17, 102, 85), (47, 145, 122)),
    ((112, 35, 20), (187, 54, 31), (239, 87, 48)),
    ((22, 47, 87), (32, 83, 149), (69, 136, 193)),
)
_FACTORY = (
    PAINTS[0],
    ((57, 27, 71), (112, 59, 137), (156, 99, 187)),
    ((115, 48, 8), (183, 89, 12), (238, 144, 39)),
    ((33, 40, 43), (67, 81, 91), (114, 126, 140)),
)
STRIPES = (CREAM, GOLD, (240, 79, 45), (74, 193, 255))
NAVY = (32, 39, 64)
COTTON = (222, 219, 223)
THREAD = (250, 245, 234)
MAID_LINEN = (250, 245, 245)
MAID_FOLD = (224, 214, 229)
_WING_RELEASE, _WING_SEAT = 0.18, 0.88
_TYRE_BAYS = (362, 520)
_STAGING_TASKS = {"fetch": "FETCHING TYRES", "ready": "TYRES READY", "return": "RETURNING SET"}
_JAM_TASKS = {
    "retry": "RETRYING NUT",
    "decision": "JAMMED WHEEL",
    "fetch": "FETCH BACKUP GUN",
    "backup": "USING BACKUP GUN",
    "release": "SECURING WHEEL",
}


def _ease(t, begin, end):
    x = min(1, max(0, (t - begin) / (end - begin)))
    return x * x * (3 - 2 * x)


class _Shoe(NamedTuple):
    heel: pg.Vector2
    forward: pg.Vector2
    lift: float = 0


def _stance(centre, forward, crew):
    side = forward.rotate(90)
    width, depth = (22, 24) if crew == "maids" else (13, 19)
    return tuple(
        _Shoe(centre + side * side_sign * width - forward * (depth + side_sign * 4), forward)
        for side_sign in (-1, 1)
    )


def _footwork(p, marks, forward, crew):
    """Sample a sequence of steps. Each shoe rests at its last world-space mark."""
    for (start, here, _), (end, there, steps) in pairwise(marks):
        if p <= end:
            break
    if not steps:
        return here, _stance(here, forward, crew)
    travel = _ease(p, start, end)
    stride = (p - start) / (end - start) * steps
    shoes = list(_stance(here, forward, crew))
    support = V()
    across = forward.rotate(90)
    direction = there - here
    sidestep = steps % 2 == 0 and abs(direction.dot(across)) > 1.25 * abs(direction.dot(forward))
    lead = int(sidestep and direction.dot(across) > 0)
    for i in range(steps):
        side = (i + lead) % 2
        # The lead foot opens a lateral step, and the trailing foot closes
        # that same step. Both reach the next mark without crossing ankles.
        fraction = (i // 2 + 1) / (steps // 2) if sidestep else min(1, (i + 1) / (steps - 1))
        target = _stance(here.lerp(there, fraction), forward, crew)[side]
        if stride < i + 1:
            swing = _ease(stride - i, 0.12, 0.86)
            lift = sin(pi * swing)
            old = shoes[side]
            heel = old.heel.lerp(target.heel, swing)
            heel += across * (2 * lift * (2 * side - 1))
            shoes[side] = _Shoe(heel, forward, lift)
            support = across * (3.5 * lift * (1 - 2 * side))
            break
        shoes[side] = target
    return here.lerp(there, travel) + support, shoes


def _drum(surface, x, y, red):
    pg.draw.circle(surface, DUST, (x + 7, y + 8), 28)
    for radius, ink in ((28, INK), (27, STEEL), (25, red), (22, (101, 40, 27)), (20, red)):
        pg.draw.circle(surface, ink, (x, y), radius)
    pg.draw.arc(surface, CREAM, (x - 25, y - 25, 50, 50), 1.7, 3.0, 2)
    for delta, r in ((-12, 6), (13, 4)):
        pt = (x + delta, y - 6)
        pg.draw.circle(surface, INK, pt, r)
        pg.draw.circle(surface, STEEL, pt, r - 2)
        pg.draw.line(surface, INK, (pt[0] - 2, pt[1] - 1), (pt[0] + 1, pt[1] + 1), 1)
    pg.draw.line(surface, CREAM, (x - 17, y + 6), (x + 16, y + 6), 4)


def _tools(dst, x, y):
    pg.draw.rect(dst, DUST, (x + 5, y + 5, 95, 52), border_radius=3)
    for side in (x + 6, x + 77):
        pg.draw.rect(dst, INK, (side, y - 4, 12, 60), border_radius=3)
    pg.draw.rect(dst, (97, 43, 28), (x, y, 95, 52), border_radius=2)
    pg.draw.rect(dst, (185, 59, 33), (x + 1, y + 1, 92, 48))
    pg.draw.rect(dst, (65, 54, 43), (x + 5, y + 5, 85, 37))
    for i in range(5):
        px, py = x + 13 + i * 12, y + 9 + i
        pg.draw.line(dst, STEEL, (px, py), (px + 4, y + 35), 3)
        for pos in ((px, py), (px + 4, y + 35)):
            pg.draw.circle(dst, CREAM, pos, 4)
            pg.draw.circle(dst, INK, pos, 2)
    for i in range(4):
        pg.draw.circle(dst, STEEL, (x + 80, y + 11 + i * 8), 4)
        pg.draw.circle(dst, INK, (x + 80, y + 11 + i * 8), 2)
    pg.draw.line(dst, STEEL, (x + 34, y + 46), (x + 61, y + 46), 2)


@lru_cache(maxsize=3)
def _apron(team, name, palette):
    """One static, mottled concrete apron per team, lit from upper left."""
    dst = pg.Surface((W, H))
    deep, paint, light = palette
    rng = Random(1967)
    dst.fill((173, 164, 141))
    for x in range(-91, W, 203):
        for y in (20, 204):
            shade = rng.randrange(-4, 5)
            pg.draw.rect(dst, tuple(n + shade for n in (176, 169, 149)), (x, y, 201, 182))
            pg.draw.line(dst, (128, 122, 105), (x - 1, y), (x - 1, y + 184))
            pg.draw.line(dst, (205, 194, 173), (x, y), (x + 200, y))
    # Sweeps of tyre rubber and the smaller oil patches left by the transaxle.
    for row in (CY - 72, CY + 72):
        for _ in range(38):
            y = rng.randint(row - 15, row + 15)
            start = rng.randrange(-120, 690)
            pg.draw.line(
                dst,
                rng.choice(((153, 145, 127), (167, 159, 139), (139, 133, 116))),
                (start, y),
                (start + rng.randrange(36, 340), y + rng.choice((-1, 0, 1))),
            )
    for _ in range(115):
        x = rng.gauss(CX - 110, 33)
        y = rng.gauss(CY + 7, 11)
        pg.draw.circle(
            dst,
            rng.choice((DUST, (145, 141, 124), (160, 151, 132))),
            (x, y),
            rng.choice((1, 1, 2, 5)),
        )
    for x, dx in ((182, 1), (705, -1)):
        for y, dy in ((108, 1), (315, -1)):
            pg.draw.lines(dst, CREAM, False, ((x + dx * 81, y), (x, y), (x, y + dy * 50)), 6)
    for y in (103, 320):
        pg.draw.line(dst, (236, 182, 80), (553, y - 13), (553, y + 12), 5)
        pg.draw.line(dst, (236, 182, 80), (516, y), (589, y), 4)
    for x in (66, 809):
        for j in range(2):
            p = x + j * 24
            pg.draw.lines(
                dst, (235, 224, 187), False, ((p, CY - 29), (p + 19, CY), (p, CY + 29)), 7
            )
    for _ in range(1800):
        x, y = rng.randrange(W), rng.randrange(50, 380)
        pg.draw.line(
            dst,
            rng.choice(((173, 164, 141), (159, 152, 135))),
            (x, y),
            (x + rng.randrange(1, 4), y),
        )
    noise = np.random.default_rng(1967).normal(0, 5.2, (W, H, 1)).astype(np.int16)
    rgb = pg.surfarray.pixels3d(dst)
    rgb[:] = np.clip(rgb + noise, 0, 255)
    del rgb
    # Enamel fascia, corrugated shutters and shadows from the pit parapet.
    pg.draw.rect(dst, (75, 72, 61), (0, 0, W, 52))
    pg.draw.rect(dst, deep, (0, 0, W, 43))
    for x in range(0, W, 12):
        pg.draw.rect(dst, paint, (x, 0, 10, 40))
        pg.draw.line(dst, light, (x, 0), (x, 38))
    pg.draw.rect(dst, INK, (0, 39, W, 5))
    pg.draw.rect(dst, BRASS, (0, 35, W, 4))
    pg.draw.rect(dst, deep, (292, 0, 330, 42))
    pg.draw.rect(dst, paint, (296, 0, 322, 38))
    for x in (306, 608):
        for y in (7, 30):
            pg.draw.circle(dst, INK, (x, y), 3)
            pg.draw.circle(dst, STEEL, (x - 1, y - 1), 2)
    text(dst, name.upper(), 457, 19, 26, "title", WHITE, "center", 267, 3)
    for x in (224, 636):
        flag(dst, x, 6, CREAM, 9, deep)
    for x in (0, 777):
        pg.draw.rect(dst, deep, (x, 0, 137, 40))
        text(
            dst,
            "GP1" if x == 0 else f"BOX  0{team + 1}",
            x + 68,
            20,
            21,
            "code",
            CREAM,
            "center",
            127,
            2,
        )
    _drum(dst, 72, 89, (181, 53, 33))
    _drum(dst, 135, 89, (202, 91, 39))
    _tools(dst, 762, 308)
    for x in (56, 94, 132, 767, 805, 843):
        pg.draw.rect(dst, DUST, (x + 3, 328 if x < 200 else 67, 31, 43), border_radius=5)
        pg.draw.rect(dst, deep, (x, 325 if x < 200 else 64, 31, 43), border_radius=5)
        top = 325 if x < 200 else 64
        pg.draw.rect(dst, paint, (x + 2, top + 2, 26, 37), border_radius=4)
        pg.draw.rect(dst, BRASS, (x + 4, top + 4, 22, 8), border_radius=3)
        pg.draw.rect(dst, INK, (x + 8, top + 6, 14, 4), border_radius=2)
        pg.draw.line(dst, light, (x + 6, top + 18), (x + 23, top + 34), 3)
        pg.draw.line(dst, light, (x + 6, top + 34), (x + 23, top + 18), 3)
    for x in range(0, W, 34):
        pg.draw.rect(dst, CREAM if x % 68 else (170, 55, 32), (x, 375, 34, 6))
    return pg.transform.scale(dst, (2 * W, 2 * H))


# The moving crew, hoses and wheel tools are drawn at twice the camera scale.
def _disc(s, colour, pos, r):
    pg.draw.circle(s, colour, V(pos) * 2, round(2 * r))


def _rod(s, colour, start, end, w):
    pg.draw.line(s, colour, V(start) * 2, V(end) * 2, round(2 * w))
    _disc(s, colour, start, w / 2)
    _disc(s, colour, end, w / 2)


def _polygon(s, colour, *points):
    pg.draw.polygon(s, colour, [point * 2 for point in points])


def _crew_head(s, head, forward, side, crew, role):
    cat = crew == "catgirls"
    portrait = (CATGIRLS if cat else SCHOOLGIRLS)[role]
    skin, hair, shade, light = (pg.Color(f"#{value:06x}") for value in portrait[:4])

    def at(x, y):
        return head + side * x + forward * y

    # Longer hair lies against the collar, following the direction of the head.
    if role == "chief" or (cat and role in ("jack", "carrier")):
        side_part = 8 if role == "carrier" else -6
        _rod(s, shade, at(side_part, -7), at(side_part * 1.7, -20), 9)
        _rod(s, hair, at(side_part, -7), at(side_part * 1.7, -20), 6)
        _disc(s, GOLD, at(side_part, -12), 2.2)
    elif role == "carrier":
        for sign in (-1, 1):
            _rod(s, shade, at(sign * 8, -5), at(sign * 13, -19), 6)
            _rod(s, hair, at(sign * 8, -5), at(sign * 13, -19), 3)
            _disc(s, (178, 38, 58), at(sign * 12, -16), 2)

    _disc(s, shade, head + (2, 3), 12.5)
    _disc(s, skin, at(0, 3), 10.5)
    _disc(s, shade, at(0, -2), 11.5)
    _disc(s, hair, at(0, -2) - (1, 1), 10.4)
    _rod(s, light, at(-5, -4) - (1, 2), at(3, 2) - (1, 2), 3)
    if cat:
        for sign in (-1, 1):
            _polygon(s, shade, at(sign * 3, -6), at(sign * 13, -17), at(sign * 15, 0))
            _polygon(s, hair, at(sign * 5, -6), at(sign * 12, -14), at(sign * 13, -2))
            _polygon(s, (231, 157, 163), at(sign * 8, -6), at(sign * 12, -12), at(sign * 12, -3))
    elif role == "jack":
        _rod(s, THREAD, at(-8, 2), at(8, 2), 3)
    elif role == "carrier":
        for sign in (-1, 1):
            lens = at(sign * 3.5, 8)
            _disc(s, shade, lens, 2.5)
            _disc(s, skin, lens, 1.5)

    if role == "chief":
        for sign in (-1, 1):
            _rod(s, NAVY, at(sign * 10.5, -1), at(sign * 10.5, 4), 5)
        _rod(s, NAVY, at(10, 3), at(7, 11), 2)
    elif role == "gun":
        _rod(s, GOLD, at(-9, 3), at(-5, -3), 1.8)
        if cat:
            _rod(s, GOLD, at(-9, -1), at(-5, -7), 1.8)
        else:
            _rod(s, GOLD, at(-9, -2), at(-5, 3), 1.8)


def _crew_tail(s, centre, forward, side, step, role):
    portrait = CATGIRLS[role]
    root = centre - forward * 11
    bend = centre - forward * 27 + side * (8 + step / 2)
    tip = bend - forward * 7 + side * 12
    for colour, width in ((portrait.shade, 8), (portrait.hair, 5.5)):
        ink = pg.Color(f"#{colour:06x}")
        _rod(s, ink, root, bend, width)
        _rod(s, ink, bend, tip, width - 1)
    _disc(s, pg.Color(f"#{portrait.light:06x}"), tip, 2.5)


def _school_skirt(s, centre, forward, side, paint):
    deep, base, light = paint
    waist = centre - forward * 6
    hem = centre - forward * 21
    _polygon(s, base, waist - 12 * side, waist + 12 * side, hem + 17 * side, hem - 17 * side)
    for fold in (-2, -1, 0, 1, 2):
        _rod(s, light, waist + 5 * fold * side, hem + 7 * fold * side, 1.6)
    _rod(s, deep, hem - 16 * side, hem + 16 * side, 2)


def _maid_dress(s, centre, forward, side, paint):
    deep, base, light = paint

    def at(x, y):
        return centre + side * x + forward * y

    # A flared skirt and curved piping, with colour showing outside the apron.
    hem = [
        at(x, y) for x, y in ((-22, -23), (-17, -27), (-8, -30), (8, -30), (17, -27), (22, -23))
    ]
    _polygon(s, deep, at(-11, -5), *hem, at(11, -5))
    _polygon(s, base, at(-10, -5), *(p + forward * 1.5 for p in hem), at(10, -5))
    for sign in (-1, 1):
        _rod(s, light, at(sign * 9, -7), at(sign * 17, -24), 2.5)
    pg.draw.lines(s, GOLD, False, [(p + forward * 3) * 2 for p in hem], 3)

    # The apron is fuller at the hem. Gathered white edging follows the curve.
    apron = (
        (-9, -9), (-12, -16), (-13, -21), (-11, -24), (-6, -26), (0, -27),
        (6, -26), (11, -24), (13, -21), (12, -16), (9, -9),
    )
    for x, y in apron[1:-1]:
        _disc(s, MAID_FOLD, at(x, y), 3)
        _disc(s, MAID_LINEN, at(x, y) - (0.5, 0.8), 2.3)
    _polygon(s, MAID_LINEN, *(at(x, y) for x, y in apron))
    for sign in (-1, 1):
        _rod(s, MAID_FOLD, at(sign * 3, -13), at(sign * 8, -22), 1.6)

    _rod(s, deep, at(-16, 0), at(16, 0), 22)
    _rod(s, base, at(-16, 1) - (1, 1), at(16, 1) - (1, 1), 18)
    _rod(s, light, at(-16, 3) - (1, 1), at(16, 3) - (1, 1), 9)
    _polygon(s, MAID_LINEN, at(-12, 7), at(12, 7), at(9, -10), at(-9, -10))
    for sign in (-1, 1):
        _rod(s, MAID_FOLD, at(sign * 15, 6), at(sign * 10, -10), 5)
        for y in (5, 1, -3, -7):
            _disc(s, MAID_LINEN, at(sign * (13.5 + y / 3), y), 2.6)
        _polygon(s, MAID_LINEN, at(0, -10), at(sign * 17, -9), at(sign * 15, -15))
        _rod(s, MAID_FOLD, at(0, -10), at(sign * 10, -12), 1.5)
        _polygon(s, deep, at(0, 9), at(sign * 8, 7), at(sign * 6, 14))
    _rod(s, MAID_LINEN, at(-10, -10), at(10, -10), 3)
    _disc(s, GOLD, at(0, 11), 2.2)


def _maid_head(s, head, forward, side, role):
    skin, hair, shade, light, iris, _ = (pg.Color(f"#{value:06x}") for value in MAIDS[role])

    def at(x, y):
        return head + side * x + forward * y

    if role == "chief":
        _disc(s, shade, at(-7, -12), 7)
        _disc(s, hair, at(-8, -13), 6)
        _rod(s, light, at(-13, -13), at(-7, -16), 2)
    elif role == "carrier":
        # Overlapping locks make the side braid readable above the shoulder.
        for i in range(4):
            x, y = 8 + 2.5 * i, -7 - 3.5 * i
            _disc(s, shade, at(x, y), 4.6 - 0.35 * i)
            _rod(s, hair, at(x - 2, y - 1), at(x + 2, y + 1), 4.5 - 0.4 * i)
        _disc(s, GOLD, at(16.5, -19), 1.6)
    elif role == "jack":
        _rod(s, shade, at(6, -6), at(15, -12), 10)
        _rod(s, shade, at(15, -12), at(15, -21), 8)
        _rod(s, hair, at(6, -8), at(16, -13), 7)
        _rod(s, hair, at(16, -13), at(16, -20), 5)
        _rod(s, light, at(12, -10), at(16, -15), 2.2)
    else:
        for sign in (-1, 1):
            _rod(s, shade, at(sign * 8, -5), at(sign * 11, 5), 7.5)
            _rod(s, hair, at(sign * 8, -5), at(sign * 10, 4), 5.5)

    _disc(s, shade, head + (1, 2), 12.4)
    _disc(s, skin, at(0, 3), 10.4)
    _disc(s, shade, at(0, -2), 11.4)
    _disc(s, hair, at(0, -2) - (1, 1), 10.6)
    _rod(s, light, at(-7, -3), at(1, 2), 2.3)
    _rod(s, light, at(1, -4), at(6, 0), 1.7)

    # A scalloped crown of linen above a dark band, arched across the hair.
    crown = [(x, -9.8 + 0.041 * x * x) for x in range(-10, 11, 4)]
    pg.draw.lines(s, shade, False, [at(x, y + 1.6) * 2 for x, y in crown], 6)
    for x, y in crown:
        _disc(s, MAID_FOLD, at(x, y - 1), 3.4)
        _disc(s, MAID_LINEN, at(x, y - 1.6), 2.6)
    pg.draw.lines(s, MAID_LINEN, False, [at(x, y) * 2 for x, y in crown], 3)

    if role == "carrier":
        _rod(s, shade, at(-2, 8.5), at(2, 8.5), 1.2)
    for sign in (-1, 1):
        eye = at(sign * 3.6, 8.5)
        if role == "carrier":
            _disc(s, shade, eye, 2.7)
            _disc(s, skin, eye, 1.8)
        _disc(s, iris, eye, 1.05)

    if role == "chief":
        for sign in (-1, 1):
            _rod(s, NAVY, at(sign * 10.5, -1), at(sign * 10.5, 4), 5)
        _rod(s, GOLD, at(-11, 0), at(-11, 2), 1.6)
        _rod(s, NAVY, at(11, 4), at(7, 11), 2)
    elif role == "gun":
        for offset in (0, 3):
            _rod(s, GOLD, at(-9, offset), at(-5, offset + 1.6), 1.5)


def _mechanic(
    s, centre, look, hands, paint, *, crew="standard", role="gun", shoes=None, hips=None,
    crouch=0, forward=None,
):
    """Project the hips, planted shoes and tool grips independently."""
    standard = crew == "standard"
    cat = crew == "catgirls"
    school = crew == "schoolgirls"
    maid = crew == "maids"
    deep, base, light = paint
    # Keep the tool targets in camera space and fit the silhouette around
    # them. The hair and face use the unscaled axes for legibility.
    size = STANDARD if standard else PETITE
    width = size.torso[0]
    centre = V(centre)
    direction = V(look) - centre
    gaze = direction.normalize() if direction.length_squared() else V(0, 1)
    facing = forward if forward is not None else gaze
    forward = facing * size.leg
    side = facing.rotate(90) * width
    hips = V(hips) if hips is not None else centre
    shoes = _stance(hips, facing, crew) if shoes is None else shoes
    _rod(s, (121, 115, 98), hips + (6, 9) - side * 11, centre + (8, 11) + side * 11, 29 * width)
    if cat:
        _crew_tail(s, hips, forward, side, 2 * (shoes[1].lift - shoes[0].lift), role)
    for sign, shoe in zip((-1, 1), shoes):
        foot, shoe_axis, lift = shoe
        toe = foot + shoe_axis * (12 - 2 * lift) + shoe_axis.rotate(90) * sign * 2
        shade = V(5 + 3 * lift, 7 + 4 * lift)
        _rod(s, (102, 97, 83), foot + shade, toe + shade, (12 - 2 * lift) * width)
        hip = hips + sign * 7 * side - forward * 8
        ankle = foot.lerp(toe, 0.32)
        knee = hip.lerp(ankle, 0.49) + side * sign * (4 + 5 * crouch) + forward * (2 + 7 * crouch)
        trouser = NAVY if maid else deep
        _rod(s, trouser, hip, knee, (10 if maid else 13) * width)
        _rod(s, trouser, knee, ankle, (8 if maid else 11) * width)
        if not maid:
            _rod(s, base, hip - (1, 1), knee - (1, 1), 8 * width)
            _rod(s, base if standard else COTTON, knee - (1, 1), ankle - (1, 1), 6 * width)
        _rod(s, INK, foot, toe, 11 * width)
        _rod(s, (111, 91, 72) if standard else NAVY, foot - (1, 1), toe - (1, 1), 7 * width)
        strap = foot.lerp(toe, 0.7)
        across = shoe_axis.rotate(90) * 2.6
        _rod(s, GOLD if maid else CREAM, strap - across, strap + across, 1.5)
    for sign, hand in zip((-1, 1), hands):
        shoulder = centre + side * sign * 16
        delta = V(hand) - shoulder
        bend = (max(0, (24 * size.arm) ** 2 - 0.25 * delta.length_squared())) ** 0.5
        arm = delta.normalize() if delta.length_squared() else V()
        pole = sign * facing.rotate(90)
        pole -= arm * pole.dot(arm)
        # A sideways reach brings the elbow back softly as it straightens.
        # Keep the bend on the same side when a hand passes its shoulder.
        pole -= facing * (0.14 + 0.23 * (1 - pole.length_squared()))
        elbow = shoulder + delta * 0.5 + pole * (bend * 0.72)
        if maid:
            skin = pg.Color(f"#{MAIDS[role].skin:06x}")
            _rod(s, (162, 96, 78), shoulder, elbow, 9 * width)
            _rod(s, (162, 96, 78), elbow, hand, 8 * width)
            _rod(s, skin, shoulder - (1, 1), elbow - (1, 1), 6.5 * width)
            _rod(s, skin, elbow - (1, 1), V(hand) - (1, 1), 6 * width)
            cuff = shoulder.lerp(elbow, 0.74)
            _rod(s, deep, shoulder, cuff, 19 * width)
            _rod(s, base, shoulder - (1, 1), cuff - (1, 1), 15 * width)
            _rod(s, light, shoulder - (2, 2), cuff - (2, 2), 7 * width)
            _rod(s, MAID_LINEN, cuff, shoulder.lerp(elbow, 0.95), 10 * width)
        else:
            for p, q, w in ((shoulder, elbow, 12), (elbow, hand, 10)):
                _rod(s, deep, p, q, w * width)
                _rod(s, base, p - (1, 1), V(q) - (1, 1), (w - 3) * width)
                _rod(s, light, p - (2, 3), V(q) - (2, 3), 2)
            _rod(s, GOLD if cat else CREAM, elbow.lerp(hand, 0.66), elbow.lerp(hand, 0.80), 10 * width)
        _disc(s, INK, hand, 5.5 * size.glove)
        _disc(s, (148, 91, 53) if standard else NAVY, V(hand) - (1, 1), 4.5 * size.glove)
        _disc(s, (207, 140, 85) if standard else (116, 115, 134), V(hand) - (2, 2), 2.5)
    head = centre + forward * (4 + 5 * crouch)
    if maid:
        _maid_dress(s, centre, forward, side, paint)
        _maid_head(s, head, gaze, gaze.rotate(90), role)
        return
    if school:
        _school_skirt(s, centre, forward, side, paint)
    a, b = centre - 16 * side, centre + 16 * side
    _rod(s, deep, a, b, 27 * size.torso[1])
    _rod(s, COTTON if school else base, a - (1, 2), b - (1, 2), 22 * size.torso[1])
    _rod(s, THREAD if school else light, a - (1, 4), b - (1, 4), 11 * size.torso[1])
    if not standard:
        if cat:
            belt = centre - forward * 9
            _rod(s, NAVY, belt - 18 * side, belt + 18 * side, 4)
            _disc(s, GOLD, belt, 2.5)
        else:
            collar = centre - forward * 5
            _polygon(
                s, base, a + forward * 7, b + forward * 7, collar + 14 * side, collar - 14 * side
            )
            _rod(s, THREAD, collar - 13 * side, collar + 13 * side, 1.5)
            knot = centre + forward * 12
            _rod(s, (191, 42, 65), knot - 3 * side, knot + 5 * forward, 3)
            _rod(s, (191, 42, 65), knot + 3 * side, knot + 5 * forward, 3)
        for sign in (-1, 1):
            shoulder = centre + sign * 18 * side
            _rod(s, COTTON if cat else deep, shoulder - 5 * forward, shoulder + 7 * forward, 7)
            _rod(s, GOLD if cat else THREAD, shoulder - 4 * forward, shoulder + 6 * forward, 2)
        _crew_head(s, head, gaze, gaze.rotate(90), crew, role)
        return
    for sign in (-1, 1):
        p = centre + side * 18 * sign
        _rod(s, CREAM, p + forward * 7, p - forward * 8, 3)
    _disc(s, deep, head + (2, 3), 13)
    _disc(s, (110, 75, 44), head, 12)
    _disc(s, (195, 144, 93), head, 10)
    _rod(s, deep, head + forward * 11 - side * 6, head + forward * 11 + side * 6, 9)
    _rod(s, base, head + forward * 11 - side * 5, head + forward * 11 + side * 5, 6)
    _disc(s, (181, 168, 141), head, 11)
    _disc(s, CREAM, head - (1, 2), 10)
    _disc(s, WHITE, head - (3, 4), 7)
    _rod(s, base, head - gaze * 10, head + gaze * 8, 3)
    _disc(s, deep, head, 2)


@lru_cache(maxsize=10)
def _spare(front, compound):
    """A tread at the same scale as the DF-01, chalk mark on new tyres."""
    w, h = (122, 44) if front else (138, 64)
    s = pg.Surface((w + 12, h + 12), pg.SRCALPHA)
    r = pg.Rect(0, 0, w, h)
    pg.draw.rect(s, (20, 19, 19, 87), r.move(8, 10), border_radius=9)
    pg.draw.rect(s, INK, r, border_radius=9)
    for i, shade in enumerate((40, 57, 73, 79, 69, 56, 39, 34)):
        pg.draw.rect(
            s,
            (shade - 6, shade, shade + 2),
            (int(3 + i * (w - 6) / 8), 4, int((w - 6) / 8) + 1, h - 8),
        )
    for y in (8, h // 3, 2 * h // 3, h - 9):
        pg.draw.line(s, INK, (4, y), (w - 5, y), 3)
    if compound == WET:
        # Deep diagonal drainage channels in the new treaded rain tyres.
        for i in range(4, w - 14, 13):
            for side in (-1, 1):
                pg.draw.lines(
                    s,
                    (14, 19, 22),
                    False,
                    [
                        (i, h // 2 + side * 4),
                        (i + 8, h // 2 + side * (h // 3)),
                        (i + 9, h // 2 + side * (h // 2 - 3)),
                    ],
                    4,
                )
    else:
        for i in range(7, w - 7, 12):
            pg.draw.line(s, INK, (i, 3), (i + 5, h // 3), 2)
            pg.draw.line(s, INK, (i, h - 3), (i + 5, h * 2 // 3), 2)
    if compound is not None:
        pg.draw.line(s, STRIPES[compound], (5, h // 2), (w - 5, h // 2), 3)
    return s


# Ten or twenty centimetres of clearance buys room to pull the wheel along
# the spindle before either fitter can move sideways. Both transfer paths
# leave the same lane open at the hub.
_LOOSEN = (0.178, 0.253)
_PULL = (0.326, 0.409)
_DROP = (0.409, 0.514)
_FETCH = (0.663, 0.765)
_SEAT = (0.765, 0.830)
_TIGHTEN = (0.877, 0.931)


class _WheelWork(NamedTuple):
    spent: pg.Vector2
    fresh: pg.Vector2
    spent_yaw: float
    fresh_yaw: float
    socket: pg.Vector2
    socket_turn: float
    hips: pg.Vector2
    shoes: tuple[_Shoe, _Shoe]
    palms: tuple[pg.Vector2, pg.Vector2]
    crouch: float
    progress: float


def _wheel_work(front, sign, p, crew):
    # Nearest corners settle first. Retain shared start/end poses, even when
    # the service camera is opened after work has already begun.
    p -= (0.038 * front + 0.023 * (sign > 0)) * sin(pi * p)
    x = CX + (142 if front else -103)
    y = CY + sign * 72
    along = 1 if front else -1
    inward = V(0, -sign)
    side = inward.rotate(90)

    def at(u, v):
        return V(x + along * u, y + sign * v)

    pull = _ease(p, *_PULL)
    drop = _ease(p, *_DROP)
    fetch = _ease(p, *_FETCH)
    seat = _ease(p, *_SEAT)
    spent = at(-69 * drop, 38 * pull + 6 * drop)
    fresh = at(81 * (1 - fetch), 38 * (1 - seat) + 6 * (1 - fetch))
    mirror = sign * along
    spent_yaw = -mirror * 12 * drop
    fresh_yaw = mirror * 13 * (1 - fetch)
    marks = (
        (0, 14, 65, 0), (0.153, 4, 49, 2), (0.326, 4, 49, 0),
        (0.409, 1, 67, 2), (0.514, -68, 68, 4),
        (0.663, 79, 68, 6), (0.765, 0, 67, 4), (0.830, 4, 52, 2),
        (0.936, 4, 52, 0), (1, 14, 65, 2),
    )
    hips, shoes = _footwork(p, [(t, at(u, v), n) for t, u, v, n in marks], inward, crew)

    # The socket is carried away between bursts. It follows a short arc to
    # its parking mark, so neither the shaft nor the hands sweep the tyre.
    home = at(12, 46)
    nut = at(0, 14 if front else 18)
    park = at(39, 17)
    place = at(34, 33)
    socket = home.lerp(nut, _ease(p, 0.106, _LOOSEN[0]))
    socket = socket.lerp(place, _ease(p, _LOOSEN[1], 0.286))
    socket = socket.lerp(park, _ease(p, 0.286, 0.313))
    socket = socket.lerp(place, _ease(p, 0.840, 0.858))
    socket = socket.lerp(nut, _ease(p, 0.858, _TIGHTEN[0]))
    socket = socket.lerp(home, _ease(p, _TIGHTEN[1], 0.984))
    turning = sum(
        sin(2 * pi * 2 * (p - start) / (end - start)) * sin(pi * (p - start) / (end - start)) ** 2
        for start, end in (_LOOSEN, _TIGHTEN) if start < p < end
    )
    turn = 11 * turning + along * sign * (
        20 * (_ease(p, 0.253, 0.313) - _ease(p, 0.840, 0.877))
    )
    trigger, brace = _gun_grips(socket, inward, turn)
    outside = -inward
    span = 22 if front else 25
    edge = 11 if front else 15
    spent_grips = tuple(spent + (side * k * span + outside * edge).rotate(-spent_yaw) for k in (-1, 1))
    fresh_grips = tuple(fresh + (side * k * span + outside * edge).rotate(-fresh_yaw) for k in (-1, 1))
    walking = tuple(hips + side * k * 19 + inward * 12 for k in (-1, 1))
    palms = tuple(
        grip.lerp(old, _ease(p, 0.307, _PULL[0]))
        .lerp(rest, _ease(p, _DROP[1], 0.551))
        .lerp(new, _ease(p, 0.622, _FETCH[0]))
        .lerp(grip, _ease(p, _SEAT[1], 0.840))
        for grip, old, rest, new in zip((trigger, brace), spent_grips, walking, fresh_grips)
    )
    crouch = _ease(p, 0.118, 0.178) - 0.65 * _ease(p, 0.377, 0.435)
    crouch -= 0.35 * _ease(p, 0.518, 0.553)
    crouch += 0.40 * _ease(p, 0.628, 0.675) + 0.60 * _ease(p, 0.783, 0.868)
    crouch -= _ease(p, 0.924, 0.973)
    return _WheelWork(spent, fresh, spent_yaw, fresh_yaw, socket, turn, hips, shoes, palms, crouch, p)


def _gun_grips(socket, inward, turn):
    barrel = inward.rotate(turn)
    side = barrel.rotate(90)
    return socket - barrel * 23 - side * 7, socket - barrel * 12 + side * 4


def _wheel_gun(s, socket, inward, turn, *, backup=False):
    barrel = inward.rotate(turn)
    trigger, _ = _gun_grips(socket, inward, turn)
    motor = socket - barrel * 18
    shell, highlight = ((37, 104, 135), (83, 162, 185)) if backup else ((123, 51, 30), (219, 109, 58))
    _rod(s, INK, socket, motor - barrel * 10, 10)
    _rod(s, STEEL, socket, socket - barrel * 12, 6)
    _rod(s, CREAM, socket - (1, 1), socket - barrel * 9 - (1, 1), 2)
    _rod(s, INK, motor, trigger, 10)
    _rod(s, (166, 60, 32), motor, trigger, 6)
    _rod(s, shell, motor + barrel * 5, motor - barrel * 9, 12)
    _rod(s, highlight, motor + barrel * 4 - (1, 2), motor - barrel * 7 - (1, 2), 6)
    _disc(s, BRASS, motor - barrel * 8, 2.4)


def _gun_exchange(front, sign):
    along = 1 if front else -1
    wheel = V(CX + (142 if front else -103), CY + sign * 72)
    discarded = wheel + V(31 * along, 23 * sign)
    handoff = wheel + V(39 * along, (43 if sign < 0 else 53) * sign)
    runner = handoff + V(38 * along, 0)
    return discarded, handoff, runner


def _jammed_gunner(s, work, front, sign, jam):
    inward = V(0, -sign)
    along = 1 if front else -1
    park, handoff, _ = _gun_exchange(front, sign)
    stage, p = jam.phase, jam.progress
    nut = V(CX + (142 if front else -103), CY + sign * (86 if front else 90))
    raised = nut - inward * 13
    socket, turn = raised, 35 * along * sign
    backup = stage == "backup"
    if stage == "retry":
        # Lift off once, reseat the socket, and lean into distinct short bursts.
        seat = 1 - _ease(p, 0, 0.14) + _ease(p, 0.14, 0.27) - _ease(p, 0.85, 1)
        pulse = sin(18 * pi * p) * (_ease(p, 0.27, 0.32) - _ease(p, 0.80, 0.85))
        socket, turn = raised.lerp(nut, seat), (1 - seat) * turn + 8 * pulse
    elif stage == "fetch":
        socket = raised.lerp(park, _ease(p, 0, 0.20))
        turn += 25 * along * sign * _ease(p, 0, 0.20)
    elif backup:
        socket = handoff.lerp(nut, _ease(p, 0.14, 0.40))
        pulse = sin(22 * pi * p) * (_ease(p, 0.43, 0.50) - _ease(p, 0.90, 1))
        turn = -64 * along * sign * (1 - _ease(p, 0.14, 0.40)) + 8 * pulse
        _wheel_gun(s, park, inward, 60 * along * sign)

    _wheel_gun(s, socket, inward, turn, backup=backup)
    palms = _gun_grips(socket, inward, turn)
    if stage == "decision":
        palms = palms[0], work.hips + V(27 * along, 5 * sign)
    elif stage == "fetch":
        reach = _ease(p, 0.20, 0.36)
        waiting = work.hips + V(-13 * along, -12 * sign)
        receiving = _gun_grips(handoff, inward, -64 * along * sign)
        palms = (palms[0].lerp(receiving[0], reach * _ease(p, 0.78, 1)),
                 palms[1].lerp(waiting, reach).lerp(receiving[1], _ease(p, 0.85, 1)))
    lean = _ease((raised - socket).dot(inward), 0, 13)
    return work._replace(palms=palms, crouch=0.45 + 0.55 * lean)


def _backup_runner(s, front, sign, jam, paint, crew):
    along = 1 if front else -1
    inward = V(0, -sign)
    _, handoff, exchange = _gun_exchange(front, sign)
    x = (676 if front else 179) if sign < 0 else (885 if front else 136)
    home = V(x, 27)
    marks = [home, V(x, 64 if sign < 0 else 273), exchange]
    approach = (exchange - marks[1]).normalize()
    if jam.phase == "backup":
        # Give the new gunner room to reseat the socket after the handoff.
        marks = [exchange, exchange.lerp(marks[1], 0.85)]
        p = _ease(jam.progress, 0.16, 1)
    else:
        p = _ease(jam.progress, 0.06, 0.95)
    distance = sum(a.distance_to(b) for a, b in pairwise(marks))
    travelled = distance * p
    for start, end in pairwise(marks):
        length = start.distance_to(end)
        if travelled <= length:
            break
        travelled -= length
    forward = (end - start).normalize()
    hips, shoes = _footwork(min(1, travelled / length), ((0, start, 0), (1, end, max(2, round(length / 28)))),
                            forward, crew)
    side = forward.rotate(90)
    palms = tuple(hips + forward * 13 + side * k * 15 for k in (-1, 1))
    old_clip = s.get_clip()
    s.set_clip(old_clip.clip(pg.Rect(0, 86, 2 * W, 662)))
    if jam.phase == "fetch":
        passing = _ease(jam.progress, 0.78, 1)
        barrel = forward.lerp(inward, passing).normalize()
        socket = (hips + forward * 34 + side * 9).lerp(handoff, passing)
        turn = -64 * along * sign * passing
        palms = _gun_grips(socket, barrel, turn)
        _wheel_gun(s, socket, barrel, turn, backup=True)
    else:
        withdraw = _ease(jam.progress, 0.07, 0.22)
        receiving = _gun_grips(handoff, inward, -64 * along * sign)
        palms = tuple(grip.lerp(rest, withdraw) for grip, rest in zip(receiving, palms))
        forward = approach.rotate(180 * withdraw)
    look = (palms[0] + palms[1]) / 2
    _mechanic(s, hips + forward * 3, look, palms, paint, crew=crew, role="carrier",
              shoes=shoes, hips=hips, forward=forward, crouch=0.15)
    s.set_clip(old_clip)


def _draw_spare(s, front, tyre, pos, angle=0, opacity=255):
    spare = _spare(front, tyre)
    if angle:
        spare = pg.transform.rotozoom(spare, angle, 1)
    if opacity < 255:
        spare = spare.copy()
        spare.set_alpha(opacity)
    centre = pos * 2 + V(6, 6).rotate(-angle)
    s.blit(spare, spare.get_rect(center=centre))


def _wheel_job(s, floor, front, sign, p, paint, tyre, crew, *, jam=None):
    work = _wheel_work(front, sign, p, crew)
    progress = work.progress
    x = CX + (142 if front else -103)
    y = CY + sign * 72
    inward = V(0, -sign)
    hub_open = _PULL[0] < progress < _SEAT[1]
    if hub_open:
        w, r = (66, 13) if front else (74, 18)
        top = y - r if sign < 0 else y - r - 1
        lost = pg.Rect(2 * (x - w / 2), 2 * top, 2 * w + 9, 4 * r + 15)
        s.blit(floor, lost, lost)
        hub = V(x, y - sign * r)
        end = hub + (0, sign * 10)
        _rod(s, INK, hub, end, 21)
        _rod(s, STEEL, hub, end, 17)
        _rod(s, CREAM, hub - (3, 0), end - (3, 0), 3)
        _rod(s, INK, end - (6, 0), end + (6, 0), 3)
        _rod(s, BRASS, end, end + (0, sign * 8), 5)

    if jam:
        work = _jammed_gunner(s, work, front, sign, jam)
    else:
        _wheel_gun(s, work.socket, inward, work.socket_turn)
    if progress > _PULL[0]:
        _draw_spare(s, front, None, work.spent, work.spent_yaw)
    opacity = round(255 * (1 - _ease(progress, _SEAT[1], 0.863)))
    if opacity and tyre is not None:
        _draw_spare(s, front, tyre, work.fresh, work.fresh_yaw, opacity)

    aim = (work.palms[0] + work.palms[1]) * 0.5
    glance = _ease(progress, 0.519, 0.57) - _ease(progress, 0.625, 0.676)
    aim = aim.lerp(work.fresh, 0.57 * glance)
    reach = (aim - work.hips).normalize()
    forward = (inward * 0.78 + reach * 0.22).normalize()
    lean = forward * (3 + 9 * work.crouch)
    _mechanic(
        s, work.hips + lean, aim, work.palms, paint,
        crew=crew, role="gun" if front else "jack", shoes=work.shoes,
        hips=work.hips, crouch=work.crouch, forward=forward,
    )


def _stacked_wheels(s, pos, radius, compound):
    """Two mounted wheels laid flat, with the lower sidewall visible below the top rim."""
    for lift in (0, 9):
        hub = pos - (0, lift)
        sidewall = pg.Rect(0, 0, radius * 4, radius * 3.3)
        sidewall.center = hub * 2
        pg.draw.ellipse(s, INK, sidewall)
        pg.draw.ellipse(s, (61, 65, 63), sidewall.inflate(-5, -5), 2)
        pg.draw.ellipse(s, (47, 49, 48), sidewall.inflate(-16, -14))
    bead = sidewall.inflate(-29, -24)
    pg.draw.ellipse(s, STRIPES[compound], bead, 2)
    pg.draw.ellipse(s, INK, bead.inflate(-8, -6))
    rim = bead.inflate(-12, -9)
    pg.draw.ellipse(s, STEEL, rim, 4)
    for spoke in range(0, 360, 60):
        end = V(1, 0).rotate(spoke)
        end.scale_to_length(radius * 0.37)
        end.y *= 0.82
        _rod(s, STEEL, hub, hub + end, 2.1)
    _disc(s, BRASS, hub, 3.4)
    _disc(s, INK, hub, 1.8)


def _tyre_trolley(s, stage, pos, outside):
    for dx in (-49, 49):
        caster = pos + (dx, 24)
        _rod(s, INK, caster - (0, 3), caster + (0, 5), 10)
        _rod(s, STEEL, caster - (1, 1), caster + (1, 2), 3)
    deck = pg.Rect(0, 0, 232, 111)
    deck.center = pos * 2
    pg.draw.rect(s, DUST, deck.move(8, 12), border_radius=12)
    pg.draw.rect(s, INK, deck, border_radius=10)
    pg.draw.rect(s, (139, 57, 37), deck.inflate(-5, -5), border_radius=9)
    pg.draw.rect(s, (185, 115, 66), deck.inflate(-11, -11), 3, border_radius=7)
    pg.draw.rect(s, (77, 63, 51), deck.inflate(-17, -17), border_radius=5)
    handle = pos + (outside * 68, -8)
    for offset in (-17, 17):
        end = handle + (0, offset)
        _rod(s, INK, end, end - (outside * 15, 0), 7)
        _rod(s, STEEL, end, end - (outside * 15, 0), 3)
    _rod(s, INK, handle - (0, 23), handle + (0, 23), 8)
    _rod(s, STEEL, handle - (1, 21), handle + (-1, 21), 3)
    _stacked_wheels(s, pos + (-28, 5), 23, stage.compound)
    _stacked_wheels(s, pos + (24, 5), 27, stage.compound)
    tag = pg.Rect(0, 0, 153, 38)
    tag.midtop = (2 * pos.x, 2 * (pos.y + 24))
    pg.draw.rect(s, INK, tag.move(4, 4), border_radius=4)
    pg.draw.rect(s, (153, 58, 33) if stage.wrong else DARK, tag, border_radius=4)
    pg.draw.rect(s, STRIPES[stage.compound], (tag.left, tag.top, 6, tag.height), border_radius=3)
    label = f"{stage.car + 7:02}" + (f"  {stage.set_id}" if stage.set_id else "")
    text(s, label, tag.centerx + 2, tag.centery, 23, "code", WHITE, "center", 137)
    return handle


def _tyre_staging(s, stage, paint, crew):
    """Push the set out of the garage, or walk it back after a stock error."""
    x = _TYRE_BAYS[stage.slot]
    outside = 2 * stage.slot - 1
    home, bay = V(x + 61 * outside, 3), V(x, 83)
    forward = V(-outside, 0.43).normalize()
    parked = stage.phase == "ready"
    returning = stage.phase == "return"
    progress = stage.progress
    travel = 1 if parked else 1 - _ease(progress, 0.22, 1) if returning else _ease(progress, 0, 0.78)
    cart = home.lerp(bay, travel)
    before = s.get_clip()
    s.set_clip(before.clip(pg.Rect(0, 86, 2 * W, 2 * H - 86)))
    sill = pg.Rect(2 * (x + 24 * outside - 51), 86, 204, 22)
    pg.draw.rect(s, (97, 90, 75), sill)
    pg.draw.line(s, STEEL, sill.bottomleft, sill.bottomright, 3)
    handle = _tyre_trolley(s, stage, cart, outside)
    if not parked:
        walking = (returning and progress < 0.22) or (not returning and progress > 0.78)
        offset = V(outside * 68, -8) - forward * 23
        start, end = home + offset, bay + offset
        # Both palms stay on the handle as the mechanic backs the cart into the garage.
        if walking:
            # Step around the rail while the cart is stationary.
            exit_mark = end + V(11 * outside, -59)
            if returning:
                foot_p, start = progress / 0.22, exit_mark
            else:
                foot_p, start, end = (progress - 0.78) / 0.22, end, exit_mark
        else:
            foot_p = (progress - 0.22) / 0.78 if returning else progress / 0.78
            if returning:
                start, end = end, start
        hips, shoes = _footwork(foot_p, ((0, start, 0), (1, end, 3 if walking else 6)), forward, crew)
        head = hips + forward * 2
        palms = (handle - (0, -outside * 17), handle + (0, -outside * 17))
        if walking:
            release = _ease(foot_p, 0, 0.28) if not returning else 1 - _ease(foot_p, 0.58, 1)
            palms = tuple(grip.lerp(head + forward * 14 + forward.rotate(90) * 17 * sign, release)
                          for sign, grip in zip((-1, 1), palms))
        look = (palms[0] + palms[1]) / 2
        _mechanic(s, head, look, palms, paint, crew=crew, role="carrier", shoes=shoes, hips=hips, forward=forward)
    s.set_clip(before)


def _service_jack(s, front, p, paint, crew):
    """Roll a low-profile trolley under the lift point, then work its handle."""
    forward = V(-0.97, -0.244).normalize() if front else V(1, 0)
    side = forward.rotate(90)
    parked = V(649, 306) if front else V(245, 304)
    lift_point = V(635 if front else 271, CY)
    ready = parked - forward * 79
    working = lift_point - forward * 79
    enter = 0.155 if front else 0.138
    depart = 0.954
    marks = ((0, ready, 0), (enter, working, 4), (depart, working, 0), (1, ready, 3))
    hips, shoes = _footwork(p, marks, forward, crew)
    # The jack rolls at the worker's pace, with the small side-to-side
    # transfer of body weight local to the worker, not to the trolley.
    roll = _ease(p, 0, enter) - _ease(p, depart, 1)
    pad = parked.lerp(lift_point, roll)
    base = pad - forward * 24
    lift = _ease(p, enter, 0.19) - _ease(p, 0.945, depart)
    pump = (_ease(p, enter, 0.19) - _ease(p, 0.19, 0.22)) * (0.5 + 0.5 * sin(150 * p))
    handle = base - forward * (36 - 8 * pump + 3 * lift)
    near, far = (base - forward * 15, base + forward * 11)
    _rod(s, (116, 110, 96), near + (5, 7), pad + (6, 8), 21)
    for end in (near, far):
        for k in (-1, 1):
            roller = end + side * k * 8
            _rod(s, INK, roller - forward * 4, roller + forward * 4, 6)
    _rod(s, INK, near - forward * 4, far + forward * 4, 19)
    _rod(s, (150, 50, 31), near - forward * 4, far + forward * 4, 15)
    for k in (-1, 1):
        _rod(s, (211, 88, 53), near + side * k * 6, far + side * k * 6, 3)
    _rod(s, STEEL, base, pad - forward * (5 - 3 * lift), 6)
    _disc(s, INK, pad, 8)
    _disc(s, STEEL, pad - (1, 1), 5.8)
    _disc(s, INK, pad, 3)
    _rod(s, INK, handle, near, 6)
    _rod(s, BRASS, handle, near, 3)
    _rod(s, INK, handle - side * 13, handle + side * 13, 6)
    _rod(s, STEEL, handle - side * 11, handle + side * 11, 3)
    palms = (handle - side * 12, handle + side * 12)
    _mechanic(
        s, hips + forward * (4 + 8 * pump), handle, palms, paint,
        crew=crew, role="jack", shoes=shoes, hips=hips, crouch=0.7 * lift, forward=forward,
    )


def _fuel_work(p, crew):
    forward = V(0, 1)
    ready, working = V(434, 76), V(399, 135)
    marks = (
        (0, ready, 0), (0.034, ready, 0), (0.254, working, 3),
        (0.794, working, 0), (1, ready, 3),
    )
    hips, shoes = _footwork(p, marks, forward, crew)
    reach = _ease(p, 0.183, 0.278) - _ease(p, 0.756, 0.824)
    port = V(407, CY - 30)
    tip = (hips + V(6, 22)).lerp(port, reach)
    return hips, shoes, tip, reach


def _filler(s, p, paint, crew):
    hips, shoes, tip, reach = _fuel_work(p, crew)
    barrel = V(-0.46, -0.89).lerp(V(-0.54, -0.84), reach)
    latch = tip + barrel * 14 + (4, 0)
    coupling = tip + barrel * 25 - V(5 * reach, 0)
    hose = []
    a, b = V(135, 84), V(248, 28 + 9 * reach)
    c, d = V(383 + 16 * reach, 50 + 10 * reach), coupling
    for i in range(31):
        t = i / 30
        hose.append(
            (a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t**2 * (1 - t) + d * t**3) * 2
        )
    pg.draw.lines(s, (117, 110, 94), False, [point + (5, 8) for point in hose], 11)
    pg.draw.lines(s, INK, False, hose, 14)
    pg.draw.lines(s, (81, 91, 84), False, [point - (2, 3) for point in hose], 4)
    _rod(s, INK, coupling, tip, 12)
    _rod(s, STEEL, tip, tip + barrel * 9, 7)
    _rod(s, BRASS, coupling, tip + barrel * 7, 7)
    _rod(s, INK, tip + barrel * 12, latch, 6)
    if reach >= 1:
        _disc(s, INK, tip, 4.6)
        _disc(s, STEEL, tip, 2.8)
    forward = V(-0.15 + 0.25 * reach, 1).normalize()
    _mechanic(
        s, hips + forward * (2 + 5 * reach), tip, (latch, coupling), paint,
        crew=crew, role="carrier", shoes=shoes, hips=hips, crouch=0.4 * reach, forward=forward,
    )


def _marshal(s, clear, paint, waiting, crew, offset=(0, 0)):
    forward = V(-0.78, 0.63)
    ready, retreat = V(748, 128) + offset, V(738, 88) + offset
    body, shoes = _footwork(clear, ((0, ready, 0), (1, retreat, 3)), forward, crew)
    lift = _ease(clear, 0, 0.72)
    # Roll the shaft across the chest and out of the driver's path. Keep the
    # board attached to its working hand during the retreat.
    board = body + V(-15, 66).lerp(V(-55, -5), lift)
    tip = body.lerp(board, 0.27)
    grip = tip.lerp(board, 0.32)
    free = body + V(9, 29).lerp(V(-18, 13), lift)
    _rod(s, INK, tip, board, 5)
    _rod(s, CREAM, tip, board, 3)
    _mechanic(
        s, body, board, (grip, free), paint, crew=crew, role="chief", shoes=shoes, forward=forward,
    )
    _disc(s, INK, board, 24)
    _disc(s, CREAM, board, 22)
    signal = "HOLD" if waiting else "GO" if clear >= 0.98 else "STOP"
    _disc(s, (16, 116, 74) if signal == "GO" else (177, 47, 24), board, 20)
    text(s, signal, board.x * 2, board.y * 2, 29, "title", WHITE, "center", 64, 1)


def _instruments(s, pos, needle, hose):
    """Wheeled service trolley with twin analogue pressure gauges."""
    # The end of the hose stays with the mechanic's hand.
    a = pos - V(34, 2)
    b = a - V(42, 2)
    c = hose + V(-38, 12)
    curve = []
    for i in range(19):
        u = i / 18
        v = 1 - u
        curve.append(2 * (a * v**3 + 3 * v**2 * u * b + 3 * v * u**2 * c + u**3 * hose))
    pg.draw.lines(s, INK, False, curve, 9)
    pg.draw.lines(s, (102, 111, 99), False, curve, 3)
    r = pg.Rect(2 * pos.x - 70, 2 * pos.y - 36, 140, 72)
    pg.draw.rect(s, DUST, r.move(10, 13), border_radius=8)
    for x in (-23, 23):
        _rod(s, INK, pos + (x, -20), pos + (x, 20), 10)
    for colour, d in ((INK, 0), ((174, 54, 27), 4), (BRASS, 12), (INK, 15)):
        pg.draw.rect(s, colour, r.inflate(-2 * d, -2 * d), border_radius=6)
    for k in (-1, 1):
        dial = pos + V(k * 14, 0)
        _disc(s, STEEL, dial, 12)
        _disc(s, CREAM, dial - (0, 1), 10)
        for j in range(-2, 3):
            direction = V(0, -1).rotate(43 * j)
            _rod(s, INK, dial + 7 * direction, dial + 9 * direction, 1.4)
        _rod(s, (181, 49, 26), dial, dial + V(0, -8).rotate(needle + 14 * k), 1.8)
        _disc(s, INK, dial, 1.6)
    _rod(s, STEEL, pos + (38, -13), pos + (38, 13), 3)


def _spanner(s, bolt, hand):
    """Ratchet with a polished spine, socket and dark handle."""
    for colour, width in ((INK, 7), (STEEL, 5), (CREAM, 1.5)):
        _rod(s, colour, bolt, hand, width)
    _rod(s, INK, bolt.lerp(hand, 0.68), hand, 6)
    for colour, r in ((INK, 8), (STEEL, 6), (CREAM, 4), (INK, 3)):
        _disc(s, colour, bolt, r)


class _WingPose(NamedTuple):
    centre: pg.Vector2
    yaw: float = 0
    lift: float = 0


def _wing_stand(s, centre):
    _rod(s, DUST, centre + (-38, 8), centre + (44, 8), 16)
    for dx in (-31, 31):
        foot = centre + (dx, 0)
        _rod(s, INK, foot + (0, -12), foot + (0, 13), 8)
        _rod(s, BRASS, foot + (0, -9), foot + (0, 8), 5)
    _rod(s, INK, centre + (-39, 0), centre + (39, 0), 10)
    _rod(s, STEEL, centre + (-37, -2), centre + (37, -2), 4)


def _wing_job(s, front, p, paint, crew, number, wing, damage, pigment, sponsors):
    """Two mechanics support the foil at both ends from release to seating."""
    out = 1 if front else -1
    anchor = V(CX + SCALE * (FRONT_WING_CENTRE if front else REAR_WING_CENTRE), CY)
    clear = anchor + (out * 57, 0)
    rack_x = 799 if front else 118
    old_stand = V(rack_x, 260)
    new_stand = V(819 if front else 111, 149)
    has_old = damage < 1
    extract, carry, pick_up, align = 0.30, 0.49, 0.62, 0.78

    slide = _ease(p, _WING_RELEASE, extract)
    stow = _ease(p, extract, carry)
    old_lift = _ease(p, _WING_RELEASE, 0.29) - _ease(p, 0.43, carry)
    old = _WingPose(anchor.lerp(clear, slide).lerp(old_stand, stow), -out * 90 * stow, old_lift)
    deliver = _ease(p, pick_up, align)
    seat = _ease(p, align, _WING_SEAT)
    new_lift = _ease(p, pick_up, 0.69) - _ease(p, 0.80, _WING_SEAT)
    new = _WingPose(new_stand.lerp(clear, deliver).lerp(anchor, seat), out * 90 * (1 - deliver), new_lift)

    _wing_stand(s, old_stand)
    _wing_stand(s, new_stand)

    def assembly(pose, wear):
        draw_wing_assembly(
            s, 2 * pose.centre, 2 * SCALE, number, wing, front, angle=radians(pose.yaw),
            lift=pose.lift, damage=wear, pigment=pigment, sponsors=sponsors,
        )

    if has_old and p >= _WING_RELEASE:
        assembly(old, damage)
    if p < _WING_SEAT:
        assembly(new, 0)

    def body(centre, sign, yaw=0):
        return centre + V(out * 51, sign * 57).rotate(yaw)

    for sign in (-1, 1):
        settled = body(anchor, sign)
        ready = settled + (out * 43, sign * 12)
        delivery = (
            (pick_up, body(new_stand, sign, out * 90), 3),
            (0.70, body(new_stand.lerp(clear, 0.5), sign, out * 45), 3),
            (align, body(clear, sign), 3), (_WING_SEAT, settled, 3),
            (0.96, settled, 0), (1, ready, 2),
        )
        if has_old:
            removal = (
                (_WING_RELEASE, settled, 0), (extract, body(clear, sign), 3),
                (0.395, body(clear.lerp(old_stand, 0.5), sign, -out * 45), 3),
                (carry, body(old_stand, sign, -out * 90), 3),
                # Opposite sides of the aisle let both mechanics turn to the
                # spare without the workers crossing through each other.
                (0.555, V(rack_x, 203 + sign * 33), 3),
            )
            yaw = old.yaw if p <= carry else -out * 90 + out * 180 * _ease(p, carry, pick_up)
        else:
            removal = ((0.42, settled, 0),)
            yaw = out * 90 * _ease(p, 0.42, pick_up)
        if p >= pick_up:
            yaw = new.yaw
        forward = V(-out, 0).rotate(yaw)
        side = forward.rotate(90)
        hips, shoes = _footwork(p, ((0, ready, 0), (0.11, settled, 3), *removal, *delivery), forward, crew)
        lean = _ease(p, 0.04, 0.12) - _ease(p, 0.95, 1)
        head = hips + forward * (3 + 6 * lean)
        carry_pose = old if has_old and _WING_RELEASE <= p <= carry else new
        carrying = (has_old and _WING_RELEASE <= p <= carry) or pick_up <= p < _WING_SEAT
        if carrying:
            grip = carry_pose.centre + V(out * -5, sign * 57).rotate(carry_pose.yaw)
            palms = (grip - side * 10, grip + side * 10)
        elif p < (_WING_RELEASE if has_old else 0.42) or p >= _WING_SEAT:
            bolt = (head + forward * 16).lerp(anchor + (10 if front else 20, sign * 25), lean)
            turn = 15 * sin(p * REPAIR_TIME[WING_JOBS[0 if front else 1]] * 9) * lean
            hand = bolt + V(out * 32, sign * 11).rotate(turn)
            grip = bolt.lerp(hand, 0.78)
            palms = (hand, grip - side * 14)
            _spanner(s, bolt, hand)
        else:
            grip = head + forward * 14
            palms = (grip - side * 17, grip + side * 17)
        _mechanic(
            s, head, grip, palms, paint, crew=crew, role="jack" if sign > 0 else "carrier",
            shoes=shoes, hips=hips, crouch=lean * (0.25 if carrying else 0.65), forward=forward,
        )


def _workshop(s, floor, job, p, paint, crew):
    """Work from the edge of the tub. Hands track their respective tools."""
    reach = _ease(p, 0, 0.15) - _ease(p, 0.85, 1)
    # A low trolley jack reaches the gearbox casing from behind the car.
    if job in ("Clutch", "Rear", "Gearbox", "Driveshaft", "Differential"):
        jack = V(117 + 107 * reach, CY)
        for offset in (-16, 16):
            _rod(s, INK, jack + (-35, offset), jack + (-25, offset), 10)
            _rod(s, INK, jack + (21, offset), jack + (26, offset), 8)
            _rod(s, (136, 40, 20), jack + (-39, offset * 0.7), jack + (29, offset * 0.7), 8)
            _rod(s, (211, 67, 32), jack + (-39, offset * 0.7 - 2), jack + (29, offset * 0.7 - 2), 4)
        _rod(s, INK, jack + (-36, 0), jack + (26, 0), 15)
        _rod(s, STEEL, jack + (-23, 0), jack + (18, 0), 8)
        _disc(s, INK, jack + (28, 0), 10)
        _disc(s, STEEL, jack + (28, 0), 7)
        end = jack - V(92 + 9 * sin(48 * p) * reach, 0)
        _rod(s, INK, jack - (32, 0), end, 5)
        _rod(s, BRASS, jack - (32, 0), end, 3)
        _rod(s, INK, end - (0, 11), end + (0, 11), 6)

    # Each mechanic has a clear path in from the apron. Work on opposite
    # cylinder banks, axle ends or sides of the exposed transaxle.
    for sign in (-1, 1):
        shift = V()
        if job in ("Clutch", "Gearbox", "Differential"):
            bolt = V(276, CY + sign * 12)
            outward = V(-0.8, sign * 0.6)
        elif job == "Brakes":
            # Slide the wheels clear to expose the rotor and caliper.
            axle = V(CX + 142, CY + sign * 72)
            clearance = _ease(p, 0.04, 0.2) - _ease(p, 0.8, 0.96)
            if clearance:
                box = pg.Rect(2 * axle.x - 66, 2 * axle.y - 25, 144, 62)
                s.blit(floor, box, box)
                hub = axle - V(0, sign * 9)
                _rod(s, INK, hub - (17, 0), hub + (17, 0), 12)
                _rod(s, STEEL, hub - (16, 0), hub + (16, 0), 7)
                _rod(s, CREAM, hub - (16, 2), hub + (16, -2), 2)
                _rod(s, (140, 46, 26), hub + (10, 0), hub + (15, 0), 13)
                _rod(s, BRASS, hub + (9, -2), hub + (14, -2), 4)
                _rod(s, INK, hub, hub + V(0, 11 * sign), 7)
                _disc(s, STEEL, hub + V(0, 10 * sign), 3)
                pos = axle + V(-30 * clearance, sign * 51 * clearance)
                s.blit(_spare(True, None), 2 * pos - (61, 22))
            bolt = axle + V(14, -sign * 9)
            outward = V(0.88, sign * 0.475)
        elif job in STEERING_JOBS:
            bolt = V(CX + 125, CY + sign * 34)
            outward = V(-0.55, sign * 0.835)
        elif job in ("Oil", "Pump", "Fuel pump", "Alternator", "Battery", *HYDRAULIC_JOBS):
            bolt = V(386 if job == "Oil" else 348, CY + sign * 28)
            outward = V(-0.24, sign * 0.97)
        elif job == "Radiator":
            bolt = V(576, CY + sign * 17)
            outward = V(0.60, sign * 0.80)
        elif job == "Front":
            bolt = V(538, CY + sign * 43)
            outward = V(-0.69, sign * 0.724)
        elif job in ("Rear", "Driveshaft"):
            bolt = V(329, CY + sign * 46)
            outward = V(0.76, sign * 0.65)
        else:
            # Move along the bank to adjust successive cylinder fittings.
            bolt = V(376, CY + sign * 22)
            shift = V(-36, 0)
            outward = V(0.43, sign * 0.903)
        perp = outward.rotate(90)
        standing = bolt + outward * 84 + V(0, 9 * sign)
        settled = bolt + outward * 64
        marks = (
            (0, standing, 0), (0.15, settled, 2), (0.45, settled, 0),
            (0.54, settled + shift, 2 if shift else 0),
            (0.85, settled + shift, 0), (1, standing + shift, 2),
        )
        hips, shoes = _footwork(p, marks, -outward, crew)
        reposition = _ease(p, 0.45, 0.47) - _ease(p, 0.52, 0.54) if shift else 0
        bolt += shift * _ease(p, 0.45, 0.54)
        pulse = (sin(38 * p + sign * 1.9) + 0.28 * sin(76 * p + sign * 1.9)) / 1.28
        swing = pulse * reach * (1 - reposition)
        pivot = bolt + outward * (32 * (1 - reach) + 14 * reposition)
        hand = pivot + (outward * 31 + perp * 8).rotate(22 * swing)
        brace = pivot + outward * 25 - perp * 16
        if sign > 0 and job in (
            "Engine",
            "Oil",
            "Fuel pump",
            "Battery",
            "Alternator",
            *HYDRAULIC_JOBS,
            *ENGINE_JOBS,
            *IGNITION_JOBS,
        ):
            hand = pivot + outward * 30 + perp * 11
            _instruments(
                s, V(460 + 60 * (1 - reach), 340), 22 * swing - 48 * (1 - reach), hand
            )
            _rod(s, INK, pivot, hand, 6)
            _rod(s, BRASS, pivot, pivot.lerp(hand, 0.35), 5)
        else:
            _spanner(s, pivot, hand)
        _mechanic(
            s,
            hips - outward * (5 + 6 * reach - 3 * reposition),
            pivot,
            [hand, brace],
            paint,
            crew=crew,
            role="gun" if sign < 0 else "jack",
            shoes=shoes,
            hips=hips,
            crouch=reach,
            forward=-outward,
        )


def draw_pit(
    dst,
    number,
    phase,
    progress,
    remaining,
    compound,
    next_compound,
    fuel,
    target,
    queued_number=None,
    *,
    repairs=(),
    repair_seconds=0.0,
    rendered=False,
    allowance=None,
    hold=None,
    wing=None,
    wing_damage=(0, 0),
    pigment=None,
    sponsors=(),
    staging=(),
    wrong_car=False,
    jam=None,
    skip_tyres=False,
):
    """Paint the active box into the 914 x 434 pit-wall camera."""
    team = (number - 7) // 2
    crew = graphics.crew_choice() if not team and not rendered else "standard"
    paint = PAINTS[team] if team else _FACTORY[current().paint]
    change = next_compound is not None and not skip_tyres
    fill = target > fuel + 0.001
    t = max(0, min(1, progress))
    p = t if phase == "service" else float(phase in ("out", "merge"))
    jam = jam if phase == "service" else None
    securing = jam is not None and jam.phase == "release"
    if skip_tyres:
        staging = tuple(stage for stage in staging if stage.car + 7 != number or stage.phase == "return")
    staged = next((stage for stage in staging if stage.car + 7 == number), None)
    waiting_for_tyres = bool(staged and staged.phase != "ready" and phase == "service" and not t and not skip_tyres)
    # Work orders share the same simulation clock. Each repair finishes
    # before the tyre change, and the fuel hose goes on after the last wheel.
    duration = service_time(next_compound, max(0, target - fuel))
    job, job_p = None, 0
    live_wear = list(wing_damage)
    if repairs and repair_seconds > 0 and phase == "service" and not waiting_for_tyres:
        elapsed = t * (duration + repair_seconds)
        clock = elapsed
        for part in repairs:
            seconds = REPAIR_TIME[part]
            if clock < seconds:
                job = part
                job_p = clock / seconds
                break
            clock -= seconds
            if part in WING_JOBS:
                live_wear[WING_JOBS.index(part)] = 0
        p = max(0, (elapsed - repair_seconds) / duration)
    handover = tyre_seconds(next_compound, fill) / duration if fill else float(next_compound is not None)
    if jam and not securing:
        p = min(p, handover * wheel_jam.LOOSEN_FRACTION)
    if not rendered:
        floor = _apron(team, current().teams[team], paint)
        s = floor.copy()
        centre = CX
        if phase == "in":
            centre -= 510 * (1 - t) ** 2
        elif phase == "out":
            centre += 190 * t * t
        elif phase == "merge":
            centre += 190
        if queued_number is not None and phase == "service":
            draw_car(s, (-120, CY * 2), SCALE * 2, 0, number=queued_number)
        elif queued_number is not None and phase == "queue":
            draw_car(s, (1792, CY * 2), SCALE * 2, 0, number=queued_number)
        tyre_p = min(1, p / handover) if change else 0
        fuel_p = min(1, max(0, (p - handover) / (1 - handover))) if fill else 0
        ready = job is None and not (repairs and phase in ("in", "queue")) and not waiting_for_tyres
        wheel_crew = (change and ready and staged is None and phase != "staging") or securing
        if wheel_crew:
            for front in (False, True):
                jack_p = 0.935 + 0.065 * jam.progress if securing else tyre_p
                _service_jack(s, front, jack_p, paint, crew)
        wing = wing if wing is not None else current().wings[number - 7]
        wing_job = job in WING_JOBS
        if wing_job:
            index = WING_JOBS.index(job)
            live_wear[index] = (wing_damage[index] if job_p < _WING_RELEASE
                                else 1 if job_p < _WING_SEAT else 0)
        if phase != "staging":
            draw_car(s, (centre * 2, CY * 2), SCALE * 2, 0, number=number, wing=wing,
                     wing_damage=live_wear, pigment=pigment, sponsors=sponsors)
        if wing_job and (wing.front if index == 0 else wing.rear):
            _wing_job(s, index == 0, job_p, paint, crew, number, wing, wing_damage[index], pigment, sponsors)
        elif job and not wing_job:
            _workshop(s, floor, job, job_p, paint, crew)
        if fill and ready and phase != "staging":
            _filler(s, fuel_p, paint, crew)
        if wheel_crew:
            for front in (False, True):
                for sign in (-1, 1):
                    corner = ("F" if front else "R") + ("L" if sign < 0 else "R")
                    if securing:
                        _wheel_job(s, floor, front, sign, 0.18 * (1 - jam.progress), paint, None, crew)
                    elif jam is not None and jam.corner == corner:
                        _wheel_job(s, floor, front, sign, tyre_p, paint, next_compound, crew, jam=jam)
                        if jam.phase in ("fetch", "backup"):
                            _backup_runner(s, front, sign, jam, paint, crew)
                    else:
                        _wheel_job(s, floor, front, sign, tyre_p, paint, next_compound, crew)
        for stage in staging:
            _tyre_staging(s, stage, paint, crew)
        release = 0 if jam else max(0, 1 - (1 - p) * duration / 0.8)
        marshal_offset = (-269, -40) if wing.front and WING_JOBS[0] in repairs else (0, 0)
        _marshal(s, min(1, release), paint, phase == "merge" or bool(hold) or waiting_for_tyres, crew, marshal_offset)
        pg.transform.smoothscale(s, (W, H), dst)

    task = {
        "in": "PIT ENTRY",
        "queue": "WAITING FOR CREW",
        "out": "PIT EXIT",
        "merge": "WAIT FOR GAP",
        "staging": "TYRE PREPARATION",
        "service": "NEW TYRES" if change and p < handover else "REFUELLING" if fill else "SERVICE",
    }[phase]
    if phase == "queue" and queued_number is not None:
        task = f"BEHIND {queued_number:02}"
    if job:
        task = {
            "Brakes": "BRAKE REPAIR",
            "Front": "FRONT SUSPENSION",
            "Rear": "REAR SUSPENSION",
            "Front wing": "FRONT WING CHANGE",
            "Rear wing": "REAR WING CHANGE",
        }.get(job, job.upper() + " REPAIR")
    if waiting_for_tyres or phase == "staging":
        task = _STAGING_TASKS[staged.phase] if staged else "TYRE PREPARATION"
    if wrong_car:
        task = "WRONG CAR"
    if jam:
        task = _JAM_TASKS[jam.phase]
    pg.draw.rect(dst, DARK, (0, 381, W, 53))
    pg.draw.rect(dst, paint[1], (0, 381, 64, 53))
    text(dst, f"{number:02}", 32, 406, 27, "title", WHITE, "center")
    text(dst, "HOLD" if hold else task, 80, 404, 18, "code", GOLD, max_w=188, spacing=1)
    if phase in ("out", "merge"):
        tyre = TYRES[compound]
    elif change:
        tyre = f"{TYRES[compound]} > {TYRES[next_compound]}"
    else:
        tyre = "KEEP " + TYRES[compound]
    if hold:
        tyre = hold.error
    elif jam and not securing:
        tyre = f"{jam.corner}  WHEEL NUT"
    elif staged and not skip_tyres and phase in ("staging", "in", "queue", "service"):
        tyre = f"{TYRES[staged.compound]} {staged.set_id}"
    text(dst, tyre.upper(), 290, 404, 17, "code", WHITE, max_w=210)
    units = f"{fuel:.1f} > {target:.1f}" if fill else f"{fuel:.1f}"
    quantity = allowance.label(fuel) if allowance else f"{units} LAPS"
    detail = f"{hold.mechanic}   +{hold.delay:.1f}s" if hold else f"FUEL  {quantity}"
    if not hold and staged and staged.wrong:
        requested = f"  >  {staged.requested_set_id}" if staged.requested_set_id else ""
        detail = staged.wrong.upper() + requested
    elif phase == "staging" and not hold:
        detail = ""
    elif wrong_car and not hold:
        mate = next((stage for stage in staging if stage.car + 7 != number), None)
        if mate:
            detail = f"SET HELD FOR {mate.car + 7:02}"
    decision = jam and jam.phase == "decision"
    if decision and not hold:
        detail = "PRESS 8 FOR CREW"
    elif securing and not hold:
        detail = f"{jam.corner}  " + ("WHEEL NUT" if jam.safe else "WHEEL AT RISK")
    text(dst, detail, 515, 404, 17, "code", GOLD if hold or decision else WHITE, max_w=250)
    text(
        dst,
        "" if phase == "staging" else "HOLD" if phase == "merge" or decision else f"{max(0, remaining):.1f} s",
        894,
        404,
        23,
        "code",
        JADE,
        "right",
        121,
    )
    pg.draw.rect(dst, paint[0], (64, 426, W - 64, 6))
    pg.draw.rect(dst, GOLD, (64, 426, round((W - 64) * t), 6))
