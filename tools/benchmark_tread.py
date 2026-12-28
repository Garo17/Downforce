"""Matched GP1 tyre pyrometer runs and a pressure sweep at Goldstone."""

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))

from downforce.geometry_desk import PRESETS
from downforce.neural import DT, Driver, Road
from downforce.stint import PRESSURE, WET, Stint
from downforce.suspension import factory
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


def measure(road, pressure=1, preset=1, water=0.0, pace=1):
    track = road.track
    car = Car(*track.spawn)
    car.fit_suspension(replace(factory(), geometry=PRESETS[preset][1]))
    driver, timer = Driver(road), LapTimer(track)
    stint = Stint(WET if water else 1, 10, pressure)
    stint.set_water(water, 0)
    stint.apply(car)
    for tick in range(120 * 180):
        old = car.x, car.y
        if water and tick % 12 == 0:
            stint.set_water(water, car.speed)
            stint.apply(car)
        driver.pace = (0.94, 0.98, 1.0)[pace] * stint.pace_factor
        car.step(DT, *driver.controls(car), track)
        stint.step(car, track, driver, pace)
        timer.step(old, (car.x, car.y), DT, car.road_height)
        if car.contact or timer.invalid or driver.recoveries:
            raise RuntimeError("Unclean Goldstone run")
        if timer.laps == 2:
            return timer.last, stint
    raise RuntimeError("No flying lap completed")


def profile(values):
    """Average across all four wheels for the inner, middle and outer lanes."""
    return tuple(sum(values[i::3]) / 4 for i in range(3))


def benchmark():
    road = Road(Track(ROOT / "circuits" / "Goldstone.png"))
    cases = [
        (PRESSURE[0], {"pressure": 0}),
        (PRESSURE[1], {"pressure": 1}),
        (PRESSURE[2], {"pressure": 2}),
        ("Endurance", {"preset": 0}),
        ("Attack", {"preset": 2}),
        ("Push", {"pace": 2}),
        ("Rain", {"water": 0.9}),
    ]
    lines = [
        "DOWNFORCE | Goldstone | 120 Hz | inner / middle / outer",
        "Neural driver, 10 fuel units, stock rates, Balanced geometry.",
        "One warm-up and one flying lap. Readings taken at the second crossing.",
        "Dry soft tyres, normal pace and standard pressure unless specified.",
        "Rain uses wet tyres on a uniform 90% water film. Wear is percent used.",
        "",
        "Test        Lap s   Mean C   Mean wear   Peak wear   Life left (laps)",
    ]
    results = {}
    for name, settings in cases:
        lap, s = measure(road, **settings)
        results[name] = s
        lines.append(
            f"{name:10} {lap:7.3f} {s.temp:8.2f} {s.wear:11.2%} {s.tread.peak:11.2%} {s.life:9.2f}"
        )
    lines.extend(["", "Test          Tyre     Temperature (C)         Wear (%)"])
    for name, s in results.items():
        for i, tyre in enumerate(("FL", "FR", "RL", "RR")):
            region = slice(3 * i, 3 * i + 3)
            heat = " ".join(f"{n:6.1f}" for n in s.tread.temps[region])
            used = " ".join(f"{n:6.2%}" for n in s.tread.wear[region])
            lines.append(f"{name:12}  {tyre}    {heat}     {used}")
    lines.append("")
    normal = results["Standard"]
    assertions = {"Seven clean AI runs": len(results) == len(cases)}
    for key in ("temps", "wear"):
        widths = {name: profile(getattr(s.tread, key)) for name, s in results.items()}
        a, b, c = widths["Low"]
        assertions[f"Low pressure biases {key} toward shoulders"] = b < min(a, c)
        a, b, c = widths["High"]
        assertions[f"High pressure biases {key} toward the middle"] = b > max(a, c)
        assertions[f"Attack increases inner {key} vs Endurance"] = (
            widths["Attack"][0] > widths["Endurance"][0]
        )
    assertions["Push raises temperature and wear"] = (
        results["Push"].temp > normal.temp and results["Push"].wear > normal.wear
    )
    assertions["Wet tyres cooled by rain"] = results["Rain"].temp < normal.temp
    assertions["Each test resolves a limiting strip"] = all(
        s.wear < s.tread.peak < 1 and s.life > 0 for s in results.values()
    )
    lines.extend(
        f"{'PASS' if ok else 'FAIL'} | {name}" for name, ok in assertions.items()
    )
    return "\n".join(lines) + "\n", all(assertions.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output/qa/tread")
    args = parser.parse_args()
    report, passed = benchmark()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "Tread.txt").write_text(report, encoding="utf8")
    print(report, end="")
    raise SystemExit(0 if passed else 1)
