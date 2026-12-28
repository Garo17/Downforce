"""Seekable pit equipment tests on an isolated service clock."""

from functools import lru_cache
from math import sin

import pygame as pg

from . import graphics, pit_art
from .car_art import draw_car
from .draw import GOLD, WHITE, rule, text
from .identity import current
from .pit_data import PitState
from .strategy import service_time, tyre_seconds

PRESETS = (
    "ENTRY",
    "QUEUE",
    "WHEELS OFF",
    "WHEELS ON",
    "FUEL",
    "REPAIR",
    "RELEASE",
    "GARAGE",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_GRID = pg.Rect(89, 178, 333, 205)
_CENTRE = pit_art.CX, pit_art.CY
_BAY = pg.Rect(0, 0, 1332, 820)
_BAY.center = 2 * _CENTRE[0], 2 * _CENTRE[1]
_CHANGE = tyre_seconds(1, True)
_ADDED = 12
_SERVICE = service_time(1, _ADDED)


def demo(car, elapsed):
    """Start anywhere in a test, without creating a GP or mutating the car."""
    elapsed = max(0, min(DURATION, elapsed))
    index = min(int(elapsed / SPAN), len(PRESETS) - 1)
    part = elapsed / SPAN - index
    name = PRESETS[index]
    if name in ("ENTRY", "QUEUE"):
        state = PitState("in" if index == 0 else "queue", part, wait=SPAN, key=1)
    elif name in ("WHEELS OFF", "WHEELS ON", "FUEL"):
        # Stretch the two wheel chapters over a single job. The nozzle
        # remains parked until every wheel has been tightened.
        tyre = min(1, (index - 2 + part) / 2)
        fuel = part if name == "FUEL" else 0.0
        age = tyre * _CHANGE + fuel * (_SERVICE - _CHANGE)
        state = PitState(
            "service",
            age / _SERVICE,
            tyre=tyre,
            fuel=fuel,
            service_age=age,
            added=_ADDED,
            key=1,
        )
    elif name == "REPAIR":
        state = PitState(
            "service",
            part,
            repair="Front",
            repair_age=part * SPAN,
            service_age=part * SPAN,
            key=2,
        )
    elif name == "RELEASE":
        state = PitState("out", part, key=2)
    else:
        state = PitState("garage", part, key=3)
    return 0.0, state


@lru_cache(maxsize=1)
def _floor():
    # The crew artwork is drawn at twice the scale of the pit camera.
    s = pg.Surface((_BAY.right, _BAY.bottom))
    s.fill((17, 49, 52))
    cx, cy = _CENTRE
    for x in range(_BAY.left + 26, _BAY.right, 80):
        rule(s, x, _BAY.top, x, _BAY.bottom, (30, 74, 73), 3)
    for y in range(_BAY.top + 10, _BAY.bottom, 80):
        rule(s, _BAY.left, y, _BAY.right, y, (30, 74, 73), 3)
    for sign in (-1, 1):
        y = 2 * (cy + sign * 105)
        for direction in (-1, 1):
            x = 2 * (cx + direction * 218)
            rule(s, x, y, x, y - sign * 55, GOLD, 8)
            rule(s, x, y, x - direction * 106, y, GOLD, 8)
        for x in range(_BAY.left, _BAY.right, 108):
            ink = (63, 118, 112) if sign < 0 else (76, 126, 123)
            y = 2 * (cy + sign * 193)
            rule(s, x, y, x + 68, y, ink, 9)
    return s


def _jack(s, tyre):
    """Show the trolley coming in under the rear axle and rolling clear."""
    cx, cy = _CENTRE
    reach = pit_art._ease(tyre, 0, 0.06) - pit_art._ease(tyre, 0.93, 1)
    x = round(2 * (cx - 207 - 185 * (1 - reach)))
    y = 2 * cy
    pg.draw.rect(s, (211, 67, 32), (x - 53, y - 24, 119, 48), border_radius=8)
    pg.draw.circle(s, (163, 176, 160), (x + 35, y), 18)
    arm = round(90 - 27 * sin(tyre * 45)) if tyre < 0.15 or tyre > 0.9 else 90
    rule(s, x - 39, y, x - 39 - arm, y, WHITE, 8)
    rule(s, x - 39 - arm, y - 24, x - 39 - arm, y + 24, GOLD, 10)


def _diagram(dst, state, elapsed):
    """Use the pit camera's mechanic, wheel, spanner and hose choreography."""
    floor = _floor()
    s = floor.copy()
    paint = pit_art._FACTORY[current().paint]
    crew = graphics.crew_choice()
    cx, cy = _CENTRE
    x = cx
    if state.phase == "in":
        x -= 321 * (1 - state.progress) ** 2
    if state.phase == "out":
        x += 373 * state.progress**2
    if state.phase == "service" and state.tyre is not None and state.tyre < 1:
        _jack(s, state.tyre)
    draw_car(s, (2 * x, 2 * cy), 2 * pit_art.SCALE, 0)
    if state.phase in ("in", "queue", "out"):
        pit_art._marshal(s, float(state.phase == "out"), paint, state.phase == "queue", crew)
    elif state.repair:
        pit_art._workshop(s, floor, state.repair, state.progress, paint, crew)
    elif state.tyre is not None and state.tyre < 1:
        for front in (False, True):
            for sign in (-1, 1):
                pit_art._wheel_job(s, floor, front, sign, state.tyre, paint, 1, crew)
    elif state.fuel is not None:
        pit_art._filler(s, state.fuel, paint, crew)
        pit_art._drum(s, 270, 168, (209, 65, 34))
        pit_art._drum(s, 206, 168, (209, 65, 34))
    elif state.phase == "garage":
        for side in (-1, 1):
            pos = pg.Vector2(cx + side * 80, cy + side * 129)
            hand = pos + pg.Vector2(25 * sin(9 * elapsed), side * 29)
            pit_art._tools(s, 2 * pos.x - 50, 2 * pos.y + side * 76 - 24)
            pit_art._mechanic(s, pos, hand, [hand - (17, 0), hand + (17, 0)], paint, crew=crew)
    pg.transform.smoothscale(s.subsurface(_BAY), _GRID.size, dst.subsurface(_GRID))


def panel(dst):
    text(dst, "PIT BOX", 91, 154, 17, "code", WHITE, spacing=1)
    for x, label in ((163, "TEST TIME"), (338, "STAGE"), (572, "ACTION")):
        text(dst, label, x, 408, 15, "code", WHITE, "center", spacing=1)
    rule(dst, 250, 404, 250, 463, (48, 77, 76))


def _job(state):
    if state.repair:
        return "SUSPENSION", "REPAIR"
    if state.phase == "in":
        return "PIT LANE", "BRAKE"
    if state.phase == "queue":
        return "WAIT FOR BOX", "HOLD"
    if state.phase == "out":
        return "PIT LANE", "GO"
    if state.phase == "garage":
        return "WORKSHOP", "TOOLS"
    if state.tyre == 1:
        return (
            "FUEL HOSE",
            "CONNECT"
            if state.fuel < 0.12
            else "CLEAR"
            if state.fuel > 0.88
            else "PUMP",
        )
    for end, job in (
        (0.15, "LIFT"),
        (0.27, "LOOSEN"),
        (0.47, "REMOVE"),
        (0.53, "EXCHANGE"),
        (0.73, "FIT"),
        (0.9, "TIGHTEN"),
    ):
        if state.tyre < end:
            return "WHEEL CHANGE", job
    return "WHEEL CHANGE", "LOWER"


def draw(dst, car, condition, elapsed, looping):
    t = elapsed or 0
    _diagram(dst, condition or PitState(), t)
    i = min(int(t / SPAN), len(PRESETS) - 1)
    stage, task, job, status = "–", "STANDBY", "READY", "SELECT A TEST"
    if condition is not None:
        task, job = _job(condition)
        stage = f"{(t / SPAN - i):.0%}"
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = t / SPAN - i if looping else t / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, task, 421, 154, 17, "code", GOLD, "right", spacing=1)
    text(
        dst,
        f"{t - i * SPAN if looping else t:.1f} s",
        163,
        447,
        23,
        "code",
        _MINT,
        "center",
        cache=False,
    )
    text(dst, stage, 338, 447, 23, "code", _MINT, "center")
    text(dst, job, 572, 447, 28, "code", WHITE, "center", 227, 1)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
