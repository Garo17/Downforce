"""Repeatable component loads, selective repairs and a six-car Goldstone sprint."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.boost import LARGE, TurboState
from downforce.cooling import Cooling
from downforce.grand_prix import GrandPrix
from downforce.internals import PARTS, WARN, EngineInternals
from downforce.lubrication import Lubrication
from downforce.practice import Practice
from downforce.track import Track
from downforce.vehicle import Car


def rig(*, rpm=0.8, coolant=90, oil=100, starvation=0.0, boost=0.0):
    """Hold external inputs fixed to isolate the response of each fitted part."""
    car = Car(0, 0, 0)
    car.rpm = rpm * car.REDLINE_RPM
    car.thermal = Cooling()
    car.thermal.coolant, car.thermal.oil = coolant, oil
    car.lube = Lubrication()
    car.lube.starvation = starvation
    if boost:
        car.turbo = TurboState(LARGE)
        car.turbo.stress = boost
    car.internals = EngineInternals()
    return car


def run(car, seconds, *, throttle=1.0, pace=1, mixture=1, **options):
    engine = car.internals
    for _ in range(round(seconds * 10)):
        engine.step(car, 0.1, pace=pace, mixture=mixture, throttle=throttle, **options)
        if engine.failure:
            break
    return engine


def bench(lines):
    lines += [
        "Fixed inputs, 80% redline, full throttle, 90 C coolant, 100 C oil unless shown.",
        "The oil and cooling loops are held constant only on this test stand.",
        "",
        f"{'Case':<25}" + "".join(f"{p:>12}" for p in PARTS) + "     Power",
    ]
    nominal = run(rig(), 120)
    high = run(rig(rpm=0.98), 120)
    boosted = run(rig(boost=2.4), 120, pace=2, mixture=2)
    hot = run(rig(coolant=118), 30, mixture=0)
    dry = run(rig(starvation=1), 15)
    over = run(rig(rpm=1.095), 10, throttle=0)
    assert nominal.severity < WARN and nominal.power == 1
    assert high.wear["Valves"] > nominal.wear["Valves"]
    assert boosted.wear["Rods"] > nominal.wear["Rods"]
    assert hot.coolant_loss > 0 and hot.heat > 0
    assert dry.wear["Crankshaft"] > dry.wear["Pistons"] > WARN
    assert over.failure == "Dropped valve" and over.power == 0
    for name, engine in (
        ("Normal, 120 s", nominal), ("98% rpm, 120 s", high),
        ("2.4 bar push rich, 120 s", boosted), ("118 C lean, 30 s", hot),
        ("Oil starvation, 15 s", dry), ("109.5% coast, up to 10 s", over),
    ):
        row = "".join(f"{engine.wear[p]:12.2%}" for p in PARTS)
        lines.append(f"{name:<25}{row}{engine.power:10.2%}")
    lines.extend(["", f"Closed-throttle over-rev ended in a failure. {over.failure}."])


def service(lines):
    engine = EngineInternals()
    engine.damage("Rings", 0.75)
    engine.damage("Rods", 0.42)
    power, burn = engine.power, engine.oil_burn
    engine.service(("Rings",))
    assert engine.wear["Rods"] == 0.42 and engine.oil_burn == 0 < burn
    assert power < engine.power < 1
    lines.append(
        f"New rings raised available power from {power:.1%} to {engine.power:.1%} and "
        f"cut excess oil use from {burn * 1000:.1f} to 0 mL/s."
    )
    lines.append(f"Rod wear remained {engine.wear['Rods']:.0%} until engine replacement.")
    engine.service(("Engine",))
    assert engine.severity == 0 and engine.power == 1


def race(lines):
    practice = Practice(Track(ROOT / "circuits/Goldstone.png"))
    practice.run()
    gp = GrandPrix(practice, 3, 1967, order=range(6))
    while not gp.race.done and gp.steps < 36000:
        gp.step()
    assert gp.race.done and all(t is not None for t in gp.race.finish), gp.reasons
    lines += [
        "",
        "Goldstone, three dry laps, seed 1967, standard grid and full cooling and oil loops.",
        "Car    Highest wear     Wear      Power    Bearings     Finish",
    ]
    for i, car in enumerate(gp.cars):
        engine = car.internals
        assert all(0 < w < WARN for w in engine.wear.values()) and engine.power == 1
        lines.append(
            f"{i + 7:02}     {engine.worst:<12}   {engine.severity:6.2%}   {engine.power:7.1%}"
            f"     {car.lube.bearing_wear:6.2%}   {gp.race.finish[i]:7.2f} s"
        )


def benchmark():
    lines = ["DOWNFORCE v0.14.30    /    ENGINE INTERNALS    /    10 Hz", ""]
    bench(lines)
    service(lines)
    race(lines)
    return "\n".join([*lines, "", "PASS", ""])


if __name__ == "__main__":
    result = benchmark()
    report = ROOT / "output/qa/internals/Internals.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(result, encoding="utf8")
    print(result)
