"""Adelaide faceplates. See docs/1989-dashboards.md for reference notes."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, radians, sin

import numpy as np
import pygame as pg

from .cockpit_1989 import LAMPS, WHITE, _lamp
from .draw import text

SIZE = (348, 184)
ATLAS_TOP = 228
GREY = ((181, 190, 164), (18, 28, 30))
COOL = ((153, 177, 174), (12, 28, 39))
MOSS = ((167, 180, 128), (21, 30, 22))
STRAW = ((195, 184, 139), (35, 29, 20))
AMBER = ((32, 18, 12), (255, 166, 66))
RED = ((33, 13, 14), (255, 81, 45))
IVORY = ((13, 15, 17), (232, 226, 201))


@dataclass(frozen=True)
class Case:
    paint: tuple[int, int, int]
    edging: int
    brow: float  # Peak projection of the anti-glare lip in metres.


CAST = Case((49, 53, 55), 0x888A87, 0.009)
BLACK = Case((27, 28, 29), 0x454541, 0.015)
SLATE = Case((38, 44, 49), 0x60686C, 0.011)
ANODISED = Case((31, 34, 36), 0x50575B, 0.006)
RUBBER = Case((23, 24, 26), 0x383A3D, 0.018)


@dataclass(frozen=True)
class Window:
    rect: tuple[int, int, int, int]
    glass: tuple
    fields: tuple[str, ...] = ()
    tach: str = ""


@dataclass(frozen=True)
class Panel:
    # Right half of the case from top to bottom, in pixels from the centreline.
    profile: tuple[tuple[int, int], ...]
    windows: tuple[Window, ...]
    # Oil, shift, temperature. Negative offsets put captions on the left.
    lamps: tuple[tuple[int, int, int], ...]
    screws: tuple[tuple[int, int], ...]
    switches: str = "split"
    case: Case = BLACK

    @property
    def outline(self):
        return [(174 + x, y) for x, y in self.profile] + [
            (174 - x, y) for x, y in reversed(self.profile)
        ]


# A scale may occupy the head of a shared LCD or a separate sealed window.
PANELS = {
    "FW13": Panel(
        ((131, 3), (149, 11), (157, 27), (157, 159), (146, 174)),
        (Window((39, 42, 270, 101), GREY, ("speed", "rpm", "gear"), "sweep"),),
        ((77, 22, 26), (144, 22, 34), (229, 22, 31)),
        ((36, 22), (312, 22), (35, 157), (313, 157)),
        "right",
        CAST,
    ),
    "640": Panel(
        ((95, 2), (122, 14), (167, 116), (167, 153), (148, 179)),
        (
            Window((103, 34, 142, 39), GREY, ("rpm",)),
            Window((61, 89, 226, 56), STRAW, ("speed", "gear")),
        ),
        ((68, 45, 0), (174, 16, 30), (280, 45, 0)),
        ((95, 14), (253, 14), (31, 141), (317, 141)),
        "ferrari",
        ANODISED,
    ),
    "B189": Panel(
        ((48, 1), (89, 7), (126, 23), (153, 48), (165, 74), (165, 157), (146, 175)),
        (Window((43, 62, 262, 79), COOL, ("gear", "rpm", "speed"), "tape"),),
        ((102, 30, 27), (246, 30, -33), (174, 30, 0)),
        ((31, 75), (317, 75), (36, 153), (312, 153)),
        "left",
        SLATE,
    ),
    "101": Panel(
        ((128, 12), (153, 24), (165, 46), (165, 144), (153, 165)),
        (Window((51, 46, 246, 91), GREY, ("rpm", "gear", "speed"), "ramp"),),
        ((29, 84, 0), (174, 28, 34), (319, 84, 0)),
        ((51, 29), (297, 29), (36, 142), (312, 142)),
        case=RUBBER,
    ),
    "BT58": Panel(
        ((114, 4), (159, 35), (159, 147), (127, 177)),
        (
            Window((43, 46, 193, 96), MOSS, ("rpm", "speed"), "sweep"),
            Window((256, 58, 48, 74), AMBER, ("gear",)),
        ),
        ((93, 24, 26), (174, 24, 33), (265, 24, 0)),
        ((34, 37), (314, 37), (31, 138), (317, 138)),
        "right",
    ),
    "ORE-1": Panel(
        ((106, 8), (159, 21), (169, 36), (169, 151), (157, 175)),
        (
            Window((31, 50, 286, 33), IVORY, tach="tape"),
            Window((46, 99, 92, 44), COOL, ("speed",)),
            Window((154, 99, 148, 44), COOL, ("gear", "rpm")),
        ),
        ((67, 28, 25), (165, 27, 32), (281, 28, -30)),
        ((25, 31), (323, 31), (25, 144), (323, 144)),
        case=SLATE,
    ),
    "A11": Panel(
        ((141, 15), (164, 37), (164, 141), (141, 161)),
        (Window((38, 55, 272, 77), STRAW, ("speed", "gear", "rpm"), "tape"),),
        ((90, 34, 26), (174, 34, 32), (258, 34, 30)),
        ((28, 42), (320, 42), (28, 137), (320, 137)),
        "left",
        RUBBER,
    ),
    "CG891": Panel(
        ((94, 2), (133, 19), (159, 53), (149, 136), (109, 175)),
        (
            Window((41, 90, 127, 44), GREY, ("speed", "gear")),
            Window((186, 35, 120, 120), IVORY, tach="dial"),
        ),
        ((75, 29, 24), (146, 29, 31), (68, 64, 30)),
        ((40, 57), (306, 43), (80, 151), (306, 141)),
        "right",
        ANODISED,
    ),
    "M189": Panel(
        ((124, 4), (148, 22), (158, 53), (158, 151), (145, 173)),
        (
            Window((51, 43, 49, 98), RED, ("gear",)),
            Window((117, 43, 180, 98), MOSS, ("speed", "rpm"), "ramp"),
        ),
        ((68, 22, 29), (151, 22, 31), (248, 22, 31)),
        ((34, 55), (314, 55), (34, 145), (314, 145)),
        "stack",
    ),
    "JS33": Panel(
        ((103, 3), (129, 9), (157, 27), (169, 54), (169, 147), (141, 174)),
        (
            Window((40, 49, 268, 36), GREY, tach="ramp"),
            Window((52, 100, 244, 44), GREY, ("rpm", "speed", "gear")),
        ),
        ((75, 27, 32), (174, 26, 32), (273, 27, -26)),
        ((34, 35), (314, 35), (31, 138), (317, 138)),
        case=CAST,
    ),
    "BMS189": Panel(
        ((59, 1), (125, 26), (164, 60), (169, 140), (148, 173)),
        (
            Window((112, 33, 124, 124), IVORY, tach="dial"),
            Window((25, 65, 72, 72), IVORY, ("speed",), "round"),
            Window((251, 65, 72, 72), IVORY, ("gear",), "round"),
        ),
        ((72, 40, 29), (174, 16, 31), (276, 40, -31)),
        ((23, 67), (325, 67), (40, 151), (308, 151)),
        "left",
        ANODISED,
    ),
    "LC89": Panel(
        ((143, 16), (170, 39), (170, 136), (145, 161)),
        (
            Window((32, 54, 98, 78), MOSS, ("speed",)),
            Window((147, 54, 169, 78), MOSS, ("rpm", "gear"), "tape"),
        ),
        ((85, 34, 30), (174, 34, 30), (263, 34, 25)),
        ((23, 39), (325, 39), (23, 140), (325, 140)),
        "stack",
        SLATE,
    ),
    "MP4/5": Panel(
        ((61, 1), (103, 10), (130, 28), (158, 57), (167, 86), (167, 158), (150, 175)),
        (
            Window((56, 35, 236, 53), IVORY, tach="arc"),
            Window((48, 104, 252, 38), AMBER, ("speed", "rpm", "gear")),
        ),
        ((35, 73, 0), (174, 17, 33), (313, 73, 0)),
        ((105, 18), (243, 18), (31, 148), (317, 148)),
        "radio",
        RUBBER,
    ),
}


def _captions(code):
    if code in ("640", "M189", "BMS189"):
        return ("OLIO", "GIRI", "ACQUA"), ("KM/H", "GIRI", "MARCIA")
    if code in ("JS33", "LC89"):
        return ("HUILE", "REGIME", "EAU"), ("KM/H", "TR/MIN", "RAPP")
    return ("OIL", "SHIFT", "TEMP"), ("KM/H", "RPM", "GEAR")


def dial_angle(rpm):
    return radians(150 + 240 * min(1, max(0, rpm / 14000)))


def _polar(centre, radius, rpm):
    angle = dial_angle(rpm)
    return round(centre[0] + radius * cos(angle)), round(centre[1] + radius * sin(angle))


def _dial(s, rect, limit):
    centre, radius = rect.center, rect.width // 2
    # The fixed 14,000 rpm dial has a painted red sector for the fitted engine.
    pg.draw.circle(s, (58, 60, 58), centre, radius - 2, 1)
    if limit < 14000:
        sector = [_polar(centre, radius - 6, rpm) for rpm in range(limit, 14000, 100)]
        sector.append(_polar(centre, radius - 6, 14000))
        pg.draw.lines(s, (179, 46, 22), False, sector, 6)
    for i in range(57):
        rpm = i * 250
        colour = (255, 208, 156) if rpm >= limit else IVORY[1]
        major = i % 4 == 0
        start = _polar(centre, radius - 4, rpm)
        end = _polar(centre, radius - (13 if major else 10 if i % 2 == 0 else 7), rpm)
        pg.draw.line(s, colour, start, end, 2 if major else 1)
        if major:
            colour = (255, 103, 62) if rpm >= limit else IVORY[1]
            text(s, i // 4, *_polar(centre, radius - 21, rpm), 12, "strong", colour, "center")
    text(s, "x1000", rect.centerx, rect.centery - 18, 10, "strong", IVORY[1], "center")
    pg.draw.rect(s, (46, 47, 47), (rect.centerx - 31, rect.centery + 25, 62, 23), 1, 2)
    for sign in (-1, 1):
        screw = rect.centerx + sign * 20, rect.centery + 8
        pg.draw.circle(s, (104, 104, 97), screw, 2)
        pg.draw.line(s, (25, 24, 24), (screw[0] - 1, screw[1]), (screw[0] + 1, screw[1]))


@lru_cache(maxsize=64)
def _scale(tach, x, y, w, h, limit):
    # Cache the strokes so only the lit bars change each frame. The MP4/5
    # expands the working range, retaining the 14 mark above the game limit.
    lo, hi = (6000, max(14000, limit)) if tach == "arc" else (0, limit)
    step = 1000 if tach == "arc" else 2000
    ticks = (*range(lo, hi - step * 3 // 4, step), hi)
    start, span = x + 14, w - 28

    def rise(t):
        if tach == "arc":
            return round(22 * (2 * t - 1) ** 2)
        if tach == "sweep":
            return round(17 * (1 - t) ** 3)
        if tach == "ramp":
            return round(10 * (1 - t))
        return 0

    marks = []
    for tick in ticks:
        t = (tick - lo) / (hi - lo)
        marks.append((f"{tick / 1000:g}", start + round(span * t), y + 7 + rise(t)))
    bars = []
    for i in range(33):
        t = i / 32
        mid = start + round(span * t)
        top = y + 15 + rise(t)
        bottom = y + h - 3
        if tach == "arc":
            # The individual lenses fan out along the curve. Leave a dark
            # gap even where adjacent segments slope towards one another.
            a = (2 * t - 1) * 88 / span
            top += 5
            bars.append(
                tuple(
                    (mid + u - a * v, top + v + a * u)
                    for u, v in ((-2, 0), (2, 0), (2, 8), (-2, 8))
                )
            )
            continue
        left = mid - int(span / 64) + 1
        right = mid + int(span / 64) - 1
        bars.append(((left, top), (right, top), (right, bottom), (left, bottom)))
    return marks, bars


@lru_cache(maxsize=64)
def _cells(window):
    """Return the tachometer band and the individual numeric cells."""
    x, y, w, h = window.rect
    if window.tach == "dial":
        return 0, [("rpm", pg.Rect(x + w // 2 - 30, y + h // 2 + 26, 60, 21))]
    if window.tach == "round":
        return 0, [(window.fields[0], pg.Rect(x + 8, y + 14, w - 16, h - 28))]
    if not window.fields:
        return h, []
    band = {"sweep": 44, "ramp": 37, "tape": 28, "": 0}[window.tach]
    weights = {"speed": 4, "rpm": 6, "gear": 2.6}
    unit = w / sum(weights[k] for k in window.fields)
    cells = []
    pos = x
    for key in window.fields:
        end = pos + unit * weights[key]
        cells.append((key, pg.Rect(round(pos), y + band, round(end) - round(pos), h - band)))
        pos = end
    return band, cells


@lru_cache(maxsize=512)
def _segment(ch, width, height, glass):
    # Draw bevelled ends before filtering down to the size of this instrument.
    tile = pg.Surface((56, 90), pg.SRCALPHA)
    ink = glass[1]
    emitting = glass in (AMBER, RED)
    ghost = (*ink, 23 if emitting else 17)
    digits = (
        "abcdef",
        "bc",
        "abdeg",
        "abcdg",
        "bcfg",
        "acdfg",
        "acdefg",
        "abc",
        "abcdefg",
        "abcdfg",
    )
    lit = digits[int(ch)] if ch.isdigit() else ""
    # Separate the mitres at each junction. The slight rake is part of the
    # electrode pattern, so the unused strokes line up with the active ones.
    for key, (x, y) in zip(
        "abcdefg", ((5, 5), (43, 5), (43, 45), (5, 85), (5, 45), (5, 5), (5, 45))
    ):
        half = 5 if emitting else 4
        length = 40 if key in "bcef" else 38
        points = (
            (2, 0),
            (6, -half),
            (length - 6, -half),
            (length - 2, 0),
            (length - 6, half),
            (6, half),
        )
        if key in "bcef":
            points = [(b, a) for a, b in points]
        points = [(x + a + round((90 - y - b) * 0.07), y + b) for a, b in points]
        pg.draw.polygon(tile, ink if key in lit else ghost, points)
    return pg.transform.smoothscale(tile.premul_alpha(), (width, height))


def _number(s, field, rect, window, data):
    value = getattr(data, field)
    h = rect.height
    labelled = window.tach != "dial"
    height = min(60, h - (17 if labelled and h >= 42 else 6))
    centre = rect.centerx, rect.y + (h - (12 if labelled and h >= 42 else 0)) // 2
    if field == "gear" and value <= 0:
        text(
            s,
            "N" if value == 0 else "R",
            *centre,
            round(height * 1.25),
            "title",
            window.glass[1],
            "center",
            max_w=rect.width - 8,
        )
        return
    label = f"{value:5}" if field == "rpm" else f"{value:03}" if field == "speed" else str(value)
    pitch = min((rect.width - 6) // len(label), round(height * 0.82))
    width = pitch - max(1, pitch // 10)
    height = min(height, width * 2)
    left = centre[0] - ((len(label) - 1) * pitch + width) // 2
    for i, ch in enumerate(label):
        s.blit(
            _segment(ch, width, height, window.glass),
            (left + i * pitch, centre[1] - height // 2),
            special_flags=pg.BLEND_PREMULTIPLIED,
        )


def _enamel(panel):
    """Bake the paint grain and contact shadows once per case."""
    s = pg.Surface(SIZE, pg.SRCALPHA)
    pg.draw.polygon(s, panel.case.paint, panel.outline)
    y = np.arange(SIZE[1])[None, :]
    crown = panel.profile[0][1] + panel.case.brow * 1000
    light = 0.72 + 0.35 * np.clip((y - crown + 11) / 24, 0, 1) - 0.16 * y / SIZE[1]
    grain = np.random.default_rng(1989).normal(0, 3, SIZE)
    pixels = pg.surfarray.pixels3d(s)
    pixels[:] = np.clip(pixels * light[:, :, None] + grain[:, :, None], 0, 255)
    del pixels
    shade = pg.Surface(SIZE, pg.SRCALPHA)
    for u, v in panel.screws:
        pg.draw.circle(shade, (0, 0, 0, 88), (u, v + 2), 8)
    for u, v, _ in panel.lamps:
        pg.draw.circle(shade, (0, 0, 0, 100), (u, v + 3), 12)
    for window in panel.windows:
        rect = pg.Rect(window.rect).inflate(18, 18).move(0, 4)
        radius = rect.w // 2 if window.tach in ("dial", "round") else 10
        pg.draw.rect(shade, (0, 0, 0, 120), rect, border_radius=radius)
    s.blit(shade, (0, 0), special_flags=pg.BLEND_ALPHA_SDL2)
    pg.draw.polygon(s, (13, 15, 17), panel.outline, 2)
    return s


def _legends(s, chassis, code, panel, labels):
    # Narrow tape on the field-labelled cases and screen print on the rest.
    tape = chassis in ("FW13", "BT58", "ORE-1", "JS33", "MP4/5")
    for (x, y, offset), name in zip(panel.lamps, labels, strict=True):
        w = abs(offset) * 2 - 27 if offset else 29
        x += offset
        if not offset:
            y += 18
        if tape and offset:
            strip = pg.Rect(0, 0, min(w + 3, 8 * len(name) + 5), 15)
            strip.center = x, y
            pg.draw.rect(s, (13, 14, 15), strip)
            pg.draw.line(s, (77, 76, 72), strip.topleft, strip.topright)
            pg.draw.line(s, (8, 9, 10), strip.bottomleft, strip.bottomright)
        family = "code" if tape else "strong"
        text(s, name, x, y, 12 if offset else 10, family, WHITE, "center", max_w=w)
    # Keep the inspection mark away from the hub. The dial cluster has
    # space beside the oil and temperature warnings.
    if chassis == "CG891":
        text(s, chassis, 148, 64, 12, "code", (178, 180, 169), "center", spacing=1)
    elif chassis != "BMS189":
        baseline = panel.profile[-1][1] - 11
        for mark, x in ((chassis, 88), (code, 260)):
            text(s, mark, x, baseline, 10, "code", (161, 163, 151), "center", spacing=1)


def _glass(s, window):
    rect = pg.Rect(window.rect)
    back = window.glass[0]
    circular = window.tach in ("round", "dial")
    radius = rect.width // 2 if circular else 3
    for grow, colour in ((14, (45, 48, 50)), (12, (87, 91, 93)), (10, (9, 12, 15)), (0, back)):
        pg.draw.rect(s, colour, rect.inflate(grow, grow), border_radius=radius + grow // 2)
    if circular or window.glass in (RED, AMBER, IVORY):
        return
    # A polarising film catches more light towards one edge. Paint this
    # before the electrodes, leaving both active and dormant segments crisp.
    x, y = np.ogrid[: rect.w, : rect.h]
    light = 1.01 - 0.07 * y / rect.h - 0.035 * (2 * x / rect.w - 1) ** 2
    light -= 0.065 * np.exp(-y / 5)
    pixels = pg.surfarray.pixels3d(s.subsurface(rect))
    pixels[:] = pixels * light[:, :, None]


@lru_cache(maxsize=32)
def _plate(chassis, code, limit):
    panel = PANELS[chassis]
    s = _enamel(panel)
    labels, captions = _captions(chassis)
    _legends(s, chassis, code, panel, labels)
    for window in panel.windows:
        _glass(s, window)
        rect = pg.Rect(window.rect)
        back, ink = window.glass
        band, cells = _cells(window)
        if window.tach == "dial":
            _dial(s, rect, limit)
        elif band:
            marks, bars = _scale(window.tach, *rect.topleft, rect.width, band, limit)
            for value, x, y in marks:
                text(s, value, x, y, 11, "strong", ink, "center", max_w=25)
            ghost = tuple(round(a * 0.87 + b * 0.13) for a, b in zip(back, ink))
            for index, points in enumerate(bars):
                pg.draw.polygon(s, ghost, points)
                if window.tach == "arc":
                    x = (points[0][0] + points[1][0]) / 2
                    y = (points[0][1] + points[1][1]) / 2 - 2
                    pg.draw.line(s, ink, (x, y), (x, y - (5 if index % 4 == 0 else 2)))
        for i, (field, cell) in enumerate(cells):
            if i:
                divider = tuple((a + b) // 2 for a, b in zip(back, ink))
                pg.draw.line(s, divider, (cell.x, cell.top + 4), (cell.x, cell.bottom - 5))
            if cell.height >= 42:
                caption = captions[("speed", "rpm", "gear").index(field)]
                text(
                    s,
                    caption,
                    cell.centerx,
                    cell.bottom - 8,
                    10,
                    "strong",
                    ink,
                    "center",
                    max_w=cell.width - 6,
                    spacing=1,
                )
    return s


def panel_surface(data, *, hardware=True):
    """The renderer mounts solid lenses, bezels and fasteners over this plate."""
    panel = PANELS[data.chassis]
    s = _plate(data.chassis, data.code, data.redline).copy()
    if hardware:
        for x, y in panel.screws:
            pg.draw.circle(s, (15, 15, 17), (x, y), 7)
            pg.draw.circle(s, (86, 87, 86), (x, y), 6)
            pg.draw.circle(s, (158, 159, 151), (x, y - 1), 5)
            pg.draw.circle(s, (25, 26, 27), (x, y), 3)
        for (x, y, _), (_, _, colour), lit in zip(panel.lamps, LAMPS, data.lamps, strict=True):
            pg.draw.circle(s, (16, 18, 18), (x, y), 12)
            pg.draw.circle(s, (172, 170, 154), (x, y - 1), 11)
            _lamp(s, x, y, colour, lit)
            pg.draw.circle(s, (255, 239, 194) if lit else (157, 164, 166), (x - 2, y - 4), 1)
    for window in panel.windows:
        rect = pg.Rect(window.rect)
        band, cells = _cells(window)
        if hardware and window.tach == "dial":
            point = _polar(rect.center, rect.width // 2 - 9, data.rpm)
            tail = _polar(rect.center, -12, data.rpm)
            angle = dial_angle(data.rpm)
            across = pg.Vector2(-sin(angle), cos(angle)) * 2.5
            pg.draw.polygon(s, (245, 78, 32), (point, tail + across, tail - across))
            pg.draw.aaline(s, (255, 160, 75), rect.center, point)
            pg.draw.circle(s, (18, 18, 20), rect.center, 8)
            pg.draw.circle(s, (179, 179, 166), rect.center, 6)
            pg.draw.circle(s, (41, 42, 42), rect.center, 5)
        elif band:
            _, bars = _scale(window.tach, *rect.topleft, rect.width, band, data.redline)
            count, ink = data.bars, window.glass[1]
            if window.tach == "arc":
                count = max(0, 1 + (32 * (data.rpm - 6000)) // (max(14000, data.redline) - 6000))
                ink = AMBER[1]
            for points in bars[:count]:
                pg.draw.polygon(s, ink, points)
        for field, cell in cells:
            _number(s, field, cell, window, data)
    return s
