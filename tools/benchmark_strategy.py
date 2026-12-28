"""Compare two tyre strategies on the same starting grid, or test a shared pit box.

    python tools/benchmark_strategy.py
    python tools/benchmark_strategy.py --queue --track Mizuki

Exit status is nonzero if a race, service or queue check fails. The clock
excludes practice, graphics and report generation. No player saves are used.
"""

import argparse
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.grand_prix import FIELD, TEAMS, GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.stint import CAPACITY, TYRES
from downforce.strategy import ENTRY, EXIT, Stop, service_time
from downforce.track import Track

OUTPUT = ROOT / "output" / "qa" / "strategy"


def plans(queue, reverse=False):
    if queue:
        return [[Stop(0, 0, 2), Stop(1, 1, 3)] for _ in range(2)]
    hard = [Stop(0, 0, 28), Stop(25, 0, 28)]
    soft = [Stop(0, 1, 23), Stop(20, 1, 23), Stop(40, 2, 12)]
    return [soft, hard] if reverse else [hard, soft]


class Trial(GrandPrix):
    """Track wall-hit episodes using the game's normal incident debouncing."""

    def __init__(self, practice, laps, seed, plan):
        super().__init__(practice, laps, seed, plans=plan, reliability="off")
        self.walls = [0] * len(self.cars)
        self.overlap = set()

    def step(self):
        super().step()
        visits = self.pits.visits
        if any(visits):
            for crew in range(len(TEAMS)):
                a, b = visits[crew * 2], visits[crew * 2 + 1]
                if a and b and a.phase == b.phase == "service":
                    self.overlap.add(crew)

    def _incident(self, key, message, team):
        previous = self.board[0]
        super()._incident(key, message, team)
        if isinstance(key, int) and self.board[0] is not previous:
            self.walls[key] += 1

    def pit_time(self, i):
        return sum(stop.loss for stop in self.pits.history[i])

    def problems(self, expected, queue):
        race = self.race
        for crew in self.overlap:
            yield f"{TEAMS[crew]} serviced two cars simultaneously"
        if race.winner is None or race.winner != race.order[0]:
            yield "Race has no classified winner"
        elif race.timers[race.winner].laps != self.laps:
            yield "Winner did not complete race distance"
        for i, stint in enumerate(self.stints):
            number = f"#{i + 7:02}"
            if i in race.retired:
                yield f"{number} retired ({self.reasons[i]})"
            elif not race.finish[i] or not math.isfinite(race.finish[i]):
                yield f"{number} lacks a valid finishing time"
            if not 0 < race.timers[i].laps <= self.laps:
                yield f"{number} incorrect lap count"
            if not 0 <= stint.fuel <= CAPACITY or not 0 <= stint.wear <= 1:
                yield f"{number} invalid final fuel or tyre condition"
            if self.pits.visits[i] is not None:
                yield f"{number} still in pit lane at classification"
            for stop in self.pits.history[i]:
                minimum = ENTRY + stop.wait + service_time(stop.compound, stop.added) + EXIT
                if (
                    not 0 <= stop.wait < stop.loss
                    or not math.isfinite(stop.loss)
                    or stop.loss + 1e-6 < minimum
                ):
                    yield f"{number} inconsistent pit timing"
                if not (0 <= stop.added <= stop.fuel <= CAPACITY and 0 <= stop.wear <= 1):
                    yield f"{number} inconsistent stop quantities"
        for i, plan in enumerate(expected):
            actual = self.pits.history[i]
            if len(actual) != len(plan) - 1:
                yield f"#{i + 7:02} received {len(actual)} of {len(plan) - 1} planned services"
            for seq, (promise, stop) in enumerate(zip(plan[1:], actual), 1):
                tag = f"#{i + 7:02} service {seq}"
                if (stop.lap, stop.compound) != (promise.lap, promise.compound):
                    yield f"{tag} differed from planned lap or compound"
                if stop.added <= 0 or not math.isclose(stop.fuel, promise.fuel, abs_tol=1e-6):
                    yield f"{tag} missed refuel target"
            if self.stints[i].compound != plan[-1].compound:
                yield f"#{i + 7:02} incorrect final compound"
        if queue:
            waited = sum(stop.wait > 0 for row in self.pits.history[:2] for stop in row)
            if waited != 1:
                yield "Expected exactly one Wren car to wait for its teammate"


def _time(value):
    return f"{value:.3f}" if value is not None else "--"


def run(practice, seed, queue, reverse=False):
    distance = 3 if queue else 50
    trial = Trial(practice, distance, seed, plans(queue, reverse))
    race = trial.race
    expected = plans(queue, reverse)
    lines = ["Starting order   " + " ".join(f"#{i + 7:02}" for i in trial.start)]
    for i, plan in enumerate(expected):
        schedule = [
            f"{'Start' if not s.lap else f'L{s.lap}'} {TYRES[s.compound]} {s.fuel}" for s in plan
        ]
        lines.append(f"#{i + 7:02}   " + "   /   ".join(schedule))
    ticks = 0
    begin = time.perf_counter()
    cpu = time.process_time()
    while not race.done:
        trial.step()
        ticks += 1
    cpu = time.process_time() - cpu
    wall = time.perf_counter() - begin
    lines += [
        "",
        "Pos No  Driver            Laps    Finish s  Stops   Pit s  Walls   Fuel  Wear  Pts  Status",
    ]
    for pos, i in enumerate(race.order, 1):
        stint = trial.stints[i]
        status = f"DNF ({trial.reasons[i]})" if i in race.retired else race.gap(i)
        lines.append(
            f"{pos:>3} {i + 7:02}  {FIELD[i].name:<17} {race.timers[i].laps:>3}"
            f"  {_time(race.finish[i]):>10}  {len(trial.pits.history[i]):>5}"
            f" {trial.pit_time(i):>7.2f} {trial.walls[i]:>6} {stint.fuel:>6.2f}"
            f" {stint.wear:>5.0%}  {trial.points(i):>3}  {status}"
        )
    lines += [
        "  |  ".join(f"{name} {trial.team_points(i)} pts" for i, name in enumerate(TEAMS)),
        "",
        "No  Lap  Tyres fitted    Old wear    Fuel added    Fuel out   Queue s   Loss s",
    ]
    for i, history in enumerate(trial.pits.history):
        for s in history:
            name = TYRES[s.compound] if s.compound is not None else "Unchanged"
            lines.append(
                f"{i + 7:02} {s.lap:>4}  {name:<13} {s.wear:>9.1%} {s.added:>13.2f} {s.fuel:>11.2f}"
                f" {s.wait:>9.3f} {s.loss:>8.3f}"
            )
    lines += [
        f"Car contacts {trial.contacts}  |  Wall contacts {sum(trial.walls)}  |  DNFs {len(race.retired)}",
        f"{ticks:,} ticks in {wall:.3f}s wall, {cpu:.3f}s CPU, {ticks * DT / wall:.2f}x real time",
    ]
    errors = list(trial.problems(expected, queue))
    if errors:
        lines.extend(f"FAIL | {error}" for error in errors)
    else:
        lines.append("PASS | Six finishers and correct Wren service" + (" and queue" if queue else ""))
    return trial, lines, not errors


def compare(trials):
    """Compare only equal distances. A lapped finisher has no 50-lap time."""
    lines = ["Comparison across both starting assignments"]
    deltas = []
    for i in range(2):
        hard, soft = trials[i], trials[1 - i]
        if any(t.race.finish[i] is None or t.race.timers[i].laps != t.laps for t in trials):
            lines.append(f"#{i + 7:02}   Distances unequal or incomplete")
            continue
        delta = soft.race.finish[i] - hard.race.finish[i]
        pit_delta = soft.pit_time(i) - hard.pit_time(i)
        deltas.append(delta)
        lines.append(
            f"#{i + 7:02}   Soft plan minus hard plan {delta:+.3f}s, including {pit_delta:+.3f}s pit loss"
        )
        gain = (pit_delta - delta) / hard.laps
        lines.append(
            f"      Soft plan gain outside pits {gain:+.3f}s/lap, break-even {pit_delta / hard.laps:+.3f}s/lap"
        )
    if len(deltas) == 2:
        lines.append(f"Mean race time difference {sum(deltas) / 2:+.3f}s (positive favours hards)")
    lines.append(
        "This paired sample includes traffic, grid position and interactions with rival strategies."
    )
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--track", type=Path, default=Path("Goldstone"), help="Circuit name or PNG path"
    )
    parser.add_argument("--seed", type=int, default=1967)
    parser.add_argument("--queue", action="store_true", help="Run a three-lap shared-box test instead")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.track
    if not source.is_file():
        source = ROOT / "circuits" / source.with_suffix(".png")
    if not source.is_file():
        parser.error(f"Unknown circuit {args.track}")
    mode = "queue" if args.queue else "50"
    output = args.output or OUTPUT / f"{source.stem}-{mode}.txt"
    track = Track(source)
    practice = Practice(track)
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    lines = [
        "DOWNFORCE v0.4 | Dry Grand Prix | " + ("Shared pit box, 3 laps" if args.queue else "50 laps"),
        f"{source.stem} | {track.length:.1f} m | Seed {args.seed} | {1 / DT:.0f} Hz | Six neural drivers",
        "Fuel in nominal laps. Loss includes the pit queue, service and exit.",
        "Wren cars run normal pace throughout. CPU and wall clocks exclude setup and rendering.",
    ]
    trials = []
    success = True
    for index in range(1 if args.queue else 2):
        print(f"Starting run {index + 1} on {source.stem}", flush=True)
        trial, details, passed = run(practice, args.seed, args.queue, bool(index))
        lines.extend(["", f"Run {index + 1}", *details])
        print("\n".join(details), flush=True)
        trials.append(trial)
        success &= passed
    if not args.queue:
        comparison = compare(trials)
        lines.extend(["", *comparison])
        print("\n".join(comparison))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report saved to {output}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
