"""Live and end-of-session tyre readings in physical wheel order."""

from math import pi

import pygame as pg

from . import rubber_desk
from .car_art import draw_car
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .identity import current
from .pressure import setup_name
from .stint import TYRES, WET

REPORT = pg.Rect(183, 144, 914, 434)
CORNERS = ("FRONT LEFT", "FRONT RIGHT", "REAR LEFT", "REAR RIGHT")
SHORT = ("FL", "FR", "RL", "RR")
BANDS = ("INNER", "MIDDLE", "OUTER")
PANEL = (21, 49, 51)
GRID = (30, 56, 58)
LINE = (61, 87, 89)
SILVER = (182, 208, 199)
COLD = (119, 193, 232)
MINT = (135, 231, 174)
HOT = (255, 133, 92)
SELECT = ("tread-0", "tread-1", "tread-compare")


def tabs(area, condition=False, pressure=False):
    return [
        (name, (area.x + x, area.y + 10, width, 33), label)
        for name, x, width, label in (
            ("tread-condition", 322, 134, "HEAT   U" if condition else "CONDITION  U"),
            ("tread-pressure", 462, 96, "HEAT   O" if pressure else "PSI   O"),
            ("tread-0", 564, 52, "07"),
            ("tread-1", 622, 52, "08"),
            ("tread-compare", 680, 100, "COMPARE"),
            ("tread-close", 786, 114, "CLOSE   Y"),
        )
    ]


def tab(dst, mouse, cmd, box, label, selected):
    r = pg.Rect(box)
    hover = r.collidepoint(mouse)
    toggle(dst, r, label, hover, selected is not None and cmd == SELECT[selected], True)
    return hover


def shortcut(dst, mouse, cmd, box, selected, post=False):
    r = pg.Rect(box)
    hover = r.collidepoint(mouse)
    if cmd.startswith("rubber-"):
        if hover or selected in (int(cmd[-1]), 2):
            pg.draw.rect(dst, GOLD if hover else TEAL, r, 2)
    else:
        toggle(dst, r, "TYRES   Y", hover, False, not post)
    return hover


def window(stint):
    return (57, 80) if stint.compound == WET else (82, 98)


def colour(temp, low, high):
    if temp < low:
        return COLD
    if temp > high:
        return HOT if temp >= high + 8 else GOLD
    return MINT


def _name(i):
    return f"0{7 + i}   {current().field[i].short}"


def _spec(s):
    tyre = getattr(s, "set_id", None) or TYRES[s.compound]
    return f"{tyre}  /  {setup_name(s.setup)}".upper()


def worst(s):
    wear = s.tread.wear
    j = wear.index(max(wear))
    if max(wear) - min(wear) < 0.0005:
        return f"EVEN   {wear[j]:.1%}"
    return f"{SHORT[j // 3]} {BANDS[j % 3]}   {wear[j]:.1%}"


def _cell(dst, s, j, x, y, width, small=False):
    temp, wear = s.tread.temps[j], s.tread.wear[j]
    shade = colour(temp, *window(s))
    height = 24 if small else 31
    pg.draw.rect(dst, shade, (x, y, width, height), border_radius=2)
    text(
        dst,
        f"{temp:.1f}°",
        x + width // 2,
        y + height // 2,
        17 if small else 19,
        "code",
        DARK,
        "center",
    )
    ink = HOT if wear >= 0.8 else GOLD if wear >= 0.65 else WHITE
    text(
        dst,
        f"{wear:.1%}",
        x + width // 2,
        y + height + 12,
        15 if small else 16,
        "code",
        ink,
        "center",
    )
    line = y + height + 22
    pg.draw.rect(dst, LINE, (x, line, width, 4))
    pg.draw.rect(dst, ink if wear >= 0.65 else GOLD, (x, line, round(width * wear), 4))


def _wheel(dst, s, k):
    right = k % 2
    x = 597 if right else 17
    y = 67 if k < 2 else 207
    # A plan view. Put the inboard strip nearest the centreline on either side.
    side = 1 if right else -1
    centre = 457 + side * 40
    y0 = 135 if k < 2 else 270
    rule(dst, centre + side * 15, y0, x if right else x + 300, y0, SILVER)
    pg.draw.rect(dst, PANEL, (x, y, 300, 126))
    pg.draw.rect(dst, LINE, (x, y, 300, 126), 1)
    text(dst, CORNERS[k], x + 11, y + 17, 16, "code", WHITE, spacing=1)
    if s.water:
        text(dst, f"{s.film[k]:.0%} WET", x + 157, y + 17, 13, "code",
             HOT if s.lift[k] >= .045 else COLD, "center")
    delta = s.tread.temps[3 * k] - s.tread.temps[3 * k + 2]
    text(
        dst,
        f"I−O  {delta:+.1f}°",
        x + 289,
        y + 17,
        14,
        "code",
        GOLD if abs(delta) >= 12 else SILVER,
        "right",
    )
    rule(dst, x + 1, y + 32, x + 298, y + 32, LINE)
    for slot in range(3):
        band = slot if right else 2 - slot
        j = 3 * k + band
        xx = x + 10 + slot * 95
        text(dst, BANDS[band], xx + 45, y + 45, 14, "code", SILVER, "center", spacing=1)
        _cell(dst, s, j, xx, y + 56, 90)
        col = colour(s.tread.temps[j], *window(s))
        pg.draw.rect(
            dst, col, (centre - 10 + slot * 7, y0 - 13, 6, 27), border_radius=1
        )


def _single(dst, s, i, puncture):
    text(dst, _name(i), 17, 27, 22, "title", WHITE, max_w=118)
    text(dst, _spec(s), 306, 27, 14, "code", MINT, "right", 162)
    for x in range(327, 597, 16):
        rule(dst, x, 54, x, 346, GRID)
    for y in range(66, 347, 16):
        rule(dst, 318, y, 596, y, GRID)
    for y in range(60, 346, 12):
        rule(dst, 457, y, 457, y + 5, LINE)
    draw_car(dst, (457, 213), 55, -pi / 2, number=7 + i)
    for k in range(4):
        _wheel(dst, s, k)
    low, high = window(s)
    rule(dst, 17, 347, 897, 347, LINE)
    text(dst, "TEMP °C", 17, 370, 15, "code", WHITE)
    for x, col, label in (
        (101, COLD, "COLD"),
        (181, MINT, f"{low}–{high}°"),
        (286, GOLD, "WARM"),
        (364, HOT, "HOT"),
    ):
        pg.draw.rect(dst, col, (x, 364, 12, 12))
        text(dst, label, x + 19, 370, 15, "code", SILVER)
    text(dst, "WEAR USED", 17, 405, 15, "code", GOLD)
    text(
        dst,
        f"AVG  {s.wear:.1%}    SET AGE  {s.age:.1f} LAPS",
        127,
        405,
        15,
        "code",
        WHITE,
    )
    rule(dst, 437, 358, 437, 420, LINE)
    text(dst, "MOST WORN", 456, 370, 15, "code", SILVER)
    text(dst, worst(s), 456, 405, 19, "code", HOT if s.tread.peak >= 0.8 else GOLD)
    text(dst, "EST. LIFE", 891, 370, 15, "code", SILVER, "right")
    life = f"{puncture} FLAT" if puncture else f"{s.life:.1f} LAPS"
    text(dst, life, 891, 405, 20, "code", HOT if puncture else WHITE, "right")


def _compare(dst, stints):
    text(dst, "TYRES", 17, 27, 23, "title", WHITE)
    text(dst, "°C   /   WEAR USED", 301, 27, 15, "code", GOLD, "right")
    rule(dst, 457, 64, 457, 423, LINE)
    for i, s in enumerate(stints):
        x = 17 + i * 452
        text(dst, _name(i), x, 78, 20, "title", WHITE, max_w=168)
        text(dst, _spec(s), x + 428, 78, 15, "code", MINT, "right", 234)
        low, high = window(s)
        for n, label in enumerate(BANDS):
            text(
                dst,
                label,
                x + 120 + 123 * n,
                107,
                14,
                "code",
                SILVER,
                "center",
                spacing=1,
            )
        for k in range(4):
            y = 124 + k * 59
            text(dst, SHORT[k], x + 21, y + 22, 20, "code", WHITE, "center")
            for band in range(3):
                _cell(dst, s, 3 * k + band, x + 62 + 123 * band, y, 116, True)
        rule(dst, x, 365, x + 428, 365, LINE)
        text(dst, f"WINDOW  {low}–{high}°", x, 386, 15, "code", MINT)
        text(
            dst,
            f"AVG  {s.temp:.1f}°  /  {s.wear:.1%}",
            x + 428,
            386,
            15,
            "code",
            WHITE,
            "right",
        )
        text(dst, "MOST WORN", x, 411, 15, "code", SILVER)
        text(
            dst,
            worst(s),
            x + 428,
            411,
            16,
            "code",
            HOT if s.tread.peak >= 0.8 else GOLD,
            "right",
        )


def draw(dst, run, selected, condition=False, review=False, pressure=False):
    dst.fill(DARK)
    rule(dst, 1, 53, 912, 53, LINE)
    if pressure:
        from . import pressure_desk

        pressure_desk.draw(dst, run, selected, review)
    elif condition:
        rubber_desk.draw(dst, run, selected, review)
    elif selected == 2:
        _compare(dst, run.stints[:2])
    else:
        _single(dst, run.stints[selected], selected, run.cars[selected].puncture)
    pg.draw.rect(dst, INK, dst.get_rect(), 2)


def diagnosis(s):
    """Describe the measured pattern, never infer pressure from a cold, unused set."""
    if s.age < 0.1:
        return "Too little running to read the tread pattern."
    if s.tread.peak >= 0.8:
        return (
            "A section is at the wear limit."
            if s.tread.peak == 1
            else "A section has entered the last 20% of its life."
        )
    means = [sum(s.tread.temps[k::3]) / 4 for k in range(3)]
    inner, centre, outer = means
    crown = centre - (inner + outer) / 2
    if crown > 4:
        return "Hot middle. Try a lower pressure on the next run."
    if crown < -4:
        return "Hot shoulders. Try more pressure on the next run."
    if abs(inner - outer) > 7:
        return (
            "Inner edges run hotter. Try less negative camber."
            if inner > outer
            else "Outer edges run hotter. Check camber under load."
        )
    low, high = window(s)
    if s.temp > high:
        return "Above the temperature window. Try a calmer pace."
    if s.temp < low:
        return "Below the temperature window. Allow more warm-up."
    return "Even heat across the width on average."


def report(dst, mouse, run, selected, race, condition=False, pressure=False):
    drawing_board(dst, "FINAL SET", "TYRE REPORT")
    text(
        dst,
        "RACE" if race else "QUALIFYING" if run.qualifying else "PRACTICE",
        183,
        111,
        26,
        "title",
        INK,
    )
    text(
        dst,
        "TYRE PRESSURE AND TEMPERATURE AT THE END OF THE RUN"
        if pressure
        else "TYRE CONDITION AT THE END OF THE RUN"
        if condition
        else "TEMPERATURE AND WEAR AT THE END OF THE RUN",
        1097,
        112,
        16,
        "code",
        DIM,
        "right",
    )
    draw(dst.subsurface(REPORT), run, selected, condition, review=True, pressure=pressure)
    hover = False
    for cmd, box, label in tabs(REPORT, condition, pressure):
        hover |= tab(dst, mouse, cmd, box, label, selected)
    for i, s in enumerate(run.stints[:2]):
        y = 611 + 39 * i
        text(dst, _name(i), 183, y, 18, "code", TEAL, max_w=176)
        note = rubber_desk.advice(run, i, review=True) or diagnosis(s)
        text(dst, note, 386, y, 19, "strong", INK, max_w=710)
    rule(dst, 183, 679, 1097, 679, INK)
    text(dst, "7 / 8   CAR     9   COMPARE", 183, 712, 16, "code", DIM)
    text(dst, "ESC   RETURN TO RESULTS", 1097, 712, 16, "code", RED, "right")
    return hover
