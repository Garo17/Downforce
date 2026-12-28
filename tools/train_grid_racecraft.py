"""Distil the former Adelaide grid's pair decisions into small ReLU networks.

The teacher is only used here. Sweep the track with a bank of traffic probes,
clustering examples where the observed actions agree. Fit the first layer's
axis-aligned margins by active sampling around each cluster. A second ReLU
layer pools margin violations. Least squares learns the final action readout.
"""

import sys
from functools import partial
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from downforce.grid_racecraft import MODEL, _predict


def initiate(s, gap, closing, space, attack):
    return np.select(
        [
            (400 <= s)
            & (s < 585)
            & (gap < 11.5)
            & (closing > 3.2)
            & (space > 18)
            & (attack > 0.5),
            (1320 <= s)
            & (s <= 1332)
            & (gap < 16.5)
            & (closing > 2)
            & (closing <= 3.2)
            & (space > 16)
            & (attack > 0.5),
            (1850 <= s) & (s < 2400) & (gap < 26) & (closing > 1),
            (3300 <= s) & (s < 3390) & (gap < 17) & (closing > 1) & (attack > 0.5),
        ],
        [1, 2, 3, 4],
    )


def continue_pair(mode, s, gap):
    """Label the lane reservation and each driver's individual lift."""
    if mode == 3:
        return (
            (abs(gap) <= 30) & ((s <= 2530) | (abs(gap) <= 7)) & (s <= 2740)
        ).astype(int)
    if mode == 4:
        keep = (abs(gap) <= 36) & ((s <= 3510) | (abs(gap) <= 7)) & (s >= 3200)
        action = np.where(s > 3620, 4, 1)
    else:
        apex = (651, 1437)[mode - 1]
        keep = (gap >= -8) & (gap <= 30) & ((s <= apex - 25) | (gap <= 10))
        keep &= (s <= apex) | (abs(gap) <= 6)
        action = np.select([s > apex + 23, s > apex + 5], [3, 2], default=1)
    return keep * np.where((gap > 0) & (action > 1), action + 3, action)


def margin(matches, inside, outside):
    """Locate the last positive sample, preserving strict inequalities."""
    if matches(outside):
        return None
    while True:
        middle = (inside + outside) / 2
        if middle == inside or middle == outside:
            return inside
        if matches(middle):
            inside = middle
        else:
            outside = middle


def separators(teacher, probes, limits, rows, responses, action):
    """Fit each hidden unit's bias by probing one input at a time."""
    first, last = rows[0], rows[-1]
    anchor = probes[responses == action].mean(axis=0)
    station = (first + last) / 2

    def matches(value):
        return np.array_equal(teacher(value, *probes.T), responses)

    yield 0, -1, margin(matches, first, max(0, first - 1))
    yield 0, 1, margin(matches, last, min(3780, last + 1))
    for j, (low, high) in enumerate(limits):

        def same_action(value, axis=j):
            x = anchor.copy()
            x[axis] = value
            return teacher(station, *x) == action

        yield j + 1, -1, margin(same_action, anchor[j], low)
        yield j + 1, 1, margin(same_action, anchor[j], high)


def fit(teacher, targets, probes, limits):
    stations = np.arange(3781)
    labels = teacher(stations[:, None], *probes.T)
    cuts = np.flatnonzero((labels[1:] != labels[:-1]).any(axis=1)) + 1
    axes = np.eye(probes.shape[1] + 1)
    units, bias, pools = [], [], []
    groups = 0
    inputs, outputs = [], []
    for rows in np.split(stations, cuts):
        responses = labels[rows[0]]
        inputs.append(np.column_stack((np.full(len(probes), rows.mean()), probes)))
        outputs.append(targets[responses])
        for action in np.unique(responses[responses != 0]):
            for axis, sign, edge in separators(
                teacher, probes, limits, rows, responses, action
            ):
                if edge is not None:
                    units.append(axes[axis] * sign)
                    bias.append(-sign * edge)
                    pools.append(groups)
            groups += 1

    w, b = np.array(units).T.copy(), np.array(bias)
    v = -np.eye(groups)[pools]
    activations = np.maximum(0, (np.concatenate(inputs) @ w + b > 0) @ v + 1)
    u = np.linalg.lstsq(activations, np.concatenate(outputs), rcond=None)[0]
    return w, b, v, u.round(12)


def train():
    rng = np.random.default_rng(198907)
    arrays = {}
    for mode in range(5):
        if mode == 0:
            teacher = initiate
            targets = np.eye(5)[:, 1:]
            limits = [(0, 50), (-10, 10), (0, 80), (0, 1)]
            probes = rng.uniform(*np.array(limits).T, (512, 4))
            probes[:, -1] = probes[:, -1].round()
        else:
            teacher = partial(continue_pair, mode)
            targets = np.array(
                [
                    [0, 0, 0],
                    [1, 0, 0],
                    [1, 0, 0.12],
                    [1, 0, 0.23],
                    [1, 0, 0.13],
                    [1, 0.12, 0],
                    [1, 0.23, 0],
                    [1, 0.13, 0],
                ]
            )
            limits = [(-50, 50)]
            probes = np.arange(-50, 51)[:, None]
        head = fit(teacher, targets, probes, limits)
        samples = rng.uniform(
            *np.array([(0, 3780), *limits]).T, (50000, 1 + len(limits))
        )
        if not mode:
            samples[:, -1] = samples[:, -1].round()
        expected = targets[teacher(*samples.T)]
        predicted = _predict(head, samples)
        np.testing.assert_allclose(predicted, expected, atol=1e-6)
        print(
            f"Head {mode}: {len(samples)} validation samples, {head[0].shape[1]} hidden units"
        )
        arrays.update(
            {f"{mode}_{key}": p for key, p in zip(("w", "b", "v", "u"), head)}
        )
    np.savez_compressed(MODEL, **arrays)


if __name__ == "__main__":
    train()
