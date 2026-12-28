"""The drawing board and circuit preparation sheet."""

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame as pg

from . import __version__, graphics
from .adelaide_driver import supports as supports_v10
from .boost import torque_factor
from .car_art import draw_car
from .draw import (
    DIM,
    INK,
    LINE,
    PAPER,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    arrow,
    cross,
    drawing_board,
    flag,
    keys,
    lap_time,
    route_image,
    rule,
    text,
)
from .identity import PAINTS, current
from .terrain import profile


def track_name(path):
    return path.stem.replace("_", " ").replace("-", " ").strip() or "Custom"


def make_garage(track, record, duel=False, *, team_engine=None, gear_setup=None):
    img = pg.Surface((W, H))
    drawing_board(img, f"DF-01   /   v{__version__}", "HEAD TO HEAD" if duel else "TEAM GARAGE")
    text(img, "DOWNFORCE", 55, 166, 134, "title", INK, max_w=666)
    rule(img, 54, 242, 721, 242, INK)
    text(
        img,
        "STARTING GRID" if duel else "WREN RACING   /   YOUR TEAM",
        55,
        267,
        18,
        "code",
        RED,
        spacing=3,
    )
    plate = (
        f"TEAM AUDIO   /   {team_engine.litres:.1f} L {team_engine.code}"
        if team_engine else "V12   /   SINGLE-SEATER"
    )
    output = ("OUTPUT", "440 hp")
    if team_engine and team_engine.turbo:
        plate = f"{team_engine.code} TURBO  /  {team_engine.turbo.boost:.2f} BAR"
        limit = round(440 * torque_factor(team_engine.turbo.boost))
        output = ("BASE / FULL BOOST", f"440 / {limit} hp")
    text(img, plate, 720, 267, 17, "code", TEAL if team_engine else DIM, "right", spacing=2)
    teams = (
        (("07", "YOU", TEAL), ("09", "NEURAL AI", RED))
        if duel
        else (("07", "KIT ARDEN", TEAL), ("08", "LUCA BELLINI", TEAL))
    )
    for row, (number, driver, col) in enumerate(teams):
        y = 365 + row * 154
        rule(img, 216, y, 713, y, LINE)
        for x in (224, 706):
            cross(img, x, y, 6)
        for x in (346, 543):
            rule(img, x, y - 70, x, y + 70, LINE)
        text(img, number, 59, y - 12, 62, "title", col)
        text(img, driver, 60, y + 35, 17, "code", INK, spacing=2)
        draw_car(img, (494, y), 81, math.pi, number=int(number))
    rule(img, 56, 442, 718, 442, LINE)
    rule(img, 56, 602, 718, 602, LINE)
    transmission = "5-speed manual"
    if gear_setup:
        rows = [f"{len(s.ratios)}sp / {s.final / 100:.2f}" for s in gear_setup]
        transmission = rows[0] if duel else "    ".join(rows)
    for x, label, value in [
        (57, *output),
        (272, "MASS", "600 kg"),
        (475, "TRANSMISSION" if not gear_setup or duel else "07   /   08     FINAL DRIVE", transmission),
    ]:
        text(img, label, x, 632, 14, "code", DIM, spacing=1)
        text(img, value, x, 664, 26, "strong", INK, max_w=252)
    rule(img, 236, 621, 236, 679, LINE)
    rule(img, 444, 621, 444, 679, LINE)
    rule(img, 752, 78, 752, 698, INK)
    if duel:
        text(img, "CIRCUIT", 785, 119, 16, "code", RED, spacing=2)
    elif track.reverse:
        text(img, "REVERSED", 1216, 175, 15, "code", RED, "right", spacing=1)
    if not duel and supports_v10(track):
        text(img, track_name(track.path).upper(), 785, 160, 35, "title", INK, max_w=427)
    else:
        title_width = 311 if track.reverse and not duel else 427
        text(img, track_name(track.path).upper(), 785, 175, 50, "title", INK, max_w=title_width)
    rule(img, 785, 215, 1220, 215, LINE)
    line = profile(track) if not duel else None
    box = pg.Rect(789, 230, 212 if line is not None else 426, 208 if duel else 135)
    outline, _, _ = route_image(track, box, PAPER, INK, RED, thickness=8)
    img.blit(outline, box)
    if line is not None:
        span = float(line.max() - line.min())
        text(img, "ELEVATION RANGE", 1014, 251, 14, "code", DIM, spacing=1)
        text(img, f"{span:.1f} m", 1014, 277, 22, "code", TEAL)
        points = [
            (1014 + round(i * 1.25), 347 - round(float(v - line.min()) * 47 / max(1, span)))
            for i, v in enumerate(line)
        ]
        pg.draw.polygon(img, (203, 219, 196), [(1014, 352), *points, (points[-1][0], 352)])
        pg.draw.lines(img, TEAL, False, points, 2)
        pg.draw.circle(img, RED, points[0], 4)
    offset = 0 if duel else 72
    for x in (794, 1213):
        for y in (235, 433 - offset):
            cross(img, x, y, 4)
    rule(img, 785, 455 - offset, 1220, 455 - offset, LINE)
    for x, caption, value in [
        (785, "DISTANCE", f"{track.length / 1000:.3f} km"),
        (948, "GATES", str(max(0, len(track.gates) - 1))),
        (1053, "PERSONAL BEST", lap_time(record)),
    ]:
        text(img, caption, x, 479 - offset, 14, "code", DIM, spacing=1)
        text(img, value, x, 506 - offset, 23, "code", INK)
    rule(img, 22, 698, W - 23, 698, INK)
    if duel:
        keys(img, 47, 722, "WASD", "Drive")
        keys(img, 212, 722, "Q / E", "Shift")
        keys(img, 375, 722, "V", "Camera")
        keys(img, 505, 722, "TAB", "Map")
        keys(img, 611, 722, "F11", "Fullscreen")
    return img


@lru_cache(maxsize=1)
def _crew_portraits():
    # The garage also runs on machines without a 3D context.
    return pg.image.load(Path(__file__).with_name("data") / "pit_crews.png")


def crew_button(dst, rect, crew, hover):
    index = graphics.PIT_CREWS.index(crew)
    active = crew == graphics.crew_choice()
    back = TEAL if active else INK if hover else PAPER
    ink = WHITE if active or hover else INK
    pg.draw.rect(dst, back, rect)
    portraits = _crew_portraits()
    w = portraits.get_width() // len(graphics.PIT_CREWS)
    h = portraits.get_height() // len(PAINTS)
    dst.blit(portraits, (rect.x + 1, rect.y + 1), (index * w, current().paint * h, w, h))
    pg.draw.rect(dst, back if active or hover else LINE, rect, 1)
    x, y = rect.x + w + 12, rect.y + 19
    pg.draw.rect(dst, ink, (x, y, 24, 22), 1)
    text(dst, index + 4, x + 12, y + 11, 16, "code", ink, "center")
    if active:
        pg.draw.lines(dst, ink, False, [(x + 80, y + 11), (x + 86, y + 17), (x + 98, y + 5)], 3)
    text(dst, crew.upper(), x, rect.y + 63, 17, "code", ink, max_w=rect.right - x - 7)


def button(dst, rect, label, hover=False, primary=False, side=None):
    r = pg.Rect(rect)
    col = RED if primary else INK
    edge = col
    if primary or hover:
        pg.draw.rect(dst, (137, 42, 24) if hover and primary else col, r)
        col = WHITE
    else:
        pg.draw.rect(dst, PAPER, r)
        pg.draw.rect(dst, edge, r, 1)
    if label in ("<", ">"):
        d = 1 if label == ">" else -1
        x, y = r.center
        pg.draw.lines(dst, col, False, [(x - 4 * d, y - 8), (x + 4 * d, y), (x - 4 * d, y + 8)], 3)
    elif primary:
        text(dst, label, r.x + 21, r.centery, 30, "title", col, max_w=r.w - 128, spacing=1)
        if side:
            text(dst, side, r.right - 69, r.centery, 15, "code", col, "right", max_w=72)
        rule(dst, r.right - 52, r.centery, r.right - 22, r.centery, col, 3)
        pg.draw.lines(
            dst,
            col,
            False,
            [(r.right - 33, r.centery - 10), (r.right - 22, r.centery), (r.right - 33, r.centery + 10)],
            3,
        )
    else:
        text(dst, label, r.centerx, r.centery, 17, "code", col, "center", max_w=r.w - 10, spacing=1)


GARAGE_ACTIONS = [
    ("suspension", (458, 31, 91, 37), "SUSP.  S"),
    ("geometry", (555, 31, 113, 37), "GEOMETRY L"),
    ("brake-setup", (674, 31, 107, 37), "BRAKES F2"),
    ("gear-setup", (787, 31, 102, 37), "GEARS F3"),
    ("steering-weekend", (260, 706, 77, 33), "STEER HOME"),
    ("fitness-weekend", (341, 706, 79, 33), "DRIVER END"),
    ("mind-weekend", (424, 706, 67, 33), "MIND INS"),
    ("relations-weekend", (495, 706, 76, 33), "TEAM PGUP"),
    ("politics-weekend", (575, 706, 75, 33), "POL. PGDN"),
    ("engineers-weekend", (654, 706, 75, 33), "ENGINEER 9"),
    ("crew-weekend", (733, 706, 59, 33), "CREW U"),
    ("strategy-live-weekend", (796, 706, 94, 33), "STRATEGY P"),
    ("inspect", (894, 706, 59, 33), "VIEW J"),
    ("dyno", (957, 706, 69, 33), "SOUND B"),
    ("atlas", (785, 99, 189, 40), "CIRCUIT GUIDE  A"),
    ("era", (982, 99, 135, 40), "TURBO ERA  Y"),
    ("previous", (1125, 99, 43, 40), "<"),
    ("next", (1177, 99, 43, 40), ">"),
    ("edit", (785, 462, 99, 44), "SET START"),
    ("import", (891, 462, 83, 44), "IMPORT"),
    ("drive", (981, 462, 93, 44), "SOLO TEST"),
    ("setup", (1081, 462, 139, 44), "HEAD TO HEAD"),
    ("race-3d", (785, 516, 105, 45), "DRY 3D  3"),
    ("wet-3d", (897, 516, 105, 45), "WET 3D  4"),
    ("season", (1010, 516, 210, 45), "CHAMPIONSHIP  C"),
    ("aero", (785, 569, 111, 45), "WINGS  W"),
    ("ground", (904, 569, 188, 45), "GROUND EFFECT  F"),
    ("career", (1100, 569, 120, 45), "CAREER  K"),
    ("gp", (785, 622, 435, 60), "3D RACE WEEKEND", "ENTER"),
]


class Editor:
    """Work on a draft until 'Use circuit'. Track route data stays in metres."""

    def __init__(self, track):
        self.track = track
        self.points = []
        self.manual = not track.route
        space = pg.Rect(46, 108, 815, 554)
        self.zoom = min(space.w / track.width, space.h / track.height)
        self.area = pg.Rect(0, 0, round(self.zoom * track.width), round(self.zoom * track.height))
        self.area.center = space.center
        rgb = np.array([(177, 183, 146), (249, 244, 222), INK], dtype=np.uint8)
        raster = pg.surfarray.make_surface(rgb[track.cells.T].astype("uint8"))
        self.map = pg.transform.smoothscale(raster, self.area.size)
        self.error = ""
        self.instructions = ""

    def point(self, p):
        return pg.Vector2(self.area.topleft) + pg.Vector2(p) * self.zoom

    def click(self, pos):
        if not self.area.collidepoint(pos):
            return
        wxy = (pg.Vector2(pos) - self.area.topleft) / self.zoom
        if self.track.surface_at(*wxy) != 1:
            self.error = "Click on the white road."
            return
        self.error = ""
        if self.manual:
            self.points.append(tuple(wxy))
        else:
            self.track.set_start(*wxy, self.track.reverse)

    def action(self, cmd):
        self.error = ""
        if cmd == "reverse" and not self.manual:
            self.track.set_start(*self.track.route[0], not self.track.reverse)
        elif cmd == "manual":
            if self.track.design_half_width is not None:
                return
            self.manual = True
            self.points.clear()
        elif cmd == "undo" and self.points:
            self.points.pop()
        elif cmd == "trace":
            self.track.set_route(self.points)
            self.manual = False

    def draw(self, dst, mouse):
        drawing_board(dst, "CIRCUIT SETUP", "TRACK EDITOR")
        dst.blit(self.map, self.area)
        pg.draw.rect(dst, INK, self.area, 1)
        track = self.track
        if not self.manual:
            line = [self.point(p) for p in track.route]
            pg.draw.lines(dst, TEAL, True, line, 2)
            for g in track.gates[1:]:
                pg.draw.line(dst, TEAL, self.point(g.a), self.point(g.b), 2)
            for j in (0, len(line) // 3, len(line) * 2 // 3):
                k = (j + min(20, len(line) // 8)) % len(line)
                diff = line[k] - line[k - 2]
                arrow(dst, line[k], math.atan2(diff.y, diff.x), RED, 10)
            start = track.gates[0]
            pg.draw.line(dst, RED, self.point(start.a), self.point(start.b), 5)
            p = self.point(start.center)
            pg.draw.line(dst, INK, p, p + (0, -35), 2)
            flag(dst, p.x, p.y - 35, INK, 5, WHITE)
        else:
            points = [self.point(p) for p in self.points]
            if points:
                if self.area.collidepoint(mouse):
                    pg.draw.line(dst, TEAL, points[-1], mouse, 1)
                if len(points) > 1:
                    pg.draw.lines(dst, TEAL, False, points, 2)
                for j, p in enumerate(points):
                    pg.draw.circle(dst, RED if not j else INK, p, 4)
        rule(dst, 885, 78, 885, 697, INK)
        text(dst, track_name(track.path).upper(), 912, 133, 43, "title", max_w=314)
        label = "TRACE ROUTE" if self.manual else "START LINE"
        text(dst, label, 914, 202, 19, "code", RED, spacing=2)
        copy = (
            [
                "Click along the white road in",
                "driving order. Begin at the start,",
                "add points through every bend,",
                "then close the loop.",
            ]
            if self.manual
            else [
                "Click the white road to place",
                "the start line. Arrows show",
                "the driving direction. Short",
                "marks are required gates.",
            ]
        )
        for i, line in enumerate(copy):
            text(dst, line, 914, 244 + i * 29, 20, "body", max_w=311)
        info = (
            f"{len(self.points)} points"
            if self.manual
            else f"{track.length / 1000:.3f} km   /   {len(track.gates) - 1} gates"
        )
        text(dst, info, 914, 386, 19, "code", TEAL)
        rule(dst, 912, 410, 1228, 410)
        if track.decks:
            text(dst, "OVERPASS ROUTE LOADED", 914, 567, 16, "code", TEAL, spacing=2)
        elif "height" in track.layers:
            text(dst, "HEIGHT MAP LOADED", 914, 567, 16, "code", TEAL, spacing=2)
        rule(dst, 22, 694, W - 23, 694, INK)
        text(
            dst,
            self.error
            or "Scale   1 px = 0.5 m     /     White road     Green runoff     Black barriers",
            222,
            724,
            18,
            "code",
            RED if self.error else DIM,
            max_w=995,
        )

    def buttons(self):
        manual = [("manual", (912, 496, 316, 48), "CLEAR POINTS" if self.manual else "TRACE MANUALLY")]
        return [
            ("undo", (912, 435, 316, 48), "UNDO POINT")
            if self.manual
            else ("reverse", (912, 435, 316, 48), "REVERSE DIRECTION"),
            *(manual if self.track.design_half_width is None else []),
            (
                "trace" if self.manual else "confirm",
                (912, 592, 316, 66),
                "CLOSE LOOP" if self.manual else "USE CIRCUIT",
                "ENTER",
            ),
            ("cancel", (47, 706, 147, 34), "ESC  BACK"),
        ]
