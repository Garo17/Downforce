"""The pit wall's driver observations and radio calls for both team cars."""

from math import pi

import pygame as pg

from . import psychology
from .brake_board import MINT, SILVER, WIDTH, _location
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    rule,
    text,
)
from .identity import current

PANELS = (48, 654)
FACE = (11, 26, 29)
FACE_LINE = (57, 80, 79)
BUTTON = (253, 248, 230)
INACTIVE = (233, 228, 211)
INACTIVE_INK = (101, 106, 92)


def _controls(w, i, x):
    for n, (job, label) in enumerate(psychology.ORDERS.items()):
        row, col = divmod(n, 3)
        box = (x + 18 + col * 183, 570 + row * 48, 176, 41)
        yield job, box, label, w.phase == "live" and psychology.available(w, i, job)


def _buttons(w):
    for i, x in enumerate(PANELS):
        for job, box, label, enabled in _controls(w, i, x):
            if enabled:
                yield f"mind-{job}-{i}", i, job, box, label


def buttons(w):
    return [(cmd, box, label) for cmd, _, _, box, label in _buttons(w)] + [
        ("mind-close", (990, 701, 233, 37), "BACK   ESC"),
    ]


def action(w, cmd):
    for key, i, job, _, _ in _buttons(w):
        if cmd == key:
            psychology.order(w, i, job)
            return True
    return False


def _draw_control(dst, box, label, enabled, selected, over=False):
    rect = pg.Rect(box)
    if over or selected:
        back, edge, ink = (INK if over else TEAL), INK, WHITE
    elif enabled:
        back, edge, ink = BUTTON, LINE, INK
    else:
        back, edge, ink = INACTIVE, LINE, INACTIVE_INK
    pg.draw.rect(dst, back, rect)
    pg.draw.rect(dst, edge, rect, 1)
    if selected:
        pg.draw.rect(dst, GOLD, (rect.x + 6, rect.y + 7, 3, rect.h - 14))
    text(dst, label.upper(), *rect.center, 16, "code", ink, "center", rect.w - 22)


def _selected(driver, job):
    return (
        job != "quiet"
        and driver is not None
        and driver.order == job
        and driver.remaining > 0
    )


def control(dst, w, cmd, over):
    if not over:
        return
    for key, i, job, box, label in _buttons(w):
        if cmd == key:
            _draw_control(
                dst, box, label, True, _selected(psychology.state(w, i), job), True
            )
            return


def _header(dst, w, run):
    phase = {
        "briefing": "BRIEFING",
        "timed": "PAUSED",
        "live": "PAUSED",
        "times": "REVIEW",
        "result": "RESULT",
    }.get(w.phase, "GARAGE")
    drawing_board(dst, f"{phase}    INSERT", "DRIVER PSYCHOLOGY")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=570)
    timed = w.phase in ("briefing", "timed", "times")
    if timed:
        qualifying = run.qualifying if run is not None else w.weekend.is_q
        session = "QUALIFYING" if qualifying else "FREE PRACTICE"
    elif run is not None:
        session = f"GRAND PRIX  /  LAP {run.lap:02} OF {run.laps:02}"
    else:
        session = "GRAND PRIX"
    text(dst, session, 1232, 115, 17, "code", TEAL, "right", spacing=1)


def _radio_icon(dst, x, y):
    pg.draw.rect(dst, FACE_LINE, (x, y, 50, 50), 1, border_radius=3)
    pg.draw.arc(dst, GOLD, (x + 11, y + 10, 28, 28), 0, pi, 2)
    pg.draw.rect(dst, GOLD, (x + 10, y + 24, 6, 11), border_radius=2)
    pg.draw.rect(dst, GOLD, (x + 34, y + 24, 6, 11), border_radius=2)
    pg.draw.lines(
        dst, GOLD, False, [(x + 37, y + 34), (x + 37, y + 39), (x + 25, y + 39)], 2
    )


def _observations(dst, x, driver):
    pg.draw.rect(dst, DARK, (x + 1, 194, WIDTH - 2, 226))
    text(dst, "ATTITUDE", x + 18, 220, 14, "code", SILVER, spacing=1)
    text(dst, driver.mood, x + 18, 252, 32, "title", WHITE, max_w=257)
    rule(dst, x + 290, 213, x + 290, 267, FACE_LINE)
    text(dst, "TRACK CUE", x + 310, 220, 14, "code", SILVER, spacing=1)
    text(dst, driver.cue, x + 310, 252, 25, "strong", GOLD, max_w=250)

    pg.draw.rect(dst, FACE, (x + 18, 283, 542, 119))
    pg.draw.rect(dst, FACE_LINE, (x + 18, 283, 542, 119), 1)
    _radio_icon(dst, x + 32, 312)
    text(dst, "DRIVER RADIO", x + 98, 305, 14, "code", SILVER, spacing=1)
    text(dst, f"“{driver.quote}”", x + 98, 338, 23, "strong", WHITE, max_w=445)
    if driver.response:
        text(dst, "REPLY", x + 98, 377, 13, "code", SILVER, spacing=1)
        text(dst, driver.response, x + 152, 377, 16, "body", MINT, max_w=390)

    for y, label, note in (
        (439, "ENGINEER'S NOTE", driver.report),
        (498, "PIT WALL ADVICE", driver.advice),
    ):
        text(dst, label, x + 18, y, 14, "code", TEAL, spacing=1)
        text(dst, note, x + 18, y + 25, 20, "body", INK, max_w=542)


def _orders(dst, w, i, x, driver, location):
    controls = tuple(_controls(w, i, x))
    if w.phase != "live":
        status = "AVAILABLE IN THE RACE"
    elif location in ("RETIRED", "FINISHED"):
        status = "CHANNEL CLOSED"
    elif driver.cooldown > 0:
        status = f"NEXT CALL IN {driver.cooldown:.0f} s" if driver.cooldown >= 1 else "CHANNEL CLEARING"
    elif not any(enabled for _, _, _, enabled in controls):
        status = "CHANNEL UNAVAILABLE"
    elif driver.remaining > 0 and driver.order != "quiet":
        status = f"CALL IN EFFECT   {driver.remaining:.0f} s" if driver.remaining >= 1 else "CALL ENDING"
    else:
        status = "READY TO CALL"
    rule(dst, x + 18, 539, x + 560, 539, LINE)
    text(dst, "RADIO ORDERS", x + 18, 555, 14, "code", TEAL, spacing=1)
    text(dst, status, x + 560, 555, 13, "code", DIM, "right", spacing=1)
    for job, box, label, enabled in controls:
        _draw_control(dst, box, label, enabled, _selected(driver, job))


def report(w):
    """Render the stored impressions without advancing the session."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        driver = psychology.state(w, i)
        name = driver.name if driver is not None else team.field[i].name
        location = _location(run, i) if run is not None else "GARAGE"
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 538))
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 538), 1)
        pg.draw.rect(dst, team.colours[0], (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        text(dst, f"{i + 7:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, name.upper(), x + 74, 171, 24, "title", WHITE, max_w=325)
        text(dst, location, x + 560, 171, 15, "code", WHITE, "right", 148, spacing=1)
        if driver is None:
            text(
                dst,
                "No driver report",
                x + WIDTH // 2,
                412,
                24,
                "strong",
                DIM,
                "center",
            )
            continue
        _observations(dst, x, driver)
        _orders(dst, w, i, x, driver, location)
    if (
        w.phase == "entry"
        and getattr(w, "mind_setup", None) == psychology.PRESSURE_TEST
    ):
        hint = "1988 PRESSURE TEST    /    07 is under pressure. 08 is frustrated. Press Esc then R to race."
    elif w.phase == "live":
        hint = "Close the panel to resume the race. Leave Alone cancels the current call."
    else:
        hint = "Compare both drivers here before choosing a radio call in the race."
    text(dst, hint, 50, 720, 17, "strong", INK, max_w=700)
    return dst
