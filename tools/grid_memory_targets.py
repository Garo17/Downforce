"""Chronological practice labels for the DF-89 recurrent networks."""

import numpy as np

from downforce.grid_senses import INPUTS


def targets(x, action):
    """Forecast at most 12 decisions (0.4 s). Discard the last 12 of each split."""

    def sensor(key):
        return x[..., INPUTS.index(key)]

    if action.shape != (*x.shape[:2], 9):
        raise ValueError("Recollect practice with the signed duel gap for each driver")
    gas, brake, steer, shift, line, lane, pressure, _ = action[..., :8].transpose(
        2, 0, 1
    )
    rival_gap = action[..., 8]

    def soon(values, n):
        return np.roll(values, -n, axis=0)

    # Sharpen sparse shift labels by including the approach to the shift.
    shifts = sum((1 - t / 7) * soon(shift, t) for t in range(7))
    peak_brake = np.maximum.reduce([soon(brake, t) for t in range(1, 7)])
    braking = peak_brake - brake
    response = np.abs(soon(steer, 3) - steer)
    # Learn the decision to take a line, including the run up to a duel.
    attack = np.maximum.reduce([soon(lane, t) > 0 for t in range(13)])
    defend = np.maximum.reduce([soon(lane, t) < 0 for t in range(13)])
    # How much of the available grip the driver uses on corner exit.
    risk = soon(gas, 3) * np.minimum(
        1, abs(soon(sensor("lat_g"), 3)) * 2 + sensor("slip")
    )
    # Predict spacing in traffic. No leader corresponds to free air.
    gap = soon(sensor("front_distance"), 12) * 50
    spacing = np.where(gap > 0, np.clip((gap - 5) / 20, 0, 1), 1)

    # A duel can end with either car in front. Follow the original rival
    # until lane release, even if a different car becomes the nearest leader.
    attacking = lane > 0
    abandon = attacking & (rival_gap > 0) & ~soon(attacking, 1)
    for _ in range(11):
        abandon |= attacking & soon(abandon, 1)

    # Require both a traffic threat and strong braking. A routine braking
    # zone with an empty road must never teach emergency intervention.
    ttc = sensor("time_to_collision") * 5
    margin = sensor("braking_margin") * 50
    threat = np.minimum((1.6 - ttc) / 1.2, (4 - margin) / 8)
    hard_braking = (np.maximum(peak_brake, brake) - 0.45) / 0.5
    emergency = (
        (sensor("front_distance") > 0) * threat.clip(0, 1) * hard_braking.clip(0, 1)
    )

    # Separate steering build-up from unwinding or a quick correction.
    # Scale by typical changes in the teacher's commands over 100 ms.
    build = np.abs(soon(steer, 3)) - np.abs(steer)
    aggression = np.where(build > 0.005, (build / 0.16).clip(0, 1), 0.5)

    speed = sensor("speed") * 80
    sliding = (speed > 12) & (np.abs(sensor("side_speed") * 4) > 0.105 * speed)
    recovering = sliding.copy()
    for t in range(1, 13):
        recovering[t:] |= sliding[:-t]
    opening = soon(gas, 3) - gas
    recovery = np.where(recovering & (opening > 0), (opening / 0.08).clip(0, 1), 0.5)
    entry_speed = soon(sensor("speed"), 12).clip(0, 1)
    return np.stack(
        (
            gas,
            brake,
            steer,
            shifts.clip(-1, 1),
            soon(line, 3) / 5,
            braking.clip(0, 1),
            response.clip(0, 1),
            attack,
            defend,
            risk * (1 - pressure),
            spacing,
            abandon,
            emergency,
            aggression,
            recovery,
            entry_speed,
        ),
        axis=-1,
    ).astype("f")
