"""Train each Adelaide driver's controls from that entry's own practice laps."""

import argparse
import os
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from math import ceil
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from downforce import driver_variation, grid_pedals, neural
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import ENTRIES, SIZE, GridRace
from downforce.grid_policy import (
    DECISION_TICKS,
    DRIVERS,
    MAX_DELAY_TICKS,
    PEDAL_HIDDEN,
    STEERING_HIDDEN,
    DriverNet,
    Pilot,
    load_drivers,
)
from downforce.track import Track

MAX_DELAY_FRAMES = ceil(MAX_DELAY_TICKS / DECISION_TICKS)
CORRECTION_STRENGTH = 0.05


def practice(*, entries=None, seed=None, observation_ms=None):
    """Pair each student's delayed view with its teacher's current command."""
    race = GridRace(Track(CIRCUIT), observation_ms=0, personal=False, entries=entries)
    learners = [
        Pilot(
            race.road,
            i,
            personal=False,
            observation_ms=observation_ms,
            variation_seed=driver_variation.driver_seed(seed, i),
        )
        for i in range(SIZE)
    ]
    traffic = deque(maxlen=MAX_DELAY_FRAMES + 1)
    rows = [[] for _ in learners]
    while not race.finished and race.elapsed < 450:
        race.step()
        tick = race.ticks - 1
        if tick % DECISION_TICKS:
            continue
        traffic.appendleft([(p.lane, p.queue, p.check) for p in race.pilots])
        for i, student in enumerate(learners):
            delay = student.delay_ticks
            if tick < delay or race.finish[i] is not None:
                continue
            # Traffic changes only at decisions. Use the last decision at
            # or before the physics tick visible to this student.
            frame = ceil(delay / DECISION_TICKS)
            student.lane, student.queue, student.check = traffic[frame][i]
            student.ticks = tick
            pedals, wheel = student.inputs(race.snapshot_at(delay)[i])
            inputs = grid_pedals.encode(
                *pedals, redline_speeds=race.cars[i].REDLINE_SPEED
            )
            rows[i].append((*inputs, *wheel, *race.pilots[i].command))
    if race.retired or race.invalid or not race.finished:
        raise RuntimeError(f"Incomplete practice data at {race.elapsed:.2f}s")
    return [np.asarray(row, dtype="f") for row in rows]


def forward(params, x):
    w, b, v, c, u, d = params
    first = np.maximum(0, x @ w + b)
    second = np.maximum(0, first @ v + c)
    return first, second @ u + d


def widen(base, x, commands, rng, epochs, strength):
    """Train the added ReLU units on errors in the original driver's commands."""
    w, b, v, c, u, d = base
    first, raw = forward(base, x)
    n = commands.shape[1]
    # Keep the original saturation margins at full braking and throttle.
    target = commands - raw[:, :n].clip(-1 if n == 1 else 0, 1)
    # The new second layer can use all first-layer features. The original
    # path stays fixed so the driver retains its behaviour away from practice.
    a = (rng.standard_normal(w.shape) / np.sqrt(len(w))).astype("f")
    bias = 0.05 - x.mean(axis=0) @ a
    h = np.column_stack((first, np.maximum(0, x @ a + bias)))
    k = (rng.standard_normal((h.shape[1], len(c))) / np.sqrt(h.shape[1])).astype("f")
    offset = 0.05 - h.mean(axis=0) @ k
    out = np.zeros((len(c), n), "f")
    params = (a, bias, k, offset, out)
    m = [np.zeros_like(p) for p in params]
    s = [np.zeros_like(p) for p in params]
    step = 0
    for epoch in range(epochs):
        rate = 0.002 if epoch < 0.75 * epochs else 0.0004
        order = rng.permutation(len(x))
        for start in range(0, len(order), 512):
            idx = order[start : start + 512]
            batch = x[idx]
            added = np.maximum(0, batch @ a + bias)
            h = np.column_stack((first[idx], added))
            second = np.maximum(0, h @ k + offset)
            error = (second @ out - target[idx]) / len(idx)
            dk = (error @ out.T) * (second > 0)
            da = (dk @ k[len(b) :].T) * (added > 0)
            grads = (batch.T @ da, da.sum(0), h.T @ dk, dk.sum(0), second.T @ error)
            step += 1
            alpha = rate * np.sqrt(1 - 0.999**step) / (1 - 0.9**step)
            for p, mean, square, grad in zip(params, m, s, grads, strict=True):
                mean *= 0.9
                mean += 0.1 * grad
                square *= 0.999
                square += 0.001 * grad**2
                p -= alpha * mean / (np.sqrt(square) + 1e-8)

    # Pack the two paths into the ordinary dense layers used by the game.
    # Only the first output of the shared wheel model controls steering.
    correction = np.zeros_like(u)
    correction[:, :n] = strength * out
    return (
        np.column_stack((w, a)),
        np.concatenate((b, bias)),
        np.column_stack((np.vstack((v, np.zeros_like(v))), k)),
        np.concatenate((c, offset)),
        np.vstack((u, correction)),
        d,
    )


def fit_car(job):
    number, data, test, teacher, epochs, strength, brake_gain = job
    rng = np.random.default_rng([1989, number])
    shifts, *pedals = teacher.pedals
    models, errors = [], []
    for base, inputs, outputs, hidden in (
        (pedals, slice(0, 20), slice(26, 28), PEDAL_HIDDEN),
        (teacher.steering, slice(20, 26), slice(28, 29), STEERING_HIDDEN),
    ):
        if (2 * len(base[1]), 2 * len(base[3])) != hidden:
            raise ValueError(
                "Use the original 48/48 and 40/32 control networks as teachers"
            )
        trained = widen(base, data[:, inputs], data[:, outputs], rng, epochs, strength)
        if base is pedals:
            # Calibrate the brake readout after fitting, before scoring. Keep
            # the throttle, brake bias, shift logic and physical limits intact.
            trained[4][:, 1] *= brake_gain
        models.append(trained)
        target = test[:, outputs]
        n = target.shape[1]
        for weights in (base, trained):
            _, raw = forward(weights, test[:, inputs])
            prediction = raw[:, :n].clip(-1 if n == 1 else 0, 1)
            errors.append(float(np.mean((prediction - target) ** 2, dtype=float)))
    print(
        f"#{number:02} trained on {len(data)} decisions, tested on {len(test)}",
        flush=True,
    )
    return DriverNet((shifts, *models[0]), models[1]), errors


def train(
    rows,
    output=DRIVERS,
    strength=CORRECTION_STRENGTH,
    *,
    teacher=None,
    validation=None,
    epochs=24,
    workers=1,
    brake_gains=None,
    reduce=(),
):
    if epochs < 1 or not 0 < strength <= 1:
        raise ValueError("Expected positive epochs and a correction strength in (0, 1]")
    if validation is None:
        # Leave a full observation interval before the held-out final third.
        splits = [len(r) * 2 // 3 for r in rows]
        validation = [r[i:] for r, i in zip(rows, splits, strict=True)]
        rows = [r[: i - MAX_DELAY_FRAMES] for r, i in zip(rows, splits, strict=True)]
    if (
        len(rows) != SIZE
        or len(validation) != SIZE
        or any(
            r.ndim != 2 or r.shape[1] != 29 or not len(r) or not np.isfinite(r).all()
            for r in (*rows, *validation)
        )
    ):
        raise ValueError("Expected finite practice examples for every driver")
    numbers = range(7, 7 + SIZE)
    if not set(reduce).issubset(numbers):
        raise ValueError("Expected reduced correction car numbers from 7 to 32")
    brake_gains = brake_gains or {}
    if any(
        i not in numbers or not np.isfinite(gain) or gain <= 0
        for i, gain in brake_gains.items()
    ):
        raise ValueError("Expected a car number from 7 to 32 and a positive brake gain")
    if teacher:
        teachers = load_drivers(teacher)
    else:
        shared = DriverNet(grid_pedals.weights(), neural.weights())
        teachers = dict.fromkeys(numbers, shared)
    jobs = [
        (
            i,
            rows[i - 7],
            validation[i - 7],
            teachers[i],
            epochs,
            strength / 2 if i in reduce else strength,
            brake_gains.get(i, 1.0),
        )
        for i in numbers
    ]
    if workers == 1:
        results = list(map(fit_car, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(fit_car, jobs))
    models, errors = zip(*results, strict=True)
    scores = np.array(errors).reshape(SIZE, 2, 2)
    for label, values in zip(
        ("Pedals", "Steering"), scores.swapaxes(0, 1), strict=True
    ):
        before, after = np.sqrt(values.mean(axis=0))
        improved = np.count_nonzero(values[:, 1] < values[:, 0])
        print(
            f"{label} held-out RMSE {before:.6f} to {after:.6f}, {improved}/{SIZE} improved"
        )
    arrays = {"numbers": np.array(numbers)}
    for key, nets in zip(("p", "s"), zip(*models, strict=True), strict=True):
        for j, layers in enumerate(zip(*nets, strict=True)):
            arrays[f"{key}{j}"] = np.stack(layers)
    if not all(np.isfinite(a).all() for a in arrays.values()):
        raise ValueError("Non-finite trained weights")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output, **arrays)
    return scores


def read_practice(paths):
    rows = [[] for _ in range(SIZE)]
    for path in paths:
        with np.load(path, allow_pickle=False) as data:
            for i, driver in enumerate(rows, start=7):
                driver.append(data[str(i)])
    return [np.concatenate(driver) for driver in rows]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record", type=Path, help="Save a three-lap practice race and exit"
    )
    parser.add_argument(
        "--seed", type=int, help="Shuffle the recorded grid and reaction delays"
    )
    parser.add_argument(
        "--observation-ms",
        type=int,
        choices=(100,),
        help="Use the fixed reference delay when recording",
    )
    parser.add_argument(
        "--teacher", type=Path, help="Original per-car grid_drivers.npz"
    )
    parser.add_argument(
        "--practice", nargs="+", type=Path, help="Recorded practice races"
    )
    parser.add_argument(
        "--validation", type=Path, help="Separate practice race for testing"
    )
    parser.add_argument("--output", type=Path, default=DRIVERS)
    parser.add_argument("--strength", type=float, default=CORRECTION_STRENGTH)
    parser.add_argument(
        "--reduce",
        type=int,
        nargs="+",
        default=[],
        metavar="CAR",
        help="Halve the learned correction for the specified car numbers",
    )
    parser.add_argument(
        "--brake-gain",
        nargs=2,
        action="append",
        default=[],
        metavar=("CAR", "GAIN"),
        help="Apply a driver's calibrated brake output gain before validation",
    )
    parser.add_argument("--epochs", type=int, default=24)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.record:
        entries = ENTRIES
        if args.seed is not None:
            entries = tuple(
                map(int, np.random.default_rng(args.seed).permutation(ENTRIES))
            )
        rows = practice(
            entries=entries, seed=args.seed, observation_ms=args.observation_ms
        )
        args.record.parent.mkdir(parents=True, exist_ok=True)
        np.savez(args.record, **{str(i): row for i, row in enumerate(rows, start=7)})
        print(f"Recorded {sum(map(len, rows))} decisions for {len(rows)} drivers")
        sys.exit(0)
    if args.seed is not None or args.observation_ms is not None:
        parser.error("Use --record when setting the practice seed or delay")
    if (
        args.validation
        and args.practice
        and args.validation.resolve() in {p.resolve() for p in args.practice}
    ):
        parser.error("Exclude the validation race from practice")
    train(
        read_practice(args.practice) if args.practice else practice(),
        args.output,
        args.strength,
        teacher=args.teacher,
        validation=read_practice([args.validation]) if args.validation else None,
        epochs=args.epochs,
        workers=args.workers,
        brake_gains={int(i): float(gain) for i, gain in args.brake_gain},
        reduce=args.reduce,
    )
