"""Run practice, qualifying and a five-lap Grand Prix on a single grid seed.

python tools/benchmark_weekend.py --track Goldstone --seed 1967
python tools/benchmark_weekend.py --track Mizuki
python tools/benchmark_weekend.py --track "Paint templates/Sandwort.png"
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

from downforce.grand_prix import FIELD, POINTS, GrandPrix, familiarity, starting_order
from downforce.pack import grid
from downforce.practice import Practice
from downforce.stint import TYRES
from downforce.timed_runs import TimedRun
from downforce.track import Track

OUTPUT = ROOT / "output" / "qa" / "weekend"
LAPS = 5


def timed_session(run, errors):
    name = "Qualifying" if run.qualifying else "Practice"
    print(f"Running {name.lower()}...", flush=True)
    while not run.done:
        run.step()

    # Check the time sheet independently of the live ranking code. Pad missing
    # laps so untimed cars fall behind every timed car, even in a tie.
    ranks = []
    draw = starting_order(run.seed)
    for i, attempts in enumerate(run.times):
        tag = f"{name} #{i + 7:02}"
        valid = sorted(t for t in attempts if t is not None)
        if len(attempts) != 3 or run.status[i] != "DONE":
            errors.append(f"{tag} completed {len(attempts)} of three attempts. {run.reasons[i]}")
        if not valid or any(not math.isfinite(t) or t <= 0 for t in valid):
            errors.append(f"{tag} lacks a usable lap time")
        if run.best[i] != min(valid, default=None) or run.timers[i].laps != len(valid):
            errors.append(f"{tag} has a timing discrepancy")
        if attempts and attempts[-1] is not None:
            splits = run.sectors[i]
            if None in splits or not math.isclose(sum(splits), attempts[-1], abs_tol=1e-6):
                errors.append(f"{tag} final sectors do not add up to its last flying lap")
        ranks.append((valid + [math.inf] * (3 - len(valid)), draw.index(i), i))
    if run.order != [i for _, _, i in sorted(ranks)]:
        errors.append(f"{name} order differs from the fastest valid laps")


def timesheet(run):
    yield "Pos No  Driver            Tyre          Lap 1    Lap 2    Lap 3      Best      Gap"
    leader = run.best[run.order[0]]
    for pos, i in enumerate(run.order, 1):
        laps = [f"{t:.3f}" if t is not None else "INVALID" for t in run.times[i]]
        times = "".join(f"{value:>9}" for value in laps + ["-"] * (3 - len(laps)))
        best = run.best[i]
        mark = "-" if best is None else f"{best:.3f}"
        gap = "-" if best is None or leader is None or pos == 1 else f"+{best - leader:.3f}"
        tyre = TYRES[run.stints[i].compound]
        yield f"{pos:>3} {i + 7:02}  {FIELD[i].name:<18}{tyre:<10}{times}{mark:>10}{gap:>9}"
    yield f"Elapsed {run.elapsed:.3f}s   |   Car contacts {run.contacts}"


def grand_prix(practice, seed, qual, learned, errors):
    print("Running Grand Prix...", flush=True)
    gp = GrandPrix(practice, LAPS, seed, order=qual.order, learned=learned)
    race = gp.race
    if gp.start != qual.order or race.order != qual.order:
        errors.append("The starting order differs from qualifying")
    for place, slot in enumerate(grid(gp.track)):
        i = qual.order[place]
        car = gp.cars[i]
        if (car.x, car.y, car.heading) != (slot.x, slot.y, slot.heading):
            errors.append(f"#{i + 7:02} did not start from slot {place + 1}")
        if gp.familiarity[i] != familiarity(learned[i]) or qual.learned[i] != learned[i]:
            errors.append(f"#{i + 7:02} lost its practice experience")
    while not race.done:
        gp.step()
    if race.winner is None or race.timers[race.winner].laps != LAPS:
        errors.append("The race did not reach the scheduled distance")
    finishers = [i for i, stamp in enumerate(race.finish) if stamp is not None]
    finishers.sort(key=lambda i: (-race.timers[i].laps, race.finish[i], i))
    if race.order[: len(finishers)] != finishers or set(race.order[len(finishers) :]) != race.retired:
        errors.append("Classification differs from the lap counts and finish times")
    for i in range(len(FIELD)):
        if i in race.retired:
            if not gp.reasons[i] or gp.points(i):
                errors.append(f"#{i + 7:02} has an inconsistent retirement")
        elif i not in finishers or gp.points(i) != POINTS[finishers.index(i)]:
            errors.append(f"#{i + 7:02} has an inconsistent result")
    return gp


def classification(gp):
    yield "Pos No  Driver            Grid   Laps  Finish s or retirement    Pts"
    for rank, i in enumerate(gp.race.order, 1):
        stamp = gp.race.finish[i]
        result = gp.reasons[i] if stamp is None else f"{stamp:.3f}"
        pos = "OUT" if stamp is None else str(rank)
        yield (
            f"{pos:>3} {i + 7:02}  {FIELD[i].name:<18} {gp.start.index(i) + 1:>3}"
            f"   {gp.race.timers[i].laps:>4}  {result:<25} {gp.points(i):>3}"
        )
    yield f"Wren Racing {gp.team_points(0)} points   |   Car contacts {gp.contacts}"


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

    errors = []
    free = TimedRun(practice, args.seed ^ 0x7000, laps=3, setups=[[1, 1, 1], [2, 1, 1]])
    timed_session(free, errors)
    learned = [sum(t is not None for t in laps) for laps in free.times]
    qual = TimedRun(practice, args.seed, qualifying=True, learned=learned)
    timed_session(qual, errors)
    gp = grand_prix(practice, args.seed, qual, learned, errors)
    lines = [
        f"DOWNFORCE v0.7 | {source.stem} | Seed {args.seed} | Six cars | Dry",
        "Times in seconds. Practice and qualifying each begin with an untimed out lap.",
        "",
        "PRACTICE   /   Three flying laps, Wren on Normal pace",
        *timesheet(free),
        "",
        "QUALIFYING   /   Fastest valid lap of three",
        *timesheet(qual),
        "",
        "STARTING GRID   /   " + "   ".join(f"P{p} #{i + 7:02}" for p, i in enumerate(gp.start, 1)),
        "",
        "GRAND PRIX   /   Five laps, normal damage",
        *classification(gp),
        "",
    ]
    if errors:
        lines.extend("FAIL | " + error for error in errors)
    else:
        lines.append(
            "PASS | Flying laps, qualifying order, grid positions and classification verified."
        )
    output = args.output or OUTPUT / f"{source.stem}-weekend.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"Report saved to {output}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
