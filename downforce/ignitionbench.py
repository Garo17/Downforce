"""One six-second start, idle and shutdown per engine on the isolated stand."""

from dataclasses import dataclass

import pygame as pg

from .draw import GOLD, LINE, WHITE, rule, text
from .engine_specs import SPECS, EngineSpec
from .ignition_audio import ENGAGE, START_TIME, Switch, catch_time, coast_time, revs

PRESETS = tuple(spec.name.upper() for spec in SPECS)
SPAN = 6.0
CUT = 3.48
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_OFF = (54, 85, 78)
_STAGES = ("POWER", "CRANK", "CATCH", "IDLE", "CUT", "COOL")


@dataclass(frozen=True, slots=True)
class Reading:
    spec: EngineSpec
    switch: Switch
    stage: int
    lit: int


def demo(car, elapsed, engines=SPECS):
    i = min(len(engines) - 1, int(elapsed / SPAN))
    spec = engines[i]
    t = elapsed - i * SPAN
    cue = Switch(t - CUT, True) if t >= CUT else Switch(t)
    fire = catch_time(spec)
    stage = sum(
        t >= point for point in (ENGAGE, fire, START_TIME, CUT, CUT + coast_time(spec))
    )
    lit = 0 if cue.off else round(spec.cylinders * min(1, max(0, (t - fire) / 0.37)))
    car.gear = 0
    car.rpm = float(revs(spec, cue.age, cue.off))
    return 0.0, Reading(spec, cue, stage, lit)


def panel(dst):
    pg.draw.rect(dst, (6, 37, 34), (90, 185, 332, 190))
    for x in range(102, 420, 22):
        rule(dst, x, 186, x, 374, (21, 54, 49))
    for y in range(192, 375, 22):
        rule(dst, 91, y, 421, y, (21, 54, 49))
    text(dst, "IGNITION SEQUENCE", 91, 157, 17, "code", WHITE, spacing=1)
    for x, label in ((165, "CYLINDERS LIT"), (339, "SWITCH"), (572, "CRANK RPM")):
        text(dst, label, x, 408, 15, "code", LINE, "center", spacing=1)
    rule(dst, 253, 403, 253, 463, _OFF)


def draw(dst, car, reading, elapsed, looping):
    t = elapsed or 0.0
    i = min(int(t / SPAN), len(PRESETS) - 1)
    spec = reading.spec if reading else SPECS[i]
    lit = reading.lit if reading else 0
    text(dst, f"{spec.litres:.1f} L", 421, 157, 17, "code", GOLD, "right")
    text(dst, spec.name.upper(), 105, 210, 22, "code", WHITE)
    text(dst, spec.crank.upper(), 405, 210, 15, "code", GOLD, "right", 135)
    # One row per bank, in physical cylinder order. Each lamp stays on
    # once its cylinder has caught, until the key cuts the ignition.
    banks = len(spec.collectors)
    cols = spec.cylinders // banks
    step = min(44, 296 // cols)
    spacing = min(36, 96 // banks)
    for j in range(spec.cylinders):
        x = round(256 + (j % cols - (cols - 1) / 2) * step)
        y = round(278 + (spec.banks[j] - (banks - 1) / 2) * spacing)
        active = j + 1 in spec.order[:lit]
        colour = _MINT if active else _OFF
        box = pg.Rect(0, 0, step - 5, spacing - 4)
        box.center = (x, y)
        pg.draw.rect(dst, colour, box, border_radius=3)
        text(dst, j + 1, x, y, 16, "code", (7, 37, 34) if active else WHITE, "center")
    for k, name in enumerate(_STAGES):
        x = 119 + 55 * k
        colour = GOLD if reading and reading.stage == k else LINE
        rule(dst, x - 24, 342, x + 23, 342, colour if colour == GOLD else _OFF, 4)
        text(dst, name, x, 359, 13, "code", colour, "center")
    key = "OFF" if not reading or reading.switch.off else "ON"
    text(dst, f"{lit} / {spec.cylinders}", 165, 446, 24, "code", _MINT, "center")
    text(dst, key, 339, 446, 24, "code", GOLD, "center")
    rpm = f"{car.rpm:,.0f}" if reading else "—"
    text(dst, rpm, 572, 446, 31, "code", WHITE, "center", cache=False)
    status = "SELECT AN ENGINE"
    if reading:
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = t % SPAN / SPAN if looping else t / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
