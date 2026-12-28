"""Evolve a dry Adelaide V10 corner plan using the game's 120 Hz physics."""

import argparse
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import ENGINE as ENGINE_1989
from downforce.adelaide_1989 import AttackDriver, Car1989, Driver1989
from downforce.adelaide_driver import TURNS, AdelaideDriver
from downforce.engine_specs import ENGINES, rpm_for
from downforce.neural import DT, Driver, Road
from downforce.track import LapTimer, Track
from downforce.vehicle import Car

# Boundaries on the straights between groups of coupled turns. The last
# corner in each group is exclusive. Use official, interpolated gate times.
SPLITS = {4: 3, 9: 6, 14: 9, 19: 10, 24: 11, 26: 13, 0: 16}
SEED = np.tile([11.0, 9.5, 0.0, 0.0, 0.0], (len(TURNS), 1))
LOW = [7.5, 6.5, -3.5, -2.7, -3.5]
HIGH = [18.0, 12.0, 3.5, 2.7, 3.5]
NOISE = np.array([1.1, 0.7, 1.2, 0.8, 1.2])
ENGINE = ENGINES["V10"]


@lru_cache(maxsize=1)
def circuit():
    return Road(Track(CIRCUIT))


def trial(plan, laps=2, offset=0.0, pace=None, vintage=False, attack=False):
    """Score both the launch and flying entries to the first chicane."""
    road = circuit()
    track = road.track
    vintage = vintage or attack
    controller = AttackDriver if attack else Driver1989 if vintage else AdelaideDriver
    pilot = controller(road, plan) if pace is None else Driver(road, pace)
    car = (Car1989 if vintage else Car)(*track.spawn)
    engine = ENGINE_1989 if vintage else ENGINE
    car.fit_engine(engine)
    car.x -= math.sin(car.heading) * offset
    car.y += math.cos(car.heading) * offset
    timer = LapTimer(track)
    times, sections = [], []
    faults = set()
    peak = revs = previous = 0.0
    for _ in range(int(150 * laps / DT)):
        old = car.x, car.y
        gate = timer.next_gate
        car.step(DT, *pilot.controls(car), track)
        if any(wheel[6] for wheel in car._contacts) or car.contact:
            faults.add(len(sections))
        event = timer.step(old, (car.x, car.y), DT, car.road_height)
        if timer.invalid or car.contact or pilot.recoveries:
            break
        if timer.laps:
            peak = max(peak, car.speed * 3.6)
            revs = max(revs, rpm_for(engine, car.rpm))
        if gate != timer.next_gate and gate in SPLITS and event != "start":
            split = timer.elapsed if gate else timer.last
            sections.append(split - previous)
            previous = split if gate else 0.0
            if not gate:
                times.append(timer.last)
                if len(times) == laps:
                    break
    return {
        "clean": not faults and len(times) == laps,
        "laps": times,
        "sections": sections,
        "faults": sorted(faults),
        "kmh": peak,
        "rpm": revs,
    }


def scores(record):
    """Credit clean sections even when a different braking zone was missed."""
    result = np.full(len(SPLITS), np.inf)
    n = len(SPLITS)
    for i, seconds in enumerate(record["sections"][n:]):
        if i not in record["faults"] and i + n not in record["faults"]:
            result[i] = seconds
    return result


def train(pool, initial, args):
    rng = np.random.default_rng(args.seed)
    run = partial(trial, vintage=args.vintage, attack=args.attack)
    limits = [32, 22, 3.5, 2.7, 3.5] if args.vintage else HIGH
    noise = NOISE * [1.6, 1.9, 0.65, 0.65, 0.65] if args.vintage else NOISE
    if args.attack:
        # Explore the extra grip of the loaded wings on the fast bends.
        limits = [56, 27, 4.1, 3.6, 4.1]
        noise = np.array([2.15, 1.3, 0.55, 0.38, 0.55])
    centre = elite = initial
    history, clean = [], {}
    for step in range(args.generations):
        spread = noise * (1 - 0.78 * step / args.generations)
        pop = np.clip(
            rng.normal(centre, spread, size=(args.population, *centre.shape)),
            LOW,
            limits,
        )
        pop[0], pop[1] = elite, centre
        results = list(pool.map(run, pop))
        losses = np.array([scores(r) for r in results])
        for plan, result in zip(pop, results):
            if result["clean"]:
                clean[result["laps"][1]] = plan.copy()
        # Cross-entropy search. Select parents independently for each sector
        # and test the recombined plans on the whole circuit next generation.
        first = 0
        elite, centre = elite.copy(), centre.copy()
        for k, last in enumerate(SPLITS.values()):
            ids = np.flatnonzero(np.isfinite(losses[:, k]))
            best = ids[np.argsort(losses[ids, k])[: max(2, args.population // 4)]]
            if len(best):
                elite[first:last] = pop[best[0], first:last]
                centre[first:last] = pop[best, first:last].mean(axis=0)
            first = last
        count = sum(r["clean"] for r in results)
        fastest = min(clean, default=None)
        history.append({"generation": step + 1, "clean": count, "best_flying": fastest})
        if clean:
            save(args.output.with_suffix(".checkpoint.npz"), clean[fastest])
        print(
            f"Generation {step + 1:02}   {count}/{len(pop)} clean   best {fastest}",
            flush=True,
        )
    if not clean:
        raise RuntimeError("No clean training laps")
    return [clean[t] for t in sorted(clean)[:8]], history


def save(path, plan):
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_suffix(".tmp.npz")
    np.savez_compressed(staging, plan=plan)
    staging.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--attack", action="store_true", help="Push the DF-89 beyond its race pace"
    )
    parser.add_argument(
        "--1989", dest="vintage", action="store_true", help="Train the six-speed DF-89"
    )
    parser.add_argument("--seed", type=int, default=1995)
    parser.add_argument("--generations", type=int, default=16)
    parser.add_argument("--population", type=int, default=16)
    parser.add_argument("--workers", type=int, default=min(os.cpu_count() or 1, 8))
    parser.add_argument(
        "--resume", type=Path, help="Start from an existing Adelaide plan"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.vintage |= args.attack
    if args.generations < 1 or args.population < 4:
        parser.error("Use at least one generation and four candidates")
    initial = SEED
    if args.output is None:
        model = (
            AttackDriver.model
            if args.attack
            else Driver1989.model
            if args.vintage
            else AdelaideDriver.model
        )
        args.output = ROOT / "output/training" / model.name
    if args.resume:
        with np.load(args.resume, allow_pickle=False) as data:
            initial = data["plan"]
    elif args.attack:
        with np.load(Driver1989.model, allow_pickle=False) as data:
            initial = data["plan"]
    elif args.vintage:
        # Transfer the five-speed line, allowing for slick grip and bigger brakes.
        with np.load(AdelaideDriver.model, allow_pickle=False) as data:
            initial = data["plan"] * [1.25, 1.55, 1, 1, 1]
    validate = partial(trial, laps=4, vintage=args.vintage, attack=args.attack)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        winners, history = train(pool, initial, args)
        tests = list(pool.map(validate, winners))
    reference = validate(initial)
    contenders = sorted(
        (max(r["laps"][1:]), i) for i, r in enumerate(tests) if r["clean"]
    )
    if not reference["clean"]:
        raise RuntimeError("Invalid reference stint")
    for slowest, i in contenders:
        if slowest >= max(reference["laps"][1:]):
            raise RuntimeError(
                "No improvement on initial controller. Kept existing model."
            )
        checks = [
            trial(winners[i], offset=shift, vintage=args.vintage, attack=args.attack)
            for shift in (-0.75, 0.75)
        ]
        if all(r["clean"] for r in checks):
            break
    else:
        raise RuntimeError("No repeatable improvement. Kept existing model.")
    if args.attack:
        stock = trial(None, 4, vintage=True)
        comparison = "original DF-89"
    else:
        stock = trial(None, 4) if args.vintage else trial(None, 4, pace=1.09)
        comparison = "trained DF-01" if args.vintage else "stock driver at 1.09"
    report = {
        "car": "DF-89" if args.vintage else "DF-01",
        "comparison": comparison,
        "seed": args.seed,
        "generations": args.generations,
        "population": args.population,
        "history": history,
        "stock": stock,
        "initial": reference,
        "trained": tests[i],
        "offsets": checks,
    }
    save(args.output, winners[i])
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )
    print(
        "Stock",
        stock["laps"],
        "Initial",
        reference["laps"],
        "Learned",
        tests[i]["laps"],
    )
    print("Saved", args.output)


if __name__ == "__main__":
    main()
