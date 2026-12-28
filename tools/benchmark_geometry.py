"""Matched steering and straight-line tests followed by AI flying laps."""

import argparse
import os
import sys
from dataclasses import dataclass, replace
from math import degrees, radians
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))

from downforce.aerodynamics import Wing
from downforce.geometry import Geometry
from downforce.ground_effect import Floor
from downforce.neural import DT, Driver, Road
from downforce.stint import Stint
from downforce.suspension import factory
from downforce.track import LapTimer, Track
from downforce.vehicle import Car


class SkidPad:
    @staticmethod
    def surface_at(x, y):
        return 1


@dataclass(frozen=True)
class Result:
    resistance: float
    scrub: float
    lean: float
    heading: float
    seconds: float
    wear: float
    clean: bool


def compare(road, geometry):
    setup = replace(factory(), geometry=geometry)
    pad = SkidPad()
    car = Car(0, 0, 0)
    car.fit_suspension(setup)
    car.vx, car.gear = 50, 0
    car.step(DT, 0, 0, 0, pad)
    # Neutral coast at 50 m/s, subtract the existing body and rolling resistance.
    resistance = round((50 - car.vx) * car.MASS / DT - (0.52 * 50**2 + 105), 8) + 0.0
    scrub = sum(abs(w.lateral) for w in car.wheels) / 4
    lean = degrees(geometry.sample(radians(15))[0].camber)
    car = Car(0, 0, 0)
    car.fit_suspension(setup)
    car.vx, car.gear = 30, 0
    for _ in range(120):
        car.step(DT, 0, 0, 0.85, pad)
    heading = degrees(car.heading)

    track = road.track
    car = Car(*track.spawn)
    floor = Floor(1982, True)
    car.wing = Wing(3, 2, 2)
    car.fit_floor(floor)
    car.fit_suspension(replace(factory(floor), geometry=geometry))
    stint = Stint(1, 8)
    stint.apply(car)
    timer, driver = LapTimer(track), Driver(road)
    clean = True
    for _ in range(round(100 / DT)):
        old = car.x, car.y
        driver.pace = stint.pace_factor
        car.step(DT, *driver.controls(car), track)
        stint.step(car, track, driver, 1)
        timer.step(old, (car.x, car.y), DT, car.road_height)
        clean &= not (car.contact or timer.invalid or track.surface_at(car.x, car.y, car.road_height) != 1)
        if timer.laps == 2:
            return Result(
                resistance, scrub, lean, heading, timer.last, stint.wear, clean and not driver.recoveries
            )
    raise RuntimeError(f"Missing flying lap with {geometry}")


def benchmark():
    road = Road(Track(ROOT / "circuits" / "Goldstone.png"))
    samples = (
        ("Square", Geometry()),
        ("Front -2 camber", Geometry(front_camber=-200)),
        ("Rear -2 camber", Geometry(rear_camber=-200)),
        ("Caster +8", Geometry(caster=800)),
        ("Front toe +0.5", Geometry(front_toe=50)),
        ("Front toe -0.5", Geometry(front_toe=-50)),
        ("Rear toe +0.5", Geometry(rear_toe=50)),
        ("Combined", Geometry(-150, -100, 600, -10, 15)),
    )
    lines = [
        "DOWNFORCE | wheel geometry | degrees per wheel | 120 Hz",
        "Flat pad, 600 kg. Extra straight-line resistance in N and mean absolute",
        "lateral demand at 50 m/s. FL camber at 15 degrees right steering lock.",
        "Heading change in degrees after 1 s from 30 m/s, 85% steering, coasting.",
        "Goldstone dry, 1982 tunnels, 440 hp, medium wings, soft tyres, 8 fuel units.",
        "Neural driver. Flying lap in seconds and total wear including warm-up.",
        "Combined: F/R camber -1.50/-1.00, caster +6, F/R toe -0.10/+0.15.",
        "",
        "Setting            Drag  Demand   FL deg  Heading   Lap s   Wear   Clean",
    ]
    results = []
    for name, geom in samples:
        r = compare(road, geom)
        results.append(r)
        lines.append(
            f"{name:17} {r.resistance:5.2f}  {r.scrub:6.3f}   {r.lean:6.2f}   {r.heading:6.3f}"
            f"  {r.seconds:6.3f}  {r.wear:6.2%}   {'yes' if r.clean else 'no'}"
        )
    base, front, rear, caster, toe_in, toe_out, rear_in, _ = results
    checks = (
        (all(r.clean for r in results), "all matched neural laps clean"),
        (front.heading > base.heading > rear.heading, "camber shifts front/rear cornering balance"),
        (caster.lean < base.lean and caster.resistance == base.resistance, "caster acts with steering"),
        (all(r.resistance > base.resistance for r in (toe_in, toe_out, rear_in)), "toe costs speed"),
        (toe_in.heading > toe_out.heading, "opposed front toe changes yaw response"),
        (rear_in.wear > base.wear, "scrub increases tyre wear"),
    )
    lines.extend([""] + [f"{'PASS' if ok else 'FAIL'} | {label}" for ok, label in checks])
    return "\n".join(lines) + "\n", all(ok for ok, _ in checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "geometry")
    args = parser.parse_args()
    report, ok = benchmark()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "Geometry.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
