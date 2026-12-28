"""The principal's two-car briefing sheet and private meeting controls."""

from dataclasses import dataclass

import pygame as pg

from . import politics
from .brake_board import MINT, SILVER, WIDTH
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
FOOTER = (
    ("relations", (823, 701, 157, 37), "TEAM   PGUP"),
    ("politics-close", (990, 701, 233, 37), "BACK   ESC"),
)
MEETINGS = (
    ("reassure", "Reassure"),
    ("standards", "Demand professionalism"),
    ("upgrade", "Promise an upgrade"),
    ("title", "Back for the title"),
    ("warn", "Issue a warning"),
    ("free", "Allow free racing"),
)
HELP = {
    "lead": "Number two is more likely to yield. Going against a signed deal can cost trust at the start.",
    "equal": "Both drivers have the same status this weekend. A contracted number one may object.",
    "reassure": "Ease frustration and rebuild trust with this driver.",
    "standards": "Ask for cleaner racing with the other car and better cooperation on orders.",
    "upgrade": "Promise a newer engine specification on the race grid within three rounds.",
    "title": "Back this driver for the race. Don't ask them to hold or give up a place permanently.",
    "warn": "The driver is more likely to obey this weekend, but trust and morale suffer.",
    "free": "Give both drivers freedom to race. Avoid hold orders and permanent swaps.",
}
LEDGER = (251, 246, 229)
INACTIVE = (233, 228, 211)
MET = (224, 232, 214)


@dataclass(frozen=True)
class _Choice:
    driver: int
    job: str
    box: tuple[int, int, int, int]
    label: str
    enabled: bool
    selected: bool = False

    @property
    def command(self):
        return f"politics-{self.job}-{self.driver}"


def _hierarchy(w, drivers):
    options = (
        (0, "lead", "07  /  NUMBER ONE", drivers[0].role == "Number one"),
        (0, "equal", "EQUAL STATUS", drivers[0].role == "Equal status"),
        (1, "lead", "08  /  NUMBER ONE", drivers[1].role == "Number one"),
    )
    for j, (i, job, label, selected) in enumerate(options):
        enabled = not selected and politics.available(w, i, job)
        yield _Choice(i, job, (66 + 386 * j, 181, 376, 44), label, enabled, selected)


def _meetings(w, i):
    for j, (job, label) in enumerate(MEETINGS):
        box = (PANELS[i] + 18 + j % 3 * 183, 596 + j // 3 * 41, 176, 34)
        yield _Choice(i, job, box, label, politics.available(w, i, job))


def _enabled(w):
    drivers = [politics.view(w, i) for i in range(2)]
    for choice in (*_hierarchy(w, drivers), *_meetings(w, 0), *_meetings(w, 1)):
        if choice.enabled:
            yield choice


def buttons(w):
    return [(choice.command, choice.box, choice.label) for choice in _enabled(w)] + list(FOOTER)


def action(w, cmd):
    for choice in _enabled(w):
        if choice.command == cmd:
            politics.order(w, choice.driver, choice.job)
            return True
    return False


def _draw_choice(dst, choice, over=False):
    rect = pg.Rect(choice.box)
    if choice.selected or over:
        back, edge, ink = (INK if over else TEAL), INK, WHITE
    elif choice.enabled:
        back, edge, ink = LEDGER, LINE, INK
    else:
        back, edge, ink = INACTIVE, LINE, DIM
    pg.draw.rect(dst, back, rect)
    pg.draw.rect(dst, edge, rect, 1)
    if choice.selected:
        pg.draw.rect(dst, GOLD, (rect.x + 8, rect.y + 8, 4, rect.h - 16))
    size = 17 if rect.h == 44 else 14
    text(dst, choice.label.upper(), *rect.center, size, "code", ink, "center", rect.w - 18)


def control(dst, w, cmd, over):
    if over:
        for choice in _enabled(w):
            if choice.command == cmd:
                _draw_choice(dst, choice, True)
                pg.draw.rect(dst, PAPER, (63, 226, 1150, 25))
                text(dst, HELP[choice.job], 66, 239, 16, "strong", TEAL, max_w=1144)
                return


def _header(dst, w, drivers):
    phase = {"timed": "PAUSED", "live": "PAUSED", "times": "REVIEW", "result": "RESULT"}
    drawing_board(dst, f"{phase.get(w.phase, 'GARAGE')}    PGDN", "TEAM POLITICS")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=850)
    pg.draw.rect(dst, PAPER, (48, 146, 1184, 110))
    pg.draw.rect(dst, INK, (48, 146, 1184, 110), 1)
    text(dst, "DRIVER HIERARCHY", 66, 164, 15, "code", TEAL, spacing=1)
    choices = tuple(_hierarchy(w, drivers))
    status = "SET BEFORE THE RACE" if any(c.enabled for c in choices) else "HIERARCHY LOCKED"
    text(dst, status, 1214, 164, 13, "code", DIM, "right", spacing=1)
    for choice in choices:
        _draw_choice(dst, choice)
    backed = next((i for i, driver in enumerate(drivers) if driver.priority), None)
    status = "Both drivers have equal backing." if backed is None else f"Car {7+backed:02} has priority on track."
    text(dst, status + "   /   Point at a decision to see its effects.", 66, 239, 16, "body", INK)


def _dossier(dst, x, i, driver, colour):
    pg.draw.rect(dst, PAPER, (x, 270, WIDTH, 417))
    pg.draw.rect(dst, colour, (x, 270, WIDTH, 45))
    pg.draw.rect(dst, DARK, (x, 270, 58, 45))
    text(dst, f"{i + 7:02}", x + 29, 292, 26, "title", WHITE, "center")
    text(dst, driver.name.upper(), x + 74, 292, 25, "title", WHITE, max_w=485)

    pg.draw.rect(dst, DARK, (x, 315, WIDTH, 84))
    rule(dst, x + 287, 329, x + 287, 383, DIM)
    text(dst, "TEAM STATUS", x + 18, 333, 14, "code", SILVER, spacing=1)
    text(dst, driver.role, x + 18, 362, 29, "title", GOLD, max_w=250)
    text(dst, "SATISFACTION", x + 306, 333, 14, "code", SILVER, spacing=1)
    text(dst, driver.mood, x + 306, 362, 29, "title", WHITE, max_w=254)
    if driver.priority:
        pg.draw.circle(dst, MINT, (x + 21, 385), 3)
        text(dst, "BACKED ON TRACK", x + 32, 385, 12, "code", MINT, spacing=1)

    rows = (
        ("CONTRACT", driver.contract or "No contract on file"),
        ("DRIVER CONCERN", driver.request or "No concern raised"),
        ("TEAM PROMISE", driver.promise or "No promise made"),
        ("LAST RESPONSE", driver.feedback or "No response yet"),
    )
    for j, (label, value) in enumerate(rows):
        y = 400 + 40 * j
        met = j == 1 and driver.met
        pg.draw.rect(dst, MET if met else LEDGER, (x + 1, y, WIDTH - 2, 40))
        rule(dst, x + 18, y + 39, x + 560, y + 39, LINE)
        text(dst, label, x + 18, y + 20, 13, "code", TEAL, spacing=1)
        text(dst, value, x + 151, y + 20, 17, "strong", INK, max_w=357 if met else 409)
        if met:
            pg.draw.rect(dst, TEAL, (x + 520, y + 10, 40, 20))
            text(dst, "MET", x + 540, y + 20, 12, "code", WHITE, "center")


def _meeting_controls(dst, w, i):
    x = PANELS[i]
    choices = tuple(_meetings(w, i))
    status = "AVAILABLE" if any(c.enabled for c in choices) else "UNAVAILABLE"
    text(dst, "PRIVATE MEETING", x + 18, 577, 14, "code", TEAL, spacing=1)
    text(dst, status, x + 560, 577, 13, "code", DIM, "right", spacing=1)
    for choice in choices:
        _draw_choice(dst, choice)
    pg.draw.rect(dst, INK, (x, 270, WIDTH, 417), 1)


def report(w):
    """Render current team policy, promises and the drivers' responses."""
    dst = pg.Surface((W, H))
    drivers = [politics.view(w, i) for i in range(2)]
    _header(dst, w, drivers)
    colour = current().colours[0]
    for i, (x, driver) in enumerate(zip(PANELS, drivers, strict=True)):
        _dossier(dst, x, i, driver, colour)
        _meeting_controls(dst, w, i)
    testing = w.phase == "entry" and getattr(w, "politics_test", False)
    hint = "One private meeting per driver each weekend. Upgrade promises are career only."
    text(dst, hint, 50, 713 if testing else 720, 17, "strong", INK, max_w=755)
    if testing:
        text(dst, "Politics test  /  Press Esc then R to start the race.", 50, 732, 15, "body", DIM)
    return dst
