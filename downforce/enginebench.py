"""Eight four-stroke layouts on the same brake dynamometer."""

from bisect import bisect_right
from dataclasses import replace

import pygame as pg

from .draw import DARK, DIM, GOLD, INK, LINE, PAPER, RED, WHITE, rule, text, toggle
from .engine_specs import ENGINES, SPECS, tune
from .garage import button

PRESETS = tuple(s.name for s in SPECS)
SPAN = 4.0
DURATION = SPAN * len(PRESETS)
HOLD = 6_000
LOAD = 0.72
TRACE = pg.Rect(412, 183, 278, 117)
_CENTRE = pg.Vector2(232, 277)
_HOT = (255, 103, 61)
_MINT = (144, 248, 192)
_SELECT = tuple(pg.Rect(54 + i * 85, 560, 78, 38) for i in range(len(SPECS)))
_CONTROLS = {
    "mix": (pg.Rect(785, 281, 81, 36), "MIX"),
    "tune": (pg.Rect(873, 281, 98, 36), "TUNE  T"),
    "turbo": (pg.Rect(978, 281, 122, 36), "TURBO  U"),
    "reset": (pg.Rect(1107, 281, 113, 36), "RESET  R"),
    "hold": (pg.Rect(785, 568, 211, 41), "H   HOLD 6,000"),
    "fit": (pg.Rect(1006, 568, 214, 41), "F   FIT TO TEAM"),
    "sweep": (pg.Rect(785, 622, 211, 55), "SWEEP 12 s"),
    "compare": (pg.Rect(1006, 622, 214, 55), "COMPARE 32 s"),
}
_SCALES = {
    # lower limit, step size, number of steps, readout
    "displacement": (1.5, 0.1, 30, "{:.1f} L"),
    "rev limit": (7000, 100, 100, "{:,.0f} RPM"),
    "header length": (0.7, 0.02, 30, "{:.0%}"),
}


def demo(car, elapsed, engines=SPECS):
    """Seek a chapter without relying on the previous engine or frame rate."""
    t = min(DURATION, max(0, elapsed))
    i = min(len(engines) - 1, int(t / SPAN))
    t -= i * SPAN
    spec = engines[i]
    # The brake holds every engine at the same speed and pedal position
    # before releasing it to pull to its own rev limit.
    run = (
        (0.00, spec.idle, 0),
        (0.16, spec.idle, 0),
        (0.32, spec.idle + 600, LOAD),
        (0.88, HOLD, LOAD),
        (1.52, HOLD, LOAD),
        (1.68, HOLD, 1),
        (2.60, spec.redline, 1),
        (2.72, spec.redline, 1),
        (2.84, spec.redline * 0.72, 1),
        (3.20, spec.redline * 0.90, 1),
        (3.28, spec.redline * 0.90, 0),
        (3.92, spec.idle, 0),
        (SPAN, spec.idle, 0),
    )
    j = min(len(run) - 2, bisect_right(run, (t, float("inf"))) - 1)
    start, rpm, gas = run[j]
    end, rpm2, gas2 = run[j + 1]
    part = (t - start) / (end - start)
    car.gear = 1 if t < 2.72 else 2
    car._shift_time = max(0, 2.825 - t) if car.gear == 2 else 0
    car.rpm = rpm + (rpm2 - rpm) * part
    low = 1 if t < 2.84 else 2
    car.vx = (
        car.REDLINE_SPEED[low] * rpm * (1 - part) + car.REDLINE_SPEED[car.gear] * rpm2 * part
    ) / spec.redline
    return gas + (gas2 - gas) * part, spec


def control(point, *, layouts_only=False):
    for i, box in enumerate(_SELECT):
        if box.collidepoint(point):
            return i
    if not layouts_only:
        return next(
            (cmd for cmd, (box, _) in _CONTROLS.items() if box.collidepoint(point)),
            None,
        )


def settings(spec):
    scale = round(spec.headers[0] / ENGINES[spec.code].headers[0], 2)
    return dict(zip(_SCALES, (spec.litres, spec.redline, scale), strict=True))


def adjusted(spec, name, ratio):
    low, step, count, _ = _SCALES[name]
    values = settings(spec)
    values[name] = round(low + step * round(count * ratio), 2)
    base = replace(ENGINES[spec.code], turbo=spec.turbo)
    return tune(base, values["displacement"], values["rev limit"], values["header length"])


def scale(spec, name):
    low, step, count, readout = _SCALES[name]
    value = settings(spec)[name]
    return (value - low) / (step * count), readout.format(value)


def panel(dst):
    """The scale is shared so equal crank speeds give equal deflections."""
    for size, colour in (
        (143, INK),
        (140, DIM),
        (137, PAPER),
        (134, LINE),
        (130, DARK),
    ):
        pg.draw.circle(dst, colour, _CENTRE, size)
    for n in range(91):
        unit = pg.Vector2(1, 0).rotate(135 + 3 * n)
        major = n % 10 == 0
        rule(
            dst,
            *(_CENTRE + unit * 124),
            *(_CENTRE + unit * (108 if major else 116)),
            WHITE if major else LINE,
            3 if major else 1,
        )
        if major:
            text(dst, n // 5, *(_CENTRE + unit * 92), 20, "code", WHITE, "center")
    text(dst, "RPM  ×  1000", 232, 245, 13, "code", LINE, "center", spacing=1)
    pg.draw.rect(dst, INK, (181, 333, 102, 40))
    pg.draw.rect(dst, DIM, (181, 333, 102, 40), 1)
    for x, caption in ((457, "GEAR"), (610, "FIRING RATE")):
        text(dst, caption, x, 340, 15, "code", LINE, "center", spacing=1)
    rule(dst, 512, 329, 512, 390, DIM)
    rule(dst, 85, 431, 695, 431, DIM)
    text(dst, "FIRING ORDER", 91, 462, 16, "code", WHITE, spacing=1)
    text(dst, "720°  /  SLOW", 91, 490, 14, "code", LINE, spacing=1)


def _ignition(dst, spec, phase):
    """Unroll a full firing cycle, one horizontal track per exhaust group."""
    count = max(spec.banks) + 1
    y = [round(479 + (i - (count - 1) / 2) * (20 if count > 2 else 34)) for i in range(count)]
    for i, row in enumerate(y):
        text(dst, chr(65 + i), 230, row, 15, "code", LINE, "center")
        rule(dst, 250, row, 694, row, DIM)
    active = bisect_right(spec.angles, phase * 720) - 1
    for i, cyl in enumerate(spec.order):
        x = round(260 + spec.angles[i] * 437 / 720)
        row = y[spec.banks[cyl - 1]]
        colour = GOLD if i == active else _MINT
        pg.draw.circle(dst, DARK, (x, row), 15)
        pg.draw.circle(dst, colour, (x, row), 14, 0 if i == active else 1)
        text(dst, cyl, x, row, 16, "code", DARK if i == active else WHITE, "center")


def draw(dst, lab, mouse):
    spec, car = lab.spec, lab.car
    team = getattr(lab.motor, "team_engine", None)
    text(dst, spec.name.upper(), 785, 133, 56, "title", INK, max_w=173)
    text(
        dst,
        f"{spec.litres:.1f} L  /  {spec.crank.upper()}",
        1220,
        119,
        18,
        "code",
        DIM,
        "right",
        245,
    )
    limit = f"{spec.redline:,} RPM LIMIT"
    if spec.turbo:
        limit = f"{spec.redline:,} RPM / {spec.turbo.boost:.2f} BAR"
    text(dst, limit, 1220, 149, 22, "code", INK, "right", 250)
    fitted = "TEAM  /  " + (team.code if team else "V12 STOCK")
    if team and team.turbo:
        fitted += " TURBO"
    text(dst, fitted, 1220, 193, 16, "code", RED, "right", spacing=1)
    if lab.comparing:
        chapter = int(lab.elapsed / SPAN) + 1
        text(
            dst,
            f"{chapter:02} / {len(SPECS):02}",
            690,
            149,
            17,
            "code",
            GOLD,
            "right",
            spacing=1,
        )
    text(dst, spec.code, 232, 219, 26, "title", WHITE, "center", spacing=1)
    # The hot sector begins at this engine's limiter, in 100 rpm steps.
    for n in range(spec.redline // 100, 181):
        unit = pg.Vector2(1, 0).rotate(135 + 1.5 * n)
        rule(dst, *(_CENTRE + unit * 128), *(_CENTRE + unit * 120), _HOT, 5)
    axis = pg.Vector2(1, 0).rotate(135 + 0.015 * car.rpm)
    wing = axis.rotate(90) * 4
    rear = _CENTRE - axis * 31
    pg.draw.polygon(dst, _HOT, [rear - wing, _CENTRE + axis * 120, rear + wing])
    pg.draw.circle(dst, LINE, _CENTRE, 13)
    pg.draw.circle(dst, INK, _CENTRE, 10)
    text(dst, f"{car.rpm:,.0f}", 232, 353, 28, "code", GOLD, "center", 96, cache=False)
    text(dst, car.gear or "N", 457, 379, 32, "code", WHITE, "center")
    text(
        dst,
        f"{spec.firing_hz(car.rpm):.0f} Hz",
        610,
        379,
        30,
        "code",
        WHITE,
        "center",
        cache=False,
    )
    _ignition(dst, spec, lab.phase)

    hover = layouts(dst, lab, mouse)
    for cmd, (box, label) in _CONTROLS.items():
        hot = box.collidepoint(mouse)
        hover |= hot
        if cmd in ("compare", "sweep"):
            running = lab.elapsed is not None and lab.comparing == (cmd == "compare")
            if running:
                label = f"STOP  {lab.elapsed:.1f} s"
            if cmd == "compare":
                pg.draw.rect(dst, (137, 42, 24) if hot else RED, box)
                text(
                    dst,
                    f"C   {label}",
                    *box.center,
                    20,
                    "code",
                    WHITE,
                    "center",
                    box.w - 20,
                    spacing=1,
                )
            else:
                button(dst, box, f"SPACE  {label}", hot)
        elif cmd == "turbo":
            colour = RED if not hot else INK
            pg.draw.rect(dst, colour, box, 0 if spec.turbo or hot else 2)
            text(
                dst,
                label,
                *box.center,
                17,
                "code",
                WHITE if spec.turbo or hot else RED,
                "center",
                spacing=1,
            )
        else:
            selected = {
                "hold": lab.hold,
                "fit": team == spec,
                "tune": lab.tuning,
                "mix": not lab.tuning,
                "reset": False,
            }
            if cmd == "fit":
                if team is None and spec == ENGINES["V12"]:
                    label = "TEAM STOCK"
                    selected[cmd] = True
                elif selected[cmd] or spec == ENGINES["V12"]:
                    label = "F   RESTORE STOCK"
            toggle(dst, box, label, hot, selected[cmd])
    return hover


def layouts(dst, lab, mouse):
    hover = False
    spec = lab.spec
    for i, box in enumerate(_SELECT):
        hot = box.collidepoint(mouse)
        hover |= hot
        toggle(dst, box, f"{i + 1} {SPECS[i].code}", hot, spec.code == SPECS[i].code)
        if lab.comparing and spec.code == SPECS[i].code:
            rule(
                dst,
                box.left,
                box.bottom + 3,
                box.left + lab.phase * box.w,
                box.bottom + 3,
                RED,
                4,
            )
    return hover
