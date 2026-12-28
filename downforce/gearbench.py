"""A scripted roller stand for listening to the drivetrain in isolation."""

from bisect import bisect_right
from itertools import accumulate, pairwise
from math import degrees, pi, sin

import pygame as pg

from .draw import DARK, DIM, GOLD, LINE, WHITE, rule, text
from .wheel_data import Condition, Wheel

PRESETS = ("LAUNCH", "UPSHIFT", "OVERRUN", "DOWNSHIFT", "HAIRPIN", "SLIP", "REVERSE", "VALVES")
SPAN = 3.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_HOT = (255, 115, 75)
_GRID = (25, 53, 53)
_OFF = (40, 67, 66)

# Time, gear, roller speed (m/s), accelerator. Road speed remains continuous
# while the new ratio takes up. In neutral the pedal moves only the crank.
_RUN = (
    (0.00, 1, 0, 0),
    (0.46, 1, 0, 1),
    (3.00, 1, 26, 1),
    (3.24, 2, 28, 1),
    (4.65, 3, 39.8, 1),
    (6.00, 3, 49, 1),
    (6.27, 3, 51, 1),
    (6.32, 3, 51, 0),
    (7.76, 3, 43, 0),
    (7.84, 3, 43, 0.68),
    (8.06, 3, 44, 0),
    (9.00, 3, 37, 0),
    (9.43, 3, 34, 0),
    (9.55, 2, 33, 0.47),
    (9.72, 2, 32, 0),
    (10.62, 2, 26, 0),
    (10.74, 1, 25, 0.47),
    (10.91, 1, 24, 0),
    (12.00, 1, 17, 0),
    (13.00, 1, 12, 0.32),
    (13.48, 1, 12, 0.81),
    (14.21, 1, 16, 0.71),
    (14.36, 1, 16, 0),
    (15.00, 1, 9, 0),
    (15.48, 1, 9.5, 0.92),
    (16.72, 1, 13, 1),
    (16.93, 1, 13, 0),
    (17.80, 0, 1, 0),
    (18.00, 0, 0, 0),
    (18.23, -1, 0, 0),
    (18.62, -1, -1, 0.85),
    (19.71, -1, -8.4, 0.69),
    (19.85, -1, -8.4, 0),
    (20.72, 0, 0, 0),
    (21.00, 0, 0, 0),
    (21.52, 0, 0, 0.77),
    (22.12, 0, 0, 0.21),
    (22.75, 0, 0, 0.97),
    (23.77, 0, 0, 0),
    (24.00, 0, 0, 0),
)
_TIMES = tuple(row[0] for row in _RUN)
# Integrate signed roller travel once so seeking or looping the test gives
# the same shaft angle without depending on the display refresh rate.
_DISTANCE = tuple(
    accumulate(((b[0] - a[0]) * (a[2] + b[2]) / 2 for a, b in pairwise(_RUN)), initial=0.0)
)


def demo(car, elapsed):
    """Set the test car at any point in the sweep and return pedal and condition."""
    t = min(DURATION, max(0, elapsed))
    i = min(bisect_right(_TIMES, t) - 1, len(_RUN) - 2)
    start, car.gear, speed, gas = _RUN[i]
    end, _, speed2, gas2 = _RUN[i + 1]
    part = (t - start) / (end - start)
    car.vx = speed + (speed2 - speed) * part
    car.wheel_spin = (_DISTANCE[i] + (t - start) * (speed + car.vx) / 2) / 0.33
    gas += (gas2 - gas) * part
    old_gear = _RUN[max(0, i - 1)][1]
    car._shift_time = max(0, 0.105 - (t - start)) if old_gear != car.gear else 0

    def revs(gear):
        if gear == 0:
            return car.IDLE_RPM + gas * (car.REDLINE_RPM - car.IDLE_RPM)
        linked = abs(car.vx) / car.REDLINE_SPEED[gear] * car.REDLINE_RPM
        return max(linked, car.IDLE_RPM + gas * 1200)

    car.rpm = revs(car.gear)
    car.rpm += (revs(old_gear) - car.rpm) * (car._shift_time / 0.105)
    # A slipping plate allows the engine to flare independently of road speed.
    condition = Condition(clutch=0.87 if 15 <= t < 17.8 else 0.0)
    car.rpm += condition.clutch * gas * 4300
    # The outside rear covers a longer arc under power through the hairpin.
    bend = sin(pi * (t - 12) / SPAN) if 12 < t < 15 else 0.0
    wheels = []
    for j in range(4):
        side = 1 if j % 2 else -1
        wheels.append(
            Wheel(
                speed=car.vx + side * bend * car.HALF_TRACK,
                load=(1350 if j < 2 else 1650) * (1 + 0.41 * side * bend),
                lateral=0.91 * bend,
                longitudinal=gas * min(1, car.gear) if j >= 2 else 0.0,
            )
        )
    car.wheels = tuple(wheels)
    return gas, condition


def panel(dst):
    """Draw the shafts and labels behind the moving gears."""
    for x in range(92, 421, 20):
        rule(dst, x, 188, x, 431, _GRID)
    for y in range(189, 432, 20):
        rule(dst, 91, y, 421, y, _GRID)
    for x, y, label in (
        (159, 159, "CRANK"),
        (351, 192, "CLUTCH"),
        (351, 274, "GEAR"),
        (572, 408, "ROAD SPEED"),
    ):
        text(dst, label, x, y, 15, "code", LINE, "center", spacing=1)
    for x, y, x2, y2 in (
        (159, 182, 159, 270),
        (251, 316, 251, 395),
        (128, 395, 376, 395),
    ):
        rule(dst, x, y, x2, y2, DIM, 12)
        rule(dst, x, y, x2, y2, LINE, 4)
    rule(dst, 215, 210, 282, 210, DIM)
    for x, label in ((128, "RL"), (376, "RR")):
        text(dst, label, x, 347, 14, "code", LINE, "center", spacing=1)


def _cog(dst, x, spin, colour):
    """A slow-motion witness mark makes engagement and reversal visible."""
    c = pg.Vector2(x, 291)
    pg.draw.circle(dst, colour, c, 43, 3)
    pg.draw.circle(dst, DARK, c, 40)
    for n in range(16):
        u = pg.Vector2(1, 0).rotate(spin + n * 22.5)
        v = u.rotate(90)
        pg.draw.polygon(
            dst,
            colour,
            [
                c + u * 41 - v * 5,
                c + u * 49 - v * 3,
                c + u * 49 + v * 3,
                c + u * 41 + v * 5,
            ],
        )
        if n % 4 == 0:
            rule(dst, *(c + u * 14), *(c + u * 41), colour, 5)
    pg.draw.circle(dst, colour, c, 16, 3)
    pg.draw.circle(dst, LINE, c, 7)


def draw(dst, car, condition, elapsed, looping):
    live = elapsed is not None
    t = elapsed if live else 0.0
    if not live or not car.gear:
        clutch, colour = "OPEN", LINE
    elif car._shift_time:
        clutch, colour = "SHIFT", GOLD
    elif condition.clutch:
        clutch, colour = "WORN", _HOT
    elif car.rpm - abs(car.vx) / car.REDLINE_SPEED[car.gear] * car.REDLINE_RPM > 200:
        clutch, colour = "SLIP", GOLD
    else:
        clutch, colour = "ENGAGED", _MINT
    text(
        dst,
        f"{car.rpm if live else 0:,.0f} RPM",
        302,
        159,
        23,
        "code",
        WHITE,
        "center",
        cache=False,
    )
    text(dst, clutch, 351, 217, 20, "code", colour, "center", spacing=1)
    gear = "R" if car.gear < 0 else car.gear or "N"
    text(dst, gear if live else "N", 351, 311, 45, "code", GOLD, "center")
    gap = 9 if clutch in ("OPEN", "SHIFT") else 1
    for y in (197, 205, 212 + gap, 220 + gap):
        pg.draw.rect(dst, colour if y > 205 else WHITE, (121, y, 76, 6), border_radius=2)
    spin = degrees(car.wheel_spin) / 40 if live else 0.0
    _cog(dst, 159, spin, colour)
    _cog(dst, 251, 11.25 - spin, LINE if not live or not car.gear else WHITE)
    # Rear axle. The two measured contact speeds bracket the differential.
    wheels = car.wheels
    split = live and abs(wheels[2].speed - wheels[3].speed) > 0.2
    axle = GOLD if split else LINE
    for r, tint in ((30, axle), (27, DARK), (20, DIM), (17, DARK)):
        pg.draw.circle(dst, tint, (251, 395), r)
    text(dst, "Δ", 251, 395, 22, "code", axle, "center")
    for x, j in ((128, 2), (376, 3)):
        pg.draw.rect(dst, DARK, (x - 19, 361, 38, 68), border_radius=6)
        pg.draw.rect(dst, axle, (x - 19, 361, 38, 68), 2, border_radius=6)
        for i in range(5):
            rule(dst, x - 13, 371 + i * 12, x + 13, 371 + i * 12, DIM, 4)
        speed = wheels[j].speed * 3.6 if live else 0.0
        text(dst, f"{speed:.1f} km/h", x, 452, 17, "code", axle, "center", cache=False)
    text(dst, f"{car.vx * 3.6:.0f} km/h", 572, 447, 31, "code", WHITE, "center", cache=False)
    status = "SELECT A TEST"
    if live:
        i = min(int(t / SPAN), len(PRESETS) - 1)
        status = f"{i + 1:02}   /   {PRESETS[i]}" + ("   /   LOOP" if looping else "")
        progress = (t % SPAN) / SPAN if looping else t / DURATION
        rule(dst, 455, 501, 685, 501, _OFF, 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
