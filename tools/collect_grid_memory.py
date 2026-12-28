"""Collect delayed, chronological practice data from the individual DF-89 teachers."""

import argparse
import sys
from math import remainder
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import ENTRIES, GridRace
from downforce.grid_memory import Memory, load_base, load_readout
from downforce.grid_policy import DECISION_TICKS, DT, REFERENCE_MS
from downforce.grid_senses import INPUTS, Sensors
from downforce.track import Track


class Teacher(Memory):
    def step(self, rows, active):
        self.sample = rows
        self.plans = super().step(rows, active)
        return self.plans


def collect(output, laps=3, *, teacher=None, seed=None, observation_ms=None):
    order = (
        ENTRIES
        if seed is None
        else tuple(map(int, np.random.default_rng(seed).permutation(ENTRIES)))
    )
    race = GridRace(
        Track(CIRCUIT),
        laps=laps,
        recurrent=False,
        entries=order,
        observation_ms=observation_ms,
    )
    sensors = Sensors(race.road)
    if teacher is not None:
        path = teacher / "grid_memory.npz"
        base = load_base(path)
        params = load_readout(base, path, teacher / "grid_reinforced.npz")
        race.sensors = sensors
        race.memory = Teacher(params=params)
    rows, labels, plans = [], [], []
    while not race.finished and race.elapsed < 150 * laps:
        gear = [car.gear for car in race.cars]
        previous = [p.offset for p in race.pilots]
        for _ in range(DECISION_TICKS):
            race.step()
        if race.retired or race.invalid:
            raise RuntimeError(f"Practice interrupted at {race.elapsed:.2f}s")
        field = race.observations
        if race.memory:
            sample = race.memory.sample
            plans.append(
                np.asarray(race.memory.plans, dtype="f")[:, : params["bias"].shape[1]]
            )
        else:
            sample = sensors.read(field, race.pilots, race.active, fields=race.fields)
        actions = []
        for i, p in enumerate(race.pilots):
            sample[i][INPUTS.index("line")] = previous[i] / 5
            actions.append(
                (
                    *p.command,
                    race.cars[i].gear - gear[i],
                    p.offset,
                    p.lane,
                    p.check,
                    p.queue,
                    remainder(
                        race.fields[i].cars[race.duels[i]].progress - field[i].progress,
                        race.distance,
                    )
                    if i in race.duels
                    else 0.0,
                )
            )
        rows.append(np.asarray(sample, dtype="f"))
        labels.append(actions)
        if len(rows) % 900 == 0:
            print(f"{race.elapsed:.0f} s, {len(race.passes)} passes", flush=True)
    if not race.finished:
        raise RuntimeError("Practice timed out")
    lengths = [int(t / (DT * DECISION_TICKS)) for t in race.finish]
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        output,
        inputs=INPUTS,
        x=np.asarray(rows, dtype="f"),
        y=np.asarray(labels, dtype="f"),
        lengths=lengths,
        order=order,
        delay_ticks=[p.delay_ticks for p in race.pilots],
        **({"plans": np.asarray(plans, dtype="f")} if plans else {}),
    )
    print(f"Collected {sum(lengths)} decisions for {len(lengths)} drivers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--laps", type=int, default=3)
    parser.add_argument(
        "--teacher",
        type=Path,
        help="Folder containing a previous GRU and optional RL update",
    )
    parser.add_argument("--seed", type=int, help="Shuffle the practice grid")
    parser.add_argument(
        "--observation-ms",
        type=int,
        choices=(REFERENCE_MS,),
        help="Use the fixed 100 ms reference delay",
    )
    args = parser.parse_args()
    collect(
        args.output,
        args.laps,
        teacher=args.teacher,
        seed=args.seed,
        observation_ms=args.observation_ms,
    )
