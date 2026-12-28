"""Race wall instruments for the stopwatch, radio and computer eras."""

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, PAPER, TEAL, WHITE, rule, text
from .grand_prix import ORDERS, PACE, TACTICS
from .identity import current
from .stint import MIX

PENCIL = (219, 223, 206)
MUTED = (186, 202, 183)
DARK_LINE = (65, 86, 83)


def stopwatch(seconds):
    if seconds is None:
        return "—"
    tenths = round(seconds * 10)
    minutes, short = divmod(tenths, 600)
    return f"{minutes}:{short // 10:02}.{short % 10}"


def lap_chart(dst, gp, focus):
    sheet = gp.period_timing
    race = gp.race
    order = sheet.order(race)
    pg.draw.rect(dst, PAPER, (14, 76, 326, 269))
    pg.draw.rect(dst, INK, (14, 76, 326, 269), 1)
    text(dst, sheet.equipment.name.upper(), 27, 87, 16, "code", TEAL)
    for x, label in ((27, "P"), (55, "NO"), (100, "DRIVER"), (211, "LAP"), (276, "GAP")):
        text(dst, label, x, 104, 12, "code", DIM)
    identity = current()
    for pos, i in enumerate(order):
        y = 111 + pos * 39
        if i < 2:
            pg.draw.rect(dst, PENCIL, (15, y + 1, 324, 38))
        if focus == i:
            pg.draw.rect(dst, TEAL, (15, y + 1, 4, 38))
        rule(dst, 15, y, 339, y, LINE)
        col = DIM if i in race.retired else INK
        text(dst, pos + 1, 33, y + 20, 20, "title", col, "center")
        pg.draw.rect(dst, identity.colour(i), (53, y + 7, 37, 26))
        text(dst, f"{7 + i:02}", 71, y + 20, 17, "code", WHITE, "center")
        text(dst, gp.field[i].short, 101, y + 20, 16, "code", col, max_w=104)
        text(dst, race.timers[i].laps, 223, y + 20, 16, "code", col, "center")
        text(dst, sheet.gap(race, i, order[0]), 328, y + 20, 16, "code", col, "right", 75)


def boards(dst, gp):
    pg.draw.rect(dst, DARK, (14, 345, 326, 165))
    text(dst, "PIT BOARDS", 27, 368, 16, "code", GOLD)
    for i, y in enumerate((395, 456)):
        pending = gp.period_timing.pending[i]
        active = i in gp.race.active
        pg.draw.rect(dst, GOLD if pending else DARK_LINE, (26, y, 37, 34))
        text(dst, f"{7 + i:02}", 44, y + 17, 21, "code", DARK if pending else WHITE, "center")
        if not active:
            text(dst, "RETIRED" if i in gp.race.retired else "FINISHED", 75, y + 17, 15, "code", MUTED)
            continue
        if pending:
            pace = PACE[pending["pace"]] if "pace" in pending else ""
            tactic = ORDERS[TACTICS.index(pending["tactic"][0])] if "tactic" in pending else ""
            mix = MIX[pending["mix"]] if "mix" in pending else ""
            revs = ("Short shift" if pending["revs"] else "Normal revs") if "revs" in pending else ""
            call = " / ".join(word for word in (pace, tactic, mix, revs) if word)
            status = "QUEUED FOR NEXT PASS"
        else:
            visit = gp.pits.visits[i]
            call = "In pits" if visit else f"Box lap {gp.pits.target(i):02}" if gp.pits.plans[i] else "Stay out"
            status = "PIT PLAN"
        text(dst, call.upper(), 75, y + 9, 17, "code", WHITE, max_w=253)
        text(dst, status, 75, y + 29, 12, "code", GOLD if pending else MUTED)
    rule(dst, 26, 443, 328, 443, DARK_LINE)
