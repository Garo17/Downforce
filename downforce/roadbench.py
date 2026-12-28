"""Repeatable roller tests for the isolated running gear in the sound lab."""

from math import pi

import pygame as pg

from .car_art import draw_car
from .draw import GOLD, LINE, WHITE, rule, text
from .wheel_data import Condition, Wheel

PRESETS = ("CORNER", "LOCK-UP", "WHEELSPIN", "BUMPS", "GRASS", "RAIN", "PUNCTURE", "DAMAGE")
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_HOT = (255, 115, 75)


def _ramp(x):
    return min(1.0, max(0.0, x))


def _rise(t, centre, half_width):
    return _ramp(1 - abs(t - centre) / half_width)


def demo(car, elapsed):
    """Drive a test car through eight three-second segments and return its condition.

    This feeds test signals into the same four contact patches used by the race
    mixer. The front contact reaches each ridge one wheelbase before the rear.
    """
    t = min(DURATION, max(0, elapsed))
    index = min(int(t / SPAN), len(PRESETS) - 1)
    t -= index * SPAN
    name = PRESETS[index]
    force = _ramp((t - 0.20) / 1.3) * _ramp((2.75 - t) / 0.75)
    brake = 0.0
    lateral = 0.0
    speed = 30.0
    water = 0.0
    damage = name == "DAMAGE"
    if name == "CORNER":
        lateral = 1.47 * force
    elif name == "LOCK-UP":
        brake = force
        speed = 45 - 27 * _ramp((t - 0.4) / 2.3)
    elif name == "WHEELSPIN":
        speed = 9 + 21 * _ramp(t / 2.7)
    elif name == "GRASS":
        lateral = 0.35 * force
    elif name == "RAIN":
        water = 0.96 * force
        speed = 43
    elif damage:
        brake = 0.56 * force
        speed = 34 - 15 * _ramp(t / 2.6)
    wheels = []
    for i in range(4):
        front, left = i < 2, i % 2 == 0
        reach = t if front else t - (car.FRONT + car.REAR) / speed
        bump = 0.0
        if name == "BUMPS":
            bump = 0.025 * _rise(reach, 0.49, 0.10) if left else 0.065 * _rise(reach, 1.26, 0.10)
            bump += 0.099 * _rise(reach, 2.22, 0.14)
        elif damage:
            bump = 0.044 * (_rise(reach, 0.55, 0.10) + _rise(reach, 2.30, 0.14))
        grass = name == "GRASS" and 0.32 < reach < 2.53 and (not left or 1.2 < reach < 1.72)
        flat = name == "PUNCTURE" and i == 3 and t >= 0.5
        longitudinal = -brake * ((1.39 if left else 1.04) if front else 0.78)
        if name == "WHEELSPIN" and not front:
            longitudinal = (1.68 if left else 1.45) * force
        load = 1280 + 550 * brake if front else 1660 - 550 * brake
        load *= 1 + (0.29 if left else -0.29) * lateral
        wheels.append(
            Wheel(
                speed=speed,
                load=load,
                lateral=lateral * (0.9 if front else 1),
                longitudinal=longitudinal,
                brake=brake,
                bump=bump,
                grass=grass,
                flat=flat,
            )
        )
    car.vx = speed
    car.wheels = tuple(wheels)
    car.puncture = "RR" if wheels[3].flat else None
    return Condition(
        water=water,
        wet=name == "RAIN",
        aquaplaning=water > 0.83,
        front=0.92 if damage else 0,
        brakes=0.83 if damage else 0,
        set_id=index,
    )


def panel(dst):
    """Static wheel diagram. The car faces up, with the driver's left on the left."""
    centre = (254, 342)
    for x in range(101, 422, 20):
        rule(dst, x, 204, x, 460, (25, 53, 53))
    for y in range(212, 460, 20):
        rule(dst, 87, y, 420, y, (25, 53, 53))
    draw_car(dst, centre, 62, -pi / 2)
    text(dst, "WHEEL LOAD", 254, 167, 18, "code", LINE, "center", spacing=2)
    text(dst, "ROAD SPEED", 572, 408, 15, "code", LINE, "center", spacing=1)


def _reading(wheel, condition, front):
    """Read the current contact input instead of inferring it from mixed audio."""
    if wheel.flat:
        return "FLAT", _HOT
    if wheel.bump > 0.008:
        return f"{wheel.bump * 1000:.0f} mm", GOLD
    if wheel.grass:
        return "GRASS", GOLD
    if condition.aquaplaning:
        return "FLOAT", _HOT
    if condition.wet:
        return "WET", _MINT
    if condition.brakes and wheel.brake > 0.10:
        return "GRIND", _HOT
    if condition.front and front:
        return "WORN", GOLD
    if wheel.longitudinal < -1.1:
        return "LOCK", _HOT
    if wheel.brake > 0.05:
        return "BRAKE", GOLD
    if wheel.longitudinal > 1.05:
        return "SPIN", _HOT
    if abs(wheel.lateral) > 1:
        return "SLIDE", _HOT
    if abs(wheel.lateral) > 0.5:
        return "SCRUB", GOLD
    return "ROLL", _MINT


def draw(dst, car, condition, elapsed, looping):
    wheels = car.wheels
    if elapsed is None:
        status = "SELECT A TEST"
    else:
        i = int(elapsed / SPAN)
        status = f"{i + 1:02}   /   {PRESETS[i]}"
        if looping:
            status += "   /   LOOP"
    for i, label in enumerate(("FL", "FR", "RL", "RR")):
        x, y = (129, 379)[i % 2], (254, 406)[i // 2]
        if elapsed is None:
            value, load, colour = "—", 0, LINE
        else:
            wheel = wheels[i]
            value, colour = _reading(wheel, condition, i < 2)
            load = wheel.load
        text(dst, label, x, y - 46, 19, "code", LINE, "center", spacing=2)
        text(dst, value, x, y - 19, 19, "code", colour, "center")
        for j in range(10):
            mark = colour if j < round(load / 300) else (40, 67, 66)
            pg.draw.rect(dst, mark, (x - 44 + j * 9, y, 7, 13))
        text(dst, f"{load / 1000:.2f} kN", x, y + 34, 16, "code", WHITE, "center", cache=False)
    text(dst, f"{car.vx * 3.6:.0f} km/h", 572, 447, 31, "code", WHITE, "center", cache=False)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
    if elapsed is not None:
        progress = (elapsed % SPAN) / SPAN if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
