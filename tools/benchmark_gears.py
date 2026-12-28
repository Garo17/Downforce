"""Exercise GP1 gearing on a straight, a loaded corner and a six-car grid."""

import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.gear_setup import GearSetup, factory, preset
from downforce.grand_prix import GrandPrix
from downforce.neural import DT, Driver
from downforce.practice import Practice
from downforce.track import Track
from downforce.turbo_era import EraGrid
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def pull(setup):
    car = Car(0, 0, 0)
    car.fit_gears(setup)
    road = Straight()
    seen = set()
    for i in range(3600):
        if i % 4 == 0:
            Driver.shift_for_speed(car, car.speed)
        seen.add(car.gear)
        car.step(DT, 1, 0, 0, road)
        if i == 599:
            speed = car.speed
    assert seen == set(range(1, len(setup.ratios) + 1))
    assert car.gear_wear == 0
    return speed * 3.6, car.speed * 3.6


def corner(lock, preload):
    car = Car(0, 0, 0)
    car.fit_gears(GearSetup(power=lock, preload=preload))
    car.gear, car.vx, car.vy = 2, 21.0, 0.3
    car._lat_g, car.yaw_rate = 1.1, 0.55
    car.step(DT, 0.55, 0, 0.6, Straight())
    return (car.vx - 21) / DT, car.wheels[3].longitudinal


def race(lines):
    track = Track(ROOT / "circuits/Goldstone.png")
    practice = Practice(track)
    practice.run()
    pair = replace(preset(track, 6), paddles=True), preset(track, 4)
    gp = GrandPrix(practice, 3, 1967, gear_setup=pair, era=EraGrid(1989, False))
    seen = [set() for _ in gp.cars]
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        for i, car in enumerate(gp.cars):
            seen[i].add(car.gear)
    assert gp.race.done and all(t is not None for t in gp.race.finish), gp.reasons
    assert [c.gear_setup for c in gp.cars] == [*pair, None, None, None, None]
    lines += [
        "",
        "Goldstone  /  1989  /  3 dry laps  /  normal reliability  /  seed 1967",
        "Car   Box       Shift     Final   Highest used    Time (s)    Place",
    ]
    for i, car in enumerate(gp.cars):
        setup = car.gear_setup or GearSetup()
        action = "Paddle" if setup.paddles else "Manual"
        lines.append(
            f"{i + 7:02}    {len(setup.ratios)}-speed   {action}    {setup.final / 100:.2f}"
            f"         {max(seen[i])}         {gp.race.finish[i]:8.3f}      P{gp.race.order.index(i) + 1}"
        )
    assert max(seen[0]) > max(seen[1])
    lines.append(f"All six finished. Contacts {gp.contacts}.")


def benchmark():
    lines = [
        "DOWNFORCE v0.14.25    /    GEARBOX AND DIFFERENTIAL    /    120 Hz",
        "",
        "Standing start, full throttle, level asphalt, 600 kg, AI shift points.",
        "Box      Final    Shift cut    5 s km/h    30 s km/h    Redline km/h",
    ]
    runs = []
    for count, final, paddle in (
        (4, 400, False),
        (5, 330, False),
        (5, 450, False),
        (6, 420, False),
        (6, 420, True),
    ):
        setup = replace(factory(count), final=final, paddles=paddle)
        five, thirty = pull(setup)
        runs.append((five, thirty))
        lines.append(
            f"{count}-speed   {final / 100:.2f}      {55 if paddle else 105:3} ms     {five:7.1f}"
            f"      {thirty:7.1f}         {setup.speeds[-1] * 3.6:7.1f}"
        )
    assert runs[1][1] > runs[2][1] and runs[4][0] > runs[3][0]
    lines += [
        "",
        "Loaded bend at 75.6 km/h in second, 1.1 g lateral load, 55% throttle.",
        "Power lock   Preload    Forward m/s^2   Inside tyre demand / grip",
    ]
    rows = []
    for lock, preload in ((0, 0), (30, 40), (100, 200)):
        a, slip = corner(lock, preload)
        rows.append((a, slip))
        lines.append(
            f"  {lock:3}%       {preload:3} Nm        {a:5.2f}                  {slip:5.2f}"
        )
    assert rows[0][0] < rows[1][0] < rows[2][0] and rows[0][1] > rows[2][1]
    race(lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/gears/Gears.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
