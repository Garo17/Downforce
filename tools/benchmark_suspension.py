"""Matched suspension rig and Goldstone flying laps at the simulation rate."""

import argparse
import os
import sys
from dataclasses import dataclass, replace
from math import degrees, pi, sin
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    sys.path.insert(0, str(ROOT))

from downforce.aerodynamics import Wing
from downforce.ground_effect import Floor
from downforce.neural import DT, Driver, Road
from downforce.stint import Stint
from downforce.suspension import SuspensionState, factory
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


@dataclass(frozen=True)
class Result:
    dive: float
    roll: float
    transfer: float
    strike: float
    recovery: float
    gap: float
    seconds: float
    clean: bool


def compare(road, setup, floor):
    """Steady braking, steady cornering, single-wheel bump, then an AI lap."""
    brake, bend, kerb = (SuspensionState(setup) for _ in range(3))
    strike = recovery = 0.0
    for tick in range(240):
        brake.step(DT, 600, -1, 0, 40, (0.0,) * 4)
        loads = bend.step(DT, 600, 0, 1, 40, (0.0,) * 4)
        bump = 0.020 * sin(pi * tick / 12) ** 2 if tick < 12 else 0.0
        fl = kerb.step(DT, 600, 0, 0, 40, (bump, 0, 0, 0))[0]
        if tick < 6:
            strike = max(strike, fl)
        if tick == 18:
            recovery = kerb.travel_mm[0]

    track = road.track
    car = Car(*track.spawn)
    car.wing = Wing(3, 2, 2)
    car.fit_floor(floor)
    car.fit_suspension(setup)
    stint = Stint(1, 8)
    stint.apply(car)
    timer, driver = LapTimer(track), Driver(road)
    clean = True
    gap = 100.0
    for _ in range(round(100 / DT)):
        old = car.x, car.y
        driver.pace = stint.pace_factor
        car.step(DT, *driver.controls(car), track)
        stint.step(car, track, driver, 1)
        if timer.laps == 1:
            gap = min(gap, *car.suspension.heights_mm)
        timer.step(old, (car.x, car.y), DT, car.road_height)
        if car.contact or timer.invalid or track.surface_at(car.x, car.y, car.road_height) != 1:
            clean = False
        if timer.laps == 2:
            return Result(
                setup.front.height - brake.front_mm,
                degrees(bend.roll),
                loads[0] - loads[1],
                strike,
                recovery,
                gap,
                timer.last,
                clean and driver.recoveries == 0,
            )
    raise RuntimeError(f"Incomplete run with {setup}")


def benchmark():
    road = Road(Track(ROOT / "circuits" / "Goldstone.png"))
    floor = Floor(1982, True)
    base = factory(floor)
    samples = [
        ("Base", {}),
        ("Spring 130", {"spring": 130}),
        ("Bump 4500", {"bump": 4500}),
        ("Rebound 6000", {"rebound": 6000}),
        ("Bar 80", {"bar": 80}),
        ("Height 12", {"height": 12}),
        ("Height 54", {"height": 54}),
    ]
    lines = [
        "DOWNFORCE | suspension | 120 Hz | changes to front axle only",
        "Base F/R spring 65/80, bump 2200/2400, rebound 3200/3600, bar 20/15, ride 32/32.",
        "Rig: 1 g braking dive (mm), 1 g roll (deg) and front load difference (N).",
        "20 mm left-front bump: peak entry force (N), travel 50 ms after the bump (mm).",
        "Goldstone dry, soft tyres, 8 fuel units, 440 hp, medium wings, 1982 tunnels.",
        "Neural driver: warm-up + flying lap. Gap is minimum corner clearance (mm).",
        "",
        "Change         Dive   Roll  F diff   Peak  Travel    Gap   Lap s  Clean",
    ]
    results = []
    for label, changes in samples:
        setup = replace(base, front=replace(base.front, **changes))
        res = compare(road, setup, floor)
        results.append(res)
        lines.append(
            f"{label:13} {res.dive:5.2f}  {res.roll:5.3f}  {res.transfer:6.1f}"
            f"  {res.strike:5.0f}  {res.recovery:6.2f}  {res.gap:5.1f}"
            f"  {res.seconds:6.3f}  {'yes' if res.clean else 'no'}"
        )
    normal, spring, bump, rebound, bar, low, high = results
    checks = (
        (all(result.clean for result in results), "all neural laps clean"),
        (spring.dive < normal.dive, "spring resists dive"),
        (bump.strike > normal.strike, "bump damping transmits a sharper strike"),
        (abs(rebound.recovery - normal.recovery) > 0.01, "rebound changes return travel"),
        (bar.roll < normal.roll and bar.transfer > normal.transfer, "bar shifts lateral load"),
        (low.gap == 0 < high.gap, "low setup bottoms, raised setup clears"),
    )
    lines.extend([""] + [f"{'PASS' if ok else 'FAIL'} | {name}" for ok, name in checks])
    return "\n".join(lines) + "\n", all(ok for ok, _ in checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "suspension")
    args = parser.parse_args()
    report, ok = benchmark()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "Suspension.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
