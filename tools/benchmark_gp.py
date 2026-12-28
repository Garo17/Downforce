"""Run a seeded six-car GP with full physics, neural drivers and no display."""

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

from downforce.grand_prix import DISTANCES, FIELD, PACE, TEAMS, GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.track import Track

OUTPUT = ROOT / "output" / "qa" / "GP" / "benchmark.txt"

# Times from green are independent of host speed. All instructions go through
# the same handlers as the pit wall, including their normal legality checks.
COMMANDS = (
    (2, 0, "Push"),
    (4, 1, "defend"),
    (14, 0, "Normal"),
    (16, 1, "race"),
    (20, 0, "hold"),
    (30, 0, "race"),
    (32, 1, "Push"),
    (47, 1, "Save"),
    (55, 1, "Normal"),
)


class MeasuredGP(GrandPrix):
    """Use the simulation's contact counter to count both participants once."""

    def __init__(self, practice, laps, seed):
        super().__init__(practice, laps, seed, reliability="off")
        self.hits = [0] * len(self.cars)
        self.walls = [0] * len(self.cars)

    def _incident(self, key, message, team):
        before = self.contacts
        previous_post = self.board[0]
        super()._incident(key, message, team)
        if self.contacts != before:
            for i in key:
                self.hits[i] += 1
        elif isinstance(key, int) and self.board[0] is not previous_post:
            self.walls[key] += 1


def _seconds(value):
    return f"{value:.3f}" if value is not None else "--"


def benchmark(path, laps, seed):
    track = Track(path)
    practice = Practice(track)
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    gp = MeasuredGP(practice, laps, seed)
    race = gp.race
    lines = [
        "DOWNFORCE | GP1 headless race | six neural drivers",
        f"{path.stem} | {track.length:.1f} m | {laps} laps | seed {seed} | {1 / DT:.0f} Hz",
        f"Practice runs {len(practice.results)} | selected pace {gp.scale:.3f}",
        "Starting order " + " ".join(f"#{i + 7:02}" for i in gp.start),
        "Team instructions from green",
    ]
    pending = iter(COMMANDS)
    command = next(pending)
    clock = time.perf_counter()
    cpu = time.process_time()
    ticks = 0
    while not race.done:
        if command and not gp.countdown and gp.steps == round(command[0] / DT):
            at, driver, instruction = command
            if driver in race.active:
                if instruction in PACE:
                    gp.set_pace(driver, PACE.index(instruction))
                else:
                    gp.order(driver, instruction)
                lines.append(f"  {at:3d}s | #{driver + 7:02} {instruction}")
            command = next(pending, None)
        gp.step()
        ticks += 1
    cpu = time.process_time() - cpu
    wall = time.perf_counter() - clock
    simulation = ticks * DT
    lines += [
        "",
        "Pos  No  Driver             Grid  Laps    Best (s)  Finish (s)  Car  Wall  Points  Status",
    ]
    for position, i in enumerate(race.order, 1):
        timer = race.timers[i]
        status = f"DNF ({gp.reasons[i]})" if i in race.retired else race.gap(i)
        lines.append(
            f" {position:>2}  {i + 7:02}  {FIELD[i].name:<17}  {gp.start.index(i) + 1:>4}  "
            f"{timer.laps:>4}  {_seconds(timer.best):>10}  {_seconds(race.finish[i]):>10}  "
            f"{gp.hits[i]:>3}  {gp.walls[i]:>4}  {gp.points(i):>6}  {status}"
        )
    lines.extend(
        [
            "Team points  "
            + "  |  ".join(f"{name} {gp.team_points(i)}" for i, name in enumerate(TEAMS)),
            (
                f"Car contacts {gp.contacts} (credited to both drivers) | wall contacts "
                f"{sum(gp.walls)} | DNFs {len(race.retired)}"
            ),
            f"Race time {race.elapsed:.3f}s | {ticks:,} ticks incl. start lights",
            (
                f"Full race loop {simulation:.3f}s simulated | {wall:.3f}s wall | {cpu:.3f}s CPU "
                f"| {simulation / wall:.2f}x real time | {ticks / wall:,.0f} ticks/s"
            ),
            "Clock excludes track import, practice, initialisation, drawing and report writing.",
        ]
    )
    ok = (
        race.winner is not None
        and race.order[0] == race.winner
        and race.timers[race.winner].laps == laps
        and sum(gp.hits) == 2 * gp.contacts
        and all(
            (i in race.retired and finish is None)
            or (i not in race.retired and finish is not None and math.isfinite(finish))
            for i, finish in enumerate(race.finish)
        )
    )
    lines.append(("PASS" if ok else "FAIL") + " | Classification and incident accounting")
    return "\n".join(lines) + "\n", ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--track", type=Path, default=Path("Goldstone"), help="Circuit name or PNG path"
    )
    parser.add_argument("--laps", type=int, default=50, choices=DISTANCES)
    parser.add_argument("--seed", type=int, default=1967)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    track = args.track
    if not track.is_file():
        track = ROOT / "circuits" / track.with_suffix(".png")
    if not track.is_file():
        parser.error(f"Unknown circuit {args.track}")
    report, ok = benchmark(track, args.laps, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(report, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
