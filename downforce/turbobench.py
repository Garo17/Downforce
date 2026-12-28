"""Turbocharger test stand. The pressure trace uses the live mixer's readings."""

from bisect import bisect_right
from collections import deque
from dataclasses import replace

import pygame as pg

from .boost import torque_factor
from .draw import (
    DARK,
    DIM,
    GOLD,
    INK,
    LINE,
    PAPER,
    RED,
    WHITE,
    rule,
    text,
    toggle,
)
from .engine_specs import V12, rpm_for
from .turbo_audio import LARGE, LAYERS, RACE, SMALL
from .vehicle import Car

DEFAULT = replace(V12, turbo=RACE)
PRESETS = (
    "SPOOL",
    "BOOST",
    "WASTEGATE",
    "LIFT",
    "RECOVERY",
    "UPSHIFTS",
    "REAPPLY",
    "COAST",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
# Time, gear, reference crank rpm, throttle. A slow opening on the rollers
# builds enough flow for the gate to take over. Close the butterflies fast
# from full boost, first for a long lift, then for a much shorter one.
_PULL = (
    (0.00, 1, 1800, 0.00),
    (0.36, 1, 1800, 0.00),
    (0.60, 1, 2400, 0.44),
    (1.70, 1, 4400, 0.63),
    (3.00, 1, 6100, 0.72),
    (3.24, 1, 6200, 1.00),
    (6.00, 1, 9850, 1.00),
    (9.00, 1, 10000, 1.00),
    (9.04, 1, 9950, 0.00),
    (10.20, 1, 7700, 0.00),
    (12.00, 1, 4950, 0.00),
    (12.08, 1, 5020, 1.00),
    (15.00, 2, 10000, 1.00),
    (15.12, 2, 7070, 1.00),
    (16.88, 3, 10000, 1.00),
    (17.00, 3, 7600, 1.00),
    (18.00, 3, 9620, 1.00),
    (18.04, 3, 9580, 0.00),
    (18.84, 3, 7960, 0.00),
    (18.92, 3, 8000, 1.00),
    (21.00, 3, 10100, 1.00),
    (21.04, 3, 10080, 0.00),
    (22.40, 3, 6200, 0.00),
    (23.84, 3, 1800, 0.00),
    (24.00, 3, 1800, 0.00),
)
_TIMES = tuple(row[0] for row in _PULL)


def demo(car, elapsed, spec=DEFAULT):
    """Drive an arbitrary engine through the same eight load changes."""
    t = max(0, min(DURATION, elapsed))
    i = min(len(_PULL) - 2, bisect_right(_TIMES, t) - 1)
    start, car.gear, rpm, pedal = _PULL[i]
    end, _, rpm2, pedal2 = _PULL[i + 1]
    part = (t - start) / (end - start)
    car.rpm = rpm_for(spec, rpm + (rpm2 - rpm) * part)
    old = _PULL[max(0, i - 1)][1]
    car._shift_time = max(0, 0.105 - (t - start)) if old != car.gear else 0.0
    car.vx = (
        Car.REDLINE_SPEED[old] * rpm * (1 - part) + Car.REDLINE_SPEED[car.gear] * rpm2 * part
    ) / Car.REDLINE_RPM
    return pedal + (pedal2 - pedal) * part


TRACE = pg.Rect(407, 182, 284, 115)
_CENTRE = pg.Vector2(232, 277)
_MINT = (144, 248, 192)
_HOT = (255, 103, 61)
PARTS = {"off": None, "small": SMALL, "race": RACE, "large": LARGE}
_SETTINGS = {
    "boost target": ("boost", 0.4, 3.0, "{:.2f} BAR"),
    "turbo lag": ("lag", 0.1, 1.2, "{:.2f} s"),
}
_CONTROLS = {
    "off": (pg.Rect(785, 181, 80, 41), "0 OFF"),
    "small": (pg.Rect(873, 181, 111, 41), "Z SMALL"),
    "race": (pg.Rect(992, 181, 109, 41), "X RACE"),
    "large": (pg.Rect(1109, 181, 111, 41), "C LARGE"),
    "chase": (pg.Rect(785, 231, 107, 37), "CHASE"),
    "cockpit": (pg.Rect(900, 231, 123, 37), "COCKPIT"),
    "isolate": (pg.Rect(1031, 231, 189, 37), "I   TURBO ONLY"),
    "mix": (pg.Rect(785, 281, 132, 36), "MIX"),
    "tune": (pg.Rect(927, 281, 145, 36), "TUNE   T"),
    "reset": (pg.Rect(1082, 281, 138, 36), "RESET   R"),
    "turbo": (pg.Rect(785, 568, 211, 41), "U   ENGINE"),
    "fit": (pg.Rect(1006, 568, 214, 41), "F   FIT TO TEAM"),
    "sweep": (pg.Rect(785, 622, 435, 55), "RUN TEST    24 s"),
}
KEYS = {
    pg.K_0: "off",
    pg.K_z: "small",
    pg.K_x: "race",
    pg.K_c: "large",
    pg.K_i: "isolate",
}


def control(point):
    return next((key for key, (box, _) in _CONTROLS.items() if box.collidepoint(point)), None)


def faders(throttle, tuning):
    boxes = {"throttle": throttle}
    if tuning:
        boxes.update(
            {name: pg.Rect(793, 365 + 82 * i, 419, 42) for i, name in enumerate(_SETTINGS)}
        )
    else:
        boxes.update({name: pg.Rect(793, 351 + 56 * i, 419, 42) for i, name in enumerate(LAYERS)})
    return boxes


def adjusted(spec, name, ratio):
    key, low, high, _ = _SETTINGS[name]
    value = round(low + (high - low) * ratio, 2)
    return replace(spec, turbo=replace(spec.turbo, **{key: value}))


def scale(spec, name):
    key, low, high, readout = _SETTINGS[name]
    value = getattr(spec.turbo, key)
    return (value - low) / (high - low), readout.format(value)


class History:
    """Time-based graph of requested throttle against measured boost."""

    def __init__(self):
        self.time = 0.0
        self.points = deque()

    def record(self, dt, gas, boost):
        if dt <= 0:
            return
        self.time += dt
        self.points.append((self.time, gas, boost))
        while self.points[0][0] < self.time - 4:
            self.points.popleft()

    def draw(self, dst, target):
        top, bottom = TRACE.top + 6, TRACE.bottom - 6
        for i, colour in ((1, GOLD), (2, _MINT)):
            points = []
            for point in self.points:
                x = TRACE.right - 2 - (self.time - point[0]) * (TRACE.w - 4) / 4
                value = point[i] if i == 1 else point[i] / max(0.4, target)
                y = bottom - min(1.12, max(0.0, value)) * (bottom - top) / 1.12
                points.append((round(x), round(y)))
            if len(points) >= 2:
                pg.draw.lines(dst, colour, False, points, i)
                pg.draw.aalines(dst, colour, False, points)
                pg.draw.circle(dst, colour, points[-1], 3)


def _unit(bar):
    return pg.Vector2(1, 0).rotate(135 + 270 * bar / 3.5)


def panel(dst):
    for radius, colour in (
        (143, INK),
        (140, DIM),
        (137, PAPER),
        (134, LINE),
        (130, DARK),
    ):
        pg.draw.circle(dst, colour, _CENTRE, radius)
    for i in range(71):
        unit = _unit(i / 20)
        major = i % 10 == 0
        rule(
            dst,
            *(_CENTRE + unit * 124),
            *(_CENTRE + unit * (107 if major else 116)),
            WHITE if major else LINE,
            3 if major else 1,
        )
        if major:
            text(dst, f"{i / 20:g}", *(_CENTRE + unit * 89), 21, "code", WHITE, "center")
    text(dst, "BOOST", 232, 221, 25, "title", WHITE, "center", spacing=2)
    text(dst, "BAR", 232, 246, 15, "code", LINE, "center", spacing=2)
    pg.draw.rect(dst, INK, (185, 353, 94, 36))
    pg.draw.rect(dst, DIM, (185, 353, 94, 36), 1)
    for x, col, caption in ((405, GOLD, "THROTTLE"), (535, _MINT, "BOOST")):
        rule(dst, x, 322, x + 16, 322, col, 3)
        text(dst, caption, x + 23, 322, 15, "code", col, spacing=1)
    text(dst, "4 s", 693, 322, 16, "code", LINE, "right")
    for x, caption in ((472, "SHAFT RPM"), (624, "ENGINE RPM")):
        text(dst, caption, x, 360, 15, "code", LINE, "center", spacing=1)
    rule(dst, 548, 355, 548, 404, DIM)
    rule(dst, 85, 431, 695, 431, DIM)
    for x, caption in ((91, "WASTEGATE"), (407, "FLUTTER")):
        text(dst, caption, x, 462, 17, "code", WHITE, spacing=2)


def _gauge(dst, target, boost):
    if target:
        mark = _unit(target)
        wing = mark.rotate(90) * 7
        pg.draw.polygon(
            dst,
            GOLD,
            [
                _CENTRE + mark * 131 - wing,
                _CENTRE + mark * 114,
                _CENTRE + mark * 131 + wing,
            ],
        )
    axis = _unit(min(3.5, max(0, boost)))
    tip = _CENTRE + axis * 121
    wing = axis.rotate(90) * 5
    rear = _CENTRE - axis * 26
    pg.draw.polygon(dst, _HOT, [rear - wing, tip, rear + wing])
    pg.draw.circle(dst, LINE, _CENTRE, 13)
    pg.draw.circle(dst, INK, _CENTRE, 10)
    text(dst, f"{boost:.2f}", 232, 371, 29, "code", GOLD, "center", cache=False)


def _meter(dst, x, value, colour):
    for i in range(24):
        pg.draw.rect(
            dst,
            colour if i < round(value * 24) else (44, 73, 71),
            (x + 12 * i, 487, 9, 20),
            border_radius=1,
        )
    text(dst, f"{value:.0%}", x + 284, 462, 21, "code", colour, "right", cache=False)


def draw(dst, lab, mouse):
    spec = lab.spec
    turbo = spec.turbo
    reading = lab.motor.turbo
    target = turbo.boost if turbo else 0
    _gauge(dst, target, reading.boost)
    lab.history.draw(dst, target)
    text(
        dst,
        f"GEAR {lab.car.gear or 'N'}",
        691,
        148,
        17,
        "code",
        GOLD,
        "right",
        spacing=1,
    )
    for x, value in ((472, reading.rpm), (624, lab.car.rpm)):
        text(dst, f"{value:,.0f}", x, 394, 28, "code", WHITE, "center", 132, cache=False)
    _meter(dst, 91, reading.gate, _MINT)
    _meter(dst, 407, reading.flutter, GOLD)
    text(dst, "TURBO", 785, 134, 58, "title", INK)
    title = turbo.name.upper() if turbo else "OFF"
    text(
        dst,
        f"{spec.litres:.1f} L {spec.code}   /   {title}",
        1220,
        116,
        19,
        "code",
        DIM,
        "right",
    )
    settings = f"{target:.2f} BAR   {turbo.lag:.2f} s" if turbo else "NATURALLY ASPIRATED"
    text(dst, settings, 1220, 149, 21, "code", RED, "right")
    if lab.tuning:
        gain = torque_factor(target) - 1
        text(dst, f"SHAFT LIMIT  {turbo.max_rpm:,} RPM", 793, 534, 16, "code", DIM)
        text(dst, f"MAX TORQUE  +{gain:.0%}", 1216, 534, 17, "code", RED, "right")
    selected = {
        lab.position,
        "tune" if lab.tuning else "mix",
        title.lower(),
    }
    if lab.turbo_only:
        selected.add("isolate")
    if lab.motor.team_engine == spec:
        selected.add("fit")
    hover = False
    for key, (box, label) in _CONTROLS.items():
        disabled = turbo is None and key in ("tune", "isolate")
        hot = not disabled and box.collidepoint(mouse)
        hover |= hot
        if key == "sweep":
            pg.draw.rect(dst, (137, 42, 24) if hot else RED, box)
            if lab.elapsed is not None:
                part = min(len(PRESETS) - 1, int(lab.elapsed / SPAN))
                label = f"{part + 1:02}  /  {PRESETS[part]}"
                text(
                    dst,
                    f"{lab.elapsed:.1f} s",
                    1068,
                    box.centery,
                    19,
                    "code",
                    WHITE,
                    "right",
                    cache=False,
                )
                rule(dst, 1081, box.top + 12, 1081, box.bottom - 12, WHITE)
                rule(
                    dst,
                    box.left,
                    box.bottom - 3,
                    box.left + box.w * lab.elapsed / DURATION,
                    box.bottom - 3,
                    GOLD,
                    5,
                )
            text(dst, label, box.left + 15, box.centery, 21, "code", WHITE, max_w=289)
            text(
                dst,
                "SPACE  STOP" if lab.elapsed is not None else "SPACE",
                box.right - 14,
                box.centery,
                16,
                "code",
                WHITE,
                "right",
                spacing=1,
            )
        else:
            if key == "fit":
                if lab.motor.team_engine is None and spec == V12:
                    label = "TEAM STOCK"
                    selected.add(key)
                elif key in selected or spec == V12:
                    label = "F   RESTORE STOCK"
            toggle(dst, box, label, hot, key in selected, inactive=disabled)
    return hover
