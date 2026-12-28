"""F10 pit-wall charging circuits, battery reserve and electrical service."""

from dataclasses import dataclass

import pygame as pg

from . import electrical_service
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
)
from .engine_specs import for_number
from .identity import current

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
BATTERIES = (
    ("light", "LIGHT", "8 Ah / −2 KG"),
    ("standard", "STANDARD", "14 Ah / 0 KG"),
    ("endurance", "ENDURANCE", "20 Ah / +3 KG"),
)
MODES = (
    ("normal", "NORMAL", "STD LOAD"),
    ("save", "SAVE", "LOWER LOAD"),
    ("isolate", "ISOLATE", "ALT OFF"),
)
FACE = (10, 30, 33)
TRACK = (47, 71, 70)
V_MIN, V_LOW, V_HIGH, V_MAX = 8.0, 11.5, 14.9, 18.0
WORN = 0.65
CRITICAL = 0.90


@dataclass(frozen=True)
class _Control:
    job: str
    box: tuple
    label: str
    note: str
    enabled: bool
    selected: bool


def _controls(w, i, x, power):
    def option(job, label, note, left, width, selected=False):
        enabled = not selected and electrical_service.available(w, i, job)
        return _Control(job, (x + left, 613, width, 38), label, note, enabled, selected)

    if w.phase in GARAGE:
        for j, (job, label, note) in enumerate(BATTERIES):
            yield option(job, label, note, 18 + 93 * j, 89, j == power.size)
        for j, (job, label, note) in enumerate(MODES):
            yield option(job, label, note, 303 + 87 * j, 83, j == power.mode)
    elif w.phase == "live":
        for j, (job, label, note) in enumerate(MODES):
            yield option(job, label, note, 18 + 75 * j, 71, j == power.mode)
        yield option("battery", "BOOK BATTERY", "+5 S AT STOP", 256, 150)
        yield option("alternator", "BOOK CHARGING", "+10 S AT STOP", 410, 150)


def _buttons(w):
    if w.phase not in (*GARAGE, "live"):
        return
    for i, x in enumerate(PANELS):
        for item in _controls(w, i, x, electrical_service.state(w, i)):
            if item.enabled:
                yield f"power-{item.job}-{i}", i, item


def buttons(w):
    return [(cmd, item.box, item.label) for cmd, _, item in _buttons(w)]


def action(w, cmd):
    for key, i, item in _buttons(w):
        if key == cmd:
            electrical_service.order(w, i, item.job)
            return True
    return False


def _draw_control(dst, item, over=False):
    rect = pg.Rect(item.box)
    dark = item.selected or over
    back = TEAL if item.selected else INK if over else PAPER
    ink = WHITE if dark else INK if item.enabled else DIM
    note_ink = GOLD if dark else DIM if item.enabled else LINE
    pg.draw.rect(dst, back, rect)
    if not item.selected:
        pg.draw.rect(dst, LINE, rect, 1)
    text(dst, item.label, rect.centerx, rect.y + 12, 15, "code", ink, "center", rect.w - 8)
    text(dst, item.note, rect.centerx, rect.y + 28, 12, "code", note_ink, "center", rect.w - 8)


def control(dst, w, cmd, over):
    if over:
        for key, _, item in _buttons(w):
            if key == cmd:
                _draw_control(dst, item, True)
                return


def _header(dst, w, run):
    phase = {"timed": "PAUSED", "live": "PAUSED", "times": "REVIEW", "result": "RESULT"}.get(w.phase, "GARAGE")
    drawing_board(dst, f"{phase}    F10", "ELECTRICAL   /   CHARGING SYSTEM")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=435)
    session = "GRAND PRIX"
    if run is not None and hasattr(run, "race"):
        session = f"LAP {run.lap:02} / {run.laps:02}"
        elapsed = run.race.elapsed
    elif run is not None:
        session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
        elapsed = run.elapsed
    elif w.phase == "briefing":
        session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
    text(dst, session, 640, 115, 18, "code", TEAL, "center", spacing=1)
    if run is not None:
        text(dst, f"ELAPSED  {lap_time(elapsed)}", 1232, 115, 17, "code", DIM, "right", spacing=1)


def _status(power, garage):
    if garage:
        return "STATIC TEST", SILVER
    if power.voltage > V_HIGH:
        return "OVERVOLTAGE", HOT
    if power.cranking:
        return "CRANKING", GOLD
    if power.voltage < V_LOW:
        return "LOW VOLTAGE", HOT
    if power.isolated:
        return "ALT ISOLATED", GOLD
    if power.load <= 0 and power.output <= 0:
        return "BUS AT REST", SILVER
    if power.output < power.load - 0.05:
        return "ON BATTERY", GOLD
    return "CHARGING" if power.output > power.load + 0.05 else "LOAD COVERED", MINT


def _reserve(minutes):
    if minutes is None:
        return "—"
    seconds = max(0, round(minutes * 60))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _readings(dst, x, power):
    net = power.output - power.load
    voltage_ink = HOT if power.voltage < V_LOW or power.voltage > V_HIGH else MINT
    net_ink = GOLD if net < -0.05 else MINT if net > 0.05 else SILVER
    reserve_ink = SILVER if power.minutes is None else HOT if power.minutes < 2 else GOLD
    for j, (label, value, ink) in enumerate((
        ("BUS VOLTAGE", f"{power.voltage:.1f} V", voltage_ink),
        ("BATTERY CURRENT", f"{net:+.1f} A" if abs(net) >= 0.05 else "0.0 A", net_ink),
        ("EST. RESERVE (MIN:SEC)", _reserve(power.minutes), reserve_ink),
    )):
        left = x + 18 + 184 * j
        if j:
            rule(dst, left - 12, 205, left - 12, 245, DIM)
        text(dst, label, left, 210, 14, "code", SILVER)
        text(dst, value, left, 233, 26, "code", ink)

    left, width = x + 18, 542

    def position(voltage):
        return left + round(width * (max(V_MIN, min(voltage, V_MAX)) - V_MIN) / (V_MAX - V_MIN))

    low, high = position(V_LOW), position(V_HIGH)
    right = left + width
    pg.draw.rect(dst, (116, 72, 49), (left, 260, low - left, 7))
    pg.draw.rect(dst, (56, 104, 83), (low, 260, high - low, 7))
    pg.draw.rect(dst, (116, 72, 49), (high, 260, right - high, 7))
    for value, label, align in (
        (V_MIN, f"{V_MIN:g} V", "left"), (V_LOW, f"{V_LOW:g}", "center"),
        (V_HIGH, f"{V_HIGH:g}", "center"), (V_MAX, f"{V_MAX:g} V", "right"),
    ):
        mark = position(value)
        rule(dst, mark, 267, mark, 272, DIM)
        text(dst, label, mark, 281, 12, "code", SILVER, align)
    mark = position(power.voltage)
    pg.draw.polygon(dst, voltage_ink, [(mark - 5, 253), (mark + 5, 253), (mark, 261)])
    rule(dst, mark, 260, mark, 267, voltage_ink, 2)


def _arrow(dst, x, y, tone, vertical=0):
    if vertical:
        pg.draw.polygon(dst, tone, [(x, y + vertical * 4), (x - 5, y - vertical * 3), (x + 5, y - vertical * 3)])
    else:
        pg.draw.polygon(dst, tone, [(x + 4, y), (x - 3, y - 5), (x - 3, y + 5)])


def _battery(dst, x, power, tone):
    box = pg.Rect(x - 51, 406, 102, 28)
    pg.draw.rect(dst, DARK, box)
    pg.draw.rect(dst, tone, box, 1)
    pg.draw.rect(dst, tone, (x - 10, 401, 20, 5))
    for i in range(6):
        left = box.x + 5 + 16 * i
        pg.draw.rect(dst, TRACK, (left, 412, 12, 16))
        fill = round(12 * max(0, min(1, power.charge * 6 - i)))
        if fill:
            pg.draw.rect(dst, tone, (left, 412, fill, 16))


def _circuit(dst, x, power, garage):
    pg.draw.rect(dst, FACE, (x + 18, 297, 542, 170))
    pg.draw.rect(dst, DIM, (x + 18, 297, 542, 170), 1)
    text(dst, "CHARGING CIRCUIT", x + 31, 311, 14, "code", WHITE, spacing=1)
    label, status_ink = _status(power, garage)
    badge = pg.Rect(x + 389, 302, 159, 19)
    pg.draw.rect(dst, TRACK, badge)
    pg.draw.circle(dst, status_ink, (badge.x + 10, badge.centery), 3)
    text(dst, label, badge.centerx + 5, badge.centery, 13, "code", status_ink, "center")
    rule(dst, x + 31, 328, x + 547, 328, DIM)

    net = power.output - power.load
    gen_ink = HOT if power.voltage > V_HIGH else MINT if power.output > 0 else SILVER
    bus_ink = HOT if power.voltage < V_LOW or power.voltage > V_HIGH else COOL
    cell_ink = HOT if power.charge < 0.20 else GOLD if power.charge < 0.45 else MINT
    branch = MINT if net > 0.05 else GOLD if net < -0.05 else DIM
    y = 372
    for left, name in ((77, "ALTERNATOR"), (186, "REGULATOR"), (272, "CUT-OUT"), (480, "CAR LOAD")):
        text(dst, name, x + left, 344, 13, "code", SILVER, "center")
    rule(dst, x + 97, y, x + 156, y, gen_ink, 2)
    rule(dst, x + 216, y, x + 256, y, gen_ink, 2)
    rule(dst, x + 288, y, x + 442, y, bus_ink, 2)
    rule(dst, x + 365, y, x + 365, 402, branch, 2)
    pg.draw.circle(dst, bus_ink, (x + 365, y), 4)
    pg.draw.circle(dst, gen_ink, (x + 77, y), 20, 2)
    pg.draw.lines(dst, gen_ink, False, [(x + 65, y), (x + 69, y - 5), (x + 73, y - 5),
                                       (x + 80, y + 5), (x + 84, y + 5), (x + 89, y)], 2)
    pg.draw.rect(dst, gen_ink, (x + 156, y - 12, 60, 24), 1)
    pg.draw.lines(dst, gen_ink, False, [(x + 168, y + 5), (x + 180, y + 5),
                                       (x + 180, y - 5), (x + 192, y - 5),
                                       (x + 192, y + 5), (x + 204, y + 5)], 2)
    switch = GOLD if power.isolated else gen_ink
    rule(dst, x + 256, y, x + 286, y - 15 if power.isolated else y, switch, 2)
    pg.draw.circle(dst, switch, (x + 256, y), 3)
    pg.draw.circle(dst, switch, (x + 288, y), 3)
    pg.draw.rect(dst, bus_ink, (x + 442, y - 14, 76, 28), 1)
    text(dst, f"{power.load:.1f} A", x + 480, y, 18, "code", bus_ink, "center")
    if power.output > 0:
        _arrow(dst, x + 132, y, gen_ink)
    if power.load > 0:
        _arrow(dst, x + 411, y, bus_ink)
    if abs(net) > 0.05:
        _arrow(dst, x + 365, 389, branch, 1 if net > 0 else -1)
    _battery(dst, x + 365, power, cell_ink)

    text(dst, f"{power.output:.1f} A", x + 77, 410, 20, "code", gen_ink, "center")
    text(dst, f"{power.rpm:,.0f} RPM", x + 77, 445, 13, "code", SILVER, "center")
    slip_ink = HOT if power.belt >= 1 else GOLD if power.slip > 0.12 else SILVER
    text(dst, "BELT SLIP", x + 195, 412, 13, "code", SILVER, "center")
    text(dst, f"{power.slip:.0%}", x + 195, 437, 19, "code", slip_ink, "center")
    text(dst, "BATTERY", x + 365, 448, 13, "code", SILVER, "center")
    text(dst, f"{power.charge:.0%}", x + 433, 412, 21, "code", cell_ink)
    text(dst, f"{power.capacity:g} Ah   {power.temperature:.0f}°C", x + 433, 437, 14, "code", SILVER)


def _wear_ink(value):
    return HOT if value >= CRITICAL else GOLD if value >= WORN else MINT


def _components(dst, x, power):
    for j, (label, value, wear) in enumerate((
        ("ALT WEAR", power.wear, power.wear), ("BELT WEAR", power.belt, power.belt),
        ("REG. WEAR", power.regulator, power.regulator), ("LOOM WEAR", power.wiring, power.wiring),
        ("BATT. HEALTH", power.health, 1 - power.health),
    )):
        left = x + 18 + 110 * j
        ink = _wear_ink(wear)
        text(dst, label, left, 484, 13, "code", SILVER)
        text(dst, f"{value:.0%}", left, 506, 19, "code", ink)
        pg.draw.rect(dst, TRACK, (left, 523, 102, 4))
        pg.draw.rect(dst, ink, (left, 523, round(102 * value), 4))


def _diagnosis(power, garage):
    if garage:
        return "BATTERY FITMENT", "More capacity extends running time if the alternator fails.", TEAL
    fault = power.fault.upper()
    if power.voltage > V_HIGH or fault == "OVERVOLTAGE":
        return "OVERVOLTAGE", "Isolate the alternator and book charging system service.", RED
    # The bus can go low as a consequence of a mechanical charging fault.
    if power.belt >= 1:
        fault = "BROKEN BELT"
    elif power.wear >= 1:
        fault = "ALTERNATOR FAILURE"
    elif power.wiring >= WORN:
        fault = "WIRING FAULT"
    elif power.slip > 0.12:
        fault = "BELT SLIP"
    if fault in ("BROKEN BELT", "BELT SLIP", "ALTERNATOR FAILURE", "WIRING FAULT"):
        if power.charge <= 0.001:
            return fault, "Reserve exhausted. Service the charging system and battery.", RED
        if power.isolated:
            return fault, "Watch reserve time and book charging system service.", RED
        return fault, "Use SAVE to extend reserve. Book charging system service.", RED
    if fault == "FLAT BATTERY":
        return fault, "Book a replacement battery and check alternator output.", RED
    if power.isolated:
        return "ALTERNATOR ISOLATED", "Watch reserve time. Restore charging once the fault is cleared.", TEAL
    if fault in ("LOW VOLTAGE", "NO CHARGE") or power.voltage < V_LOW:
        label = fault or "LOW VOLTAGE"
        return label, "Compare output with load. Use SAVE if the battery is draining.", RED
    if fault:
        return fault, "Check charging output and component wear.", RED
    if power.health <= 1 - WORN:
        return "BATTERY WORN", "Book a fresh battery if the car needs more reserve.", RED
    if max(power.wear, power.belt, power.regulator, power.wiring) >= WORN:
        return "CHARGING SYSTEM WORN", "Check component wear and book charging system service.", RED
    if power.cranking:
        return "STARTER DRAW", "Check that bus voltage recovers once the engine fires.", TEAL
    if power.output < power.load - 0.05:
        return "BATTERY DISCHARGING", "Use SAVE if reserve time is too short to reach the pits.", TEAL
    return "CHARGING MONITOR", "Positive battery current means the alternator is replenishing reserve.", TEAL


def _service_strip(dst, w, i, x, power):
    title, advice, ink = _diagnosis(power, w.phase in GARAGE)
    text(dst, title, x + 18, 552, 14, "code", ink, spacing=1)
    text(dst, advice, x + 18, 575, 16, "strong", INK, max_w=542)
    if w.phase in GARAGE:
        text(dst, "BATTERY SPECIFICATION", x + 18, 599, 13, "code", TEAL, spacing=1)
        text(dst, "POWER MODE", x + 303, 599, 13, "code", TEAL, spacing=1)
    elif w.phase == "live":
        text(dst, "POWER MODE", x + 18, 599, 13, "code", TEAL, spacing=1)
        text(dst, "PIT SERVICE", x + 256, 599, 13, "code", TEAL, spacing=1)
    else:
        text(dst, "SERVICE LOCKED", x + 18, 599, 13, "code", DIM, spacing=1)
        fitment = f"{BATTERIES[power.size][1]} BATTERY   /   {MODES[power.mode][1]} MODE"
        text(dst, fitment, x + 18, 631, 16, "code", INK)
    text(dst, electrical_service.info(w, i), x + 18, 670, 16, "strong", DIM, max_w=542)


def report(w):
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        number = i + 7
        power = electrical_service.state(w, i)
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
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 345))
        text(dst, f"{number:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 171, 24, "title", WHITE, max_w=295)
        text(dst, status, x + 560, 171, 17, "code", GOLD, "right", spacing=1)
        garage = w.phase in GARAGE
        _readings(dst, x, power)
        _circuit(dst, x, power, garage)
        _components(dst, x, power)
        _service_strip(dst, w, i, x, power)
        for item in _controls(w, i, x, power):
            _draw_control(dst, item)
    return dst
