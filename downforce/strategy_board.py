"""The strategist's race calls and pit forecasts for both team cars."""

import pygame as pg

from . import intelligence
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
    font,
    rule,
    text,
)
from .identity import current
from .stint import TYRES
from .strategists import RATINGS

MINT = (139, 232, 196)
PALE = (232, 234, 213)
PANELS = (48, 650)
WIDTH = 582
COMMANDS = ("strategy-live-0", "strategy-live-1")
BACK = ("strategy-live-close", (1041, 701, 191, 37), "BACK  ESC")
ORDER_PHASES = {"entry", "briefing", "live"}
PHASES = {
    "entry": "RACE GRID",
    "briefing": "SESSION BRIEF",
    "live": "PIT WALL",
    "result": "RESULT",
    "timed": "ON TRACK",
    "times": "DEBRIEF",
}


def _box(i):
    return pg.Rect(PANELS[i] + 18, 623, WIDTH - 36, 43)


def _advice(w, i):
    return intelligence.read(w, i) if w.phase in ORDER_PHASES else None


def buttons(w):
    items = [BACK]
    for i, cmd in enumerate(COMMANDS):
        a = _advice(w, i)
        if a and a.actionable:
            items.append((cmd, tuple(_box(i)), a.button.upper()))
    return items


def action(w, cmd):
    if cmd not in COMMANDS or w.phase not in ORDER_PHASES:
        return False
    return intelligence.accept(w, COMMANDS.index(cmd))


def _choice(dst, i, advice, over=False):
    rect = _box(i)
    if advice.actionable:
        fill, ink = (INK if over else TEAL), WHITE
        label = advice.button.upper()
    else:
        fill, ink = PALE, DIM
        label = "MONITORING"
    pg.draw.rect(dst, fill, rect)
    pg.draw.rect(dst, INK if advice.actionable else LINE, rect, 1)
    text(dst, label, *rect.center, 17, "code", ink, "center", spacing=1)


def control(dst, w, cmd, over):
    if over and cmd in COMMANDS:
        i = COMMANDS.index(cmd)
        a = _advice(w, i)
        if a and a.actionable:
            _choice(dst, i, a, over)


def _meter(dst, x, y, width, value, fill=TEAL):
    pg.draw.rect(dst, LINE, (x, y, width, 4))
    pg.draw.rect(dst, fill, (x, y, round(width * value / 100), 4))


def _strategist(dst, strategist):
    pg.draw.rect(dst, PALE, (48, 150, 1184, 96))
    pg.draw.rect(dst, DARK, (48, 150, 340, 96))
    pg.draw.rect(dst, GOLD, (48, 150, 5, 96))
    text(dst, "RACE STRATEGIST", 71, 175, 14, "code", MINT, spacing=1)
    text(dst, strategist.name.upper(), 71, 211, 32, "title", WHITE, max_w=295)
    best = max(getattr(strategist, key) for key in RATINGS)
    for j, key in enumerate(RATINGS):
        x = 405 + 117 * j
        rating = getattr(strategist, key)
        if j:
            rule(dst, x - 9, 165, x - 9, 232, LINE)
        text(dst, key.upper(), x, 174, 13, "code", DIM)
        text(dst, rating, x, 202, 24, "code", TEAL if rating == best else INK)
        _meter(dst, x, 224, 87, rating, TEAL if rating == best else DIM)
    pg.draw.rect(dst, INK, (48, 150, 1184, 96), 1)


def _lap(lap, laps):
    return "FINISH" if lap >= laps else f"LAP {lap:02}"


def _window(window, laps):
    first, last = window
    if first == last:
        return _lap(first, laps)
    return f"{first:02} TO {last:02}"


def _reason(dst, message, x, width):
    lines = [message]
    measure = font("body", 17).size
    if measure(message)[0] > width:
        line = []
        words = message.split()
        for word in words:
            candidate = " ".join([*line, word])
            if measure(candidate)[0] > width and line:
                break
            line.append(word)
        lines = [" ".join(line), " ".join(words[len(line):])]
    for j, line in enumerate(lines):
        text(dst, line, x, 374 + j * 21, 17, "body", INK, max_w=width)


def _stint(dst, x, a, laps):
    pg.draw.rect(dst, PALE, (x + 1, 412, WIDTH - 2, 61))
    values = (
        ("CURRENT PLAN", _lap(a.planned, laps)),
        ("RECOMMENDED", _lap(a.lap, laps)),
        ("PIT WINDOW", _window(a.window, laps)),
        ("NEXT TYRES", TYRES[a.compound].upper() if a.compound is not None else "—"),
    )
    for j, (label, value) in enumerate(values):
        left = x + 19 + 140 * j
        if j:
            rule(dst, left - 12, 424, left - 12, 460)
        text(dst, label, left, 429, 13, "code", DIM, spacing=1)
        text(dst, value, left, 453, 20, "code", TEAL if j == 1 else INK, max_w=126)
    rule(dst, x + 291, 483, x + 291, 508)
    text(dst, "FUEL RANGE", x + 19, 495, 14, "code", DIM)
    text(dst, f"{a.fuel:.1f} laps", x + 270, 495, 18, "code", INK, "right")
    text(dst, "TYRE LIFE", x + 313, 495, 14, "code", DIM)
    text(dst, f"{a.life:.1f} laps", x + WIDTH - 19, 495, 18, "code", INK, "right")


def _forecast(dst, x, a, laps):
    start, end = x + 19, x + WIDTH - 19
    rule(dst, start, 518, end, 518)
    title = "PIT FORECAST   /   IF PITTING" if a.lap >= laps else "PIT FORECAST"
    text(dst, title, start, 533, 13, "code", TEAL, spacing=1)
    gain = round(a.gain, 1)
    values = (
        ("PIT LOSS", f"{a.loss:.1f}s", INK),
        ("QUEUE", f"{a.queue:.1f}s", RED if a.queue else INK),
        ("REJOIN", f"P{a.rejoin}" if a.rejoin else "—", INK),
        ("GAP AHEAD", (f"{a.gap:.1f}s" if a.gap else "CLEAR") if a.rejoin else "—", INK),
        ("TIME SAVED", f"{gain:+.1f}s" if gain else "0.0s", RED if gain < 0 else TEAL),
    )
    for j, (label, value, col) in enumerate(values):
        left = start + 110 * j
        text(dst, label, left, 557, 13, "code", DIM)
        text(dst, value, left, 582, 22, "code", col, max_w=106)
    rule(dst, start, 604, end, 604)


def _unavailable(w, i):
    if w.gp is not None and w.phase in ("live", "result"):
        race = w.gp.race
        if i in race.retired:
            return "RETIRED", "The car is out of the race."
        if race.finish[i] is not None:
            return "FINISHED", f"Classified P{race.order.index(i) + 1}."
        if w.gp.pits.visits[i]:
            return "IN THE PITS", "The next call will appear after the car rejoins."
    if w.phase == "result":
        return "RACE COMPLETE", "The pit wall has closed."
    if w.phase in ("timed", "times"):
        return "RACE CALLS PAUSED", "Strategy is available from the race grid."
    return "AWAITING DATA", "The strategist is preparing a race call."


def _panel(dst, w, i, driver):
    x, y = PANELS[i], 266
    panel = pg.Rect(x, y, WIDTH, 422)
    a = _advice(w, i)
    pg.draw.rect(dst, PAPER, panel)
    pg.draw.rect(dst, DARK, (x, y, WIDTH, 48))
    pg.draw.rect(dst, TEAL, (x, y, 62, 48))
    text(dst, f"{7 + i:02}", x + 31, y + 24, 31, "title", WHITE, "center")
    text(dst, driver.name.upper(), x + 78, y + 24, 24, "title", WHITE, max_w=WIDTH - 97)
    if a is None:
        status, detail = _unavailable(w, i)
        text(dst, status, x + 19, 349, 26, "title", DIM)
        text(dst, detail, x + 19, 386, 17, "body", INK, max_w=WIDTH - 38)
    else:
        laps = w.gp.laps if w.phase == "live" else w.laps
        colour = RED if a.call == "BOX NOW" else TEAL
        text(dst, a.call.upper(), x + 19, 342, 30, "title", colour, max_w=375)
        text(dst, "CONFIDENCE", x + 420, 336, 13, "code", DIM)
        text(dst, f"{a.confidence}%", x + WIDTH - 19, 336, 17, "code", TEAL, "right")
        _meter(dst, x + 420, 350, WIDTH - 439, a.confidence)
        _reason(dst, a.reason, x + 19, WIDTH - 38)
        _stint(dst, x, a, laps)
        _forecast(dst, x, a, laps)
        _choice(dst, i, a)
    pg.draw.rect(dst, INK, panel, 1)


def report(w):
    dst = pg.Surface((W, H))
    drawing_board(dst, f"{PHASES.get(w.phase, 'WEEKEND')}    7", "RACE STRATEGY")
    text(dst, w.name, 48, 114, 38, "title", INK, max_w=710)
    distance = f"LAP {w.gp.lap:02} / {w.gp.laps:02}" if w.phase == "live" and w.gp else f"{w.laps} LAPS"
    text(dst, f"{intelligence.era(w).upper()}    /    {distance}", 1232, 114, 15, "code", TEAL,
         "right", max_w=456, spacing=1)
    _strategist(dst, intelligence.analyst(w))
    field = current().field
    for i in range(2):
        _panel(dst, w, i, field[i])
    if w.strategy_test and w.phase == "entry":
        hint = "Esc then R starts the race. Open this report again with 7."
    elif w.phase in ORDER_PHASES:
        hint = "Pit forecasts are estimates. Time saved compares the call to the current plan."
    else:
        return dst
    text(dst, hint, 48, 719, 17, "strong", TEAL, max_w=977)
    return dst
