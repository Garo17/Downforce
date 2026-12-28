"""F11 pit-wall hydraulic readings and service for both team cars."""

from dataclasses import dataclass

import pygame as pg

from . import hydraulic_service
from .brake_board import COOL, HOT, MINT, SILVER, WIDTH, _location
from .clutch_board import _percent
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
from .hydraulics import POWER_YEAR
from .identity import current

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
MODES = (
    ("normal", "NORMAL", "STANDARD"),
    ("conserve", "CONSERVE", "LOWER DEMAND"),
    ("isolate", "ISOLATE", "PUMP OFF"),
)
SERVICE = (
    ("fluid", "TOP UP", "+4 S AT STOP"),
    ("lines", "LINES", "+9 S AT STOP"),
    ("pump", "PUMP", "+12 S AT STOP"),
)
FACE = (10, 30, 33)
TRACK = (47, 71, 70)


@dataclass(frozen=True)
class _Control:
    job: str
    box: tuple[int, int, int, int]
    label: str
    note: str
    enabled: bool
    selected: bool


def _controls(w, i, x, hyd):
    if w.phase not in (*GARAGE, "live"):
        return
    groups = ((18, MODES), (299, SERVICE)) if w.phase == "live" else ((18, MODES),)
    for left, options in groups:
        for j, (job, label, note) in enumerate(options):
            if job in ("isolate", "pump") and not hyd.powered:
                note = f"{POWER_YEAR} ONWARD"
            selected = options is MODES and j == hyd.mode
            enabled = not selected and hydraulic_service.available(w, i, job)
            yield _Control(job, (x + left + 88 * j, 613, 85, 38), label, note, enabled, selected)


def _buttons(w):
    if w.phase not in (*GARAGE, "live"):
        return
    for i, x in enumerate(PANELS):
        for item in _controls(w, i, x, hydraulic_service.state(w, i)):
            if item.enabled:
                yield f"hyd-{item.job}-{i}", i, item


def buttons(w):
    return [(cmd, item.box, item.label) for cmd, _, item in _buttons(w)]


def action(w, cmd):
    for key, i, item in _buttons(w):
        if key == cmd:
            hydraulic_service.order(w, i, item.job)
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
    phase = {"timed": "PAUSED", "live": "PAUSED", "times": "REVIEW", "result": "RESULT"}
    drawing_board(dst, f"{phase.get(w.phase, 'GARAGE')}    F11", "HYDRAULICS   /   PRESSURE SYSTEMS")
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


def _remaining(value):
    return HOT if value < 0.65 else GOLD if value < 0.85 else MINT


def _fluid_ink(value):
    return HOT if value < 0.25 else GOLD if value < 0.80 else MINT


def _wear(value):
    return HOT if value >= 0.90 else GOLD if value >= 0.65 else MINT


def _leak_ink(value):
    return HOT if value >= 0.35 else GOLD if value > 0 else SILVER


def _bar(dst, x, y, width, value, ink):
    pg.draw.rect(dst, TRACK, (x, y, width, 4))
    fill = round(width * max(0, min(1, value)))
    if fill:
        pg.draw.rect(dst, ink, (x, y, fill, 4))


def _eta(minutes):
    if minutes is None:
        return "—"
    seconds = max(0, round(minutes * 60))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _status(hyd, garage):
    if hyd.failure:
        return "FAILURE", HOT
    if min(*hyd.brake_factor, hyd.clutch_factor) < 0.65:
        return "CAPACITY LIMITED", HOT
    if hyd.leak > 0 or max(hyd.brake_leak) > 0:
        return "LEAK DETECTED", GOLD
    if hyd.mode == 2:
        return "PUMP ISOLATED", GOLD
    if hyd.fault:
        return "CHECK SYSTEM", GOLD
    return ("STATIC CHECK", SILVER) if garage else ("IN SERVICE", MINT)


def _readings(dst, x, hyd, garage):
    era = "SHIFT ASSIST" if hyd.assisted else "PUMP ASSIST" if hyd.powered else "MANUAL HYDRAULICS"
    text(dst, f"{hyd.year}  /  {era}", x + 18, 211, 15, "code", SILVER, spacing=1)
    status, status_ink = _status(hyd, garage)
    badge = pg.Rect(x + 394, 201, 166, 21)
    pg.draw.rect(dst, TRACK, badge)
    pg.draw.circle(dst, status_ink, (badge.x + 12, badge.centery), 3)
    text(dst, status, badge.centerx + 5, badge.centery, 14, "code", status_ink, "center", badge.w - 25)
    rule(dst, x + 18, 227, x + 560, 227, DIM)

    if hyd.powered:
        pressure, rating = "SUPPLY PRESSURE", f"{hyd.target:g} BAR RATED"
        pressure_ink = HOT if hyd.reserve < 0.25 else GOLD if hyd.reserve < 0.48 else MINT
    else:
        pressure, rating = "CLUTCH PRESSURE", f"{hyd.target:g} BAR PEAK"
        pressure_ink = _remaining(hyd.clutch_factor) if hyd.pressure else SILVER
    eta_ink = SILVER if hyd.minutes is None else HOT if hyd.minutes < 2 else GOLD
    loss = hyd.rate + sum(hyd.brake_rate)
    rate = "<0.01" if 0 < loss < 0.01 else f"{loss:.2f}"
    values = (
        (pressure, f"{hyd.pressure:.1f} BAR", rating, pressure_ink),
        ("TOTAL FLUID LOSS", f"{rate} mL/s", "ALL THREE CIRCUITS", GOLD if loss > 0 else SILVER),
        ("EST. LEAK RESERVE", _eta(hyd.minutes), "MIN:SEC TO FIRST EMPTY", eta_ink),
    )
    for j, (label, value, note, ink) in enumerate(values):
        left = x + 18 + 185 * j
        if j:
            rule(dst, left - 12, 235, left - 12, 293, DIM)
        text(dst, label, left, 241, 14, "code", SILVER)
        text(dst, value, left, 266, 29, "code", ink, max_w=170)
        text(dst, note, left, 288, 13, "code", SILVER, max_w=169)


def _tile(dst, x, label, key):
    box = pg.Rect(x, 320, 174, 121)
    pg.draw.rect(dst, FACE, box)
    pg.draw.rect(dst, DIM, box, 1)
    pg.draw.rect(dst, key, (box.x + 1, box.y + 1, 3, 29))
    text(dst, label, x + 13, 335, 15, "code", key, spacing=1)


def _caliper(dst, x, y, fluid, ink):
    """One reservoir and caliper for each independent brake circuit."""
    pg.draw.rect(dst, ink, (x, y - 9, 16, 11), 1)
    fill = round(7 * max(0, min(1, fluid)))
    if fill:
        pg.draw.rect(dst, ink, (x + 3, y - fill, 10, fill))
    pg.draw.lines(dst, ink, False, [(x + 8, y + 2), (x + 8, y + 10), (x + 24, y + 10)], 1)
    pg.draw.circle(dst, ink, (x + 31, y + 10), 7, 1)
    pg.draw.circle(dst, ink, (x + 31, y + 10), 2)
    rule(dst, x + 24, y + 4, x + 24, y + 15, ink, 2)


def _brake(dst, x, hyd, axle, label, key):
    fluid, leak, factor = hyd.brake_fluid[axle], hyd.brake_leak[axle], hyd.brake_factor[axle]
    ink = _remaining(factor)
    _tile(dst, x, label, key)
    text(dst, f"{hyd.brake_pressure[axle]:.1f} BAR", x + 13, 365, 24, "code", ink, max_w=107)
    _caliper(dst, x + 121, 360, fluid, _leak_ink(leak) if leak else key)
    text(dst, f"FLUID {_percent(fluid)}", x + 13, 393, 13, "code", _fluid_ink(fluid))
    text(dst, f"LEAK {_percent(leak)}", x + 161, 393, 13, "code", _leak_ink(leak), "right")
    text(dst, "BRAKE FORCE", x + 13, 416, 13, "code", SILVER)
    text(dst, _percent(factor), x + 161, 416, 17, "code", ink, "right")
    _bar(dst, x + 13, 430, 148, factor, ink)


def _clutch(dst, x, hyd):
    ink = _remaining(hyd.clutch_factor)
    _tile(dst, x, "CLUTCH", GOLD)
    text(dst, _percent(hyd.clutch_factor), x + 13, 365, 24, "code", ink)
    rule(dst, x + 121, 365, x + 160, 365, GOLD, 2)
    for j in range(5):
        rule(dst, x + 130 + j * 5, 355 + j % 2 * 3, x + 130 + j * 5, 375 - j % 2 * 3, GOLD, 2)
    text(dst, "CLUTCH ACTUATION", x + 13, 393, 13, "code", SILVER)
    fitment = "CLUTCH + SHIFT ASSIST" if hyd.assisted else "PUMP SUPPLIED" if hyd.powered else "PEDAL ACTUATED"
    text(dst, fitment, x + 13, 416, 13, "code", GOLD, max_w=148)
    _bar(dst, x + 13, 430, 148, hyd.clutch_factor, ink)


def _circuits(dst, x, hyd):
    text(dst, "INDEPENDENT BRAKE CIRCUITS", x + 18, 308, 13, "code", SILVER, spacing=1)
    text(dst, "DRIVELINE", x + 386, 308, 13, "code", SILVER, spacing=1)
    _brake(dst, x + 18, hyd, 0, "FRONT BRAKE", COOL)
    _brake(dst, x + 199, hyd, 1, "REAR BRAKE", MINT)
    _clutch(dst, x + 386, hyd)


def _components(dst, x, hyd):
    rule(dst, x + 18, 452, x + 560, 452, DIM)
    name = "SUPPLY FLUID" if hyd.powered else "CLUTCH FLUID"
    temp_ink = HOT if hyd.temperature > 115 else GOLD if hyd.temperature > 105 else WHITE
    values = [
        (name, _percent(hyd.fluid), f"LEAK {_percent(hyd.leak)}", _fluid_ink(hyd.fluid), _leak_ink(hyd.leak)),
        ("FLUID CONDITION", f"{hyd.temperature:.0f}°C", f"CONTAM. {_percent(hyd.contamination)}", temp_ink, _wear(hyd.contamination)),
    ]
    if hyd.powered:
        values.extend((
            ("PRESSURE PUMP", f"{hyd.flow:.1f} L/min", f"WEAR {_percent(hyd.wear)}", COOL, _wear(hyd.wear)),
            ("ACCUMULATOR", _percent(hyd.reserve), f"WEAR {_percent(hyd.accumulator)}", _remaining(hyd.reserve), _wear(hyd.accumulator)),
        ))
    else:
        text(dst, "PEDAL CIRCUIT", x + 299, 469, 13, "code", SILVER, spacing=1)
        text(dst, "Pedal → master cylinder → clutch", x + 299, 496, 16, "code", GOLD, max_w=261)
    for j, (label, value, detail, ink, detail_ink) in enumerate(values):
        left = x + 18 + 140 * j
        if j:
            rule(dst, left - 11, 463, left - 11, 523, DIM)
        text(dst, label, left, 469, 13, "code", SILVER, spacing=1)
        text(dst, value, left, 493, 23, "code", ink, max_w=120)
        text(dst, detail, left, 516, 13, "code", detail_ink)


def _diagnosis(hyd, garage):
    if hyd.failure:
        return hyd.failure.upper(), "Check circuit losses and available force before the next run.", RED
    if hyd.powered and hyd.wear >= 1:
        return "PUMP FAILURE", "Book pump replacement. Watch clutch actuation on stored pressure.", RED
    if max(hyd.brake_leak) > 0:
        front, rear = hyd.brake_leak
        axle = "FRONT & REAR" if front and rear else "FRONT" if front else "REAR"
        return f"{axle} BRAKE LEAK", "Book line repair. Watch brake force and remaining fluid.", RED
    if hyd.leak > 0:
        circuit = "SUPPLY" if hyd.powered else "CLUTCH"
        advice = "Use CONSERVE and book line repair. Check the leak reserve."
        if hyd.mode == 2:
            advice = "Book line repair. Watch fluid level and clutch actuation."
        return f"{circuit} LINE LEAK", advice, RED
    if min(hyd.brake_fluid) < 0.80 or hyd.fluid < 0.80:
        return "LOW FLUID", "Book a top-up. Check for fluid loss before the next stop.", RED
    if hyd.mode == 2:
        return "PUMP ISOLATED", "Watch accumulator reserve. Restore NORMAL when pressure is needed.", TEAL
    if hyd.fault == "Low pressure":
        return "LOW PRESSURE", "Check the fluid level and pump flow. Use CONSERVE until service.", RED
    if hyd.temperature > 105:
        return "HOT FLUID", "Use CONSERVE to reduce demand. Watch fluid loss as heat rises.", RED
    if hyd.contamination > 0.65:
        return "DIRTY FLUID", "Book a fluid service to restore clutch actuation.", RED
    if hyd.powered and max(hyd.wear, hyd.accumulator) >= 0.65:
        return "PUMP ASSEMBLY WORN", "Book pump and accumulator replacement. Watch pressure and reserve.", RED
    if hyd.fault:
        return hyd.fault.upper(), "Check pressure and available actuation. Use CONSERVE if needed.", RED
    if garage:
        return "CIRCUIT CHECK", "Brake circuits hold their own fluid. Check both axles before the run.", TEAL
    return "CIRCUITS STABLE", "Compare front and rear brake force as the driver loads the pedal.", TEAL


def _service_strip(dst, w, i, x, hyd):
    title, advice, ink = _diagnosis(hyd, w.phase in GARAGE)
    text(dst, title, x + 18, 553, 15, "code", ink, max_w=542, spacing=1)
    text(dst, advice, x + 18, 577, 16, "strong", INK, max_w=542)
    if w.phase in (*GARAGE, "live"):
        text(dst, "HYDRAULIC MODE", x + 18, 601, 13, "code", TEAL, spacing=1)
        if w.phase == "live":
            text(dst, "PIT SERVICE", x + 299, 601, 13, "code", TEAL, spacing=1)
        else:
            text(dst, "SESSION FITMENT", x + 299, 601, 13, "code", TEAL, spacing=1)
            text(dst, "PUMP + ACCUMULATOR" if hyd.powered else "PEDAL CLUTCH", x + 299, 632, 16, "code", INK)
    else:
        text(dst, "SERVICE LOCKED", x + 18, 601, 13, "code", DIM, spacing=1)
        text(dst, f"{MODES[hyd.mode][1]} MODE", x + 18, 632, 16, "code", INK)
    text(dst, hydraulic_service.info(w, i), x + 18, 670, 16, "strong", DIM, max_w=542)


def report(w):
    """Draw both physical cars without stepping any of their circuits."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        hyd = hydraulic_service.state(w, i)
        if run is None:
            driver = team.field[i].name.upper()
            location = "GARAGE"
        else:
            driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
            location = _location(run, i)
        pg.draw.rect(dst, PAPER, (x, 149, WIDTH, 535))
        pg.draw.rect(dst, INK, (x, 149, WIDTH, 535), 1)
        pg.draw.rect(dst, team.colours[0], (x, 149, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 149, 58, 45))
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 344))
        text(dst, f"{i + 7:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 171, 24, "title", WHITE, max_w=295)
        text(dst, location, x + 560, 171, 17, "code", GOLD, "right", spacing=1)
        _readings(dst, x, hyd, w.phase in GARAGE)
        _circuits(dst, x, hyd)
        _components(dst, x, hyd)
        _service_strip(dst, w, i, x, hyd)
        for item in _controls(w, i, x, hyd):
            _draw_control(dst, item)
    return dst
