"""Printed results of a single practice run or the three flying qualifying laps."""

import pygame as pg

from .car_art import draw_car
from .draw import (
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    lap_time,
    rule,
    text,
)
from .identity import current
from .pressure import setup_name
from .strategy_sheet import CODES, badge

PER_PAGE = 5


def buttons(run, page=0):
    stock = ("stock", (707, 706, 142, 34), "ENGINES   E")
    if run.qualifying:
        return [stock, ("to-grid", (883, 609, 337, 66), "STARTING GRID", "ENTER")]
    items = [
        stock,
        ("back-entry", (51, 609, 205, 66), "ESC  WEEKEND"),
        ("another", (604, 609, 270, 66), "R  MORE PRACTICE"),
        ("qualify", (888, 609, 332, 66), "QUALIFYING", "ENTER"),
    ]
    if page:
        items.append(("prev-times", (284, 617, 49, 50), "<"))
    if (page + 1) * PER_PAGE < run.laps:
        items.append(("next-times", (520, 617, 49, 50), ">"))
    return items


def _banner(dst, run):
    """The chequered strip carries the livery of the car that set the time."""
    leader = run.order[0]
    best = run.best[leader]
    if best is None:
        text(dst, "NO VALID LAPS", 51, 145, 48, "title", INK)
        note = (
            "The starting order follows the original draw."
            if run.qualifying
            else "Complete a timed lap in another practice run."
        )
        text(dst, note, 1219, 145, 20, "strong", DIM, "right", 730)
        return
    colour = current().colour(leader)
    pg.draw.rect(dst, colour, (51, 98, 1170, 105))
    tint = tuple(c + (255 - c) // 8 for c in colour)
    for row in range(5):
        for col in range(row % 2, 15, 2):
            pg.draw.rect(dst, tint, (1200 - col * 21, 98 + row * 21, 21, 21))
    text(dst, f"{leader + 7:02}", 106, 150, 70, "title", WHITE, "center", 89)
    rule(dst, 166, 114, 166, 187, tint, 2)
    title = "POLE POSITION" if run.qualifying else "FASTEST IN PRACTICE"
    text(dst, title, 193, 125, 17, "code", WHITE, spacing=2)
    name = "YOU" if run.human == leader else current().field[leader].name.upper()
    text(dst, name, 193, 166, 44, "title", WHITE, max_w=403)
    winning_lap = run.times[leader].index(best) + 1
    text(dst, f"FLYING LAP  {winning_lap:02}", 625, 125, 17, "code", WHITE, spacing=2)
    text(dst, lap_time(best), 625, 166, 42, "code", WHITE, max_w=255)
    draw_car(dst, (1055, 150), 49, 0, number=leader + 7)


def _lap(dst, x, y, times, index, best, fastest):
    if index >= len(times):
        text(dst, "-", x, y, 19, "code", DIM, "center")
    elif times[index] is None:
        text(dst, "INVALID", x, y, 17, "code", RED, "center")
    else:
        seconds = times[index]
        if seconds == best:
            pg.draw.rect(dst, GOLD if fastest else TEAL, (x - 54, y - 15, 108, 30))
        ink = WHITE if seconds == best and not fastest else INK
        text(dst, lap_time(seconds), x, y, 19, "code", ink, "center", 101)


def _table(dst, run, page):
    first = page * PER_PAGE
    count = min(PER_PAGE, run.laps - first)
    # On long practice runs place setup detail below the name to fit five laps.
    wide = count > 3
    start = 334 if wide else 474
    step = (928 - start) / max(count, 3)
    centers = [round(start + (j + 0.5) * step) for j in range(count)]
    headings = [(70, "GRID" if run.qualifying else "POS"), (122, "NO"), (235, "DRIVER")]
    if not wide:
        headings.append((402, "TYRE / PRESS."))
    if run.laps == 1:
        headings.extend([(550, "SECTOR 1"), (701, "SECTOR 2"), (852, "SECTOR 3")])
    else:
        headings.extend((x, f"LAP {first + k + 1:02}") for k, x in enumerate(centers))
    headings.extend([(1006, "BEST LAP"), (1151, "GAP")])
    for x, label in headings:
        text(dst, label, x, 227, 15, "code", DIM, "center", spacing=1)
    rule(dst, 51, 246, 1221, 246, INK)
    for pos, i in enumerate(run.order):
        y = 274 + 56 * pos
        if i < 2:
            pg.draw.rect(dst, current().tint, (51, y - 27, 1170, 55))
        if pos:
            rule(dst, 51, y - 28, 1221, y - 28)
        colour = current().colour(i)
        best = run.best[i]
        rank = pos + 1 if run.qualifying or best is not None else "-"
        text(dst, rank, 70, y, 24, "title", INK, "center")
        pg.draw.rect(dst, colour, (100, y - 15, 44, 30))
        text(dst, f"{i + 7:02}", 122, y, 18, "code", WHITE, "center")
        driver = current().field[i].name if i != run.human else "You"
        text(dst, driver, 162, y - 9, 20, "strong", INK, max_w=159)
        stint = run.stints[i]
        pressure = setup_name(stint.setup).upper()
        if wide:
            detail = f"{CODES[stint.compound]} / {pressure}"
        else:
            detail = current().teams[current().owner(i)].upper()
            badge(dst, (348, y), stint.compound)
            text(dst, pressure, 375, y, 15, "code", DIM, max_w=93)
        stopped = run.status[i] == "STOP"
        if stopped:
            detail = run.reasons[i].upper()
        text(dst, detail, 162, y + 14, 14, "code", RED if stopped else colour, max_w=158, spacing=1)
        if run.laps == 1:
            for x, seconds in zip((550, 701, 852), run.sectors[i]):
                value = f"{seconds:.3f}" if seconds is not None else "-"
                text(dst, value, x, y, 19, "code", INK, "center")
        else:
            for k, x in enumerate(centers):
                _lap(dst, x, y, run.times[i], first + k, best, pos == 0)
        if best is None:
            label = "INVALID" if run.laps == 1 and run.times[i] else "NO TIME"
            text(dst, label, 1006, y, 18, "code", RED, "center")
            text(dst, "-", 1151, y, 18, "code", DIM, "center")
        else:
            text(dst, lap_time(best), 1006, y, 22, "code", INK, "center", 133)
            gap = f"+{best - run.best[run.order[0]]:.3f}" if pos else "POLE" if run.qualifying else "P1"
            text(dst, gap, 1151, y, 19, "code", DIM if pos else TEAL, "center", 120)
    rule(dst, 51, 582, 1221, 582, INK)
    for x in (928, 1084):
        rule(dst, x, 247, x, 581, LINE)


def sheet(run, track_name, page=0):
    """Render once on arrival and again only when turning pages."""
    dst = pg.Surface((W, H))
    mode = "QUALIFYING" if run.qualifying else "PRACTICE"
    drawing_board(dst, track_name, mode)
    _banner(dst, run)
    _table(dst, run, page)
    rule(dst, 23, 698, 1256, 698, INK)
    if run.qualifying:
        text(
            dst,
            current().teams[0].upper(),
            52,
            643,
            20,
            "code",
            current().colours[0],
            max_w=180,
            spacing=2,
        )
        for i in (0, 1):
            x = 253 + i * 285
            rule(dst, x, 616, x, 668)
            text(
                dst,
                f"0{i + 7}  {current().field[i].short}",
                x + 23,
                642,
                18,
                "code",
                current().colours[0],
                max_w=145,
            )
            text(dst, f"P{run.order.index(i) + 1}", x + 249, 642, 35, "title", INK, "right")
        note = "Fastest valid lap sets the grid. Drivers without a time start at the back."
        text(dst, note, 51, 722, 16, "code", DIM, max_w=629)
        text(dst, "3 FLYING LAPS", 1218, 722, 16, "code", INK, "right", spacing=1)
    else:
        if run.laps > PER_PAGE:
            first = page * PER_PAGE
            label = f"LAPS {first + 1:02} - {min(first + PER_PAGE, run.laps):02}"
        else:
            valid = sum(t is not None for laps in run.times for t in laps)
            label = f"VALID LAPS   {valid} / {len(run.times) * run.laps}"
        text(dst, label, 427, 642, 17, "code", INK, "center")
        text(dst, "TRACK FAMILIARITY", 51, 722, 16, "code", TEAL, spacing=1)
        for i in (0, 1):
            banked = run.learned[i] + sum(t is not None for t in run.times[i])
            label = f"0{i + 7}  {current().field[i].short}   {min(3, banked)}/3"
            text(dst, label, 270 + 223 * i, 722, 17, "code", INK)
        text(dst, "Three valid laps give the full benefit.", 1218, 722, 16, "code", DIM, "right")
    return dst
