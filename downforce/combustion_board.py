"""F9 pit-wall telemetry and combustion orders for both team cars."""

import pygame as pg

from .brake_board import COOL, HOT, MINT, SILVER, WIDTH, _location
from .combustion import FUEL_STEP, KNOCK_LIMIT, SPARK_STEP, order, reading, settings
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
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
from .stint import MIX

PANELS = (48, 654)
TRIMS = (
    ("mixture", "MIXTURE", 548, round(100 * FUEL_STEP), "%"),
    ("ignition", "IGNITION", 590, SPARK_STEP, "°"),
)


def _can_trim(w, i):
    if w.phase in ("entry", "briefing"):
        return True
    if w.phase == "timed":
        return w.weekend.run is not None and i in w.weekend.run.active
    return w.phase == "live" and w.gp is not None and i in w.gp.race.active


def _offset(step, amount, unit):
    return (f"{step * amount:+d}" if step else "0") + unit


def _controls(w):
    """Draw, hit-test and validate against the same phase and per-car limits."""
    for i, x in enumerate(PANELS):
        mixture, _, _, fuel, spark = settings(w, i)
        can_trim = _can_trim(w, i)
        can_map = can_trim and w.phase in ("entry", "live")
        for value, name in enumerate(MIX):
            yield (
                f"comb-map-{i}-{value}", (x + 152 + value * 137, 455, 132, 37),
                name.upper(), value == mixture, can_map, i, "map", value,
            )
        for (key, _, y, amount, unit), step in zip(TRIMS, (fuel, spark), strict=True):
            for direction, dx, delta in (("down", 250, -1), ("up", 391, 1)):
                value = step + delta
                yield (
                    f"comb-{key}-{i}-{direction}", (x + dx, y - 17, 53, 34),
                    _offset(delta, amount, unit), False, can_trim and -2 <= value <= 2,
                    i, key, value,
                )


def buttons(w):
    return [(cmd, box, label) for cmd, box, label, _, enabled, *_ in _controls(w) if enabled]


def action(w, cmd):
    for key, _, _, _, enabled, i, kind, value in _controls(w):
        if key == cmd and enabled:
            return order(w, i, kind, value)
    return False


def control(dst, w, cmd, over):
    if over:
        for key, box, label, selected, enabled, *_ in _controls(w):
            if key == cmd and enabled:
                toggle(dst, pg.Rect(box), label, True, selected)
                break


def _header(dst, w, run):
    caption = "90% REDLINE  /  FULL LOAD"
    if run is None:
        phase, session = "GARAGE", "GRAND PRIX"
        if w.phase == "briefing":
            session = "QUALIFYING" if w.weekend.is_q else "FREE PRACTICE"
    else:
        phase = "RESULT" if w.phase in ("times", "result") else "PAUSED"
        if hasattr(run, "race"):
            session, elapsed = f"LAP {run.lap:02} / {run.laps:02}", run.race.elapsed
        else:
            session = "QUALIFYING" if run.qualifying else "FREE PRACTICE"
            elapsed = run.elapsed
        caption = f"ELAPSED  {lap_time(elapsed)}"
    drawing_board(dst, f"{phase}    F9", "COMBUSTION   /   FUEL & IGNITION")
    text(dst, w.name, 48, 115, 38, "title", INK, max_w=435)
    text(dst, session, 640, 115, 18, "code", TEAL, "center", spacing=1)
    text(dst, caption, 1232, 115, 17, "code", DIM, "right", spacing=1)


def _bar(dst, x, y, width, value, ink):
    pg.draw.rect(dst, DIM, (x, y, width, 5))
    pg.draw.rect(dst, ink, (x, y, round(width * min(1, max(0, value))), 5))


def _telemetry(dst, x, r):
    pg.draw.rect(dst, DARK, (x, 195, WIDTH, 162))
    pg.draw.rect(dst, INK, (x, 195, WIDTH, 33))
    text(dst, f"{r.rpm:,} RPM", x + 18, 212, 16, "code", WHITE)
    text(dst, f"LOAD  {r.load:.0%}", x + WIDTH // 2, 212, 16, "code", SILVER, "center")
    text(dst, f"BOOST  {r.boost:.2f} BAR", x + 560, 212, 16, "code", SILVER, "right")
    for dx in (183, 380):
        rule(dst, x + dx, 240, x + dx, 344, DIM)

    text(dst, "AIR–FUEL RATIO", x + 18, 248, 15, "code", SILVER, spacing=1)
    ratio = f"{r.afr:.2f}:1" if r.fuel else "NO FUEL"
    text(dst, ratio, x + 18, 284, 32, "code", WHITE, max_w=158)
    # Fixed scale, with the 14.7:1 reference marked beneath the track.
    rule(dst, x + 18, 315, x + 165, 315, DIM, 3)
    ref = x + 18 + round(147 * (14.7 - 9) / 10)
    rule(dst, ref, 318, ref, 322, SILVER)
    marker = x + 18 + round(147 * min(1, max(0, (r.afr - 9) / 10)))
    pg.draw.circle(dst, GOLD, (marker, 315), 4)
    text(dst, "RICHER", x + 18, 338, 13, "code", SILVER)
    text(dst, "14.7", ref, 338, 13, "code", SILVER, "center")
    text(dst, "LEANER", x + 165, 338, 13, "code", SILVER, "right")

    text(dst, "IGNITION  •  BTDC", x + 200, 248, 15, "code", SILVER, spacing=1)
    text(dst, f"{r.advance:.1f}°", x + 200, 284, 32, "code", WHITE)
    text(dst, f"TARGET  {r.target:.1f}°", x + 200, 321, 16, "code", GOLD)
    text(dst, "BEST TORQUE", x + 200, 339, 13, "code", SILVER)

    knock_ink = HOT if r.knock >= KNOCK_LIMIT else GOLD if r.knock >= 0.15 else MINT
    for y, label, value, face, ink in (
        (251, "EFFICIENCY", r.efficiency, f"{r.efficiency:.0%}", MINT),
        (301, "KNOCK INDEX", r.knock, f"{r.knock * 100:.0f}/100", knock_ink),
    ):
        text(dst, label, x + 397, y, 15, "code", SILVER)
        text(dst, face, x + 560, y, 17, "code", ink, "right")
        _bar(dst, x + 397, y + 16, 163, value, ink)


def _effects(dst, x, r):
    text(dst, "CHANGES VS BASE FUEL MAP", x + 18, 375, 14, "code", DIM, spacing=1)
    for j, (label, value) in enumerate((
        ("POWER", r.power), ("FUEL BURN", r.fuel), ("HEAT LOAD", r.heat), ("ENGINE WEAR", r.wear),
    )):
        left = x + 18 + 137 * j
        delta = value - 1
        neutral = abs(delta) < 0.0005
        better = delta > 0 if j == 0 else delta < 0
        ink = INK if neutral else TEAL if better else RED
        text(dst, label, left, 399, 14, "code", DIM, spacing=1)
        text(dst, "0.0%" if neutral else f"{delta:+.1%}", left, 426, 24, "code", ink)
    rule(dst, x + 18, 444, x + 560, 444)


def _orders(dst, w, i, x):
    _, spec_mix, spec_spark, fuel, spark = settings(w, i)
    state = "WEEKEND TRIM" if _can_trim(w, i) else "TRIM LOCKED"
    text(dst, "FUEL MAP", x + 18, 474, 16, "code", INK, spacing=1)
    for dx, label in ((197, "SPEC"), (347, state), (505, "TOTAL")):
        text(dst, label, x + dx, 513, 14, "code", DIM, "center", spacing=1)
    for (_, label, y, amount, unit), spec, trim in zip(TRIMS, (spec_mix, spec_spark), (fuel, spark), strict=True):
        text(dst, label, x + 18, y, 16, "code", INK, spacing=1)
        text(dst, _offset(spec, amount, unit), x + 197, y, 18, "code", DIM, "center")
        text(dst, _offset(trim, amount, unit), x + 347, y, 21, "code", TEAL, "center")
        text(dst, _offset(spec + trim, amount, unit), x + 505, y, 21, "code", INK, "center")


def _notes(dst):
    pg.draw.rect(dst, INK, (48, 630, 1184, 56))
    rule(dst, 640, 640, 640, 676, DIM)
    for x, title, line, ink in (
        (66, "FUEL MAP", "Lean saves fuel. Rich adds power, fuel burn and heat.", COOL),
        (658, "WEEKEND TRIM", "Add fuel to enrich the mixture. Advance fires the spark sooner.", GOLD),
    ):
        text(dst, title, x, 645, 14, "code", ink, spacing=1)
        text(dst, line, x, 668, 17, "strong", WHITE, max_w=550)


def report(w):
    """Keep driver positions fixed and show the current or preview operating point."""
    dst = pg.Surface((W, H))
    run = w.tyre_run
    _header(dst, w, run)
    for i, x in enumerate(PANELS):
        number = i + 7
        if run is None:
            spec = for_number(number, w.team_engine)
            location = f"{spec.litres:g} L  {spec.code}" + (" TURBO" if spec.turbo else "")
            driver = current().field[i].name.upper()
        else:
            location = _location(run, i)
            if run.cars[i].delivery and run.cars[i].delivery.starvation > 0.05:
                location = "LOW FUEL PRESSURE   F1"
            driver = "YOU" if getattr(run, "human", None) == i else run.field[i].name.upper()
        pg.draw.rect(dst, PAPER, (x, 150, WIDTH, 468))
        pg.draw.rect(dst, INK, (x, 150, WIDTH, 468), 1)
        pg.draw.rect(dst, current().colours[0], (x, 150, WIDTH, 45))
        pg.draw.rect(dst, DARK, (x, 150, 58, 45))
        text(dst, f"{number:02}", x + 29, 172, 26, "title", WHITE, "center")
        text(dst, driver, x + 74, 172, 24, "title", WHITE, max_w=288)
        text(dst, location, x + 560, 172, 17, "code", GOLD, "right", spacing=1)
        r = reading(w, i)
        _telemetry(dst, x, r)
        _effects(dst, x, r)
        _orders(dst, w, i, x)
    for _, box, label, selected, enabled, *_ in _controls(w):
        toggle(dst, pg.Rect(box), label, False, selected, inactive=not enabled and not selected)
    _notes(dst)
    return dst
