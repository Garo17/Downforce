"""Isolated tyre damage on the same four contact microphones as the race."""

from math import cos, sin, tau

import pygame as pg

from .draw import GOLD, LINE, WHITE, rule, text
from .tyre_audio import CORNERS, air_left
from .wheel_data import Condition, Wheel

PRESETS = (
    "SLOW LEAK",
    "PUNCTURE",
    "FLAP",
    "CORNER",
    "RIM",
    "PIT STOP",
    "FRONT BURST",
    "REAR BURST",
)
SPAN = 5.0
DURATION = SPAN * len(PRESETS)
_CORNERS = (0, 1, 2, 3, 0, 3, 1, 2)
_MINT = (144, 248, 192)
_HOT = (255, 120, 92)
_OFF = (54, 85, 78)


def _unit(x):
    return min(1.0, max(0.0, x))


def demo(car, elapsed):
    i = min(7, int(elapsed / SPAN))
    t = elapsed - i * SPAN
    corner = _CORNERS[i]
    mode = "rolling"
    lateral = 0.0
    load = 1380 if corner < 2 else 1690
    active = 0.36 <= t < 4.72
    u = _unit((t - 0.36) / 4.36)
    if i == 0:
        mode, speed, run = "slow", 12, 0.46 * u
    elif i == 1:
        mode, speed, run = "rapid", 38 - 23 * u, 0.36 * u
    elif i == 2:
        speed, run = 5 + 29 * u, 0.33
    elif i == 3:
        speed, run = 24, 0.43
        lateral = sin(tau * u * 2)
        load *= 1 + 0.80 * lateral
    elif i == 4:
        speed, run = 26 - 15 * u, 0.52 + 0.46 * u
    elif i == 5:
        speed = 31 * (1 - _unit(t / 2.6)) + 16 * _unit((t - 3.8) / 1.2)
        run = 0.78
        active = t < 3.4
    else:
        speed = 48 if i == 6 else 64
        run = min(1, 0.38 + 0.62 * _unit((t - 0.36) / 2.72))
        active = t >= 0.36
    car.vx = speed
    car.puncture = CORNERS[corner] if active else None
    car.wheels = tuple(
        Wheel(
            speed=speed,
            load=load if j == corner else 1500,
            lateral=lateral,
            flat=active and j == corner,
        )
        for j in range(4)
    )
    return 0.0, Condition(
        set_id=2 * i + int(i == 5 and not active),
        flat_run=run if active else None,
        tyre_test=mode,
    )


def panel(dst):
    text(dst, "TYRE PROFILE", 91, 157, 17, "code", WHITE, spacing=1)
    pg.draw.rect(dst, (6, 37, 34), (90, 185, 332, 190))
    for x in range(100, 420, 20):
        rule(dst, x, 186, x, 374, (21, 54, 49))
    for y in range(192, 375, 20):
        rule(dst, 91, y, 421, y, (21, 54, 49))
    for x, label in ((164, "EST. AIR"), (338, "LOAD"), (572, "ROAD SPEED")):
        text(dst, label, x, 408, 15, "code", LINE, "center", spacing=1)
    rule(dst, 253, 403, 253, 463, _OFF)
    rule(dst, 102, 354, 272, 354, LINE, 2)


def _wheel(dst, air, load, angle, colour, blown):
    # A fixed rim sits lower in the casing as the contact patch spreads.
    sag = round(min(33, (1 - air) * (22 + load / 275)))
    x, y = 186, 285 + sag
    for radius, width in ((68, 3), (61, 1)):
        points = []
        for j in range(80):
            a = tau * j / 80
            base = sin(a)
            bulge = sag * max(0, base) ** 3
            points.append((x + (radius + bulge) * cos(a), min(352, y + radius * base)))
        pg.draw.lines(
            dst, colour, not blown, points if not blown else points[8:72], width
        )
    pg.draw.circle(dst, LINE, (x, y), 34, 2)
    for i in range(6):
        a = angle + i * tau / 6
        rule(dst, x, y, x + 31 * cos(a), y + 31 * sin(a), _OFF, 4)
    pg.draw.circle(dst, WHITE, (x, y), 9, 2)
    if blown:
        for dx, dy in ((40, -23), (46, 14), (61, -30), (58, 19)):
            rule(dst, x + dx, y + dy, x + dx + 11, y + dy - 6, colour, 3)


def draw(dst, car, condition, elapsed, looping):
    i, t = divmod(elapsed or 0, SPAN)
    i = int(i)
    corner = _CORNERS[i]
    run = condition.flat_run if condition else None
    load = car.wheels[corner].load if condition else 0
    air = 1 if run is None else air_left(run, condition.tyre_test == "slow")
    blown = run == 1
    colour = _MINT if run is None else GOLD if air > 0.05 else _HOT
    status = "READY" if not condition else "FRESH" if i == 5 and t >= 3.4 else "INTACT"
    if run is not None:
        status = (
            "BURST"
            if blown
            else "LEAK"
            if air > 0.05
            else "ON RIM"
            if run > 0.60
            else "FLAT"
        )
    text(dst, status, 421, 157, 17, "code", colour, "right", spacing=1)
    # Slow the spokes for the display. Integrate the speed ramp so they
    # stop during service and start turning again on the way out.
    distance = car.vx * t
    if i in (1, 2, 4):
        start = {1: 38, 2: 5, 4: 26}[i]
        distance = (
            start * t + (car.vx - start) * (max(0, t - 0.36) + max(0, t - 4.72)) / 2
        )
    elif i == 5:
        braking = min(t, 2.6)
        distance = 31 * braking * (1 - braking / 5.2) + 8 * max(0, t - 3.8) ** 2 / 1.2
    _wheel(dst, air, load, 0.10 * distance, colour, blown)
    for k, label in enumerate(CORNERS):
        x, y = 312 + 66 * (k % 2), 236 + 74 * (k // 2)
        mark = colour if k == corner else _OFF
        pg.draw.rect(dst, mark, (x - 24, y - 21, 48, 42), 2, border_radius=5)
        text(dst, label, x, y, 19, "code", mark if k == corner else LINE, "center")
    text(
        dst, f"{air:.0%}" if condition else "—", 164, 446, 26, "code", colour, "center"
    )
    text(
        dst,
        f"{load / 1000:.2f} kN" if condition else "—",
        338,
        446,
        21,
        "code",
        WHITE,
        "center",
        cache=False,
    )
    speed = f"{car.vx * 3.6:.0f} km/h" if condition else "—"
    text(dst, speed, 572, 446, 29, "code", WHITE, "center", cache=False)
    label = "SELECT A TEST"
    if condition:
        label = PRESETS[i] + ("   /   LOOP" if looping else "   /   SWEEP")
        progress = t / SPAN if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, label, 92, 501, 18, "code", WHITE, spacing=1)
