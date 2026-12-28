"""Repeatable wind tunnel and cockpit tests on a separate Sound Lab car."""

from math import exp, hypot, pi, sin, tau

import pygame as pg

from .aerodynamics import Wing
from .car_art import draw_car
from .draw import GOLD, LINE, WHITE, rule, text
from .technology import trim
from .wheel_data import Condition, Wheel

PRESETS = (
    "RUN-UP",
    "CROSSWIND",
    "BARE CAR",
    "HIGH WING",
    "LOW WINGS",
    "WAKE",
    "HELMET",
    "RATTLES",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_BARE = Wing()
_HIGH = Wing(1, 0, 3)
_LOW = Wing(3, 2, 2)
_MINT = (144, 248, 192)
_TUNNEL = pg.Rect(89, 184, 333, 199)
_SPEED = 65.0


def _rise(phase):
    u = max(0.0, min(1.0, phase))
    return u * u * (3 - 2 * u)


def _road(t, left):
    """Sample both elevation and accumulated travel, even between narrow ridges."""
    height = travel = 0.0
    for centre, size in ((0.48 if left else 1.13, 0.038), (1.76, 0.030), (2.32, 0.055)):
        part = (t - centre) / 0.095
        bump = size * max(0, 1 - abs(part))
        height += bump
        travel += bump if part <= 0 else 2 * size - bump
    return height, travel


def demo(car, elapsed):
    """Seek to an instant in the sweep. Wind vectors are in world metres per second."""
    t = max(0, min(DURATION, elapsed))
    i = min(int(t / SPAN), len(PRESETS) - 1)
    u = t - i * SPAN
    test = PRESETS[i]
    speed = _SPEED
    wind_x = wind_y = wake = bend = 0.0
    gas = 0.74
    wing = _BARE
    if test == "RUN-UP":
        speed *= _rise(u / SPAN)
        gas = _rise(u / 0.50)
    elif test == "CROSSWIND":
        wind_y = 18 * sin(tau * u / SPAN)
    elif test == "HIGH WING":
        wing = _HIGH
    elif test in ("LOW WINGS", "WAKE", "HELMET"):
        wing = _LOW
    if test == "WAKE":
        wake = _rise((u - 0.15) / 0.63) * _rise((2.9 - u) / 0.79)
    elif test == "HELMET":
        gust = sin(pi * u / SPAN) ** 2
        wind_x = -gust * (11 + 5 * sin(9 * u))
        wind_y = gust * (14 * sin(6 * u) - 5 * sin(15 * u))
        bend = 0.75 * gust * sin(4 * u)
        braking = _rise(u - 2)
        speed -= 39 * braking
        gas = 0.9 * (1 - braking)
    elif test == "RATTLES":
        speed = 26
        gas = 0.35
    # All three wing configurations see the same tunnel speed. Only the
    # axle loads, drag and aerodynamic surfaces change between those tests.
    car.wing = wing
    car.vx = speed
    car.yaw_rate = 0.23 * bend
    car.gear = next(g for g in range(1, 6) if car.REDLINE_SPEED[g] * 0.96 >= speed)
    car.rpm = max(car.IDLE_RPM, car.REDLINE_RPM * speed / car.REDLINE_SPEED[car.gear])
    wheels = []
    for j in range(4):
        front, left = j < 2, j % 2 == 0
        bump = strike = 0.0
        if test == "RATTLES":
            arrival = u if front else u - (car.FRONT + car.REAR) / speed
            bump, strike = _road(arrival, left)
        load = (
            1260 + wing.front_force(speed) / 2
            if front
            else 1680 + wing.rear_force(speed) / 2
        )
        load *= 1 + (0.4 if left else -0.4) * bend + 5 * bump
        wheels.append(
            Wheel(speed=speed, load=load, lateral=bend, bump=bump, strike=strike)
        )
    car.wheels = tuple(wheels)
    return gas, Condition(wind_x=wind_x, wind_y=wind_y, wake=wake)


def panel(dst):
    """Grid, wind-tunnel aperture and instruments."""
    pg.draw.rect(dst, (17, 49, 52), _TUNNEL)
    for x in range(_TUNNEL.left + 6, _TUNNEL.right, 20):
        rule(dst, x, _TUNNEL.top, x, _TUNNEL.bottom, (24, 63, 65))
    for y in range(_TUNNEL.top + 10, _TUNNEL.bottom, 20):
        rule(dst, _TUNNEL.left, y, _TUNNEL.right, y, (24, 63, 65))
    for x, label in ((163, "ROAD SPEED"), (572, "AIR SPEED")):
        text(dst, label, x, 408, 15, "code", LINE, "center", spacing=1)
    rule(dst, 250, 404, 250, 463, (48, 77, 76))


def _flow(dst, t, car, air, wing):
    """Schematic streamlines round the open wheels, disturbed by yaw and wake."""
    old_clip = dst.get_clip()
    dst.set_clip(_TUNNEL)
    cx, cy = _TUNNEL.center
    drift = air.wind_y / max(1, car.vx - air.wind_x)

    # Integrate the run-up and final slowdown so the moving streaks
    # follow the same speed profile even after seeking to a new test.
    def distance(elapsed, duration):
        u = min(1.0, max(0.0, elapsed / duration))
        return duration * u**3 * (1 - u / 2) + max(0.0, elapsed - duration)

    travel = _SPEED * distance(t, SPAN) - 39 * distance(t - 20, 1)
    for j in (-4, -3, -2, -1, 1, 2, 3, 4):
        path = []
        for x in range(_TUNNEL.left - 4, _TUNNEL.right + 5, 4):
            offset = x - cx
            k = exp(-((offset / 112) ** 4))
            gap = 17 * abs(j) + (55 - 8 * abs(j)) * k
            y = cy + (gap if j > 0 else -gap) - drift * offset * (1 - 0.75 * k)
            y += (3 + air.wake * 9) * sin(x / 19 + 14 * t + j) * (1 - k)
            path.append((x, y))
        pg.draw.aalines(dst, (58, 115, 117), False, path)
        if car.vx:
            start = int((13 * j - travel) % 31)
            for index in range(start, len(path) - 4, 31):
                pg.draw.aalines(
                    dst,
                    GOLD if air.wake > 0.6 else _MINT,
                    False,
                    path[index : index + 5],
                )
    draw_car(dst, (cx - 8, cy), 57, 0, wing=wing)
    dst.set_clip(old_clip)


def draw(dst, car, condition, elapsed, looping):
    live = elapsed is not None
    t = elapsed if live else 0.0
    air = condition if live else Condition()
    wing = car.wing if live else _BARE
    speed = car.vx if live else 0.0
    i = min(int(t / SPAN), len(PRESETS) - 1)
    test = PRESETS[i]
    _flow(dst, t, car, air, wing)
    year = 1968 if wing == _HIGH else 1969 if wing == _LOW else 1967
    text(dst, "WIND TUNNEL", 91, 157, 17, "code", WHITE, spacing=1)
    text(dst, f"{year} KIT  /  {trim(wing)}", 421, 157, 17, "code", GOLD, "right")
    if test in ("CROSSWIND", "HELMET"):
        label, value = "CROSSWIND", f"{air.wind_y:+.1f} m/s"
    elif test == "WAKE":
        label, value = "WAKE", f"{air.wake:.0%}"
    elif test == "RATTLES":
        label, value = "BUMP", f"{max(w.bump for w in car.wheels) * 1000:.0f} mm"
    else:
        label, value = (
            "WING LOAD",
            f"{wing.front_force(speed) + wing.rear_force(speed):,.0f} N",
        )
    text(dst, label, 339, 408, 15, "code", LINE, "center", spacing=1)
    text(dst, value, 339, 447, 23, "code", _MINT, "center", cache=False)
    text(
        dst,
        f"{speed * 3.6:.0f} km/h",
        163,
        447,
        23,
        "code",
        WHITE,
        "center",
        cache=False,
    )
    relative = hypot(speed - air.wind_x, air.wind_y)
    text(
        dst,
        f"{relative * 3.6:.0f} km/h",
        572,
        447,
        31,
        "code",
        WHITE,
        "center",
        cache=False,
    )
    status = "SELECT A TEST"
    if live:
        status = f"{i + 1:02}   /   {test}" + ("   /   LOOP" if looping else "")
        progress = (t % SPAN) / SPAN if looping else t / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
