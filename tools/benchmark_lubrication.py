"""Repeatable pump, pickup, bearing and six-car track checks."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.cooling import Cooling
from downforce.grand_prix import GrandPrix
from downforce.lubrication import Lubrication, OilSetup
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car

LIGHT = OilSetup(0, 8, 0, 0)
ENDURANCE = OilSetup(2, 12, 2, 2)


def rig(setup=None, *, year=1967, rpm=8400, temp=100, lateral=0.0, longitudinal=0.0):
    car = Car(0, 0, 0)
    car.rpm = rpm
    car._lat_g = lateral
    car._long_g = longitudinal
    car.thermal = Cooling()
    car.thermal.oil = temp
    car.lube = Lubrication(setup, year)
    return car


def run(car, seconds, *, throttle=0.80, pace=1, **options):
    for _ in range(round(seconds * 10)):
        car.lube.step(car, 0.1, pace=pace, throttle=throttle, **options)
    return car.lube


def bench(lines):
    lines += [
        "Controlled runs at 8400 rpm, 80% throttle. Normal pace, 1967 unless shown.",
        "Each run lasts four seconds. Pressure and demand in bar. Temperature in C.",
        "Configuration       Oil    Pressure  Demand    Surge    Starvation   Power",
    ]
    rows = []
    for name, car in (
        ("Standard", rig()),
        ("Hot oil", rig(temp=130)),
        ("Hot, light grade", rig(OilSetup(grade=0), temp=130)),
        ("Hot, heavy grade", rig(OilSetup(grade=2), temp=130)),
        ("Small pump", rig(OilSetup(pump=0))),
        ("Large pump", rig(OilSetup(pump=2))),
        ("Standard at 1.8g", rig(lateral=1.8)),
        ("Light at 1.8g", rig(LIGHT, lateral=1.8)),
        ("Heavy at 1.8g", rig(ENDURANCE, lateral=1.8)),
        ("1999 light 1.8g", rig(LIGHT, year=1999, lateral=1.8)),
        ("Light braking 2g", rig(LIGHT, longitudinal=-2)),
    ):
        oil = run(car, 4)
        rows.append(oil)
        lines.append(
            f"{name:18} {car.thermal.oil:4.0f}      {oil.pressure:4.2f}    {oil.required:4.2f}"
            f"    {oil.surge:5.1%}       {oil.starvation:6.1%}     {oil.power:6.1%}"
        )
    assert rows[2].pressure < rows[1].pressure < rows[3].pressure
    assert rows[4].pressure < rows[0].pressure < rows[5].pressure
    assert rows[7].protected and rows[-1].protected
    assert rows[7].surge > rows[6].surge > rows[8].surge
    assert rows[9].pressure > rows[7].pressure

    # Resume the same low-volume tank on the straight.
    car = rig(LIGHT, lateral=1.8)
    run(car, 4)
    car._lat_g = 0
    for i in range(1, 81):
        if not run(car, 0.1).protected:
            break
    assert not car.lube.protected and car.lube.bearing_wear > 0
    lines += [
        "",
        f"After 1.8g, the light car recovered in {i / 10:.1f} s of straight running.",
        f"Bearing wear after recovery {car.lube.bearing_wear:.2%}.",
    ]


def faults(lines):
    car = rig()
    car.lube.leak = 0.65
    oil = run(car, 60)
    remaining = oil.litres
    oil.service(("Oil",))
    assert remaining < 8 and oil.litres == 10 and not oil.leak
    lines.append(f"Leak for 60 s left {remaining:.2f} L. Oil service restored {oil.litres:.2f} L.")
    car.lube.litres = 0.5
    for i in range(1, 601):
        if run(car, 0.1).failure:
            break
    assert oil.failure == "Engine seizure" and oil.power == 0
    lines.append(f"With only 0.5 L and the bench held at full speed, seizure took {i / 10:.1f} s.")


def race(lines):
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    gp = GrandPrix(practice, 3, 1967, order=range(6), oil_setup=(LIGHT, ENDURANCE))
    surge, peak, limit = [0.0] * 6, [0.0] * 6, [0] * 6
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        if gp.steps and gp.steps % 12 == 0:
            for i in gp.race.active:
                oil = gp.cars[i].lube
                surge[i] = max(surge[i], oil.surge)
                peak[i] = max(peak[i], oil.pressure)
                limit[i] += int(oil.protected)
    assert gp.race.done and all(t is not None for t in gp.race.finish), gp.reasons
    assert surge[0] > surge[1] and peak[0] < peak[1]
    lines += [
        "",
        "Goldstone, 3 dry laps. 07 light kit with basic scavenging, 08 heavy kit with",
        "high flow scavenging, 09 to 12 standard. Start order fixed to car number.",
        "Car    Fill    End      Peak pressure    Peak surge    Protected      Finish",
    ]
    for i, car in enumerate(gp.cars):
        oil = car.lube
        lines.append(
            f"{i + 7:02}   {oil.setup.capacity:3d} L  {oil.litres:6.3f} L     {peak[i]:5.2f} bar"
            f"        {surge[i]:5.1%}      {limit[i] / 10:5.1f} s      {gp.race.finish[i]:6.2f} s"
        )


def benchmark():
    lines = ["DOWNFORCE v0.14.29    /    ENGINE LUBRICATION    /    10 Hz", ""]
    bench(lines)
    faults(lines)
    race(lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/lubrication/Lubrication.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
