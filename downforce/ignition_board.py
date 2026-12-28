"""F12 pit-wall spark plug inspection and ignition service for both team cars."""

from dataclasses import dataclass

import pygame as pg

from . import ignition_service
from .brake_board import COOL, HOT, MINT, SILVER, WIDTH, _location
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
    lap_time,
    rule,
    text,
    toggle,
)
from .engine_specs import for_number
from .identity import current

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
GRADES = (("cold", "COLD"), ("standard", "STD"), ("hot", "HOT"))
FACE = (10, 30, 33)
LIT = (37, 67, 69)


@dataclass(frozen=True)
class _Control:
    cmd: str
    box: tuple
    label: str
    enabled: bool = True
    selected: bool = False
    cylinder: int = 0
    job: str = ""
    note: str = ""


def _miss(ignition, c):
    return bool(ignition.miss_mask & (1 << (c - 1)))


def _selected(w, i, ignition):
    c = getattr(w, "spark_selection", {}).get(i, 0)
    if 1 <= c <= ignition.count:
        return c
    return max(range(1, ignition.count + 1), key=lambda c: _condition_rank(ignition, c))


def _condition_rank(ignition, c):
    plug = ignition.plugs[c - 1]
    return _miss(ignition, c), max(plug.damage, plug.wear, plug.fouling), plug.misses


def _wear_ink(value):
    return HOT if value >= 0.75 else GOLD if value >= 0.35 else MINT


def _tile_ink(ignition, c):
    return HOT if _miss(ignition, c) else _wear_ink(_condition_rank(ignition, c)[1])


def _controls(w, i, x, ignition):
    selected = _selected(w, i, ignition)
    one_row = ignition.count <= 8
    columns = ignition.count if one_row else (ignition.count + 1) // 2
    step = 548 // columns
    for c in range(1, ignition.count + 1):
        row, col = divmod(c - 1, columns)
        box = (x + 18 + step * col, 284 + 36 * row, step - 6, 67 if one_row else 31)
        yield _Control(f"spark-cylinder-{i}-{c}", box, f"{c:02}", selected=c == selected, cylinder=c)

    def service(job, label, dx, width, note="", selected=False):
        enabled = not selected and ignition_service.available(w, i, job)
        return _Control(f"spark-{job}-{i}", (x + dx, 612, width, 38), label, enabled, selected, job=job, note=note)

    if w.phase in GARAGE:
        for grade, (job, label) in enumerate(GRADES):
            yield service(job, label, 18 + 66 * grade, 60, selected=grade == ignition.grade)
        yield service("plugs", "FIT PLUGS", 227, 158, "£300   /   10 MIN")
        yield service("electrics", "RENEW ELECTRICS", 393, 167, "£900   /   20 MIN")
    elif w.phase == "live":
        if getattr(w, "spark_retire", None) == i:
            yield _Control(
                f"spark-retire-confirm-{i}", (x + 18, 612, 325, 38), "CONFIRM RETIREMENT",
                ignition_service.available(w, i, "retire"), job="retire-confirm",
            )
            yield _Control(f"spark-retire-cancel-{i}", (x + 351, 612, 209, 38), "CANCEL", job="retire-cancel")
        else:
            yield service("plugs", "BOOK PLUGS", 18, 169, "+6 S AT STOP")
            yield service("electrics", "BOOK ELECTRICS", 195, 181, "+10 S AT STOP")
            yield service("retire", "RETIRE CAR", 384, 176)


def _all_controls(w):
    for i, x in enumerate(PANELS):
        ignition = ignition_service.state(w, i)
        for item in _controls(w, i, x, ignition):
            yield i, ignition, item


def buttons(w):
    return [(item.cmd, item.box, item.label) for _, _, item in _all_controls(w) if item.enabled]


def action(w, cmd):
    for i, _, item in _all_controls(w):
        if item.cmd != cmd or not item.enabled:
            continue
        if item.cylinder:
            w.spark_selection = {**getattr(w, "spark_selection", {}), i: item.cylinder}
        elif item.job == "retire":
            w.spark_retire = i
        else:
            w.spark_retire = None
            if item.job != "retire-cancel":
                job = "retire" if item.job == "retire-confirm" else item.job
                ignition_service.order(w, i, job)
        return True
    return False


def _draw_control(dst, ignition, item, over=False):
    rect = pg.Rect(item.box)
    if item.cylinder:
        ink = _tile_ink(ignition, item.cylinder)
        pg.draw.rect(dst, LIT if item.selected or over else INK, rect)
        pg.draw.rect(dst, WHITE if over else ink if item.selected else DIM, rect, 1)
        pg.draw.rect(dst, ink, (rect.x + 3, rect.bottom - 4, rect.w - 6, 2))
        text(dst, item.label, rect.centerx, rect.centery - 1, 17, "code", ink, "center")
        return
    if item.job == "retire-confirm" and item.enabled:
        pg.draw.rect(dst, INK if over else RED, rect)
        text(dst, item.label, *rect.center, 17, "code", WHITE, "center")
        return
    if not item.note:
        toggle(dst, rect, item.label, over, item.selected, inactive=not item.enabled and not item.selected)
        return
    dark = over and item.enabled
    pg.draw.rect(dst, INK if dark else PAPER, rect)
    pg.draw.rect(dst, LINE, rect, 1)
    ink = WHITE if dark else INK if item.enabled else LINE
    text(dst, item.label, rect.centerx, rect.y + 12, 15, "code", ink, "center")
    text(dst, item.note, rect.centerx, rect.y + 28, 12, "code", GOLD if dark else DIM if item.enabled else LINE, "center")


def control(dst, w, cmd, over):
    if over:
        for _, ignition, item in _all_controls(w):
            if item.cmd == cmd and item.enabled:
                _draw_control(dst, ignition, item, True)
                return


def _header(dst, w, run):
    phase = "GARAGE" if run is None else "RESULT" if w.phase in ("times", "result") else "PAUSED"
    session = "GRAND PRIX"
    if run is not None and hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    elif run is not None:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    elif w.phase == "briefing":
        session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
    drawing_board(dst, f"{phase}    F12", "IGNITION   /   SPARK PLUGS")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=435)
    text(dst, session, 640, 115, 18, "code", TEAL, "center", spacing=1)
    if run is not None:
        text(dst, f"ELAPSED  {lap_time(elapsed)}", 1232, 115, 17, "code", DIM, "right", spacing=1)


def _readings(dst, x, ignition, garage):
    firing = ignition.count - ignition.miss_mask.bit_count()
    knock = max(p.knock for p in ignition.plugs)
    preignition = max(p.preignition for p in ignition.plugs)
    loss = 1 - ignition.power
    for j, (label, value, ink) in enumerate((
        ("SPARK READY" if garage else "FIRING", f"{firing} / {ignition.count}", MINT if firing == ignition.count else HOT),
        ("PEAK KNOCK", f"{knock:.0%}", MINT if not knock else GOLD if knock < 0.30 else HOT),
        ("PRE-IGNITION", f"{preignition:.0%}", MINT if not preignition else GOLD if preignition <= 0.10 else HOT),
        ("TORQUE LOSS", f"{loss:.1%}", MINT if loss < 0.001 else HOT),
    )):
        left = x + 18 + 137 * j
        if j:
            rule(dst, left - 12, 205, left - 12, 248, DIM)
        text(dst, label, left, 211, 14, "code", SILVER)
        text(dst, value, left, 235, 25, "code", ink)


def _plug(dst, x, y, ink):
    """Cutaway silhouette of the terminal, ceramic, thread and electrode."""
    rule(dst, x, y - 8, x, y + 91, DIM)
    pg.draw.rect(dst, SILVER, (x - 4, y, 9, 10))
    pg.draw.rect(dst, WHITE, (x - 9, y + 10, 19, 33), border_radius=4)
    for py in range(y + 14, y + 31, 5):
        rule(dst, x - 9, py, x + 9, py, SILVER, 2)
    pg.draw.polygon(dst, SILVER, [(x - 10, y + 38), (x + 10, y + 38), (x + 15, y + 45),
                                 (x + 10, y + 52), (x - 10, y + 52), (x - 15, y + 45)])
    pg.draw.rect(dst, DIM, (x - 8, y + 52, 17, 20))
    for py in range(y + 53, y + 70, 4):
        rule(dst, x - 8, py + 2, x + 8, py, SILVER)
    pg.draw.lines(dst, ink, False, [(x + 7, y + 71), (x + 7, y + 81), (x, y + 81)], 2)
    rule(dst, x - 2, y + 72, x - 2, y + 77, ink, 2)


def _inspection(dst, x, ignition, c):
    text(dst, "SELECT CYLINDER", x + 18, 269, 14, "code", SILVER, spacing=1)
    for dx, tag, ink in ((262, "SERVICEABLE", MINT), (378, "WORN", GOLD), (447, "FAULT", HOT)):
        pg.draw.rect(dst, ink, (x + dx, 266, 6, 6))
        text(dst, tag, x + dx + 12, 269, 13, "code", SILVER)

    plug = ignition.plugs[c - 1]
    grade = GRADES[ignition.grade][1]
    tone = _tile_ink(ignition, c)
    pg.draw.rect(dst, FACE, (x + 18, 362, 542, 133))
    pg.draw.rect(dst, DIM, (x + 18, 362, 542, 133), 1)
    rule(dst, x + 98, 373, x + 98, 483, DIM)
    _plug(dst, x + 58, 387, tone)
    text(dst, f"CYLINDER {c:02}", x + 113, 382, 19, "code", WHITE)
    tag = f"{grade} PLUG"
    if _miss(ignition, c):
        tag += "   /   MISFIRE"
    text(dst, tag, x + 546, 382, 16, "code", tone, "right")
    rule(dst, x + 113, 400, x + 546, 400, DIM)
    temp_ink = COOL if plug.temp < 430 else HOT if plug.temp > 850 else MINT
    for j, (label, value, ink) in enumerate((
        ("PLUG WEAR", f"{plug.wear:.0%}", _wear_ink(plug.wear)),
        ("FOULING", f"{plug.fouling:.0%}", _wear_ink(plug.fouling)),
        ("TIP TEMP", f"{plug.temp:.0f}°C", temp_ink),
        ("MISSES", f"{plug.misses:,}", HOT if _miss(ignition, c) else WHITE),
        ("CYL DAMAGE", f"{plug.damage:.0%}", _wear_ink(plug.damage)),
    )):
        left = x + 113 + 88 * j
        text(dst, label, left, 427, 13, "code", SILVER)
        text(dst, value, left, 457, 21, "code", ink, max_w=84)


def _electrics(dst, x, ignition):
    pg.draw.rect(dst, INK, (x, 508, WIDTH, 69))
    for j, (label, value) in enumerate((
        ("COIL WEAR", ignition.coil), ("DISTRIBUTOR WEAR", ignition.distributor), ("WIRING WEAR", ignition.wiring),
    )):
        left = x + 18 + 183 * j
        ink = _wear_ink(value)
        text(dst, label, left, 530, 13, "code", SILVER)
        text(dst, f"{value:.0%}", left + 176, 545, 20, "code", ink, "right")
        pg.draw.rect(dst, DIM, (left, 561, 176, 4))
        pg.draw.rect(dst, ink, (left, 561, round(176 * value), 4))


def _service_strip(dst, w, i, x):
    note = ignition_service.info(w, i)
    ink = DIM
    if w.phase in GARAGE:
        text(dst, "PLUG GRADE", x + 18, 594, 14, "code", TEAL, spacing=1)
        text(dst, "GRADE CHANGE FITS FRESH PLUGS", x + 227, 594, 14, "code", TEAL)
    elif w.phase == "live":
        pending = getattr(w, "spark_retire", None) == i
        text(dst, "RETIREMENT ORDER" if pending else "PIT WORKSHOP", x + 18, 594, 14, "code", RED if pending else TEAL, spacing=1)
        if pending:
            note, ink = f"Car {i + 7:02} will withdraw from the race.", RED
    else:
        text(dst, "SERVICE LOCKED", x + 18, 594, 14, "code", DIM, spacing=1)
    text(dst, note, x + 18, 668, 17, "strong", ink, max_w=542)


def report(w):
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        number = i + 7
        ignition = ignition_service.state(w, i)
        if run is None:
            driver = team.field[i].name.upper()
            status = for_number(number, w.team_engine).code
        else:
            driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
            status = _location(run, i)
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 535))
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 535), 1)
        pg.draw.rect(dst, team.colours[0], (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 314))
        text(dst, f"{number:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 171, 24, "title", WHITE, max_w=295)
        text(dst, status, x + 560, 171, 17, "code", GOLD, "right", spacing=1)
        _readings(dst, x, ignition, run is None)
        rule(dst, x + 18, 254, x + 560, 254, DIM)
        _inspection(dst, x, ignition, _selected(w, i, ignition))
        _electrics(dst, x, ignition)
        _service_strip(dst, w, i, x)
        for item in _controls(w, i, x, ignition):
            _draw_control(dst, ignition, item)
    return dst
