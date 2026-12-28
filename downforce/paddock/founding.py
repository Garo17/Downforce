"""A founding charter, freight map and the off-screen championships' race wire."""

import math
from random import Random

import pygame as pg

from ..career import ORIGINS
from ..draw import DARK, GOLD, WHITE
from .ruleset import AMBITIONS
from .sheet import BRASS, MINT

TERMS = (
    ("Independent", "Keep control. Meet an annual bank covenant."),
    ("Fabricator", "A chassis contact wants one customer car each year."),
    ("Manufacturer", "Develop an engine or pay royalties to the works."),
)


def map_plate(s, cfg, start, finish, box):
    if s.dst is None:
        return
    frame = pg.Rect(box)
    s.box(*frame, DARK)
    for x in range(frame.x+18, frame.right-10, 24):
        s.line(x, frame.y+12, x, frame.bottom-12, (26, 54, 57))
    for y in range(frame.y+18, frame.bottom-10, 24):
        s.line(frame.x+12, y, frame.right-12, y, (26, 54, 57))
    points = []
    east, north = zip(*((c.east, c.north) for c in cfg.countries), strict=True)
    for a, b in zip(east, north, strict=True):
        x = frame.x + 64 + round((a-min(east)) * (frame.w-128) / max(1, max(east)-min(east)))
        y = frame.y + 69 + round((max(north)-b) * (frame.h-140) / max(1, max(north)-min(north)))
        # Crowded coastlines need room for typeset country names, even on a small sheet.
        candidates = [(cx, cy) for cx in range(frame.x+58, frame.right-48, 15)
                      for cy in range(frame.y+62, frame.bottom-57, 11)]
        def penalty(pos, x=x, y=y):
            overlap = sum(max(0, 98-abs(pos[0]-px)) * max(0, 54-abs(pos[1]-py))
                          for px, py in points)
            return math.dist(pos, (x, y)) + overlap * 2
        points.append(min(candidates, key=penalty))
    for i, (x, y) in enumerate(points):
        rng = Random(1989 + i)
        outline = []
        for k in range(22):
            a = math.tau * k / 22
            r = rng.uniform(.6, 1.16)
            outline.append((x+round(42*r*math.cos(a)), y+round(32*r*math.sin(a))))
        pg.draw.polygon(s.dst, (27, 71, 65), outline)
        pg.draw.polygon(s.dst, (52, 99, 91), outline, 1)
    for i in range(len(points)):
        for j in range(i):
            if cfg.neighbours(i, j):
                s.line(*points[i], *points[j], (79, 137, 120))
    a = points[start]
    for i, pt in enumerate(points):
        if i == start or (finish is not None and i != finish):
            continue
        arc = [(round(a[0]*(1-t)+pt[0]*t),
                round(a[1]*(1-t)+pt[1]*t - min(39, math.dist(a, pt)*.15)*math.sin(t*math.pi)))
               for t in (f/40 for f in range(41))]
        for j in range(0, 40, 2):
            s.line(*arc[j], *arc[j+1], BRASS if i == finish else MINT)
    for i, (x, y) in enumerate(points):
        active = i in (start, finish)
        ink = GOLD if active else MINT
        pg.draw.circle(s.dst, ink, (x, y), 5 if active else 3)
        if active:
            pg.draw.circle(s.dst, ink, (x, y), 10, 1)
        name = cfg.countries[i].name.upper()
        s.write(name, x, y+22, 14, "code", WHITE if active else MINT, "center", 92)
    s.write("UBV   /   MOTOR CLUBS", frame.x+20, frame.y+23, 15, "code", BRASS, spacing=1)
    s.write("N  ↑", frame.right-20, frame.y+23, 16, "code", MINT, "right")
    s.write("FREIGHT ROUTES    /    SCHEMATIC", frame.x+20, frame.bottom-20, 13, "code", MINT, spacing=1)


def charter(b, s):
    cfg = b.charter
    country = cfg.countries[b.base]
    s.head("FOUNDING CHARTER", "GP1    /    01")
    s.title("Full campaign", "1947 — 1966    /    PREHISTORY", 51, 124)
    s.write(f"{b.name.upper()}    /    {ORIGINS[b.origin][0].upper()}", 52, 192,
            25, "title", width=522)
    s.write(TERMS[b.origin][1], 52, 226, 17, "body", width=523)
    s.write("01   HOME COUNTRY", 52, 276, 16, "code", s.theme.accent, spacing=1)
    s.switch("base", country.name + "    /    " + country.capital, 51, 299, 514, keys=True)
    s.write(f"Industry {country.industry}/5     Tradition {country.tradition}/5     {country.bloc} bloc",
            52, 363, 16, "code", width=516)
    s.write("02   PRINCIPAL'S AMBITION", 52, 411, 16, "code", s.theme.accent, spacing=1)
    s.switch("goal", AMBITIONS[b.goal], 51, 434, 514)
    s.keys.update({pg.K_UP: "world:goal-", pg.K_DOWN: "world:goal+"})
    s.write("03   CAREER SAVING", 52, 517, 16, "code", s.theme.accent, spacing=1)
    for i, mode in enumerate(("OPEN SLOTS", "IRONMAN")):
        s.button(f"save-{i}", 51+i*264, 539, 250, 44, f"{i+1}   {mode}", pg.K_1+i, selected=b.ironman == i)
    s.write("One rolling file. Recovery after a crash." if b.ironman else
            "Save during sessions and keep separate copies.", 52, 610, 17, "body", width=520)
    map_plate(s, cfg, b.base, None, (607, 182, 613, 381))
    s.write("40 historic races run before your first winter.", 608, 599, 19, "strong", width=598)
    s.write("Allow several minutes. Esc suspends the current race.", 608, 632, 17, "body", width=600)
    s.footer("← →   Home country     /     ↑ ↓   Ambition")
    s.button("sign-charter", 849, 683, 372, 51, "SIGN CHARTER     ENTER", pg.K_RETURN, primary=True)


def wire(b, s):
    c = b.career
    cup = c.world.academy if c.world.founded else c.world.past
    s.head("JUNIOR CHAMPIONSHIP" if cup.junior else "CHAMPIONSHIP HISTORY", "RACE WIRE")
    job = b.support
    venue = cup.venue(c.season.calendar).replace("_", " ")
    round_no = cup.slot + 1 if cup.junior else len(cup.races)+1
    rounds = cup.rounds if cup.junior else 40
    s.title(f"{cup.year}   /   {venue}", f"HEAT   {round_no:02}   /   {rounds:02}", 51, 125)
    s.box(51, 182, 1170, 137, DARK)
    progress = job.progress if job else 0
    s.write("CURRENT RACE" if job else "PREPARING GRID", 76, 214, 16, "code", MINT, spacing=2)
    s.write(f"{progress:3}%", 1195, 214, 22, "code", WHITE, "right")
    s.box(76, 240, 1119, 10, (45, 73, 73))
    s.box(76, 240, round(11.19 * progress), 10, BRASS)
    s.write("6 cars    /    Full physics    /    One flying heat", 76, 283, 16, "code", WHITE)
    count = len(cup.races)
    s.write(f"{count} result{'s' if count != 1 else ''} saved", 1196, 283, 16, "code", MINT, "right")
    s.write("ENTRY LIST", 52, 360, 16, "code", s.theme.accent, spacing=2)
    s.write("LATEST WINNERS", 648, 360, 16, "code", s.theme.accent, spacing=2)
    for i, driver in enumerate(cup.active):
        s.row(f"{i+7:02}   {driver.name}", cup.clubs[i//2].name, 52, 402+i*36, 537)
    for i, result in enumerate(reversed(cup.races[-6:])):
        s.row(f"{result.year}   {result.track.replace('_', ' ')}", result.winner,
              648, 402+i*36, 573, accent=i == 0)
    if not cup.races:
        s.write("The first result will appear here.", 648, 410, 18, "body")
    if cup.news:
        s.write(cup.news[-1], 52, 634, 18, "strong", s.theme.accent, width=1160)
    s.footer(b.wire_error or "Ctrl S saves this heat. Leaving suspends the race until you return.",
             "SUSPEND    ESC", "stop-wire")
    if b.wire_error:
        s.button("retry-wire", 1012, 687, 209, 43, "RETRY   ENTER", pg.K_RETURN, primary=True)
