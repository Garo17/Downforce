"""Compare tunnel generations and ride heights in matched neural laps."""

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    sys.path.insert(0, str(ROOT))

from downforce.aerodynamics import Wing
from downforce.ground_effect import BAN, DEBUT, RIDES, Floor
from downforce.neural import DT, Driver, Road
from downforce.stint import Stint
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


@dataclass(frozen=True)
class Lap:
    seconds: float
    peak: float
    bottomed: int
    clean: bool


def flying_lap(road, floor):
    """Warm the same soft tyres, then measure the second timed lap."""
    track = road.track
    car = Car(*track.spawn)
    car.wing = Wing(3, 2, 2)
    car.fit_floor(floor)
    stint = Stint(1, 8)
    stint.apply(car)
    timer, driver = LapTimer(track), Driver(road)
    peak = 0.0
    bottomed = 0
    clean = True
    for _ in range(round(100 / DT)):
        old = car.x, car.y
        driver.pace = stint.pace_factor
        car.step(DT, *driver.controls(car), track)
        stint.step(car, track, driver, 1)
        if timer.laps == 1:
            peak = max(peak, car.floor_reading.load)
            bottomed += car.floor_reading.bottomed
        timer.step(old, (car.x, car.y), DT, car.road_height)
        if car.contact or timer.invalid or track.surface_at(car.x, car.y, car.road_height) != 1:
            clean = False
        if timer.laps == 2:
            return Lap(timer.last, peak, bottomed, clean and driver.recoveries == 0)
    raise RuntimeError(f"Missing flying lap with {floor}")


def benchmark():
    road = Road(Track(ROOT / "circuits" / "Goldstone.png"))
    lines = [
        "DOWNFORCE | Goldstone | dry | solo neural driver | 120 Hz",
        "440 hp NA | stage 3 medium wings | 8 fuel units | soft tyres | warm-up + flying lap",
        "Bench at 40 m/s on smooth asphalt. Peak floor load and bottoming time on flying lap.",
        "",
        "Year  Skirt     Trim      mm  Bench N  Drag N  Seal %   Peak N  Scrape s    Lap s  Clean",
    ]
    failures = []
    laps = {}
    floors = [Floor(DEBUT - 1, False), *(Floor(year, True) for year in range(DEBUT, BAN))]
    floors.extend((Floor(1982, True, 0), Floor(1982, True, 2), Floor(BAN, False)))
    for floor in floors:
        sample = floor.sample(40)
        lap = laps[floor] = flying_lap(road, floor)
        ride = RIDES[floor.ride] if floor.active else "--"
        if not lap.clean or bool(lap.peak) != floor.active:
            failures.append(f"{floor.year} {ride} lap invalid or incorrect tunnel activity")
        lines.append(
            f"{floor.year}  {floor.skirt:8}  {ride:8}  {floor.height_mm:2}  {sample.load:7.1f}"
            f"  {sample.drag:6.1f}  {100 * sample.seal:6.1f}  {lap.peak:7.1f}"
            f"  {lap.bottomed * DT:8.3f}  {lap.seconds:7.3f}  {'yes' if lap.clean else 'no'}"
        )
    bare = laps[floors[0]]
    if laps[floors[-1]] != bare:
        failures.append("Flat-bottom lap differs from the matched conventional car")
    for year in range(DEBUT, BAN):
        if laps[Floor(year, True)].seconds >= bare.seconds:
            failures.append(f"{year} standard tunnels did not improve the flying lap")
    if not laps[Floor(1982, True, 0)].bottomed or laps[Floor(1982, True, 2)].bottomed:
        failures.append("Low and high settings did not show the expected clearance trade-off")
    lines.append("")
    lines.extend(f"FAIL | {message}" for message in failures)
    if not failures:
        lines.append(
            "PASS | Clean laps, tunnel gains, ride sensitivity and the 1983 reset verified."
        )
    return "\n".join(lines) + "\n", not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "ground")
    args = parser.parse_args()
    report, ok = benchmark()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "Ground.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
