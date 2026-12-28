"""F1 pit-wall fuel cell, pump selection and rail pressure for both cars."""

from dataclasses import dataclass
from math import ceil, sqrt

import pygame as pg

from . import fuel_service
from .brake_board import HOT, MINT, SILVER, WIDTH, _location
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
)
from .engine_specs import for_number
from .identity import current

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
CELLS = (("plain", "PLAIN", "+0 KG"), ("baffled", "BAFFLED", "+2 KG"), ("collector", "COLLECTOR", "+4 KG"))
MODES = (("main", "MAIN", "MAIN ONLY"), ("auto", "AUTO", "FAILOVER"), ("reserve", "RESERVE", "SPARE ONLY"))
FACE = (10, 30, 33)
FUEL = (155, 101, 34)
STARVED = 0.05
SEVERE = 0.40
WORN = 0.65


@dataclass(frozen=True)
class _Control:
    job: str
    box: tuple
    label: str
    note: str
    enabled: bool
    selected: bool


def _controls(w, i, x, delivery):
    def option(job, label, note, left, width, selected=False):
        enabled = not selected and fuel_service.available(w, i, job)
        return _Control(job, (x + left, 613, width, 38), label, note, enabled, selected)

    if w.phase in GARAGE:
        for j, (job, label, note) in enumerate(CELLS):
            yield option(job, label, note, 18 + 94 * j, 88, j == delivery.tank)
        for j, (job, label, note) in enumerate(MODES):
            yield option(job, label, note, 303 + 87 * j, 83, j == delivery.mode)
    elif w.phase == "live":
        for j, (job, label, note) in enumerate(MODES):
            yield option(job, label, note, 18 + 114 * j, 107, j == delivery.mode)
        yield option("pump", "BOOK PUMP", "+8 S AT STOP", 364, 196)


def _buttons(w):
    for i, x in enumerate(PANELS):
        for item in _controls(w, i, x, fuel_service.state(w, i)):
            if item.enabled:
                yield f"delivery-{item.job}-{i}", i, item


def buttons(w):
    return [(cmd, item.box, item.label) for cmd, _, item in _buttons(w)]


def action(w, cmd):
    for key, i, item in _buttons(w):
        if key == cmd:
            fuel_service.order(w, i, item.job)
            return True
    return False


def _draw_control(dst, item, over=False):
    rect = pg.Rect(item.box)
    dark = item.selected or over
    back = TEAL if item.selected else INK if over else PAPER
    ink = WHITE if dark else INK if item.enabled else LINE
    note_ink = GOLD if dark else DIM if item.enabled else LINE
    pg.draw.rect(dst, back, rect)
    if not item.selected:
        pg.draw.rect(dst, LINE, rect, 1)
    text(dst, item.label, rect.centerx, rect.y + 12, 15, "code", ink, "center", rect.w - 6)
    text(dst, item.note, rect.centerx, rect.y + 28, 12, "code", note_ink, "center")


def control(dst, w, cmd, over):
    if over:
        for key, _, item in _buttons(w):
            if key == cmd:
                _draw_control(dst, item, True)
                return


def _header(dst, w, run):
    phase = {"timed": "PAUSED", "live": "PAUSED", "times": "REVIEW", "result": "RESULT"}.get(w.phase, "GARAGE")
    drawing_board(dst, f"{phase}    F1", "FUEL DELIVERY   /   PUMP & PICKUP")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=435)
    if run is not None and hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    elif run is not None:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    elif w.phase == "briefing":
        session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
    else:
        session = "GRAND PRIX"
    text(dst, session, 640, 115, 18, "code", TEAL, "center", spacing=1)
    if run is not None:
        text(dst, f"ELAPSED  {lap_time(elapsed)}", 1232, 115, 17, "code", DIM, "right", spacing=1)


def _severity(value):
    return HOT if value >= SEVERE else GOLD if value > STARVED else MINT


def _pressure(dst, x, delivery, scale, garage):
    if garage:
        status, ink = "PUMPS OFF", SILVER
    elif not delivery.running:
        status, ink = "PUMP STOPPED", HOT
    elif delivery.starvation > STARVED:
        status, ink = "STARVATION", _severity(delivery.starvation)
    elif delivery.pressure < delivery.target * 0.95:
        status, ink = "LOW PRESSURE", GOLD
    else:
        status, ink = "AT PRESSURE", MINT

    for left, title, value, tone in (
        (18, "RAIL PRESSURE", delivery.pressure, ink),
        (221, "REQUIRED", delivery.target, WHITE),
    ):
        text(dst, title, x + left, 211, 14, "code", SILVER, spacing=1)
        text(dst, f"{value:.2f} bar", x + left, 239, 28, "code", tone)
    pg.draw.rect(dst, FACE, (x + 406, 219, 154, 29))
    pg.draw.rect(dst, DIM, (x + 406, 219, 154, 29), 1)
    pg.draw.circle(dst, ink, (x + 420, 233), 3)
    text(dst, status, x + 484, 233, 14, "code", ink, "center")
    left, width = x + 18, 542
    pg.draw.rect(dst, DIM, (left, 263, width, 7))
    pg.draw.rect(dst, ink, (left, 263, round(width * delivery.pressure / scale), 7))
    target = left + round(width * delivery.target / scale)
    rule(dst, target, 259, target, 273, WHITE, 2)
    pg.draw.polygon(dst, WHITE, [(target - 4, 256), (target + 4, 256), (target, 261)])
    text(dst, "0", left, 281, 12, "code", SILVER)
    text(dst, f"{scale:g} bar", left + width, 281, 12, "code", SILVER, "right")


def _fuel_surface(box, level, tilt):
    """Clip the tilted fuel surface to the cell while preserving its cross-sectional area."""
    spread = abs(tilt) * 0.88
    if level < spread / 2:
        high = sqrt(2 * level * spread)
        low = high - spread
    elif level > 1 - spread / 2:
        low = 1 - sqrt(2 * (1 - level) * spread)
        high = low + spread
    else:
        low, high = level - spread / 2, level + spread / 2
    left, right = (high, low) if tilt < 0 else (low, high)
    # Include the intersection with the floor or roof when an edge is submerged.
    stops = [0, 1]
    if spread:
        stops.extend((bound - left) / (right - left) for bound in (0, 1) if low < bound < high)
    surface = []
    for t in sorted(stops):
        height = max(0, min(1, left + (right - left) * t))
        surface.append((box.left + round(box.w * t), box.bottom - round(box.h * height)))
    return surface


def _shift(value, low, high):
    return f"{abs(value):.0%} {low if value < 0 else high}" if abs(value) >= 0.01 else "–"


def _cell(dst, x, delivery, level, label):
    text(dst, "FUEL CELL", x + 30, 310, 14, "code", SILVER, spacing=1)
    text(dst, label, x + 258, 310, 17, "code", GOLD, "right", max_w=131)
    shell = [(x + 29, 343), (x + 40, 330), (x + 247, 330), (x + 259, 343),
             (x + 259, 408), (x + 248, 421), (x + 40, 421), (x + 29, 408)]
    pg.draw.polygon(dst, INK, shell)
    pg.draw.polygon(dst, SILVER, shell, 1)
    box = pg.Rect(x + 40, 339, 208, 73)
    pg.draw.rect(dst, DARK, box)
    for y in (box.y + 18, box.y + 36, box.y + 54):
        rule(dst, box.x, y, box.right, y, DIM)
    if level:
        surface = _fuel_surface(box, level, delivery.side)
        pg.draw.polygon(dst, FUEL, surface + [box.bottomright, box.bottomleft])
        pg.draw.lines(dst, GOLD, False, surface, 2)
    if delivery.tank:
        for px in (x + 106, x + 182):
            rule(dst, px, 352, px, 386, SILVER, 2)
            rule(dst, px, 392, px, 402, SILVER, 2)
    if delivery.tank == 2:
        pg.draw.lines(dst, WHITE, False, [(x + 123, 389), (x + 123, 412), (x + 165, 412), (x + 165, 389)], 2)
    pickup = HOT if delivery.pickup < 0.75 else MINT
    pg.draw.lines(dst, pickup, False, [(x + 144, 409), (x + 144, 429), (x + 280, 429),
                                      (x + 280, 381), (x + 297, 381)], 2)
    pg.draw.circle(dst, DARK, (x + 144, 409), 5)
    pg.draw.circle(dst, pickup, (x + 144, 409), 5, 2)
    text(dst, "PICKUP", x + 30, 447, 13, "code", SILVER)
    text(dst, f"{delivery.pickup:.0%}", x + 258, 447, 16, "code", pickup, "right")
    shift = f"SHIFT  {_shift(delivery.side, 'L', 'R')}   /   {_shift(delivery.fore, 'REAR', 'FWD')}"
    text(dst, shift, x + 30, 465, 12, "code", SILVER)


def _pump(dst, center, tone):
    pg.draw.circle(dst, FACE, center, 13)
    pg.draw.circle(dst, tone, center, 13, 2)
    x, y = center
    pg.draw.polygon(dst, tone, [(x - 4, y - 5), (x - 4, y + 5), (x + 6, y)])


def _hold_up(delivery):
    return "COLLECTOR" if delivery.tank == 2 else "FEED CUP"


def _feed(dst, x, delivery):
    text(dst, _hold_up(delivery), x + 316, 310, 13, "code", SILVER, "center")
    text(dst, "PUMPS", x + 384, 310, 14, "code", SILVER, spacing=1)
    text(dst, "WEAR", x + 541, 310, 13, "code", SILVER, "right")
    reservoir = pg.Rect(x + 296, 337, 40, 85)
    pg.draw.rect(dst, INK, reservoir, border_radius=3)
    pg.draw.rect(dst, SILVER, reservoir, 1, border_radius=3)
    height = round(75 * delivery.collector)
    if height:
        pg.draw.rect(dst, FUEL, (x + 301, 417 - height, 30, height))
        rule(dst, x + 301, 417 - height, x + 330, 417 - height, GOLD, 2)
    collector = HOT if delivery.collector < 0.25 else GOLD
    text(dst, f"{delivery.collector:.0%}", x + 316, 447, 16, "code", collector, "center")
    rule(dst, x + 336, 381, x + 351, 381, SILVER, 2)
    rule(dst, x + 351, 355, x + 351, 407, DIM, 2)
    rule(dst, x + 542, 355, x + 542, 407, DIM, 2)
    rail = MINT if delivery.running else DIM
    rule(dst, x + 542, 381, x + 554, 381, rail, 2)
    pg.draw.polygon(dst, rail, [(x + 556, 381), (x + 551, 377), (x + 551, 385)])
    text(dst, "TO RAIL", x + 548, 447, 13, "code", SILVER, "right")
    cavitation = GOLD if delivery.cavitation > 0.15 else SILVER
    text(dst, f"CAVITATION  {delivery.cavitation:.0%}", x + 548, 465, 12, "code", cavitation, "right")
    for y, name, wear, active in (
        (355, "MAIN", delivery.wear, delivery.running and not delivery.backup),
        (407, "STANDBY", delivery.reserve_wear, delivery.running and delivery.backup),
    ):
        status, tone = ("FAILED", HOT) if wear >= 1 else ("RUNNING", MINT) if active else ("IDLE", SILVER)
        rule(dst, x + 351, y, x + 542, y, tone if active else DIM, 2)
        _pump(dst, (x + 384, y), tone)
        text(dst, name, x + 405, y - 14, 13, "code", WHITE)
        text(dst, f"{wear:.0%}", x + 541, y - 14, 14, "code", HOT if wear >= WORN else SILVER, "right")
        text(dst, status, x + 405, y + 13, 12, "code", tone)


def _readings(dst, x, delivery):
    cuts = delivery.cut_mask.bit_count()
    loss = 1 - delivery.power
    rule(dst, x + 18, 482, x + 560, 482, DIM)
    for j, (label, value, ink) in enumerate((
        ("STARVATION", f"{delivery.starvation:.0%}", _severity(delivery.starvation)),
        ("WORST", f"{delivery.peak:.0%}", _severity(delivery.peak)),
        ("CYL. CUTS", f"{cuts}", HOT if cuts else MINT),
        ("TORQUE LOSS", f"{loss:.1%}", _severity(loss)),
        ("FUEL TEMP", f"{delivery.temperature:.0f}°C", WHITE),
    )):
        left = x + 18 + 110 * j
        text(dst, label, left, 497, 13, "code", SILVER)
        text(dst, value, left, 521, 22, "code", ink)


def _diagnosis(w, i, delivery):
    if w.phase in GARAGE:
        return "CELL OPTIONS", "Baffles slow fuel surge. A collector adds a local supply.", TEAL
    active, spare = ("STANDBY", "main") if delivery.backup else ("MAIN", "reserve")
    wear, spare_wear = (
        (delivery.reserve_wear, delivery.wear) if delivery.backup else (delivery.wear, delivery.reserve_wear)
    )
    if not delivery.running:
        if spare_wear < 1 and fuel_service.available(w, i, spare):
            return "FEED PUMP STOPPED", f"Try {spare} and book pump service at a stop.", RED
        return "FEED PUMP STOPPED", "Check pump wear. Pump service replaces both units.", RED
    if delivery.pickup < 0.75 or delivery.collector < 0.25:
        if fuel_service.level(w, i) < 0.014:
            return "LOW FUEL AT PICKUP", "Review the fuel load and the next legal refuelling stop.", RED
        if delivery.collector < 0.25:
            return f"{_hold_up(delivery)} LOW", "Review the fuel load and cell hardware.", RED
        return "PICKUP UNCOVERING", "Baffles or a collector can help through corners and under braking.", TEAL
    if wear >= WORN:
        advice = "Pump service replaces both units."
        if spare_wear < wear and fuel_service.available(w, i, spare):
            advice = f"Select {spare.upper()} and book pump service at a stop."
        return f"{active} PUMP WORN", advice, RED
    if delivery.cavitation > 0.15:
        return "PUMP CAVITATION", "Check fuel at the pickup and watch for falling rail pressure.", RED
    if delivery.starvation > STARVED:
        return "FUEL FLOW LIMITED", "Reduce demand and compare actual rail pressure with the target.", RED
    if delivery.backup:
        advice = "Check main pump wear before switching back."
        if delivery.wear >= WORN and fuel_service.available(w, i, "pump"):
            advice = "Book pump service at a stop."
        return "STANDBY PUMP FEEDING", advice, TEAL
    if delivery.peak > STARVED:
        return "STARVATION RECORDED", "Compare the worst reading with the current pickup and pump state.", TEAL
    return "FEED MONITOR", "Watch the pickup when the fuel cell is nearly empty.", TEAL


def _service_strip(dst, w, i, x, delivery):
    title, advice, ink = _diagnosis(w, i, delivery)
    text(dst, title, x + 18, 553, 14, "code", ink, spacing=1)
    text(dst, advice, x + 18, 575, 16, "strong", INK, max_w=542)
    if w.phase in GARAGE:
        headings = ((18, "CELL HARDWARE"), (303, "PUMP SELECTOR"))
    elif w.phase == "live":
        headings = ((18, "PUMP SELECTOR"), (364, "PIT SERVICE"))
    else:
        headings = ((18, "SERVICE LOCKED"), (303, "FITTED HARDWARE"))
        cell, mode = CELLS[delivery.tank][1], MODES[delivery.mode][1]
        text(dst, f"{cell} CELL   /   {mode} PUMP", x + 303, 632, 16, "code", INK)
    for left, title in headings:
        text(dst, title, x + left, 600, 14, "code", TEAL, spacing=1)
    text(dst, fuel_service.info(w, i), x + 18, 670, 16, "strong", DIM, max_w=542)


def report(w):
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    states = [fuel_service.state(w, i) for i in range(2)]
    scale = max(1, ceil(max(max(d.pressure, d.target) for d in states) + 0.25))
    for i, (x, delivery) in enumerate(zip(PANELS, states, strict=True)):
        number = i + 7
        if run is None:
            driver, status = team.field[i].name.upper(), for_number(number, w.team_engine).code
        else:
            driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
            status = _location(run, i)
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 535))
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 535), 1)
        pg.draw.rect(dst, team.colours[0], (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 345))
        text(dst, f"{number:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 171, 24, "title", WHITE, max_w=295)
        text(dst, status, x + 560, 171, 17, "code", GOLD, "right", spacing=1)
        pg.draw.rect(dst, FACE, (x + 18, 296, 542, 181))
        pg.draw.rect(dst, DIM, (x + 18, 296, 542, 181), 1)
        _pressure(dst, x, delivery, scale, w.phase in GARAGE)
        _cell(dst, x, delivery, fuel_service.level(w, i), fuel_service.label(w, i))
        _feed(dst, x, delivery)
        _readings(dst, x, delivery)
        _service_strip(dst, w, i, x, delivery)
        for item in _controls(w, i, x, delivery):
            _draw_control(dst, item)
    return dst
