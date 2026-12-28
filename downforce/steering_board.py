"""Pit-wall steering inspection, setup and service for both team cars."""

from dataclasses import dataclass

import pygame as pg

from . import steering_service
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
from .identity import current
from .steering import LIMIT

PANELS = (48, 654)
GARAGE = ("entry", "briefing")
RATIOS = (
    ("quick", "QUICK", "10:1"),
    ("standard", "STANDARD", "14:1"),
    ("slow", "SLOW", "18:1"),
)
MODES = (
    ("manual", "MANUAL", "NO ASSIST"),
    ("light", "LIGHT", "LOW ASSIST"),
    ("full", "FULL", "HIGH ASSIST"),
)
FACE = (10, 28, 32)
GRID = (29, 49, 52)
TRACK = (44, 68, 70)
WORN, CRITICAL = 0.65, 0.90
BENT, HEAVY = 0.10, 12.0


@dataclass(frozen=True)
class _Control:
    job: str
    box: tuple[int, int, int, int]
    label: str
    note: str
    enabled: bool
    selected: bool


def _controls(w, i, x, rack):
    def option(job, label, note, left, width, selected=False):
        enabled = not selected and steering_service.available(w, i, job)
        return _Control(job, (x + left, 613, width, 38), label, note, enabled, selected)

    if w.phase in GARAGE:
        stride = 89 if rack.powered else 182
        for j, (job, label, note) in enumerate(RATIOS):
            yield option(job, label, note, 18 + stride * j, stride - 4, note == _ratio(rack))
        if rack.powered:
            for j, (job, label, note) in enumerate(MODES):
                yield option(job, label, note, 296 + 89 * j, 86, j == rack.mode)
    elif w.phase == "live":
        if rack.powered:
            for j, (job, label, note) in enumerate(MODES):
                yield option(job, label, note, 18 + 75 * j, 71, j == rack.mode)
        yield option("rack", "BOOK RACK", "+12 S AT STOP", 250, 153 if rack.powered else 310)
        if rack.powered:
            yield option("servo", "BOOK SERVO", "+8 S AT STOP", 407, 153)


def _buttons(w):
    if w.phase not in (*GARAGE, "live"):
        return
    for i, x in enumerate(PANELS):
        for item in _controls(w, i, x, steering_service.state(w, i)):
            if item.enabled:
                yield f"rack-{item.job}-{i}", i, item


def buttons(w):
    return [(cmd, item.box, item.label) for cmd, _, item in _buttons(w)]


def action(w, cmd):
    for key, i, item in _buttons(w):
        if key == cmd:
            steering_service.order(w, i, item.job)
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
    drawing_board(dst, f"{phase}    HOME", "STEERING   /   FRONT AXLE")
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


def _severity(value):
    return HOT if value >= CRITICAL else GOLD if value >= WORN else MINT


def _ratio(rack):
    return f"{rack.ratio:g}:1"


def _signed(value, places=1):
    rounded = round(value, places)
    return f"{rounded:+.{places}f}" if rounded else f"{0:.{places}f}"


def _status(rack, garage):
    if rack.failure:
        return "FAILURE", HOT
    if rack.fault or abs(rack.bent) > BENT or rack.wear >= WORN:
        return "CHECK STEERING", GOLD
    return ("STATIC CHECK", SILVER) if garage else ("IN SERVICE", MINT)


def _readings(dst, x, rack, garage):
    fitment = "POWER-ASSISTED RACK" if rack.powered else "MANUAL RACK"
    text(dst, f"{rack.year}  /  {fitment}", x + 18, 212, 15, "code", SILVER, spacing=1)
    status, ink = _status(rack, garage)
    badge = pg.Rect(x + 383, 202, 177, 21)
    pg.draw.rect(dst, TRACK, badge)
    pg.draw.circle(dst, ink, (badge.x + 11, badge.centery), 3)
    text(dst, status, badge.centerx + 6, badge.centery, 13, "code", ink, "center", badge.w - 24)
    rule(dst, x + 18, 230, x + 560, 230, DIM)

    readings = (
        ("STEERING RATIO", _ratio(rack), WHITE),
        ("WHEEL INPUT", f"{_signed(rack.wheel)}°", COOL),
        ("MEAN ROAD ANGLE", f"{_signed(rack.angle)}°", MINT),
        ("DRIVER EFFORT", f"{rack.effort:.1f} Nm", GOLD if rack.effort >= HEAVY else WHITE),
    )
    for j, (label, value, ink) in enumerate(readings):
        left = x + 18 + j * 138
        if j:
            rule(dst, left - 11, 238, left - 11, 277, DIM)
        text(dst, label, left, 244, 13, "code", SILVER)
        text(dst, value, left, 268, 24, "code", ink, max_w=120)


def _tyre(dst, x, y, angle, ink):
    center = pg.Vector2(x, y)
    along, across = pg.Vector2(0, -1).rotate(angle), pg.Vector2(1, 0).rotate(angle)
    if abs(angle) >= 2:
        rule(dst, x, y - 33, x, y + 31, TRACK)

    corners = [
        center + along * length + across * width
        for length, width in ((25, -9), (22, -13), (-22, -13), (-25, -9), (-25, 9), (-22, 13), (22, 13), (25, 9))
    ]
    pg.draw.polygon(dst, DARK, corners)
    pg.draw.polygon(dst, ink, corners, 2)
    for side in (-7, 0, 7):
        tread = center + across * side
        pg.draw.line(dst, TRACK, tread - along * 20, tread + along * 20)
    forward = center + along * 32
    pg.draw.polygon(dst, ink, [forward, forward - along * 6 - across * 4, forward - along * 6 + across * 4])
    pg.draw.circle(dst, ink, center, 3)


def _driver_wheel(dst, x, y, angle):
    center = pg.Vector2(x, y)
    pg.draw.circle(dst, FACE, center, 17)
    pg.draw.circle(dst, COOL, center, 17, 2)
    for degrees in (0, 120, 240):
        spoke = pg.Vector2(0, -1).rotate(angle + degrees)
        pg.draw.line(dst, COOL, center, center + spoke * 15, 2)
    marker = center + pg.Vector2(0, -1).rotate(angle) * 16
    pg.draw.circle(dst, WHITE, marker, 2)
    pg.draw.circle(dst, COOL, center, 3)


def _rack_diagram(dst, x, rack):
    box = pg.Rect(x + 18, 288, 542, 193)
    pg.draw.rect(dst, FACE, box)
    pg.draw.rect(dst, DIM, box, 1)
    for dx in range(20, box.w, 20):
        rule(dst, box.x + dx, box.y + 47, box.x + dx, box.y + 153, GRID)
    for dy in range(53, 151, 20):
        rule(dst, box.x + 1, box.y + dy, box.right - 2, box.y + dy, GRID)

    left, center, right = x + 85, x + 289, x + 493
    for mid, label, value, ink in (
        (left, "LEFT FRONT", f"{_signed(rack.left)}°", MINT),
        (center, "RACK TRAVEL", f"{_signed(rack.travel)} mm", GOLD),
        (right, "RIGHT FRONT", f"{_signed(rack.right)}°", MINT),
    ):
        text(dst, label, mid, 303, 13, "code", SILVER, "center", spacing=1)
        text(dst, value, mid, 322, 17, "code", ink, "center")

    y = 371
    shift = round(max(-LIMIT, min(LIMIT, rack.travel)) * (26 / LIMIT))
    pinion = (center, y + 11)
    rule(dst, center, pinion[1], center, 416, COOL, 3)
    pg.draw.rect(dst, TRACK, (center - 7, y + 25, 14, 10), 1)
    pg.draw.rect(dst, DARK, (center - 81, y - 8, 162, 16), border_radius=4)
    pg.draw.rect(dst, DIM, (center - 81, y - 8, 162, 16), 1, border_radius=4)
    pg.draw.line(dst, GOLD, (center - 111 + shift, y), (center + 111 + shift, y), 3)
    for mark in range(-42, 43, 7):
        dx = center + shift + mark
        rule(dst, dx, y - 4, dx, y, GOLD)
    for end, wheel, angle in ((-1, left, rack.left), (1, right, rack.right)):
        joint = (center + end * 111 + shift, y)
        hub = pg.Vector2(wheel, y) + pg.Vector2(-end * 8, 7).rotate(angle)
        bent = (joint[0] + hub.x) / 2, y + 5 + rack.bent * end * 24
        link = GOLD if abs(rack.bent) > BENT else SILVER
        pg.draw.lines(dst, link, False, [joint, bent, hub], 2)
        pg.draw.circle(dst, GOLD, joint, 4, 1)
        _tyre(dst, wheel, y, angle, MINT)
        pg.draw.circle(dst, link, hub, 3)
    pg.draw.circle(dst, DARK, pinion, 9)
    pg.draw.circle(dst, COOL, pinion, 9, 2)
    pin = pg.Vector2(pinion) + pg.Vector2(0, -6).rotate(rack.wheel)
    pg.draw.line(dst, COOL, pinion, pin)
    _driver_wheel(dst, center, 418, rack.wheel)

    rule(dst, box.x + 12, 445, box.right - 13, 445, DIM)
    if rack.powered:
        assist = (
            ("ASSIST", f"{rack.assist:.0%}"),
            ("PRESSURE", f"{rack.pressure:.1f} bar"),
            ("FLOW", f"{rack.flow:.1f} L/min"),
        )
        for offset, (label, value) in zip((31, 198, 378), assist, strict=True):
            text(dst, label, x + offset, 463, 13, "code", SILVER)
            text(dst, value, x + offset + 70, 463, 16, "code", COOL)
    else:
        text(dst, "DIRECT MECHANICAL DRIVE", x + 31, 463, 13, "code", SILVER, spacing=1)
        text(dst, "− LEFT   /   + RIGHT", x + 547, 463, 13, "code", SILVER, "right")


def _condition(dst, x, rack):
    metrics = [
        ("RACK WEAR", f"{rack.wear:.0%}", rack.wear, _severity(rack.wear)),
        ("TIE-ROD BEND", f"{_signed(rack.bent * 100, 0)}%", abs(rack.bent), GOLD if abs(rack.bent) > BENT else MINT),
        ("WHEEL PLAY", f"{rack.play:.1f}°", rack.play / 16, _severity(rack.play / 16)),
    ]
    if rack.powered:
        metrics.append(("SERVO WEAR", f"{rack.servo:.0%}", rack.servo, _severity(rack.servo)))
    metrics.append(("ARM FATIGUE", f"{rack.fatigue:.0%}", rack.fatigue, _severity(rack.fatigue)))
    stride = 550 // len(metrics)
    for j, (label, value, level, ink) in enumerate(metrics):
        left = x + 18 + stride * j
        width = stride - 10
        text(dst, label, left, 496, 13, "code", SILVER, max_w=width)
        text(dst, value, left, 516, 20, "code", ink)
        pg.draw.rect(dst, TRACK, (left, 530, width, 3))
        fill = round(width * max(0, min(1, level)))
        if fill:
            pg.draw.rect(dst, ink, (left, 530, fill, 3))


def _diagnosis(rack, garage, jobs):
    rack_service = (
        "Book rack service to replace the rack and tie rods."
        if "rack" in jobs
        else "Check wheel play and both front angles."
    )
    if rack.failure:
        return rack.failure.upper(), rack_service, RED
    if abs(rack.bent) > BENT:
        return "BENT LINKAGE", rack_service, RED
    if rack.wear >= WORN:
        return "RACK WEAR", rack_service, RED
    if rack.powered and rack.servo >= WORN:
        servo_service = (
            "Book servo service to restore assistance."
            if "servo" in jobs
            else "Check assist mode, pressure, and servo wear."
        )
        return rack.fault.upper() or "SERVO WEAR", servo_service, RED
    if rack.fault in ("Lost assistance", "Low pressure"):
        return rack.fault.upper(), "Check hydraulic supply pressure on the F11 board.", RED
    if rack.fatigue >= WORN or rack.effort >= HEAVY:
        advice = (
            "Increase assist to ease the driver’s load."
            if "full" in jobs
            else "Watch fatigue as the driver makes repeated corrections."
        )
        return "HEAVY STEERING", advice, RED
    if rack.fault:
        return rack.fault.upper(), "Compare driver effort and wheel play through the next corner.", RED
    if garage:
        return "RACK SETUP", "Quick needs less wheel input. Slow gives finer control.", TEAL
    if rack.powered:
        return "ASSIST MONITOR", "Compare driver effort with delivered assist through the corner.", TEAL
    return "MANUAL STEERING", "Watch driver effort through long, loaded corners.", TEAL


def _service_strip(dst, w, i, x, rack, controls):
    garage = w.phase in GARAGE
    live = w.phase == "live"
    jobs = {item.job for item in controls if item.enabled}
    title, advice, ink = _diagnosis(rack, garage, jobs)
    text(dst, title, x + 18, 553, 14, "code", ink, max_w=542, spacing=1)
    text(dst, advice, x + 18, 576, 16, "strong", INK, max_w=542)
    if garage:
        ratio_label = "STEERING RATIO" if any(job in jobs for job, *_ in RATIOS) else "RATIO LOCKED"
        text(dst, ratio_label, x + 18, 601, 13, "code", TEAL, spacing=1)
        if rack.powered:
            text(dst, "ASSIST MODE", x + 296, 601, 13, "code", TEAL, spacing=1)
    elif live:
        text(dst, "PIT SERVICE", x + 250, 601, 13, "code", TEAL, spacing=1)
        if rack.powered:
            text(dst, "ASSIST MODE", x + 18, 601, 13, "code", TEAL, spacing=1)
        else:
            text(dst, "RATIO LOCKED", x + 18, 601, 13, "code", DIM, spacing=1)
            text(dst, _ratio(rack), x + 18, 632, 18, "code", INK)
    else:
        text(dst, "SERVICE LOCKED", x + 18, 601, 13, "code", DIM, spacing=1)
        mode = MODES[rack.mode][1] if rack.powered else "MANUAL"
        text(dst, f"{_ratio(rack)} RACK   /   {mode} MODE", x + 18, 632, 16, "code", INK)
    text(dst, steering_service.info(w, i), x + 18, 670, 16, "strong", DIM, max_w=542)


def report(w):
    """Draw both physical cars without advancing their steering state."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    team = current()
    for i, x in enumerate(PANELS):
        rack = steering_service.state(w, i)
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
        pg.draw.rect(dst, DARK, (x, 194, WIDTH, 348))
        text(dst, f"{i + 7:02}", x + 29, 171, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 171, 24, "title", WHITE, max_w=295)
        text(dst, location, x + 560, 171, 17, "code", GOLD, "right", spacing=1)
        _readings(dst, x, rack, w.phase in GARAGE)
        _rack_diagram(dst, x, rack)
        _condition(dst, x, rack)
        controls = tuple(_controls(w, i, x, rack))
        _service_strip(dst, w, i, x, rack, controls)
        for item in controls:
            _draw_control(dst, item)
    return dst
