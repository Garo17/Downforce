"""The GP1 prizegiving print and its two-handled, gilt challenge cup."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

import pygame as pg

from .car_art import draw_car
from .draw import DARK, DIM, INK, LINE, WHITE, drawing_board, rule, text
from .identity import current

V = pg.Vector2
FOIL = (248, 200, 99)
AMBER = (202, 132, 49)
BRONZE = (133, 73, 28)
UMBER = (86, 47, 26)
SUN = (255, 236, 159)


def _arc(a, b, c, d, steps=32):
    """Points along a cubic curve, including the endpoints."""
    a, b, c, d = map(V, (a, b, c, d))
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        yield a * u**3 + b * (3 * t * u**2) + c * (3 * t**2 * u) + d * t**3


@lru_cache(maxsize=1)
def _engraving(year):
    # Work in a 500 by 400 box with the stem on x=0. Downsample the whole
    # print together to keep the edges of the handles and the cutting crisp.
    img = pg.Surface((1500, 1200), pg.SRCALPHA)

    def xy(p):
        return (round(750 + p[0] * 3), round(p[1] * 3))

    def fill(colour, pts):
        pg.draw.polygon(img, colour, [xy(p) for p in pts])

    def line(colour, width, pts):
        pg.draw.lines(img, colour, False, [xy(p) for p in pts], round(3 * width))

    def dot(colour, x, y, radius):
        pg.draw.circle(img, colour, xy((x, y)), radius * 3)

    def branches(t):
        return V(45 + 148 * sin(t), 185 + 177 * cos(t))

    for side in (-1, 1):

        def mirror(p, side=side):
            return side * p[0], p[1]

        line(FOIL, 3, [mirror(branches(i * 0.025)) for i in range(1, 94)])
        for n in range(13):
            t = 0.25 + n * 0.166
            for direction in (-1, 1):
                if n == 0 and direction == 1:
                    continue
                start = branches(t)
                stem = (branches(t + 0.2) - start).normalize()
                leaf = stem.rotate(direction * (32 if n < 12 else 18)) * (48 - 0.8 * n)
                normal = leaf.rotate(90) * 0.3
                end = start + leaf
                for half, colour in ((1, FOIL), (-1, AMBER)):
                    centre = start + leaf * 0.48 + normal * half
                    edge = _arc(start, centre, centre, end)
                    fill(colour, [mirror(v) for v in edge])
        # Each scroll handle has a rolled rim and a cast lower bracket.
        handle = list(_arc((70, 111), (110, -7), (191, 83), (113, 159), 160))
        handle.extend(_arc((113, 159), (94, 177), (87, 179), (64, 193)))
        curl = list(_arc((125, 58), (151, 96), (100, 113), (111, 82)))
        for curve in (curl, handle):
            for width, colour, offset in ((16, UMBER, 0), (13, FOIL, 0), (8, AMBER, 2), (3, SUN, -3)):
                positions = [mirror(p + (0, offset)) for p in curve]
                line(colour, width, positions)
                for x, y in positions:
                    dot(colour, x, y, width / 2)
        for colour, r in ((UMBER, 10), (FOIL, 8), (SUN, 4)):
            dot(colour, side * 111, 82, r)

    # Sweep strips of reflected light along the turned profile. A narrow
    # highlight on the left and warm shadow on the right give the cup depth.
    stops = (
        (-1, UMBER),
        (-0.94, AMBER),
        (-0.8, FOIL),
        (-0.68, SUN),
        (-0.57, WHITE),
        (-0.45, SUN),
        (-0.25, FOIL),
        (0.21, (232, 162, 58)),
        (0.44, AMBER),
        (0.56, BRONZE),
        (0.72, UMBER),
        (0.79, AMBER),
        (0.93, SUN),
        (0.97, BRONZE),
        (1, UMBER),
    )

    def turn(*profile):
        for (left, colour), (right, _) in pairwise(stops):
            edge = [(r * left, y) for r, y in profile]
            edge.extend((r * right, y) for r, y in reversed(profile))
            fill(colour, edge)

    def rim(width, y, size):
        turn((width - 3, y), (width, y + 2), (width, y + size - 2), (width - 3, y + size))
        line(SUN, 1, [(-width + 3, y), (width - 3, y)])
        line(UMBER, 2, [(-width + 3, y + size), (width - 3, y + size)])

    turn((24, 219), (16, 250), (14, 277), (19, 298), (30, 311), (55, 321), (55, 332))
    rim(27, 233, 9)
    rim(25, 251, 7)
    rim(22, 289, 6)
    rim(55, 316, 6)
    rim(65, 324, 8)
    turn((84, 79), (78, 115), (75, 151), (68, 185), (58, 202), (39, 218), (24, 224))
    # Fluted base of the bowl.
    for j in range(-5, 6):
        x = j * 12
        fill(BRONZE, [(x - 2, 178), (x, 194), (x * 0.35, 219)])
        fill(SUN, [(x, 178), (x + 3, 192), (x * 0.35, 219)])
    rim(36, 220, 10)
    rim(73, 169, 6)
    rim(83, 98, 5)
    turn((18, 38), (25, 46), (57, 54), (76, 64), (80, 74), (80, 80))
    rim(88, 73, 9)
    rim(84, 85, 7)
    rim(24, 33, 8)
    for colour, r in ((BRONZE, 16), (FOIL, 14)):
        dot(colour, 0, 19, r)
    dot(WHITE, -5, 14, 5)
    for colour, r in ((UMBER, 31), (SUN, 29), (BRONZE, 27), (DARK, 24)):
        dot(colour, 0, 136, r)
    text(img, "GP1", *xy((0, 136)), 50, "title", SUN, "center", 112)
    # Lacquered block and brass date plate.
    for w, y, h, colour in (
        (66, 333, 48, (50, 39, 29)),
        (72, 333, 5, UMBER),
        (72, 333, 2, SUN),
        (52, 344, 32, FOIL),
        (74, 380, 13, UMBER),
        (74, 380, 3, AMBER),
        (80, 389, 8, BRONZE),
        (80, 389, 3, FOIL),
    ):
        pg.draw.rect(img, colour, (*xy((-w, y)), 6 * w, 3 * h))
    for x in (-44, 44):
        dot(BRONZE, x, 360, 2)
    text(img, year, *xy((0, 360)), 72, "title", UMBER, "center", 201, 6)
    for x, y, r in [(-70, 72, 19), (138, 190, 9), (184, 51, 10), (-118, 256, 7)]:
        fill(
            WHITE,
            [
                (x - r, y),
                (x - r / 6, y - r / 6),
                (x, y - r * 1.4),
                (x + r / 6, y - r / 6),
                (x + r, y),
                (x + r / 6, y + r / 6),
                (x, y + r * 1.4),
                (x - r / 6, y + r / 6),
            ],
        )
    return img.premul_alpha()


@lru_cache(maxsize=6)
def _cup(height, year):
    return pg.transform.smoothscale(_engraving(year), (round(height * 1.25), height))


def trophy(dst, center, height):
    """A free-standing gilt cup and laurel branches on transparent ground."""
    image = _cup(round(height), current().year)
    return dst.blit(image, image.get_rect(center=center), special_flags=pg.BLEND_PREMULTIPLIED)


def _winner(dst, row, team, season):
    x = 1004 if team else 276
    i = row.index
    label = "CONSTRUCTORS' CHAMPIONSHIP" if team else "DRIVERS' CHAMPIONSHIP"
    reg = season.register
    owner = i if team else reg.team_for(i, season.records) if reg else i // 2
    name = current().teams[i] if team else reg.names[i] if reg else current().field[i].name
    text(dst, label, x, 147, 17, "code", FOIL, "center", 370, 2)
    text(dst, name.upper(), x, 198, 53, "title", WHITE, "center", 366)
    colour = current().colours[owner]
    for y in (292, 299, 306):
        rule(dst, x - 180, y, x + 180, y, colour, 4)
    if reg:
        entries = [(e, k) for e in reversed(season.records) for k in e.entry.indices(i, team)]
        numbers = list(dict.fromkeys(k for _, k in entries))
        if team:
            names = list(dict.fromkeys(reg.names[e.entry.people[k]].split()[-1] for e, k in entries))
            subtitle = "   /   ".join(names[:3]).upper()
        else:
            subtitle = f"{7 + numbers[0]:02}   /   {reg.teams[owner].upper()}"
        for j, number in enumerate(numbers[:2]):
            pair = len(numbers) > 1
            draw_car(dst, ((x+55-82*j, 267+83*j) if pair else (x-24, 307)),
                     42 if pair else 76, pi if pair else 0, number=7 + number, pigment=colour)
    elif team:
        draw_car(dst, (x + 55, 267), 42, pi, number=7 + 2 * i)
        draw_car(dst, (x - 27, 350), 42, pi, number=8 + 2 * i)
        subtitle = f"{current().field[2 * i].short}   /   {current().field[2 * i + 1].short}"
    else:
        draw_car(dst, (x - 24, 307), 76, 0, number=7 + i)
        subtitle = f"{i + 7:02}   /   {current().teams[i // 2].upper()}"
    text(dst, subtitle, x, 410, 17, "code", WHITE, "center", 350, 2)
    rule(dst, x - 181, 433, x + 181, 433, (103, 126, 106))
    for j, (stat, value) in enumerate(
        (("POINTS", row.points), ("WINS", row.wins), ("PODIUMS", row.podiums))
    ):
        cx = x + (j - 1) * 122
        text(dst, value, cx, 469, 38, "title", WHITE if j else FOIL, "center")
        text(dst, stat, cx, 508, 15, "code", WHITE, "center", 99, 1)


def draw(dst, season):
    """Draw the championship prizegiving, leaving the footer for navigation."""
    drivers, teams = season.standings(), season.standings(teams=True)
    drawing_board(dst, "FINAL   /   12 OF 12", "CHAMPIONSHIP   /   SEASON HONOURS")
    pg.draw.rect(dst, DARK, (48, 101, 1184, 450))
    pg.draw.rect(dst, (158, 135, 77), (56, 109, 1168, 434), 1)
    trophy(dst, (640, 295), 288)
    text(dst, "GRAND PRIX ONE", 640, 480, 25, "title", FOIL, "center", 245, 3)
    for team, table in ((False, drivers), (True, teams)):
        _winner(dst, table[0], team, season)
    for j, (table, i) in enumerate(((teams, 0), (drivers, 0), (drivers, 1))):
        rank, row = next((n, r) for n, r in enumerate(table, 1) if r.index == i)
        x = 51 + 395 * j
        if j:
            rule(dst, x - 12, 575, x - 12, 650, LINE)
        label = "YOUR CONSTRUCTOR" if not j else f"YOUR DRIVER    /    0{7 + i}"
        name = current().teams[0] if not j else season.register.names[i] if season.register else current().field[i].name
        text(dst, label, x + 10, 591, 15, "code", DIM, spacing=1)
        text(dst, name.upper(), x + 10, 630, 29, "title", current().colours[0], max_w=191)
        text(dst, f"P{rank}", x + 245, 627, 35, "title", INK, "center")
        text(dst, f"{row.points} PTS", x + 361, 628, 17, "code", current().colours[0], "right")
    rule(dst, 23, 674, 1256, 674, INK)
