"""Run the same DF-89 grid as the spectator session, without audio or graphics."""

import argparse
import csv
import math
import sys
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import DT, STEERING_RATE, GridRace
from downforce.grid_policy import (
    DECISION_TICKS,
    MAX_OBSERVATION_MS,
    MIN_OBSERVATION_MS,
    REFERENCE_MS,
)
from downforce.track import Track

CRASH_LIMIT = 0.005


class CrashRecord(NamedTuple):
    starts: int = 0
    crashes: int = 0

    @property
    def rate(self):
        return self.crashes / self.starts if self.starts else 0.0

    @property
    def over_limit(self):
        return self.rate > CRASH_LIMIT


def record_crashes(race, output):
    """Accumulate each driver's own exposure, keeping comparison runs separate."""
    model = "individual" if race.personal else "shared"
    if race.memory is not None:
        model = "reinforced" if race.memory.reinforced else "recurrent"
        # Leave the previous 76-input drivers' crash histories intact.
        width = race.memory.params["mean"].size
        if width != 76:
            model += f" {width} inputs"
        hidden = race.memory.state.shape[1]
        if hidden != 64:
            model += f" {hidden} units"
    if race.personal:
        net = race.pilots[0].net
        if net.pedals[2].size != 48:
            model += f" pedals {net.pedals[2].size} steering {net.steering[1].size}"
    steering = "" if race.steering_rate == 1 else f" {race.steering_rate:g}x steering"
    delay = race.observation_ms
    if delay is None:
        delay = f"{MIN_OBSERVATION_MS}-{MAX_OBSERVATION_MS}"
    path = output / f"Crash rates - {model} {delay}ms{steering}.csv"
    totals = {i + 7: CrashRecord() for i in range(len(race.cars))}
    if path.exists():
        with path.open(newline="") as f:
            previous = list(csv.DictReader(f))
        if sorted(int(row["Car"]) for row in previous) != sorted(totals):
            raise ValueError(f"Invalid car numbers in {path}")
        for row in previous:
            record = CrashRecord(int(row["Laps started"]), int(row["Crashes"]))
            if not 0 <= record.crashes <= record.starts:
                raise ValueError(f"Invalid crash totals in {path}")
            totals[int(row["Car"])] = record
    for i, timer in enumerate(race.timers):
        # A retirement counts the current lap, even at the starting lights.
        starts = min(race.laps, timer.laps + int(i in race.retired))
        before = totals[i + 7]
        totals[i + 7] = CrashRecord(
            before.starts + starts, before.crashes + int(i in race.crashes)
        )
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["Car", "Laps started", "Crashes", "Rate", "Limit", "Over limit"])
        for number, record in totals.items():
            out.writerow(
                [
                    number,
                    record.starts,
                    record.crashes,
                    f"{record.rate:.4%}",
                    f"{CRASH_LIMIT:.1%}",
                    "Yes" if record.over_limit else "No",
                ]
            )
    temp.replace(path)
    return totals


def results(race, output):
    grid = race.order.copy()
    laps = [[] for _ in grid]
    following = [0.0 for _ in grid]
    walls, runoff = set(), set()
    kerbs, slides = set(), set()
    peak = [0.0 for _ in grid]
    while not race.finished and race.elapsed < 150 * race.laps:
        race.step()
        for i, car in enumerate(race.cars):
            timer = race.timers[i]
            if timer.laps > len(laps[i]):
                laps[i].append(round(timer.last, 3))
            if race.finish[i] is not None:
                continue
            if car.contact:
                walls.add(i + 7)
            if i in race.retired:
                continue
            if any(w[6] for w in car._contacts):
                runoff.add(i + 7)
            # Kerb lips are 16 or 24 mm high. Street joints top out at 8 mm.
            if any(w[5] > 0.012 for w in car._contacts):
                kerbs.add(i + 7)
            speed = car.speed
            peak[i] = max(peak[i], speed)
            # Count body sideslip separately from wheelspin on the start line.
            if speed > 10:
                side = car.vy * math.cos(car.heading) - car.vx * math.sin(car.heading)
                if abs(side) > speed * math.tan(math.radians(6)):
                    slides.add(i + 7)
        # Sample at the traffic planner's 30 Hz. Exclude the standing start
        # and time after either car takes the flag.
        if race.ticks % DECISION_TICKS == 1:
            running = [i for i in race.order if i not in race.retired]
            for j, i in pairwise(running):
                if (
                    race.finish[j] is None
                    and race.timers[i].active
                    and race.progress[j] - race.progress[i] <= 15
                ):
                    following[i] += DECISION_TICKS * DT
    if (
        not race.finished
        or race.invalid
        or any(len(laps[i]) != race.laps for i in race.active)
    ):
        raise RuntimeError(
            f"Unclassified race at {race.elapsed:.1f} s, {race.invalid} invalid"
        )

    output.mkdir(parents=True, exist_ok=True)
    with (output / "Classification.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "Place",
                "Car",
                "Grid",
                "Gain",
                "Race (s)",
                "Gap (s)",
                "Best (s)",
                "Peak (km/h)",
                "Within 15 m (s)",
                *(f"Lap {n + 1} (s)" for n in range(race.laps)),
                "Status",
            ]
        )
        for pos, i in enumerate(race.order):
            finished = race.finish[i] is not None
            gap = race.finish[i] - race.finish[race.winner] if finished else None
            out.writerow(
                [
                    pos + 1,
                    i + 7,
                    grid.index(i) + 1,
                    grid.index(i) - pos,
                    round(race.finish[i], 3) if finished else "",
                    round(gap, 3) if finished else "",
                    min(laps[i], default=""),
                    round(peak[i] * 3.6, 1),
                    round(following[i], 2),
                    *laps[i],
                    *([""] * (race.laps - len(laps[i]))),
                    race.reasons[i] or "Finished",
                ]
            )
    with (output / "Overtakes.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["Race (s)", "Lap", "Passing car", "Passed car", "From line (m)"])
        for move in race.passes:
            lap, station = divmod(move.distance, race.distance)
            out.writerow(
                [
                    round(move.time, 3),
                    int(lap) + 1,
                    move.driver + 7,
                    move.rival + 7,
                    round(station, 1),
                ]
            )
    totals = record_crashes(race, output)
    print(
        f"{len(race.active)} finished, {len(race.passes)} passes, {race.contacts} contacts"
    )
    print(
        f"{len(race.crashes)} crash retirements this race. "
        f"Highest cumulative driver rate {max(r.rate for r in totals.values()):.3%} "
        f"(limit {CRASH_LIMIT:.1%} per driver per lap)."
    )
    print(
        f"Cars riding kerbs {sorted(kerbs)}, cars exceeding 6° sideslip {sorted(slides)}"
    )
    print(
        f"{race.invalid} invalid laps, cars hitting walls {sorted(walls)}, "
        f"cars with wheels on runoff {sorted(runoff)}"
    )
    if race.winner is not None:
        print(f"Winner #{race.winner + 7:02} in {race.finish[race.winner]:.3f} s")
    over = [
        f"#{number:02} ({r.crashes}/{r.starts})"
        for number, r in totals.items()
        if r.over_limit
    ]
    if over:
        raise RuntimeError(f"Above {CRASH_LIMIT:.1%} per lap for " + ", ".join(over))
    if race.retired - race.crashes:
        raise RuntimeError("Non-crash retirement during benchmark")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "output/Adelaide 1995/Grid"
    )
    parser.add_argument("--laps", type=int, default=3)
    parser.add_argument(
        "--observation-ms",
        type=int,
        choices=(0, REFERENCE_MS),
        help="Override the random per-driver delays for a fixed reference run",
    )
    parser.add_argument(
        "--shared", action="store_true", help="Use the base control networks"
    )
    parser.add_argument(
        "--feedforward", action="store_true", help="Disable the recurrent controllers"
    )
    parser.add_argument(
        "--imitation", action="store_true", help="Use the original GRUs before RL"
    )
    parser.add_argument(
        "--steering-rate",
        type=float,
        choices=(1, 2),
        default=STEERING_RATE,
        help="Steering rack speed multiplier (1 is the original speed)",
    )
    args = parser.parse_args()
    if args.laps < 1:
        parser.error("--laps must be positive")
    results(
        GridRace(
            Track(CIRCUIT),
            args.laps,
            observation_ms=args.observation_ms,
            personal=not args.shared,
            recurrent=False if args.feedforward else None,
            reinforced=not args.imitation,
            steering_rate=args.steering_rate,
        ),
        args.output,
    )
