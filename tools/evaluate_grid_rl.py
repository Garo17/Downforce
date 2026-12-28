"""Compare frozen DF-89 readouts on matching, unseen starting orders."""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.train_grid_rl import (
    ENTRIES,
    MODEL,
    SHAPE,
    STEERING_RATE,
    WALL_RULE,
    lineup,
    np,
    rollout,
    write_json,
)

SCALES = (0.5, 1.0, 2.0)


def grids(split):
    if split == "validation":
        return [(str(s), lineup(s), 2) for s in range(89001, 89004)]
    if split == "test":
        return [("standard", ENTRIES, 3)] + [
            (str(s), lineup(s), 3) for s in range(89101, 89105)
        ]
    raise ValueError(split)


def jobs_for(folder, theta, splits, rate=STEERING_RATE):
    folder.mkdir(exist_ok=True, parents=True)
    spec = {
        "model": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
        "wall_rule": WALL_RULE,
        "steering_rate": rate,
        "policy": hashlib.sha256(theta.tobytes()).hexdigest(),
    }
    config = folder / "config.json"
    if config.exists():
        old = json.loads(config.read_text())
        old.setdefault("steering_rate", 1.0)
        if old != spec:
            raise ValueError("Use a different folder for each model")
    write_json(config, spec)
    return [
        (folder / f"{split}-{key}.json", entries, theta, laps, rate)
        for split in splits
        for key, entries, laps in grids(split)
    ]


def evaluate(jobs, pool):
    results = []
    for job, race in zip(jobs, pool.map(rollout, jobs), strict=True):
        rows = race["drivers"]
        print(
            job[0].parent.name,
            job[0].stem,
            "mean time {:.3f}".format(mean(d["time"] for d in rows)),
            "mean return {:.3f}".format(mean(d["reward"] for d in rows)),
            "passes",
            race["passes"],
            "contacts",
            race["contacts"],
            "crashes",
            sum(d["crash"] for d in rows),
            flush=True,
        )
        results.append(race)
    return results


def scaled(theta, scale):
    return np.clip(theta * scale, -1.5, 1.5).astype("f")


def selected_policy(theta, selection):
    """Apply driver-specific step reductions chosen on training incidents."""
    step = selection["scale"]
    reduced = selection.get("reduced", [])
    selected = scaled(theta, step)
    name = f"step-{step}"
    for number in reduced:
        if number not in ENTRIES:
            raise ValueError("Unknown DF-89 driver")
        selected[number - 7] *= 0.25
        name += f"-reduce-{number}"
    return name, selected


def select(root, pool, reduced):
    """Pick the learning step on validation grids before running the test races."""
    spec = json.loads((root / "config.json").read_text())
    if spec["model"] != hashlib.sha256(MODEL.read_bytes()).hexdigest():
        raise ValueError("Training used a different GRU model")
    theta = np.load(root / f"round-{spec['rounds']}.npy", allow_pickle=False)
    variants = {scale: scaled(theta, scale) for scale in SCALES}
    jobs = [
        job
        for scale, params in variants.items()
        for job in jobs_for(root / f"step-{scale}", params, ["validation"])
    ]
    results = evaluate(jobs, pool)
    count = len(grids("validation"))
    scores = {}
    for i, scale in enumerate(variants):
        races = results[i * count : (i + 1) * count]
        if any(r["invalid"] for r in races) or any(
            d["crash"] or d["laps"] != job[3]
            for job, r in zip(jobs[i * count : (i + 1) * count], races, strict=True)
            for d in r["drivers"]
        ):
            continue
        scores[scale] = mean(d["reward"] for r in races for d in r["drivers"])
    if not scores:
        raise ValueError("No candidate completed all validation laps cleanly")
    best = max(scores, key=scores.get)
    print("Validation returns", scores, "selected", best, flush=True)
    selection = {"returns": scores, "scale": best, "reduced": sorted(set(reduced))}
    name, selected = selected_policy(theta, selection)
    write_json(root / "selection.json", selection)
    jobs = jobs_for(root / name, selected, ["test", "validation"])
    jobs.extend(jobs_for(root / f"{name}-1x", selected, ["test"], 1.0))
    # Replay any training crash grids without parameter noise. Keep these out
    # of both the validation score and the independent test set.
    for path in sorted(root.glob("race-*.json")):
        race = json.loads(path.read_text())
        if any(d["crash"] for d in race["drivers"]):
            jobs.append(
                (
                    root / name / f"replay-{path.name}",
                    tuple(race["entries"]),
                    selected,
                    spec["laps"],
                    STEERING_RATE,
                )
            )
    evaluate(jobs, pool)
    jobs = jobs_for(root / "base-2x", np.zeros(SHAPE, "f"), ["validation", "test"])
    jobs.extend(jobs_for(root / "base", np.zeros(SHAPE, "f"), ["test"], 1.0))
    evaluate(jobs, pool)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--select",
        action="store_true",
        help="Compare step sizes, then test the winner against the original GRUs",
    )
    parser.add_argument("--split", choices=["validation", "test"])
    parser.add_argument(
        "--reduce",
        nargs="+",
        type=int,
        choices=ENTRIES,
        default=[],
        help="Use a quarter of the selected update for these car numbers",
    )
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        if args.select:
            select(args.folder, pool, args.reduce)
        else:
            splits = [args.split] if args.split else ["validation", "test"]
            evaluate(jobs_for(args.folder, np.zeros(SHAPE, "f"), splits), pool)
