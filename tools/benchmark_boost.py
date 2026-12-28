"""Compare four V12 configurations in matched, headless Goldstone Grands Prix."""

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.boost import LARGE, RACE, SMALL
from downforce.engine_specs import V12
from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.strategy import suggestions
from downforce.track import Track
from downforce.vehicle import Car


def pull(spec, pedal):
    """Hold fourth gear at 60 m/s on a virtual dynamometer for four seconds."""
    car = Car(0, 0, 0)
    car.fit_engine(replace(V12, turbo=spec))
    car.gear = 4
    half = None
    for tick in range(1, round(4 / DT) + 1):
        car._drive(DT, 60, pedal)
        if half is None and car.turbo.boost >= spec.boost / 2:
            half = tick * DT
    return half, car.turbo.boost


def benchmark():
    practice = Practice(Track(ROOT / "circuits" / "Goldstone.png"))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    # Lock tyre choice and starting mass, including for the naturally aspirated run.
    plans = suggestions(3)
    lines = [
        "DOWNFORCE | Goldstone | 3 laps | dry | seed 1967 | 6 neural drivers",
        "V12 | Normal pace and reliability | Standard mixture | identical grid and fuel",
        "Fuel in tank units, peak gauge pressure in bar, final engine temperature in C, wear in percent",
        "",
        "Setup  Car  Finish s  Best lap s  Fuel used  Reserve  Peak  Temp  Engine  Clutch  Finished",
    ]
    failures = []
    baseline = []
    for spec in (None, SMALL, RACE, LARGE):
        name = spec.name if spec else "NA"
        gp = GrandPrix(practice, 3, 1967, plans=plans, team_engine=replace(V12, turbo=spec))
        race = gp.race
        peak = [0.0, 0.0]
        while not race.done:
            gp.step()
            for i in (0, 1):
                turbo = gp.cars[i].turbo
                if turbo:
                    peak[i] = max(peak[i], turbo.boost)
        finished = sum(
            t is not None and timer.laps == 3 for t, timer in zip(race.finish, race.timers)
        )
        if finished != 6:
            failures.append(f"{name} had {finished} full-distance finishers")
        for i in (0, 1):
            reserve = gp.stints[i].fuel
            used = plans[i][0].fuel - reserve
            temp = gp.temperature[i]
            wear = gp.health[i].damage
            engine, clutch = wear["Engine"] * 100, wear["Clutch"] * 100
            finish = race.finish[i]
            stamp = f"{finish:.3f}" if finish is not None else "DNF"
            best = race.timers[i].best
            lap = f"{best:.3f}" if best is not None else "--"
            lines.append(
                f"{name:5}   {i + 7:02}  {stamp:>8}  {lap:>10}  {used:9.3f}  {reserve:7.3f}"
                f"  {peak[i]:4.2f}  {temp:4.1f}  {engine:6.2f}  {clutch:6.2f}       {finished}/6"
            )
            valid_boost = 0 < peak[i] <= spec.boost if spec else peak[i] == 0
            if not (valid_boost and used > 0 and reserve > 0 and best):
                failures.append(f"{name} #{i + 7:02} invalid pressure, fuel or lap data")
            if spec is None:
                baseline.append((finish, used, temp, engine, clutch))
            elif spec == RACE:
                time0, fuel0, temp0, engine0, clutch0 = baseline[i]
                if not (
                    finish is not None
                    and time0 is not None
                    and finish < time0
                    and used > fuel0
                    and temp > temp0
                    and engine > engine0
                    and clutch > clutch0
                ):
                    failures.append(f"Race #{i + 7:02} expected a faster finish with higher costs")

    lines += [
        "",
        "Cold pulls in fourth at 60 m/s | time to half target at full pedal",
        "Setup  Target bar  Half time s  Bar at 35% pedal, 4 s  Bar at full pedal, 4 s",
    ]
    previous = 0
    for spec in (SMALL, RACE, LARGE):
        half, full = pull(spec, 1.0)
        _, partial = pull(spec, 0.35)
        if not (half and half > previous and 0 < partial < full <= spec.boost):
            failures.append(f"{spec.name} unexpected spool time or part-throttle pressure")
        previous = half or 0
        lines.append(
            f"{spec.name:5}  {spec.boost:10.2f}  {half or 0:11.3f}  {partial:21.3f}  {full:22.3f}"
        )
    lines.append("")
    lines.extend(f"FAIL | {message}" for message in failures)
    if not failures:
        lines.append(
            "PASS | All 24 finished. Both Race cars gained time and used more fuel, with higher heat and wear."
        )
    return "\n".join(lines) + "\n", not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "qa" / "boost")
    args = parser.parse_args()
    report, ok = benchmark()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "Boost.txt").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
