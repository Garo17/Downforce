"""Compare repairing a faulty engine batch with staying out on the same grid.

    python tools/benchmark_damage.py
    python tools/benchmark_damage.py --track Mizuki --seed 1967

Both runs use the game's trial setting. Only the Wren pit orders change.
"""

import argparse
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["OPENBLAS_NUM_THREADS"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from downforce.grand_prix import FIELD, GrandPrix
from downforce.practice import Practice
from downforce.stint import TYRES
from downforce.strategy import ENTRY, EXIT, Stop, service_time
from downforce.track import Track

LAPS = 5
FUEL = 9
THRESHOLD = 0.30
OUTPUT = ROOT / "output" / "qa" / "damage"


def run(practice, seed, repair):
    plans = [[Stop(0, TYRES.index("Soft"), FUEL)] for _ in range(2)]
    gp = GrandPrix(practice, LAPS, seed, plans=plans, weather="dry", reliability="trial")
    race = gp.race
    events = []
    errors = []
    detected = {}
    serviced = set()
    while not race.done:
        gp.step()
        if gp.countdown:
            continue
        for i in (0, 1):
            health = gp.health[i]
            damage = health.damage["Engine"]
            stamp = f"{race.elapsed:7.2f}s  #{i + 7:02}"
            if damage >= THRESHOLD and i not in detected:
                lap = gp.pits.next_lap(i)
                detected[i] = (race.elapsed, lap)
                action = "Stay out"
                if repair and i in race.active and lap < LAPS and race.winner is None:
                    gp.pits.schedule(i, [Stop(lap, None, 0, repairs=("Engine",))])
                    action = f"Repair at the end of lap {lap}"
                events.append(f"{stamp}  Engine damage {damage:.1%}   {action}")

            history = gp.pits.history[i]
            if history and i not in serviced:
                serviced.add(i)
                stop = history[0]
                events.append(
                    f"{stamp}  Engine damage {damage:.1%}   Rejoined after lap {stop.lap}"
                    f"   Work {stop.repair_seconds:.2f}s   Queue {stop.wait:.2f}s"
                    f"   Total pit loss {stop.loss:.2f}s"
                )
                minimum = ENTRY + EXIT + stop.wait + service_time(None, 0) + stop.repair_seconds
                if damage >= THRESHOLD or health.leaking:
                    errors.append(f"#{i + 7:02} still has an engine fault on pit exit")
                if not math.isfinite(stop.loss) or stop.loss + 1e-6 < minimum:
                    errors.append(f"#{i + 7:02} did not incur the full repair time")

    if race.winner is None or race.timers[race.winner].laps != LAPS:
        errors.append("The race did not reach the scheduled distance")
    for i in (0, 1):
        number = f"#{i + 7:02}"
        history = gp.pits.history[i]
        if i not in detected:
            errors.append(f"{number} did not exhibit the trial fault")
        elif repair:
            if len(history) != 1 or i in race.retired or not race.finish[i]:
                errors.append(f"{number} did not finish with one completed repair")
                continue
            stop = history[0]
            if stop.lap != detected[i][1] or stop.compound is not None or stop.added:
                errors.append(f"{number} missed the requested engine-only service")
            if stop.repairs != ("Engine",) or not stop.repair_seconds > 0:
                errors.append(f"{number} lacks a timed engine repair")
        elif history or i not in race.retired or "engine" not in gp.reasons[i].lower() or gp.points(i):
            errors.append(f"{number} did not retire with an engine failure and zero points")
    return gp, detected, events, errors


def classification(gp):
    yield "Pos No  Driver            Laps  Finish s or retirement    Pts"
    for rank, i in enumerate(gp.race.order, 1):
        time = gp.race.finish[i]
        result = gp.reasons[i] if time is None else f"{time:.3f}"
        pos = "OUT" if time is None else str(rank)
        yield (
            f"{pos:>3} {i + 7:02}  {FIELD[i].name:<18} {gp.race.timers[i].laps:>3}"
            f"  {result:<24} {gp.points(i):>3}"
        )
    yield f"Wren Racing {gp.team_points(0)} points  |  Car contacts {gp.contacts}"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--track", type=Path, default=Path("Goldstone"))
    parser.add_argument("--seed", type=int, default=1967)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.track
    if not source.is_file():
        source = ROOT / "circuits" / source.with_suffix(".png")
    if not source.is_file():
        parser.error(f"Unknown circuit {args.track}")
    practice = Practice(Track(source))
    practice.run()
    if practice.error:
        raise RuntimeError(practice.error)
    lines = [
        f"DOWNFORCE v0.6 | {source.stem} | Seed {args.seed} | {LAPS} laps | Dry | Reliability trial",
        f"Both Wren cars start on softs with {FUEL} laps of fuel and run Normal pace.",
        f"At {THRESHOLD:.0%} engine damage, stay out or call for engine repairs only.",
    ]
    errors = []
    for repair in (False, True):
        title = "REPAIR BOTH ENGINES" if repair else "STAY OUT"
        print(f"Running {title} at {source.stem}", flush=True)
        gp, detected, events, problems = run(practice, args.seed, repair)
        lines.extend(["", title, "Grid   " + "  ".join(f"#{7 + i:02}" for i in gp.start)])
        lines.extend([*events, "", *classification(gp)])
        errors.extend(f"{title} | {problem}" for problem in problems)
        if not repair:
            grid = gp.start
            first = detected.get(0)
        elif grid != gp.start or first != detected.get(0):
            errors.append("Grid or first Wren engine fault changed between runs")
    lines.append("")
    if errors:
        lines.extend("FAIL | " + error for error in errors)
    else:
        lines.append("PASS | Both untreated engines failed. Both repaired cars finished.")
    output = args.output or OUTPUT / f"{source.stem}-trial.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"Report saved to {output}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
