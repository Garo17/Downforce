"""Measure launch, missed shifts, thermal fade and an entire Goldstone field."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.clutch import FADE, MODES
from downforce.gear_setup import GearSetup
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def launches(lines):
    road = Straight()
    lines += [
        "Standing start, 600 kg, first gear, full throttle, Normal shifts",
        "Bite    1 s km/h    Lock at (s)    Peak C    Plate wear",
    ]
    runs = []
    for bite in (30, 50, 70):
        car = Car(0, 0, 0)
        car.fit_gears(GearSetup(bite=bite))
        c = car.clutch
        locked, peak = None, c.temperature
        for tick in range(1, 241):
            car.step(DT, 1, 0, 0, road)
            peak = max(peak, c.temperature)
            if tick == 120:
                speed = car.speed * 3.6
            if not locked and c.engagement == 1 and not c.slip:
                locked = tick * DT
        assert locked and peak > c.ambient and c.wear > 0
        runs.append((speed, locked, c.wear))
        lines.append(f"{bite:3}%    {speed:7.2f}       {locked:7.3f}      {peak:6.1f}      {c.wear:6.3%}")
    soft, normal, firm = runs
    assert soft[0] < normal[0] < firm[0]
    assert soft[1] > normal[1] > firm[1]
    assert soft[2] > normal[2] > firm[2]


def upshift(setup, skill, seed):
    car = Car(0, 0, 0)
    car.fit_gears(setup)
    car.clutch.skill, car.clutch.seed = skill, seed
    car.vx = 26
    car.rpm = car.REDLINE_RPM * car.speed / car.REDLINE_SPEED[1]
    car._drive(DT, car.speed, 1)
    car.shift(1)
    return car


def changes(lines):
    lines += [
        "",
        "First to second, 93.6 km/h, full throttle, fresh parts for each attempt",
        "Shift     Box      Skill    Clean cut (ms)    Misses / 1024",
    ]
    runs = []
    for mode, paddle, skill in ((0, False, 0.75), (1, False, 0.75), (2, False, 0.75),
                                (2, False, 0.1), (2, True, 0.1)):
        setup = GearSetup(mode=mode, paddles=paddle)
        misses, cut = 0, None
        for i in range(1024):
            car = upshift(setup, skill, i * 0x9E3779B9 & 0xFFFFFFFF)
            misses += car.clutch.misses
            if car.gear == 2 and cut is None:
                ticks = 0
                while ticks < 30 and not car._drive(DT, car.speed, 1):
                    ticks += 1
                assert 0 < ticks < 30
                cut = ticks * DT * 1000
        box = "Paddle" if paddle else "Manual"
        lines.append(f"{MODES[mode]:8}  {box}   {skill:5.0%}       {cut:7.1f}          {misses:4}")
        runs.append((cut, misses))
    gentle, normal, attack, novice, paddle = runs
    assert gentle[0] > normal[0] > attack[0] > paddle[0]
    assert novice[1] > attack[1] and novice[1] > paddle[1]


def faults(lines):
    # The brake on a stationary test stand holds the gearbox input at zero.
    car = Car(0, 0, 0)
    c = car.clutch
    for tick in range(1, 1621):
        force = car._drive(DT, 0, 1)
        if tick == 120:
            cold = force
    temp, wear = c.temperature, c.wear
    assert temp > FADE and 0 < force < cold and wear > 0
    car.shift(-1)
    for _ in range(1200):
        car._drive(DT, 0, 0)
    assert c.temperature < temp and c.wear == wear
    lines += [
        "",
        "Held at zero road speed in first, full throttle, followed by 10 s in neutral",
        f"Axle force at 1 s {cold:.0f} N, at 13.5 s {force:.0f} N. Plate wear {wear:.2%}.",
        f"Plates reached {temp:.1f} C and cooled to {c.temperature:.1f} C.",
        "",
        "Failure and recovery checks",
    ]
    car = upshift(GearSetup(mode=2), 0.1, 1972)
    assert car.gear == 0 and car.clutch.retry == 2
    for tick in range(1, 121):
        if car._drive(DT, car.speed, 1):
            break
    assert car.gear == 2 and car.clutch.event == "GRINDING" and car.gear_wear > 0
    lines.append(f"False neutral, seed 1972. Second delivered torque after {tick * DT:.3f} s.")
    car = Car(0, 0, 0)
    car.gear = 4
    for _ in range(60):
        car._drive(DT, 0, 1)
    assert car.clutch.stalled
    for _ in range(3):
        car.shift(-1)
    for _ in range(190):
        car._drive(DT, 0, 0)
    assert not car.clutch.stalled and car._drive(DT, 0, 1) > 0
    lines.append("Fourth-gear launch stalled. The starter restored drive in first.")
    car = Car(0, 0, 0)
    car.gear, car.vx, car.gear_wear = 3, 1.04 * car.REDLINE_SPEED[2], 0.74
    car.shift(-1)
    assert car.clutch.lost == 2
    for _ in range(80):
        car._drive(DT, car.speed, 0)
    assert car.gear == 3
    car.vx = 24
    car.shift(-1)
    assert car.gear == 1
    lines.append("74% worn gearbox, downshift at 104% redline. Second lost, third to first verified.")


def race(lines):
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    pair = GearSetup(mode=0, bite=40), GearSetup(mode=2, bite=60)
    gp = GrandPrix(practice, 3, 1967, gear_setup=pair)
    peak = [c.clutch.temperature for c in gp.cars]
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        for i, car in enumerate(gp.cars):
            peak[i] = max(peak[i], car.clutch.temperature)
    assert gp.race.done and len(gp.cars) == 6 and all(t is not None for t in gp.race.finish), gp.reasons
    lines += [
        "",
        "Goldstone, 3 dry laps, normal reliability, seed 1967",
        "Car   Shift    Bite    Peak C    Plate wear   Misses    Time (s)    Place",
    ]
    for i, car in enumerate(gp.cars):
        c = car.clutch
        assert c.active and c.wear > 0 and not c.failure
        lines.append(
            f"{i + 7:02}    {MODES[c.mode]:7}  {c.bite:2}%     {peak[i]:5.1f}       {c.wear:6.3%}"
            f"       {c.misses:2}      {gp.race.finish[i]:8.3f}      P{gp.race.order.index(i) + 1}"
        )
    lines.append(f"All six finished. Contacts {gp.contacts}.")


def benchmark():
    lines = ["DOWNFORCE v0.14.26    /    CLUTCH AND GEAR CHANGES    /    120 Hz", ""]
    launches(lines)
    changes(lines)
    faults(lines)
    race(lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/clutch/Clutch.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
