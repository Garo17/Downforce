"""Two-car brake setup sheet and a comparative thermal test on fixed-speed rollers."""

from dataclasses import replace
from functools import lru_cache

import pygame as pg

from .brake_board import COOL, HOT, MINT, SILVER
from .brake_setup import FIELDS, LIMITS, BrakeSetup, setup_at
from .brakes import Brakes
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    RED,
    TEAL,
    WHITE,
    drawing_board,
    rule,
    text,
    toggle,
)
from .garage import button

STANDARD = BrakeSetup()
PRESETS = (
    ("WET", BrakeSetup(58, 85, 2, 2)),
    ("SPRINT", BrakeSetup(61, 110, 2, 2)),
    ("LONG RUN", BrakeSetup(58, 95, 5, 4)),
)
NAMES = ("Front bias", "Line pressure", "Front ducts", "Rear ducts")
HELP = (
    "Move bias forward if the rears lock. Move it back if the fronts lock first.",
    "More pressure gives the same braking force with less pedal travel. Watch for lock-ups.",
    "Open the front ducts to fight fade. Smaller inlets warm cold discs faster and cut drag.",
    "Open the rear ducts to fight fade. Smaller inlets warm cold discs faster and cut drag.",
)
ROWS = (242, 316, 390, 464)
LEFT, RIGHT = 904, 1168
GRID = (32, 57, 59)
BAND = (32, 76, 70)


@lru_cache(maxsize=64)
def _trace(material, setup):
    """Four identical pedal applications on a dry rig at 144 km/h, 20°C.

    Set the pedal for 120 kW total on standard brakes at full efficiency.
    Keep speed and pedal travel fixed even if one axle fades.
    Sample the thermal model at 10 Hz, independently of any entered cars.
    """
    rig = Brakes(material, setup=setup)
    load = 120_000 * rig.pressure_scale
    front, rear = load * rig.front_share, load * rig.rear_share
    samples = [(rig.temperature[0], rig.temperature[2])]
    for tick in range(400):
        if tick % 100 < 20:
            f = front * rig.efficiency[0]
            r = rear * rig.efficiency[2]
            rig.step(0.1, (f, f, r, r), speed=40, failures=False)
        else:
            rig.step(0.1, speed=40, failures=False)
        samples.append((rig.temperature[0], rig.temperature[2]))
    return tuple(zip(*samples))


@lru_cache(maxsize=2)
def _rotor(ink):
    """Drilled rotor, floating bell and opposed-piston caliper."""
    dst = pg.Surface((360, 360), pg.SRCALPHA)
    centre = pg.Vector2(180, 180)
    pg.draw.circle(dst, DARK, centre, 160)
    for radius, width, col in (
        (159, 3, SILVER),
        (151, 50, ink),
        (144, 2, DARK),
        (108, 2, DARK),
        (94, 4, SILVER),
        (74, 2, DIM),
    ):
        pg.draw.circle(dst, col, centre, radius, width)
    for index in range(24):
        axis = pg.Vector2(1, 0).rotate(15 * index)
        for radius, angle in ((117, 0), (134, 5)):
            pg.draw.circle(dst, DARK, centre + axis.rotate(angle) * radius, 5)
        if index % 3 == 0:
            at = centre + axis * 88
            pg.draw.circle(dst, SILVER, at, 10)
            pg.draw.circle(dst, DARK, at, 5)
    pg.draw.polygon(dst, DARK, [(9, 95), (92, 95), (92, 266), (9, 266)])
    housing = [
        (14, 114),
        (34, 97),
        (89, 97),
        (80, 180),
        (89, 263),
        (34, 263),
        (14, 246),
    ]
    pg.draw.polygon(dst, INK, housing)
    pg.draw.lines(dst, WHITE, True, housing, 4)
    for y in (137, 223):
        pg.draw.circle(dst, ink, (48, y), 20, 4)
        pg.draw.circle(dst, SILVER, (48, y), 9)
    rule(dst, 28, 180, 68, 180, WHITE, 4)
    return pg.transform.smoothscale(dst, (120, 120))


def _bench(dst, rig):
    pg.draw.rect(dst, DARK, (52, 169, 506, 388))
    for x in range(65, 554, 20):
        rule(dst, x, 170, x, 556, GRID)
    for y in range(184, 552, 20):
        rule(dst, 53, y, 557, y, GRID)
    text(dst, "BENCH TEST", 74, 194, 16, "code", WHITE, spacing=2)
    text(dst, "4 × 2 s   /   144 km/h", 536, 194, 16, "code", SILVER, "right")
    for y in (215, 349):
        rule(dst, 74, y, 536, y, DIM)
    rule(dst, 305, 230, 305, 334, DIM)

    # Keep the temperature scale fixed when the player moves a slider.
    spec = rig.spec

    def y_at(temp):
        return 517 - round(130 * temp / (spec.hot + 300))

    top, bottom = y_at(spec.hot), y_at(spec.cold)
    text(dst, "DISC TEMP   /   °C", 75, 372, 15, "code", SILVER, spacing=1)
    pg.draw.rect(dst, BAND, (369, 366, 19, 12))
    text(dst, "WORKING RANGE", 536, 372, 15, "code", SILVER, "right", spacing=1)
    pg.draw.rect(dst, BAND, (113, top, 420, bottom - top))
    for y, value in ((top, spec.hot), (bottom, spec.cold)):
        rule(dst, 113, y, 533, y, DIM)
        text(dst, value, 103, y, 15, "code", SILVER, "right")
    for j in range(5):
        x = 113 + 105 * j
        rule(dst, x, 392, x, 517, DIM)
        text(dst, f"{10 * j} s", x, 538, 14, "code", SILVER, "center")
    rule(dst, 113, 517, 533, 517, DIM)

    front, rear = _trace(rig.material, rig.setup)
    for x, axle, ink, share, temps in (
        (132, "FRONT", MINT, rig.setup.bias, front),
        (373, "REAR", GOLD, 100 - rig.setup.bias, rear),
    ):
        peak = max(temps)
        dst.blit(_rotor(ink), (x - 60, 222))
        text(dst, f"{share}%", x, 282, 22, "code", WHITE, "center")
        text(dst, axle, x + 71, 249, 17, "code", ink, spacing=2)
        text(dst, f"{peak:.0f}°C", x + 71, 282, 28, "code", WHITE)
        label, col = "PEAK", SILVER
        if peak > spec.hot:
            label, col = "FADE", HOT
        elif peak < spec.cold:
            label, col = "COLD", COOL
        text(dst, label, x + 71, 314, 15, "code", col, spacing=2)
        points = [(113 + 420 * k / 400, y_at(t)) for k, t in enumerate(temps)]
        pg.draw.lines(dst, ink, False, points, 2)
        pg.draw.aalines(dst, ink, False, points)
        pg.draw.circle(dst, ink, points[temps.index(peak)], 4)


def _badge(setup):
    if setup == STANDARD:
        return "STANDARD"
    return next((label for label, spec in PRESETS if spec == setup), "CUSTOM")


def _slider(row):
    return pg.Rect(LEFT - 8, ROWS[row] - 24, RIGHT - LEFT + 17, 48)


class BrakeDesk:
    def __init__(self, origin, pair, *, material="Iron", recall=None):
        self.origin = origin
        self.material = material
        self.specs = [setup_at(pair, i) for i in range(2)]
        self.recall = tuple(recall) if recall else (None, None)
        self.car = self.row = 0
        self.drag = False

    @property
    def current(self):
        return self.specs[self.car]

    @property
    def pair(self):
        return None if self.specs == [STANDARD, STANDARD] else tuple(self.specs)

    def buttons(self):
        items = [
            ("brake-back", (52, 684, 171, 49), "ESC   CANCEL"),
            ("stock", (435, 684, 192, 49), "R   RESET CAR"),
            ("copy", (640, 684, 198, 49), f"C   COPY TO 0{8 - self.car}"),
            ("brake-fit", (851, 678, 370, 60), "APPLY SETUP", "ENTER"),
        ]
        if self.recall[self.car] is not None:
            items.append(("best", (236, 684, 187, 49), "B   USE BEST"))
        for i, spec in enumerate(self.specs):
            items.append(
                (
                    f"pick-{i}",
                    (587 + i * 321, 100, 313, 49),
                    f"CAR 0{7 + i}    /    {_badge(spec)}",
                )
            )
        for i, (label, _) in enumerate(PRESETS):
            items.append(
                (f"preset-{i}", (587 + i * 214, 514, 206, 43), f"{i + 1}   {label}")
            )
        for i, y in enumerate(ROWS):
            items.append((f"step-{i}-down", (846, y - 19, 38, 38), "<"))
            items.append((f"step-{i}-up", (1183, y - 19, 38, 38), ">"))
        return items

    def key(self, key):
        if key in (pg.K_UP, pg.K_DOWN):
            self.drag = False
            self.row = (self.row + (1 if key == pg.K_DOWN else -1)) % len(ROWS)
        if key in (pg.K_LEFT, pg.K_RIGHT):
            return f"step-{self.row}-{'up' if key == pg.K_RIGHT else 'down'}"
        return {
            pg.K_7: "pick-0",
            pg.K_8: "pick-1",
            pg.K_TAB: f"pick-{1 - self.car}",
            pg.K_c: "copy",
            pg.K_b: "best" if self.recall[self.car] is not None else None,
            pg.K_r: "stock",
            pg.K_1: "preset-0",
            pg.K_2: "preset-1",
            pg.K_3: "preset-2",
            pg.K_ESCAPE: "brake-back",
            pg.K_RETURN: "brake-fit",
            pg.K_KP_ENTER: "brake-fit",
        }.get(key)

    def _set(self, value):
        name = FIELDS[self.row]
        lo, hi, step = LIMITS[name]
        value = max(lo, min(hi, lo + step * round((value - lo) / step)))
        self.specs[self.car] = replace(self.current, **{name: value})

    def select(self, cmd):
        self.drag = False
        if cmd in ("pick-0", "pick-1"):
            self.car = int(cmd[-1])
        elif cmd == "stock":
            self.specs[self.car] = STANDARD
        elif cmd == "best" and self.recall[self.car] is not None:
            self.specs[self.car] = self.recall[self.car]
        elif cmd == "copy":
            self.specs[1 - self.car] = self.current
        elif cmd.startswith("preset-"):
            self.specs[self.car] = PRESETS[int(cmd[-1])][1]
        elif cmd.startswith("step-"):
            _, row, direction = cmd.split("-")
            self.row = int(row)
            name = FIELDS[self.row]
            step = LIMITS[name][2]
            self._set(
                getattr(self.current, name) + (step if direction == "up" else -step)
            )

    def adjust(self, event, to_logical):
        if event.type in (pg.MOUSEBUTTONUP, pg.WINDOWFOCUSLOST):
            self.drag = False
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            pos = to_logical(event.pos)
            for row in range(len(ROWS)):
                if _slider(row).collidepoint(pos):
                    self.drag = True
                    self.row = row
                    break
            else:
                return False
        elif event.type != pg.MOUSEMOTION or not self.drag:
            return False
        x, _ = to_logical(event.pos)
        lo, hi, _ = LIMITS[FIELDS[self.row]]
        self._set(lo + (hi - lo) * (x - LEFT) / (RIGHT - LEFT))
        return True

    def _adjustments(self, dst, mouse, rig):
        pg.draw.rect(dst, INK, (587, 169, 634, 36))
        text(dst, "ADJUSTMENT", 602, 187, 15, "code", WHITE, spacing=2)
        text(dst, "VALUE", 792, 187, 15, "code", WHITE, "center", spacing=2)
        text(dst, "SETTING", 1034, 187, 15, "code", WHITE, "center", spacing=2)
        details = (
            f"{100 - self.current.bias}% REAR",
            f"{rig.pressure_scale:.0%} FORCE",
            f"{rig.airflow[0]:.0%} AIRFLOW",
            f"{rig.airflow[1]:.0%} AIRFLOW",
        )
        hover = False
        for row, y in enumerate(ROWS):
            active = row == self.row
            hot = _slider(row).collidepoint(mouse)
            hover |= hot
            name = FIELDS[row]
            value = getattr(self.current, name)
            lo, hi, step = LIMITS[name]
            rule(dst, 587, y + 37, 1221, y + 37, LINE)
            if active:
                pg.draw.rect(dst, RED, (587, y - 19, 4, 38))
            text(dst, NAMES[row], 603, y - 10, 18, "strong", INK)
            text(dst, details[row], 604, y + 14, 15, "code", DIM)
            unit = ("%", " bar", " / 5", " / 5")[row]
            col = RED if active or hot else TEAL
            text(dst, f"{value}{unit}", 792, y, 22, "code", col, "center")
            scale = (RIGHT - LEFT) / (hi - lo)
            end = LEFT + round((value - lo) * scale)
            for tick in range(lo, hi + 1, step):
                x = LEFT + round((tick - lo) * scale)
                rule(dst, x, y - 13, x, y - 6, DIM)
            rule(dst, LEFT, y - 5, RIGHT, y - 5, LINE, 3)
            rule(dst, LEFT, y - 5, end, y - 5, col, 4)
            pg.draw.circle(dst, col, (end, y - 5), 6)
            text(dst, lo, LEFT, y + 15, 14, "code", DIM, "center")
            text(dst, hi, RIGHT, y + 15, 14, "code", DIM, "center")
        return hover

    def draw(self, dst, mouse):
        drawing_board(dst, f"CAR 0{7 + self.car}   /   SETUP", "CHASSIS    /    BRAKES")
        text(dst, "BRAKES", 52, 125, 51, "title", INK)
        rig = Brakes(self.material, setup=self.current)
        window = f"{self.material.upper()} DISCS   /   {rig.spec.cold}–{rig.spec.hot}°C"
        text(dst, window, 557, 127, 17, "code", TEAL, "right", spacing=1)
        _bench(dst, rig)
        hover = self._adjustments(dst, mouse, rig)
        text(dst, NAMES[self.row].upper(), 53, 586, 17, "code", RED, spacing=2)
        text(dst, HELP[self.row], 53, 615, 19, "body", INK, max_w=701)
        text(
            dst,
            "7 / 8   Car     ↑ ↓   Row     ← →   Adjust     Drag a scale to set",
            53,
            646,
            15,
            "code",
            DIM,
        )
        columns = (815, 880, 947, 1016, 1144)
        titles = ("CAR", "BIAS", "BAR", "DUCTS", "Δ DRAG AT 144 km/h")
        for x, label in zip(columns, titles):
            text(dst, label, x, 586, 15, "code", DIM, "center")
        rule(dst, 789, 598, 1221, 598, LINE)
        for i, setup in enumerate(self.specs):
            y = 615 + i * 30
            drag = Brakes(self.material, setup=setup).duct_drag * 40**2
            values = (
                f"0{7 + i}",
                f"{setup.bias}/{100 - setup.bias}",
                setup.pressure,
                f"F{setup.front} R{setup.rear}",
                f"{drag:+.1f} N",
            )
            if i == self.car:
                pg.draw.rect(dst, TEAL, (789, y - 13, 432, 26))
            for x, value in zip(columns, values):
                text(
                    dst,
                    value,
                    x,
                    y,
                    16,
                    "code",
                    WHITE if i == self.car else INK,
                    "center",
                )
        rule(dst, 23, 668, 1256, 668, INK)
        if self.recall[self.car] is None:
            toggle(dst, pg.Rect(236, 684, 187, 49), "NO BEST LAP", False, inactive=True)
        for cmd, box, label, *side in self.buttons():
            rect = pg.Rect(box)
            hot = rect.collidepoint(mouse)
            hover |= hot
            if cmd.startswith(("pick-", "preset-")):
                selected = cmd == f"pick-{self.car}" or (
                    cmd.startswith("preset-")
                    and PRESETS[int(cmd[-1])][1] == self.current
                )
                toggle(dst, rect, label, hot, selected)
            else:
                button(dst, rect, label, hot, bool(side), *side)
        return hover
