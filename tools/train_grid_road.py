"""Distil the DF-89 corner plans and car-following examples into a spatial net."""

import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import AttackDriver, Driver1989
from downforce.grid_policy import MODEL, RoadFeatures, hidden
from downforce.neural import DT, Road
from downforce.track import Track


def following(s, push):
    """Fit local traffic neurons to the teacher's unsaturated brake demand."""
    rng = np.random.default_rng(1989)
    samples = rng.uniform([0, -10, -2.5, 0, 0], [55, 15, 0, 90, 1], (64, 5))
    samples[:, 4] = samples[:, 4].round()
    gap, closing, decel, speed, paired = samples.T
    x = np.column_stack((np.ones_like(gap), samples, speed * paired))
    s = s[:, None]
    short = (s > 270) & (s < 570) & (paired == 0)
    room = np.where(short, 7.8, 8.2)
    delay = np.where(short, 0.055, np.where((s > 1490) & (s < 1860), 0.06, 0.12))
    pressure = (
        closing - 0.75 * (gap - room - delay * speed) - 0.08 * 9.81 * decel
    ) * 0.15
    pressure -= push * 0.08 * ((s > 300) & (s < 3100) & (paired == 0))
    return np.linalg.lstsq(x, pressure.T, rcond=None)[0].T


def demonstration(reference, driver, push):
    """Free, queued and two-wide targets, sampled at every road station."""
    s = np.arange(driver.road.n)
    line = np.asarray(driver.offsets)
    outside = np.minimum(line, np.where((400 <= s) & (s < 780), -2.4, -2.65))
    inside = np.maximum(line, np.where((400 <= s) & (s < 780), 2.3, 1.85))
    outside[3100:] = np.minimum(line[3100:], -3.45)
    inside[3100:] = np.maximum(line, 1.85 - np.maximum(0, s - 3460) * 0.009)[3100:]
    bend = np.zeros(len(s))
    for apex, cut, span in (
        (196, -1.60, 20),
        (226, 1.75, 20),
        (1231, -1.65, 45),
        (1319, 1.45, 45),
        (1793, 1.80, 45),
    ):
        bend += push * cut * np.clip(1.5 * (1 - abs(s - apex) / span), 0, 1)
    speed = np.array(driver.targets)
    for apex in (651, 1437):
        start = apex - 120
        speed += 0.6 * push * np.clip(np.minimum(s - start, apex + 15 - s) / 25, 0, 1)
    speed = np.roll(speed, -driver.preview)
    follow = (s < 1100) & ((s <= 270) | (s >= 570))
    correction = np.where(
        follow & (s >= 260), np.roll(reference.targets, -driver.preview) - speed, 0
    )
    # Offset labels refer to the sample ahead of the car.
    queued = np.where(s < 1100, reference.offsets - line, 0)
    exit_push = np.zeros(len(s))
    if push > 0.5:
        for apex in (651, 807, 956, 1437, 2711, 3451):
            exit_push[apex : apex + 11] = push
    return np.column_stack(
        (
            outside,
            line + bend,
            inside,
            queued,
            speed,
            correction,
            exit_push,
            following(s, push),
            58 - speed,
            np.where((s >= 470) & (s <= 740), 1, -1),
        )
    )


def train():
    road = Road(Track(CIRCUIT))
    reference, attack = Driver1989(road), AttackDriver(road)
    examples, style = [], []
    for k, push in enumerate((1.0, 0.30, 0.70, 0.95, 0.55, 0.12)):
        driver = attack if k % 3 == 0 else reference
        examples.append(demonstration(reference, driver, push))
        style.append(
            (
                driver is attack,
                1 - 0.04 * (k % 3),
                (15, 22)[k % 2] * DT,
                driver.gas_rate,
                driver.brake_rate,
            )
        )
    # A least-squares fit of the output layer with local Gaussian units.
    # The circular basis makes station zero continuous with the pit straight.
    n, units = road.n, road.n // 3
    centres, h = hidden(n, units)
    layer = np.zeros((n, units))
    np.put_along_axis(layer, centres, h, axis=1)
    labels = np.stack(examples, axis=1).reshape(n, -1)
    fit = np.linalg.solve(layer.T @ layer, layer.T @ labels)
    rmse = np.sqrt(np.mean((layer @ fit - labels) ** 2, axis=0)).reshape(len(style), -1)
    gap = np.arange(101)
    gate = np.linalg.lstsq(
        np.column_stack((np.ones_like(gap), gap)), 55 - gap, rcond=None
    )[0]
    # Aggressive three-lap calibration. Keep the full corner pace and leave
    # extra steering grip specifically on the approach to Wakefield.
    fields = RoadFeatures._fields
    gains = np.ones((3, len(fields)))
    gains[0, fields.index("exit_push")] = 0.70
    gains[0, fields.index("acceleration")] = 1.6
    gains[1:, fields.index("speed")] = 1.0, 0.91
    np.savez_compressed(
        MODEL,
        samples=n,
        spatial=fit.reshape(units, len(style), -1).astype("f"),
        gate=gate,
        style=style,
        gains=gains,
    )
    print(
        f"Max style RMSE: line {rmse[:, 1].max():.4f} m, speed {rmse[:, 4].max():.4f} m/s"
    )


if __name__ == "__main__":
    train()
