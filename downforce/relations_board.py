"""Both team cars' paddock relationships and race orders on the pit wall."""

import pygame as pg

from . import relationships
from .brake_board import MINT, SILVER, WIDTH, _location
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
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
FOOTER = (
    ("mind", (843, 701, 137, 37), "MIND   INS"),
    ("relations-close", (990, 701, 233, 37), "BACK   ESC"),
)
LEDGER = (251, 246, 229)
TEAM_ROW = (224, 232, 214)
NOTE = (26, 51, 52)
FACE_LINE = (71, 94, 85)
INACTIVE = (233, 228, 211)
INACTIVE_INK = (101, 106, 92)
TACTICS = {
    "race": "Free to race",
    "hold": "Holding position",
    "yield": "Letting teammate by",
    "defend": "Defending position",
}


def _controls(w, i, x, driver):
    place_job, place_label = ("return", "Give back") if driver.loan else ("loan", "Lend place")
    orders = (
        ("race", "Free to race", (x + 18, 567, 176, 37)),
        ("hold", "Hold", (x + 201, 567, 176, 37)),
        ("yield", "Let by", (x + 384, 567, 176, 37)),
        ("talk", "Clear the air", (x + 18, 611, 267, 37)),
        (place_job, place_label, (x + 292, 611, 268, 37)),
    )
    for job, label, box in orders:
        enabled = w.phase == "live" and relationships.available(w, i, job)
        selected = w.phase == "live" and job == driver.tactic
        yield f"relations-{job}-{i}", job, box, label, enabled, selected


def _buttons(w):
    if w.phase == "live":
        for i, x in enumerate(PANELS):
            driver = relationships.view(w, i)
            for key, job, box, label, enabled, selected in _controls(w, i, x, driver):
                if enabled:
                    yield key, i, job, box, label, selected


def buttons(w):
    return [(key, box, label) for key, _, _, box, label, _ in _buttons(w)] + list(FOOTER)


def action(w, cmd):
    for key, i, job, _, _, _ in _buttons(w):
        if cmd == key:
            relationships.order(w, i, job)
            return True
    return False


def _draw_control(dst, box, label, enabled, selected, over=False):
    rect = pg.Rect(box)
    if over or selected:
        back, edge, ink = (INK if over else TEAL), INK, WHITE
    elif enabled:
        back, edge, ink = LEDGER, LINE, INK
    else:
        back, edge, ink = INACTIVE, LINE, INACTIVE_INK
    pg.draw.rect(dst, back, rect)
    pg.draw.rect(dst, edge, rect, 1)
    if selected:
        pg.draw.rect(dst, GOLD, (rect.x + 7, rect.y + 7, 3, rect.h - 14))
    text(dst, label.upper(), *rect.center, 16, "code", ink, "center", rect.w - 24)


def control(dst, w, cmd, over):
    if not over:
        return
    for key, _, _, box, label, selected in _buttons(w):
        if cmd == key:
            _draw_control(dst, box, label, True, selected, True)
            return


def _header(dst, w, run):
    phase = {
        "briefing": "BRIEFING",
        "timed": "PAUSED",
        "live": "PAUSED",
        "times": "REVIEW",
        "result": "RESULT",
    }.get(w.phase, "GARAGE")
    drawing_board(dst, f"{phase}    PGUP", "TEAM RELATIONS")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=570)
    if w.phase in ("briefing", "timed", "times"):
        qualifying = run.qualifying if run is not None else w.weekend.is_q
        session = "QUALIFYING" if qualifying else "FREE PRACTICE"
    elif run is not None:
        session = f"GRAND PRIX  /  LAP {run.lap:02} OF {run.laps:02}"
    else:
        session = "GRAND PRIX"
    text(dst, session, 1232, 115, 17, "code", TEAL, "right", spacing=1)


def _brief(dst, x, driver):
    pg.draw.rect(dst, DARK, (x + 1, 194, WIDTH - 2, 117))
    rule(dst, x + 287, 209, x + 287, 261, FACE_LINE)
    text(dst, "TRUST IN TEAM", x + 18, 218, 14, "code", SILVER, spacing=1)
    text(dst, driver.trust, x + 18, 248, 32, "title", GOLD, max_w=248)
    text(dst, "LAST RADIO REPLY", x + 306, 218, 14, "code", SILVER, spacing=1)
    if driver.response:
        text(dst, driver.response, x + 306, 248, 24, "strong", MINT, max_w=254)
    else:
        text(dst, "No reply yet", x + 306, 248, 20, "body", SILVER)
    pg.draw.rect(dst, NOTE, (x + 18, 273, WIDTH - 36, 28))
    pg.draw.rect(dst, GOLD, (x + 18, 273, 3, 28))
    text(dst, driver.note, x + 29, 287, 17, "body", WHITE, max_w=521)


def _ledger(dst, x, i, rows):
    pg.draw.rect(dst, LEDGER, (x + 1, 311, WIDTH - 2, 219))
    text(dst, "NO.", x + 39, 334, 13, "code", TEAL, "center", spacing=1)
    text(dst, "DRIVER", x + 70, 334, 13, "code", TEAL, spacing=1)
    text(dst, "RELATIONSHIP", x + 273, 334, 13, "code", TEAL, spacing=1)
    text(dst, "RECENT HISTORY", x + 560, 334, 13, "code", TEAL, "right", spacing=1)
    for n, row in enumerate(rows):
        y = 347 + n * 35
        teammate = row.number == 8 - i
        if teammate:
            pg.draw.rect(dst, TEAM_ROW, (x + 18, y, WIDTH - 36, 35))
        rule(dst, x + 18, y, x + 560, y, LINE)
        box = pg.Rect(x + 24, y + 5, 30, 25)
        pg.draw.rect(dst, TEAL if teammate else PAPER, box)
        if not teammate:
            pg.draw.rect(dst, LINE, box, 1)
        text(dst, f"{row.number:02}", *box.center, 15, "code", WHITE if teammate else INK, "center")
        text(dst, row.name, x + 70, y + (11 if teammate else 17), 19, "strong", INK, max_w=190)
        if teammate:
            text(dst, "TEAMMATE", x + 70, y + 26, 11, "code", TEAL, spacing=1)
        bond_ink = RED if row.bond in ("Fierce rivals", "Strained", "Rivals") else TEAL
        text(dst, row.bond, x + 273, y + 17, 17, "strong", bond_ink, max_w=131)
        text(dst, row.history, x + 560, y + 17, 15, "body", DIM, "right", 145)


def _orders(dst, w, i, x, driver, location):
    controls = tuple(_controls(w, i, x, driver))
    active = w.phase == "live" and location not in ("RETIRED", "FINISHED")
    if w.phase != "live":
        status = "AVAILABLE IN THE RACE"
    elif not active:
        status = "CHANNEL CLOSED"
    else:
        status = "CHOOSE A CALL" if any(c[4] for c in controls) else "CHANNEL UNAVAILABLE"
    rule(dst, x + 18, 529, x + 560, 529, LINE)
    text(dst, "TEAM ORDERS", x + 18, 551, 14, "code", TEAL, spacing=1)
    text(dst, status, x + 560, 551, 13, "code", DIM, "right", spacing=1)
    for _, _, box, label, enabled, selected in controls:
        _draw_control(dst, box, label, enabled, active and selected)
    if active:
        pg.draw.rect(dst, DARK, (x + 1, 656, WIDTH - 2, 30))
        text(dst, TACTICS[driver.tactic], x + 18, 671, 16, "strong", WHITE)
        if driver.loan:
            text(dst, "PLACE OWED TO TEAMMATE", x + 560, 671, 13, "code", GOLD, "right", spacing=1)
        elif driver.talked:
            text(dst, "TALK USED", x + 560, 671, 13, "code", SILVER, "right", spacing=1)


def report(w):
    """Render a frozen view of the relationships and current race orders."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team_colour = current().colours[0]
    for i, x in enumerate(PANELS):
        driver = relationships.view(w, i)
        location = _location(run, i) if run is not None else "GARAGE"
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 538))
        pg.draw.rect(dst, team_colour, (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        text(dst, f"{i + 7:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver.name.upper(), x + 74, 171, 24, "title", WHITE, max_w=325)
        text(dst, location, x + 560, 171, 15, "code", WHITE, "right", 148, spacing=1)
        _brief(dst, x, driver)
        _ledger(dst, x, i, driver.rows)
        _orders(dst, w, i, x, driver, location)
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 538), 1)
    if w.phase == "entry" and getattr(w, "rivalry_test", False):
        hint = "1989 rivalry test. 07 distrusts the team. Press Esc then R to race."
    elif w.phase == "live":
        hint = "Esc resumes the race. Clear the air once per driver."
        text(dst, "Lend a place now and promise to give it back before the flag.", 50, 730, 15, "body", DIM)
    else:
        hint = "Review both drivers here. Give team orders during the race."
    text(dst, hint, 50, 711 if w.phase == "live" else 720, 17, "strong", INK, max_w=590)
    return dst
