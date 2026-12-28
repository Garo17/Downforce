"""Two-car pit-wall structural telemetry."""

import pygame as pg

from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    H,
    W,
    drawing_board,
    rule,
    text,
)
from .materials import LAYUPS, MATERIALS
from .staff_pages import MINT
from .structure import FAULTS, ZONES
from .torsion_art import draw_rig


def available(w):
    return any(car.flex for car in getattr(w.tyre_run, "cars", ())[:2])


def buttons(w):
    return [("flex-close", (990, 701, 233, 37), "BACK   ESC")]


def action(w, cmd):
    return False


def feedback(flex):
    """Report only symptoms and measurements from the selected car."""
    if not flex:
        return "Works chassis. Fit a built tub in the Materials Lab."
    state = flex.state
    if flex.remaining < 300:
        return "Outside the service limit. Replace this tub after the race."
    if flex.remaining < 600:
        defect = FAULTS[flex.shell.material]
        zone = ZONES[flex.stress.index(max(flex.stress))]
        return f"{zone} / {defect}. Ease off and inspect in the lab."
    if max(flex.stress) >= 1 or state.peak > 0.65:
        return "Heavy load at the mounts. Stay off the high kerbs."
    if abs(state.fore) > 1.3:
        return "Movement under braking." if state.fore < 0 else "Rear bulkhead moving on power."
    if abs(state.side) > 1.5:
        return "The chassis is moving through the corners."
    return "Stable platform. No structural concerns."


def _panel(dst, x, run, seat):
    car = run.cars[seat]
    flex = car.flex
    pg.draw.rect(dst, WHITE, (x, 150, 580, 526))
    pg.draw.rect(dst, DARK, (x, 150, 580, 238))
    text(dst, f"0{7 + seat}", x + 19, 177, 30, "title", GOLD)
    text(dst, run.field[seat].name.upper(), x + 76, 177, 22, "title", WHITE, max_w=224)
    name = "Standard chassis"
    if flex:
        build = run.designs[0].pair[seat]
        name = f"{MATERIALS[flex.shell.material].name} / {LAYUPS[build.recipe % 3]}"
    text(dst, name, x + 559, 177, 16, "code", MINT, "right", 250)
    zone_loads = flex.stress if flex else (0, 0, 0)
    draw_rig(dst, pg.Rect(x + 16, 208, 345, 165), flex.shell.material if flex else 0,
             flex.twist if flex else 0, zone_loads)
    text(dst, "PEAK LOAD", x + 384, 220, 14, "code", GOLD, spacing=1)
    for i, label in enumerate(("Front", "Cockpit", "Rear")):
        y = 250 + i * 44
        ratio = zone_loads[i]
        col = MINT if ratio < 0.8 else GOLD if ratio < 1 else (255, 125, 93)
        text(dst, label, x + 384, y, 16, "strong", WHITE)
        text(dst, f"{ratio:.0%}" if flex else "—", x + 558, y, 16, "code", col, "right")
        pg.draw.rect(dst, (59, 87, 87), (x + 384, y + 14, 174, 6))
        pg.draw.rect(dst, col, (x + 384, y + 14, round(174 * min(1, ratio)), 6))
    if flex:
        state = flex.state
        rows = (
            ("Twist", f"{flex.twist:+.3f}°", "Peak twist", f"{state.peak:.3f}°"),
            ("Torque", f"{state.torque:+.0f} Nm", "Stiffness", f"{flex.stiffness:,} Nm/°"),
            ("Fore / aft", f"{state.fore:+.2f} mm", "Lateral", f"{state.side:+.2f} mm"),
            ("Impact loss", f"{state.shock / 10:.2f}%", "Fatigue", f"{state.fatigue / 10:.3f}%"),
        )
        for i, row in enumerate(rows):
            y = 415 + 37 * i
            for j in range(2):
                left = x + 19 + 276 * j
                text(dst, row[2*j], left, y, 17, "strong", INK)
                text(dst, row[2*j+1], left + (264 if j else 247), y, 16, "code", TEAL, "right", 151)
            rule(dst, x + 19, y + 18, x + 560, y + 18, LINE)
        text(dst, "TUB LIFE", x + 19, 568, 15, "code", DIM)
        pg.draw.rect(dst, LINE, (x + 122, 563, 327, 10))
        pg.draw.rect(dst, TEAL if flex.remaining >= 500 else RED,
                     (x + 122, 563, round(327 * flex.remaining / 1000), 10))
        text(dst, f"{flex.remaining / 10:.1f}%", x + 559, 568, 19, "code", INK, "right")
    else:
        text(dst, "STANDARD CHASSIS", x + 290, 467, 30, "title", TEAL, "center")
        text(dst, "No strain gauges fitted", x + 290, 506, 17, "code", DIM, "center")
    pg.draw.rect(dst, DARK, (x, 598, 580, 78))
    text(dst, "ENGINEER", x + 19, 618, 14, "code", GOLD, spacing=1)
    text(dst, feedback(flex), x + 19, 649, 18, "strong", WHITE, max_w=542)


def report(w):
    run = w.tyre_run
    dst = pg.Surface((W, H))
    drawing_board(dst, "PIT WALL    /    BACKSPACE", "CHASSIS   /   STRUCTURAL LOADS")
    text(dst, "CHASSIS FLEX", 51, 114, 39, "title", INK)
    text(dst, w.name.upper(), 1228, 115, 23, "strong", TEAL, "right", 580)
    for i, x in enumerate((51, 649)):
        _panel(dst, x, run, i)
    text(dst, "Peak loads as a share of proof load. Mileage wear is applied after classification.",
         51, 719, 16, "code", DIM, max_w=910)
    return dst
