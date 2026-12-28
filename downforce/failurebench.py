"""Scripted progression from first symptoms to repair or engine seizure."""

from math import cos, tau

import pygame as pg

from .draw import GOLD, LINE, WHITE, rule, text
from .failure_audio import HEALTHY, Symptoms
from .wheel_data import Wheel

PRESETS = (
    "BEARING",
    "VALVES",
    "EXHAUST",
    "STEAM",
    "CLUTCH",
    "BRAKES",
    "SUSPENSION",
    "SEIZURE",
)
SPAN = 5.0
DURATION = SPAN * len(PRESETS)
_MINT = (144, 248, 192)
_HOT = (255, 120, 92)
_OFF = (54, 85, 78)
_NOTES = (
    "Big-end knock under load",
    "Valve tick and weak cylinder",
    "Pulses at a leaking header",
    "Coolant escaping under pressure",
    "Plates slipping on take-up",
    "Disc rubbing under braking",
    "Front left and rear right mounts",
    "Knock, misfire and pressure loss",
)


def _wear(t):
    return min(1.0, max(0.0, (t - 0.16) / 3.64))


def demo(car, elapsed):
    i, t = divmod(elapsed, SPAN)
    i = int(i)
    wear = _wear(t)
    gas = 0.69 - 0.24 * cos(tau * t / 1.9)
    rpm = 2600 + 3600 * gas
    brake = 0
    car.gear = 2
    car._shift_time = 0.0
    if i == 4:
        car._shift_time = 0.07 if t % 0.86 < 0.24 else 0
        car.gear = 1
    elif i == 5:
        brake = 0.73 - 0.21 * cos(tau * t)
        gas, rpm = 0.0, 7200 - 1050 * t
    elif i == 7:
        rpm = 3600 + 4600 * wear
    car.vx = rpm / 147
    car.rpm = rpm
    car.wheels = tuple(
        Wheel(
            speed=car.vx,
            brake=brake,
            bump=0.001 * cos(tau * (6 * t + j / 4)),
            strike=0.049 if j in (0, 3) and (t - j * 0.055) % 0.41 < 0.078 else 0,
        )
        for j in range(4)
    )
    if i == 7:
        if wear >= 1:
            car.rpm = car.vx = 0
            return 0.0, Symptoms(seized=True)
        return gas, Symptoms(
            bearing=wear, valves=wear**2, exhaust=wear**3, steam=wear**4
        )
    if t >= 4.25:
        return gas, HEALTHY
    # Ramp out the isolated layer just before the simulated repair.
    wear *= min(1, (4.25 - t) / 0.075)
    return gas, (
        Symptoms(bearing=wear),
        Symptoms(valves=wear),
        Symptoms(exhaust=wear),
        Symptoms(steam=wear),
        Symptoms(clutch=wear),
        Symptoms(brakes=wear),
        Symptoms(front=wear, rear=wear),
    )[i]


def panel(dst):
    text(dst, "FAULT MONITOR", 91, 157, 17, "code", WHITE, spacing=1)
    pg.draw.rect(dst, (6, 37, 34), (90, 185, 332, 190))
    for x, label in ((165, "SEVERITY"), (339, "STATUS"), (572, "CRANK RPM")):
        text(dst, label, x, 408, 15, "code", LINE, "center", spacing=1)
    rule(dst, 253, 403, 253, 463, _OFF)


def draw(dst, car, reading, elapsed, looping):
    i, t = divmod(elapsed or 0.0, SPAN)
    i = int(i)
    seized = reading and reading.seized
    repaired = i != 7 and t >= 4.25
    wear = 0 if repaired else _wear(t)
    stage = "CRITICAL" if wear >= 0.65 else "INSPECT" if wear >= 0.3 else "WEAR"
    if not wear:
        stage = "READY" if not reading else "REPAIRED" if repaired else "HEALTHY"
    if seized:
        stage = "SEIZED"
    colour = _HOT if wear >= 0.65 else GOLD if wear >= 0.3 else _MINT
    text(dst, f"{i + 1:02} / 08", 421, 157, 17, "code", GOLD, "right")
    text(dst, PRESETS[i], 106, 216, 26, "code", WHITE, spacing=1)
    note = "Crank locked, pressure venting" if seized else _NOTES[i]
    text(dst, note, 106, 248, 16, "code", LINE, max_w=300)
    for j in range(40):
        segment = _MINT if j < 12 else GOLD if j < 26 else _HOT
        pg.draw.rect(
            dst, segment if j < round(40 * wear) else _OFF, (116 + j * 7, 279, 5, 36)
        )
    for x, label in ((116, "0"), (200, "30%"), (298, "65%"), (394, "100%")):
        rule(dst, x, 320, x, 327, LINE)
        text(dst, label, x, 346, 14, "code", LINE, "center")
    text(dst, f"{wear:.0%}", 165, 446, 26, "code", colour, "center")
    text(dst, stage, 339, 446, 21, "code", colour, "center")
    rpm = f"{car.rpm:,.0f}" if reading else "—"
    text(dst, rpm, 572, 446, 31, "code", WHITE, "center", cache=False)
    status = "SELECT A FAULT"
    if reading:
        status = PRESETS[i] + ("   /   LOOP" if looping else "   /   SWEEP")
        progress = t / SPAN if looping else elapsed / DURATION
        rule(dst, 455, 501, 685, 501, (40, 67, 66), 5)
        rule(dst, 455, 501, 455 + 230 * progress, 501, _MINT, 5)
    text(dst, status, 92, 501, 18, "code", WHITE, spacing=1)
