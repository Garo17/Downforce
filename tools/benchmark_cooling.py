"""Controlled thermal loads and a six-car race with the production solver."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.cooling import Cooling, CoolingSetup
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car
from tools.benchmark_brakes import Straight


def rig(setup=None, speed=40, rpm=8100):
    car = Car(0, 0, 0)
    car.vx = speed
    car.rpm = rpm
    car.thermal = Cooling(setup)
    return car


def run(car, seconds=90, *, pace=1, mixture=1, throttle=0.45, ambient=20, rain=0, **options):
    """Hold revs and air speed constant to isolate the thermal response."""
    heat = car.thermal
    for _ in range(round(seconds * 10)):
        heat.step(
            car, 0.1, pace=pace, mixture=mixture, throttle=throttle, ambient=ambient,
            rain=rain, **options,
        )
    return heat


def coast(setup):
    car = rig(setup, 60)
    car.gear = 0
    track = Straight()
    for _ in range(round(10 / DT)):
        car.step(DT, 0, 0, 0, track)
    return car.speed


def bench(lines):
    lines += [
        "90 seconds at 144 km/h, 8100 rpm, 45% throttle, normal pace, standard mixture.",
        "20 C still air, dry unless indicated. Temperatures in C. Air is inlet flow.",
        "Configuration       Air   Coolant      Oil    Drag change at 60 m/s   Power",
    ]
    rows = []
    for name, setup, inputs in (
        ("Small radiator", CoolingSetup(radiator=0), {}),
        ("Standard", CoolingSetup(), {}),
        ("Large radiator", CoolingSetup(radiator=2), {}),
        ("Small oil cooler", CoolingSetup(oil=0), {}),
        ("Large oil cooler", CoolingSetup(oil=2), {}),
        ("50% open", CoolingSetup(opening=50), {}),
        ("100% open", CoolingSetup(opening=100), {}),
        ("30% wake loss", None, {"wake": 0.30}),
        ("Heavy rain", None, {"rain": 1}),
        ("Hot air (35 C)", None, {"ambient": 35}),
    ):
        heat = run(rig(setup), **inputs)
        rows.append(heat)
        lines.append(
            f"{name:17}  {heat.airflow:4.0%}   {heat.coolant:6.1f}   {heat.oil:6.1f}"
            f"               {heat.drag * 60**2:+6.1f} N      {heat.power:5.0%}"
        )
    small, stock, large, small_oil, large_oil, taped, open_, wake, rain, hot = rows
    assert small.coolant > stock.coolant > large.coolant
    assert small_oil.oil > stock.oil > large_oil.oil
    assert taped.coolant > stock.coolant > open_.coolant and taped.protected
    assert wake.coolant > stock.coolant > rain.coolant and hot.coolant > stock.coolant
    speeds = [coast(row.setup) * 3.6 for row in (small, stock, large)]
    assert speeds[0] > speeds[1] > speeds[2]
    lines += [
        "",
        "Neutral coast from 216 km/h for 10 s on a flat straight.",
        f"Small {speeds[0]:.2f} km/h    Standard {speeds[1]:.2f} km/h    Large {speeds[2]:.2f} km/h",
    ]


def stress(lines):
    car = rig()
    warned = limited = reset = None
    for i in range(1, 1201):
        heat = run(car, 0.1, pace=2, mixture=2)
        if heat.warning and warned is None:
            warned = i / 10
        if heat.protected:
            if limited is None:
                limited = i / 10
        elif limited is not None:
            reset = i / 10
            break
    assert warned and limited and reset and warned < limited < reset and not heat.failure
    lines += [
        "",
        "Same rig at push pace and rich mixture. Automatic protection enabled.",
        f"Warning {warned:.1f} s    Protection {limited:.1f} s    Released {reset:.1f} s",
    ]

    car = rig()
    car.thermal.blockage = 0.95
    for i in range(1, 1201):
        heat = run(car, 0.1)
        if heat.failure:
            break
    assert heat.failure == "Overheating" and heat.power == 0
    lines.append(
        f"Normal pace, 95% inlet obstruction. {heat.failure} at {i / 10:.1f} s, "
        f"{heat.coolant:.1f} C coolant."
    )


def race(lines):
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    team = CoolingSetup(0, 45, 0), CoolingSetup(2, 90, 2)
    gp = GrandPrix(practice, 3, 1967, order=range(6), cooling_setup=team)
    water = [0.0] * 6
    oil = [0.0] * 6
    limited = [0] * 6
    while not gp.race.done and gp.steps < 36000:
        gp.step()
        if gp.steps % 12 == 0:
            for i, car in enumerate(gp.cars):
                heat = car.thermal
                water[i] = max(water[i], heat.coolant)
                oil[i] = max(oil[i], heat.oil)
                limited[i] += int(heat.protected)
    assert gp.race.done and all(t is not None for t in gp.race.finish), gp.reasons
    assert water[0] > water[1] and oil[0] > oil[1] and limited[0] > limited[1], (water, oil, limited)
    lines += [
        "",
        "Goldstone, three dry laps, seed 1967. Car 07 small coolers, 08 large, rivals stock.",
        "Car   Opening   Peak coolant   Peak oil   Time protected   Finish",
    ]
    for i, car in enumerate(gp.cars):
        lines.append(
            f"{i + 7:02}       {car.thermal.setup.opening:3}%       {water[i]:6.1f} C"
            f"     {oil[i]:5.1f} C         {limited[i] / 10:5.1f} s   {gp.race.finish[i]:6.2f} s"
        )


def benchmark():
    lines = ["DOWNFORCE v0.14.28    /    ENGINE COOLING    /    10 Hz", ""]
    bench(lines)
    stress(lines)
    race(lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/cooling/Cooling.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
