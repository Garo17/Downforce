"""Audit the matched DF-89 races and optionally install their tested readout."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from downforce.grid_memory import MODEL, NUMBERS, REINFORCED, Intent, weights
from tools.benchmark_adelaide_grid import CRASH_LIMIT, CrashRecord
from tools.evaluate_grid_rl import SCALES, grids, selected_policy
from tools.train_grid_rl import SHAPE, STEERING_RATE, lineup, policy


def read_race(path, order, laps):
    race = json.loads(path.read_text())
    if (
        tuple(race["entries"]) != order
        or tuple(d["number"] for d in race["drivers"]) != NUMBERS
    ):
        raise ValueError(f"Wrong driver or starting order in {path}")
    for row in race["drivers"]:
        row["starts"] = min(laps, row["laps"] + 1)
        row["dnf"] = int(row["laps"] < laps)
    return race


def save_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def driver_totals(races):
    result = []
    for i, number in enumerate(NUMBERS):
        rows = [race["drivers"][i] for race in races]
        total = {
            k: sum(row[k] for row in rows)
            for k in (
                "starts",
                "laps",
                "crash",
                "dnf",
                "decisions",
                "passes",
                "lost",
                "defences",
                "contacts",
                "walls",
                "slides",
                "caught",
            )
        }
        record = CrashRecord(total["starts"], total["crash"])
        result.append(
            {
                "Car": number,
                "Laps started": total["starts"],
                "Laps completed": total["laps"],
                "Crashes": total["crash"],
                "Crash rate": f"{record.rate:.4%}",
                "Limit": f"{CRASH_LIMIT:.1%}",
                "Over limit": record.over_limit,
                "DNFs": total["dnf"],
                "Decisions": total["decisions"],
                "Passes": total["passes"],
                "Passed by rivals": total["lost"],
                "Defences": total["defences"],
                "Contacts": total["contacts"],
                "Wall touches": total["walls"],
                "Slides": total["slides"],
                "Recovered within 1s": total["caught"],
                "Mean finish time (s)": round(mean(d["time"] for d in rows), 4)
                if not total["dnf"]
                else "",
                "Mean return": round(mean(d["reward"] for d in rows), 4),
            }
        )
    return result


def export(path, theta, laps):
    params = policy(weights(), theta)
    temp = path.with_suffix(".tmp.npz")
    np.savez_compressed(
        temp,
        numbers=NUMBERS,
        outputs=Intent._fields,
        base=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
        laps=laps,
        out=params["out"],
        bias=params["bias"],
    )
    temp.replace(path)


def report(root, output, install):
    output.mkdir(exist_ok=True, parents=True)
    spec = json.loads((root / "config.json").read_text())
    if spec["model"] != hashlib.sha256(MODEL.read_bytes()).hexdigest():
        raise ValueError("Training used a different GRU model")
    seeds = range(spec["seed"], spec["seed"] + spec["pairs"] * spec["rounds"])
    training = [
        read_race(root / f"race-{s}-{sign:+d}.json", lineup(s), spec["laps"])
        for s in seeds
        for sign in (1, -1)
    ]
    totals = driver_totals(training)
    save_csv(output / "Training.csv", totals)
    trained_laps = [r["Laps completed"] for r in totals]
    print(
        "Training laps per driver",
        min(trained_laps),
        "to",
        max(trained_laps),
        "decisions",
        sum(r["Decisions"] for r in totals),
    )
    theta = np.load(root / f"round-{spec['rounds']}.npy", allow_pickle=False)
    selection = json.loads((root / "selection.json").read_text())
    if selection["scale"] not in SCALES:
        raise ValueError("Unknown validation step")
    name, theta = selected_policy(theta, selection)
    ok = min(trained_laps) >= 100
    summary = []
    for split in ("validation", "test"):
        drivers = []
        scores = {}
        base = np.zeros(SHAPE, "f")
        models = [
            ("Original", base, STEERING_RATE, root / "base-2x"),
            ("RL", theta, STEERING_RATE, root / name),
        ]
        if split == "test":
            models.extend(
                [
                    ("Original", base, 1.0, root / "base"),
                    ("RL", theta, 1.0, root / f"{name}-1x"),
                ]
            )
        for tag, candidate, rate, folder in models:
            config = json.loads((folder / "config.json").read_text())
            if (
                config["model"] != spec["model"]
                or config["steering_rate"] != rate
                or config["policy"] != hashlib.sha256(candidate.tobytes()).hexdigest()
            ):
                raise ValueError(f"{folder} does not match the selected checkpoint")
            races = []
            for key, entries, laps in grids(split):
                race = read_race(folder / f"{split}-{key}.json", entries, laps)
                races.append(race)
                rows = race["drivers"]
                summary.append(
                    {
                        "Set": split,
                        "Grid": key,
                        "Model": tag,
                        "Steering rate": rate,
                        "Laps": laps,
                        "Mean finish time (s)": round(mean(d["time"] for d in rows), 4)
                        if not any(d["dnf"] for d in rows)
                        else "",
                        "Passes": race["passes"],
                        "Contacts": race["contacts"],
                        "Crashes": sum(d["crash"] for d in rows),
                        "DNFs": sum(d["dnf"] for d in rows),
                        "Invalid laps": race["invalid"],
                        "Mean return": round(mean(d["reward"] for d in rows), 4),
                    }
                )
            records = driver_totals(races)
            drivers.extend({"Model": tag, "Steering rate": rate, **r} for r in records)
            if tag == "RL" and rate == STEERING_RATE:
                ok &= not any(r["Over limit"] or r["DNFs"] for r in records)
                ok &= not any(race["invalid"] for race in races)
            scores[tag, rate] = mean(d["reward"] for r in races for d in r["drivers"])
            print(
                split,
                tag,
                rate,
                "mean return",
                round(scores[tag, rate], 4),
                "passes",
                sum(r["passes"] for r in races),
                "contacts",
                sum(r["contacts"] for r in races),
            )
        ok &= scores["RL", STEERING_RATE] > scores["Original", STEERING_RATE]
        save_csv(output / f"{split.title()} by driver.csv", drivers)
    save_csv(output / "Race comparison.csv", summary)
    replays = []
    for path in sorted(root.glob("race-*.json")):
        race = json.loads(path.read_text())
        if not any(d["crash"] for d in race["drivers"]):
            continue
        replay = read_race(
            root / name / f"replay-{path.name}",
            tuple(race["entries"]),
            spec["laps"],
        )
        ok &= not replay["invalid"] and not any(d["dnf"] for d in replay["drivers"])
        for d in replay["drivers"]:
            replays.append(
                {
                    "Training race": path.stem,
                    "Car": d["number"],
                    "Slot": d["slot"],
                    "Training crash": race["drivers"][d["number"] - 7]["crash"],
                    "Replay laps": d["laps"],
                    "Replay contacts": d["contacts"],
                    "Replay crash": d["crash"],
                }
            )
    if replays:
        save_csv(output / "Incident replays.csv", replays)
    if install:
        if not ok:
            raise ValueError(
                "Insufficient training, reduced return or unsafe evaluation. Keeping the current weights."
            )
        export(REINFORCED, theta, trained_laps)
        print("Installed", REINFORCED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    report(args.folder, args.output, args.install)
