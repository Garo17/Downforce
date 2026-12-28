"""Mirrored policy gradients with parameter-based exploration on the DF-89 grid.

Run two full physics races from each shuffled grid. The 26 policies sample
independent perturbations, then reverse them together in the second race.
Each car learns from its own return difference, never the team's average.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import ENTRIES, SIZE, STEERING_RATE, GridRace
from downforce.grid_memory import MODEL, Intent, Memory, weights
from downforce.grid_policy import DECISION_TICKS, DT
from downforce.track import Track
from tools.wall_penalties import RULE as WALL_RULE
from tools.wall_penalties import WallPenalties

# Normalised coordinates for the GRU readout. A gain changes sensitivity
# to the learned hidden features, a bias changes the mean action.
SCALE = np.array(
    [
        [
            0.045,
            0.025,
            0.018,
            0.10,
            0.05,
            0.12,
            0.12,
            0.18,
            0.15,
            0.16,
            0.10,
            0.10,
            0.08,
            0.10,
            0.10,
            0.025,
        ],
        [
            0.045,
            0.015,
            0.004,
            0.09,
            0.022,
            0.06,
            0.06,
            0.14,
            0.11,
            0.12,
            0.08,
            0.05,
            0.025,
            0.06,
            0.06,
            0.01,
        ],
    ],
    dtype="f",
)
SHAPE = (SIZE, 2, len(Intent._fields))


@lru_cache(maxsize=1)
def circuit():
    return Track(CIRCUIT)


def policy(base, theta):
    """Keep the pretrained recurrent feature extractor frozen."""
    if (
        theta.shape != SHAPE
        or theta.dtype != np.float32
        or not np.isfinite(theta).all()
    ):
        raise ValueError("Expected 26 finite, single-precision GRU readout adjustments")
    gain, bias = (theta * SCALE).transpose(1, 0, 2)
    return dict(
        base, out=base["out"] * (1 + gain[:, :, None]), bias=base["bias"] + bias
    )


def lineup(seed):
    rng = np.random.default_rng(seed)
    return tuple(map(int, rng.permutation(ENTRIES)))


def noise(seed):
    rng = np.random.default_rng([seed, 89])
    return rng.standard_normal(SHAPE).clip(-2, 2).astype("f")


def reward(row, laps):
    """Seconds saved plus racecraft, less incidents and loss of control."""
    # Losing the car always costs more than recovering it. Never reward
    # creating a slide or trading the same position repeatedly.
    loss = row["slide_s"] * 0.10 + 0.25 * (row["slides"] - row["caught"])
    gain = row["passes"] - row["lost"]
    return (
        95 * laps
        - row["time"]
        + 0.40 * gain
        + 0.10 * row["defences"]
        - loss
        - 1.75 * row["contacts"]
        - 4 * row["walls"]
        - 20 * (laps - row["laps"])
        - 30 * row["crash"]
    )


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False))
    tmp.replace(path)


def rollout(job, *, params=None, observation_ms=None, variation_seed=None):
    path, entries, theta, laps, steering_rate = job
    if path.exists():
        return json.loads(path.read_text())
    start = time.monotonic()
    race = GridRace(
        circuit(),
        laps,
        entries=entries,
        reinforced=False,
        steering_rate=steering_rate,
        observation_ms=observation_ms,
        variation_seed=variation_seed,
    )
    base = weights() if params is None else params
    race.memory = Memory(
        params=base if theta is None else policy(base, theta), reinforced=False
    )
    drivers = [
        {
            "number": i + 7,
            "slot": entries.index(i + 7) + 1,
            "passes": 0,
            "lost": 0,
            "defences": 0,
            "walls": 0,
            "contacts": 0,
            "slides": 0,
            "caught": 0,
            "slide_s": 0.0,
            "decisions": 0,
            "times": [],
        }
        for i in range(SIZE)
    ]
    slides = [None] * SIZE
    wall_penalties = WallPenalties(race.track, SIZE)
    pairs = {}
    contacts = {}
    next_pass = 0
    while not race.finished and race.elapsed < 145 * laps + 25:
        race.step()
        for i in race.active:
            if race.finish[i] is not None:
                continue
            wall_penalties.tick(i, race.cars[i])
            drivers[i]["walls"] = wall_penalties.counts[i]
        if race.ticks % DECISION_TICKS != 1:
            continue
        for pair, last in race._last_hit.items():
            if last - contacts.get(pair, -1) > 0.35:
                for i in pair:
                    if race.finish[i] is None:
                        drivers[i]["contacts"] += 1
            contacts[pair] = last
        for move in race.passes[next_pass:]:
            drivers[move.driver]["passes"] += 1
            drivers[move.rival]["lost"] += 1
        next_pass = len(race.passes)
        for attacker, leader in pairs.items():
            if (
                attacker not in race.duels
                and leader in race.active
                and attacker in race.active
                and race.finish[leader] is None
                and race.progress[leader] - race.progress[attacker] > 4.6
            ):
                drivers[leader]["defences"] += 1
        pairs = race.duels.copy()
        for i in race.active:
            row, timer = drivers[i], race.timers[i]
            if timer.laps > len(row["times"]):
                row["times"].append(timer.last)
            if race.finish[i] is not None:
                continue
            row["decisions"] += 1
            c = race.observations[i]
            side = abs(c.instruments[1] * 4)
            if c.speed > 12 and side > c.speed * 0.105:
                if slides[i] is None:
                    slides[i] = (race.elapsed, row["contacts"] + row["walls"])
                    row["slides"] += 1
            elif slides[i] is not None and side < max(1, c.speed) * 0.06:
                since, hits = slides[i]
                if (
                    c.speed > 12
                    and race.elapsed - since < 1
                    and hits == row["contacts"] + row["walls"]
                ):
                    row["caught"] += 1
                slides[i] = None
            if slides[i] is not None:
                row["slide_s"] += DECISION_TICKS * DT
        if race.ticks % 3600 == 1:
            path.with_suffix(".progress").write_text(
                f"{race.elapsed:.0f}s {sum(t.laps for t in race.timers)} laps"
            )
    for i, row in enumerate(drivers):
        timer = race.timers[i]
        if timer.laps > len(row["times"]):
            row["times"].append(timer.last)
        row.update(
            laps=timer.laps,
            crash=int(i in race.crashes),
            time=race.finish[i] or 145.0 * laps,
            reason=race.reasons[i],
            position=race.order.index(i) + 1,
        )
        row["reward"] = reward(row, laps)
    result = {
        "entries": entries,
        "drivers": drivers,
        "contacts": race.contacts,
        "invalid": race.invalid,
        "passes": len(race.passes),
        "seconds": time.monotonic() - start,
    }
    write_json(path, result)
    return result


def update(theta, pairs, rate):
    """Antithetic estimate of the per-driver expected return gradient."""
    changes = []
    for seed, positive, negative in pairs:
        advantage = np.array(
            [
                a["reward"] - b["reward"]
                for a, b in zip(positive["drivers"], negative["drivers"], strict=True)
            ]
        )
        # Bound the influence of an isolated crash in a small batch.
        changes.append(noise(seed) * np.tanh(advantage[:, None, None] / 1.5))
    return np.clip(theta + rate * np.mean(changes, axis=0), -1.5, 1.5).astype("f")


def train(folder, workers, rates, seed=198912, pairs=5, laps=2):
    folder.mkdir(parents=True, exist_ok=True)
    rounds = len(rates)
    spec = {
        "seed": seed,
        "rounds": rounds,
        "steering_rates": list(rates),
        "pairs": pairs,
        "laps": laps,
        "wall_rule": WALL_RULE,
        "model": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
    }
    config = folder / "config.json"
    if config.exists():
        previous = json.loads(config.read_text())
        # An existing schedule can be extended without changing any old race.
        old_rounds = previous.pop("rounds")
        old_rates = previous.pop("steering_rates", [1.0] * old_rounds)
        if previous != {
            k: v for k, v in spec.items() if k not in ("rounds", "steering_rates")
        } or old_rates != list(rates[:old_rounds]):
            raise ValueError(
                "Choose a separate output directory for this training configuration"
            )
    write_json(config, spec)
    theta = np.zeros(SHAPE, "f")
    total = np.zeros(SIZE, int)
    crashes = np.zeros(SIZE, int)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for epoch in range(rounds):
            seeds = range(seed + epoch * pairs, seed + (epoch + 1) * pairs)
            jobs = [
                (
                    folder / f"race-{s}-{sign:+d}.json",
                    lineup(s),
                    theta + sign * noise(s),
                    laps,
                    rates[epoch],
                )
                for s in seeds
                for sign in (1, -1)
            ]
            print(f"Round {epoch + 1} / {rounds} starting", flush=True)
            results = list(pool.map(rollout, jobs))
            for race in results:
                total += [d["laps"] for d in race["drivers"]]
                crashes += [d["crash"] for d in race["drivers"]]
            theta = update(
                theta, zip(seeds, results[::2], results[1::2], strict=True), 0.50
            )
            np.save(folder / f"round-{epoch + 1}.npy", theta)
            print(
                f"Round {epoch + 1}: {total.min()}-{total.max()} laps per driver, "
                f"{crashes.sum()} crashes, {sum(r['passes'] for r in results)} passes",
                flush=True,
            )
    return theta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument(
        "--rates",
        type=float,
        nargs="+",
        choices=(1, 2),
        default=[STEERING_RATE] * 5,
        help="Steering rate for each 20-lap round",
    )
    args = parser.parse_args()
    train(args.folder, args.workers, args.rates)
