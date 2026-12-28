"""Scripted collisions for the Sound Lab. Never touch a race or its damage state."""

from math import cos, exp, sin, tau

import pygame as pg

from .car_art import draw_car
from .contact_data import Strike
from .draw import GOLD, WHITE, rule, text
from .wheel_data import Condition

PRESETS = (
    "TAP",
    "WHEELS",
    "SCRAPE",
    "REAR HIT",
    "CRUMPLE",
    "BARRIER",
    "DEBRIS",
    "REBOUND",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_ORANGE = (255, 131, 74)
_GRID = pg.Rect(89, 184, 333, 199)

# Seconds from the start of each test, with normal and tangential speeds in m/s.
# The rail scrape continues over multiple updates, with a single initial knock.
_TRIALS = (
    (
        (0.44, Strike("car", 2.5, 0, "front", "centre")),
        (1.52, Strike("car", 3.4, 0, "front", "centre")),
    ),
    (
        (0.44, Strike("car", 5.8, 3.2, "side", "left")),
        (1.52, Strike("car", 6.5, 5.5, "side", "right")),
    ),
    (
        (0.44, Strike("wall", 2.9, 43, "side", "left")),
        *(
            (0.44 + i * 0.04, Strike("wall", 0.35, 43 - i * 25 / 45, "side", "left"))
            for i in range(1, 46)
        ),
    ),
    ((0.44, Strike("car", 9.5, 1.1, "rear", "right")),),
    ((0.44, Strike("car", 15.5, 2.5, "front", "left")),),
    ((0.44, Strike("wall", 31, 0, "front", "centre")),),
    (
        (0.44, Strike("debris", 39, 0, "front", "left")),
        (1.05, Strike("debris", 36, 0, "front", "right")),
        (1.90, Strike("debris", 30, 0, "front", "left")),
    ),
    (
        (0.44, Strike("car", 12, 6, "side", "right")),
        (1.02, Strike("wall", 22, 17, "front", "left")),
        (1.68, Strike("wall", 7, 11, "rear", "left")),
    ),
)
_EVENTS = tuple(
    (i * SPAN + t, hit) for i, trial in enumerate(_TRIALS) for t, hit in trial
)


def seek(car, elapsed):
    """Jump between presets without triggering any intervening sounds."""
    car._crash_time = elapsed
    car.strikes = ()


def demo(car, elapsed):
    """Send each contact once, even if one frame crosses multiple cues."""
    # Repeated frame intervals can land just below an exact cue boundary.
    t = max(0, min(elapsed + 1e-9, DURATION))
    start = min(int(t / SPAN), len(PRESETS) - 1) * SPAN
    previous = getattr(car, "_crash_time", start)
    if previous > t:  # An individual preset has looped.
        previous = start
    hits = [hit for when, hit in _EVENTS if previous < when <= t]
    # Consecutive rubbing measurements describe a single ongoing contact.
    # On slow displays only the latest of those measurements is needed.
    car.strikes = tuple(hit for hit in hits[:-1] if hit.speed >= 1) + tuple(hits[-1:])
    car._crash_time = t
    return 0.0, Condition()


def panel(dst):
    pg.draw.rect(dst, (17, 49, 52), _GRID)
    for x in range(_GRID.left + 6, _GRID.right, 20):
        rule(dst, x, _GRID.top, x, _GRID.bottom, (24, 63, 65))
    for y in range(_GRID.top + 10, _GRID.bottom, 20):
        rule(dst, _GRID.left, y, _GRID.right, y, (24, 63, 65))
    text(dst, "CONTACT ZONE", 91, 157, 17, "code", WHITE, spacing=1)
    for x, label in ((338, "SLIDE"), (572, "CONTACT")):
        text(dst, label, x, 408, 15, "code", WHITE, "center", spacing=1)
    rule(dst, 250, 404, 250, 463, (48, 77, 76))


def _rail(dst, point, normal, travel):
    """A striped barrier translates along the side of the car during a scrape."""
    tangent = normal.rotate(90)
    for i in range(-16, 17):
        p = point + tangent * (18 * i + travel % 36)
        pg.draw.polygon(
            dst,
            (215, 80, 45) if i % 2 else WHITE,
            [
                p,
                p + tangent * 18,
                p + tangent * 24 + normal * 10,
                p + tangent * 6 + normal * 10,
            ],
        )
    pg.draw.line(dst, GOLD, point - 275 * tangent, point + 275 * tangent, 2)


def _diagram(dst, hit, age, travel):
    """Car-relative view. The second car or rail moves into the contact patch."""
    clip = dst.get_clip()
    dst.set_clip(_GRID)
    centre = pg.Vector2(_GRID.center)
    if hit:
        side = {"left": -1, "centre": 0, "right": 1}[hit.side]
        if hit.end == "side":
            normal = pg.Vector2(0, side)
            offset = pg.Vector2(64, 41 * side)
        else:
            direction = 1 if hit.end == "front" else -1
            normal = pg.Vector2(direction, 0)
            offset = pg.Vector2(
                (104 if not side else 76) if direction > 0 else -79, 32 * side
            )
            if hit.kind == "wall" and side:
                normal = pg.Vector2(0.6 * direction, 0.8 * side)
                offset = pg.Vector2(76 if direction > 0 else -64, side * 39)
        point = centre + offset
        gap = max(0, -age) * 150 + min(28, max(age, 0) * 66)
        if hit.kind == "wall":
            _rail(dst, point + normal * gap, normal, travel)
        if hit.kind == "car":
            if hit.end == "side":
                other = centre + normal * (83 + gap)
            elif hit.end == "front" and side:
                other = centre + normal * (138 + gap) + (0, side * 64)
            else:
                other = centre + normal * (184 + gap) + (0, side * 32)
            draw_car(dst, other, 45, 0, rival=True)
        if hit.kind == "debris" and age < 0:
            for dx, dy in ((0, -3), (7, 4), (14, -5)):
                pg.draw.circle(dst, GOLD, point + (gap + dx, dy), 3)
        centre -= normal * (
            max(0, age) * exp(-18 * max(0, age)) * min(420, 16 * hit.speed)
        )
    draw_car(dst, centre, 45, 0)
    if hit:
        if 0 <= age < 0.75:
            pg.draw.circle(dst, _ORANGE, point, 12 + int(64 * age), 2)
            if hit.kind == "debris" or hit.speed >= 8:
                for i in range(16):
                    theta = tau * i / 16
                    distance = (1 - exp(-age * 4)) * (26 + (i * 19) % 73)
                    p = point + pg.Vector2(cos(theta), sin(theta)) * distance
                    pg.draw.line(dst, GOLD if i % 2 else WHITE, p, p + (3, -2), 2)
        col = GOLD if age < 0 else _ORANGE
        pg.draw.circle(dst, col, point, 12, 2)
        pg.draw.circle(dst, WHITE, point, 4)
        for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            u = pg.Vector2(x, y)
            pg.draw.line(dst, col, point + u * 9, point + u * 19, 2)
    dst.set_clip(clip)


def draw(dst, car, condition, elapsed, looping):
    live = elapsed is not None
    hit, age, travel = None, 0, 0
    region, source, status = "STANDBY", "—", "SELECT A TEST"
    if live:
        i = min(int(elapsed / SPAN), len(PRESETS) - 1)
        t = elapsed - i * SPAN + 1e-9
        trial = _TRIALS[i]
        lead = 0.0 if PRESETS[i] == "SCRAPE" else 0.23
        when, hit = max(
            (pair for pair in trial if pair[0] <= t + lead), default=trial[0]
        )
        age = t - when
        if PRESETS[i] == "SCRAPE":
            dt = min(1.8, max(0, t - trial[0][0]))
            travel = -5 * dt * (43 - 0.5 * dt * 25 / 1.8)
        region = f"{hit.end} / {hit.side}".upper()
        source = {"car": "CAR 09", "wall": "BARRIER", "debris": "DEBRIS"}[hit.kind]
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = t / SPAN if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    _diagram(dst, hit, age, travel)
    text(dst, region, 421, 157, 17, "code", GOLD, "right")
    text(
        dst,
        "ROAD SPEED" if source == "DEBRIS" else "CLOSING",
        163,
        408,
        15,
        "code",
        WHITE,
        "center",
        spacing=1,
    )
    for x, value in ((163, hit.speed if hit else 0), (338, hit.slide if hit else 0)):
        text(dst, f"{value:.1f} m/s", x, 447, 23, "code", _MINT, "center", cache=False)
    text(dst, source, 572, 447, 30, "code", WHITE, "center", spacing=1)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
