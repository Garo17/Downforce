"""Seekable tests for rainfall, visor impacts and water under each wheel."""

from math import pi, sin

import pygame as pg

from .car_art import draw_car
from .draw import GOLD, WHITE, rule, text
from .stint import WET, Stint
from .wheel_data import Condition, Wheel

PRESETS = (
    "DRIZZLE",
    "DOWNPOUR",
    "VISOR",
    "SPRAY",
    "PUDDLES",
    "AQUAPLANE",
    "TRAFFIC",
    "DRYING LINE",
)
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_BLUE = (111, 209, 253)
_GRID = pg.Rect(89, 178, 333, 205)
_PPM = 43
_CENTRE = (255, 291)


def _rise(x):
    t = min(1.0, max(0.0, x))
    return t * t * (3 - 2 * t)


def _pool(t):
    """A steep leading edge and a shallower run back onto the damp line."""
    return 0.08 + 0.9 * _rise((t + 0.04) / 0.04) * _rise((0.25 - t) / 0.16)


def demo(car, elapsed):
    """Run on fresh wet tyres. The rear axle follows the front by one wheelbase."""
    elapsed = min(DURATION, max(0, elapsed))
    index = min(int(elapsed / SPAN), len(PRESETS) - 1)
    t = elapsed - index * SPAN
    test = PRESETS[index]
    speed = rain = water = plume = side = 0.0
    patches = ()
    if test == "DRIZZLE":
        rain = 0.09 + 0.12 * _rise(t / SPAN)
    elif test == "DOWNPOUR":
        rain = 0.21 + 0.79 * _rise(t / 0.75) - 0.48 * _rise((t - 2.25) / 0.75)
    elif test == "VISOR":
        # Accelerate into the rain before a film has formed on the asphalt.
        speed = 57 * _rise(t / 2.5)
        rain = 0.52 * _rise((3 - t) / 0.38)
        # The shower clears just as the tyres reach the first damp strip.
        water = 0.08 * _rise((t - 2.77) / 0.23)
    elif test == "SPRAY":
        # Sky clear, road still wet. Build a rooster tail, then slow down.
        speed = 57 - 25 * _rise((t - 1) / 1.8)
        water = 0.08 + 0.55 * _rise(t / 1.7) * _rise((3 - t) / 0.7)
    elif test == "PUDDLES":
        speed = 32
        lag = (car.FRONT + car.REAR) / speed
        patches = tuple(
            _pool(t - start - delay) for delay in (0, lag) for start in (0.64, 1.84)
        )
        water = sum(patches) / 4
    elif test == "AQUAPLANE":
        speed = 32 + 24 * _rise(t / 1.1) - 12 * _rise((t - 1.9) / 1.1)
        water = 0.08 + 0.88 * _rise(t / 1.5) - 0.65 * _rise((t - 1.75) / 1.25)
    elif test == "TRAFFIC":
        speed, water = 44, 0.31
        # Hold speed and local drainage fixed as the plume crosses the cockpit.
        plume = _rise((t - 0.15) / 0.58) * _rise((2.85 - t) / 0.58)
        side = 2 * _rise((t - 0.48) / 2.04) - 1
    else:
        speed = 44
        water = 0.31 * (1 - _rise(t / 2.84))

    car.vx = speed
    car.wheels = tuple(
        Wheel(speed=speed, load=1260 if i < 2 else 1680) for i in range(4)
    )
    # Use the same lift threshold as a race stint, independent of lab frame rate.
    stint = Stint(WET, 0)
    stint.set_water(water, speed)
    return 0.0, Condition(
        rain=rain,
        water=water,
        patches=patches or (water,) * 4,
        wet=True,
        aquaplaning=stint.aquaplaning,
        plume=plume,
        plume_side=side,
    )


def panel(dst):
    """The car faces up, so the gauges are on the driver's left and right."""
    pg.draw.rect(dst, (17, 49, 52), _GRID)
    for x in range(_GRID.left + 6, _GRID.right, 20):
        rule(dst, x, _GRID.top, x, _GRID.bottom, (24, 63, 65))
    for y in range(_GRID.top + 8, _GRID.bottom, 20):
        rule(dst, _GRID.left, y, _GRID.right, y, (24, 63, 65))
    text(dst, "WATER FILM", 91, 154, 17, "code", WHITE, spacing=1)
    for x, label in ((163, "ROAD SPEED"), (338, "RAIN"), (572, "TRACK WATER")):
        text(dst, label, x, 408, 15, "code", WHITE, "center", spacing=1)
    rule(dst, 250, 404, 250, 463, (48, 77, 76))


def _diagram(dst, car, state, t):
    old_clip = dst.get_clip()
    dst.set_clip(_GRID.inflate(-108, 0))
    cx, cy = _CENTRE
    patches = state.patches or (0,) * 4
    # Each tyre throws its own fan, sized by the water measured beneath it.
    for i, depth in enumerate(patches):
        flow = min(1, car.vx / 32) * depth
        side = 1 if i % 2 else -1
        x = cx + _PPM * side * car.HALF_TRACK
        y = cy - _PPM * (car.FRONT if i < 2 else -car.REAR)
        if flow > 0.02:
            for n in range(round(70 * flow)):
                age = (t * 3 + n * 0.618 + i * 0.23) % 1
                spread = (n * 17 % 29) / 29
                dx = side * (5 + age * (10 + 65 * spread) * flow)
                dy = 12 + age * (34 + 17 * (1 - spread))
                colour = _BLUE if n % 4 else WHITE
                rule(dst, x + dx, y + dy, x + dx * 1.1, y + dy + 3, colour)

    draw_car(dst, _CENTRE, _PPM, -pi / 2)
    # Seekable rain and airborne spray, independent of the audio RNG.
    for n in range(round(105 * state.rain)):
        x = _GRID.left + 54 + (n * 83) % 225
        y = _GRID.top + (n * 151 + t * (209 + 23 * (n % 8))) % _GRID.h
        rule(dst, x, y, x - 2, y + 5 + car.vx / 8, _BLUE if n % 5 else WHITE)
    for n in range(round(170 * state.plume)):
        age = (t * 1.95 + n * 0.618) % 1
        x = cx + 56 * state.plume_side + (n * 53 % 101 - 50) * (0.65 + age)
        y = _GRID.top + 152 * age
        rule(dst, x, y, x + sin(n) * 2, y + 5, _BLUE if n % 3 else WHITE)
    dst.set_clip(old_clip)

    for i, label in enumerate(("FL", "FR", "RL", "RR")):
        x = 121 if i % 2 == 0 else 389
        y = 235 if i < 2 else 328
        depth = patches[i]
        colour = GOLD if depth > 0.8 else _BLUE
        text(dst, label, x, y - 21, 15, "code", WHITE, "center", spacing=1)
        text(dst, f"{depth:.0%}", x, y, 18, "code", colour, "center")
        for j in range(8):
            col = colour if j < round(depth * 8) else (49, 90, 92)
            pg.draw.rect(dst, col, (x - 23 + 6 * j, y + 14, 4, 9))


def draw(dst, car, condition, elapsed, looping):
    state = condition or Condition()
    _diagram(dst, car, state, elapsed or 0)
    status, reading = "SELECT A TEST", "STANDBY"
    if elapsed is not None:
        i = min(int(elapsed / SPAN), len(PRESETS) - 1)
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        if not car.vx:
            reading = "STATIONARY"
        elif state.aquaplaning:
            reading = "AQUAPLANING"
        elif PRESETS[i] == "TRAFFIC":
            reading = f"PLUME {state.plume:.0%}"
        elif PRESETS[i] == "PUDDLES" and max(state.patches) > 0.2:
            reading = (
                "SPLASH LEFT"
                if state.patches.index(max(state.patches)) % 2 == 0
                else "SPLASH RIGHT"
            )
        else:
            reading = "WET TYRES"
        progress = elapsed / SPAN - i if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, reading, 421, 154, 17, "code", GOLD, "right")
    text(
        dst,
        f"{car.vx * 3.6:.0f} km/h",
        163,
        447,
        23,
        "code",
        _MINT,
        "center",
        cache=False,
    )
    text(dst, f"{state.rain:.0%}", 338, 447, 23, "code", _MINT, "center")
    text(dst, f"{state.water:.0%}", 572, 447, 30, "code", WHITE, "center", spacing=1)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
