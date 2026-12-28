"""Animation curves in each performer's own 24 fps clock, before the camera cut."""

import numpy as np
from grid_detail import head_frame, smooth


def _beat(f, a, b, c, d):
    return smooth(f, a, b) * (1 - smooth(f, c, d))


def _expression(name, f):
    # A look anticipates each nod. The eyebrow leads the cheek and lip
    # movement, then relaxes while the smile is still being held.
    if name == "blue":
        smile = (
            -0.50 + 1.16 * _beat(f, 16, 34, 44, 69) + 0.49 * _beat(f, 84, 100, 118, 138)
        )
        brow = 0.67 * _beat(f, 11, 21, 26, 37) + 0.35 * _beat(f, 81, 93, 99, 113)
        corner = 0.56 * _beat(f, 23, 30, 34, 54)
        look = 0.62 * _beat(f, 9, 12, 17, 30) - 0.63 * _beat(f, 51, 54, 65, 73)
        look -= 0.46 * _beat(f, 90, 93, 99, 115) - 0.75 * _beat(f, 138, 142, 153, 168)
        down = 0.59 * _beat(f, 48, 53, 67, 77)
    elif name == "amber":
        # Catch the grandstand, smile through the wave, then glance at the car.
        smile = -.34 + .94 * _beat(f, 17, 39, 66, 89) + .44 * _beat(f, 94, 109, 117, 136)
        brow = .66 * _beat(f, 11, 25, 34, 49) + .40 * _beat(f, 64, 70, 77, 87)
        corner = .42 * _beat(f, 32, 42, 56, 69) - .27 * _beat(f, 82, 92, 104, 120)
        look = .68 * _beat(f, 6, 13, 20, 34) - .62 * _beat(f, 73, 83, 107, 123)
        look += .59 * _beat(f, 135, 141, 149, 163)
        down = .56 * _beat(f, 83, 93, 108, 118)
    elif name == "pearl":
        # Catch the camera as the hand rises to the waist, then look to the driver.
        smile = 0.74 * _beat(f, 8, 35, 61, 84) + 0.32 * _beat(f, 96, 110, 117, 130)
        brow = 0.54 * _beat(f, 7, 15, 22, 39) + 0.29 * _beat(f, 81, 92, 101, 122)
        corner = 0.58 * _beat(f, 24, 43, 59, 77)
        look = 0.66 * _beat(f, 3, 9, 28, 49) - 0.68 * _beat(f, 76, 80, 104, 122)
        look += 0.59 * _beat(f, 136, 142, 153, 166)
        down = 0.57 * _beat(f, 80, 88, 102, 116)
    elif name == "red":
        smile = (
            -0.42 + 0.52 * _beat(f, 12, 27, 37, 58) + 1.14 * _beat(f, 74, 92, 109, 131)
        )
        brow = 0.40 * _beat(f, 9, 15, 18, 28) + 0.81 * _beat(f, 65, 73, 80, 94)
        corner = 0.94 * _beat(f, 68, 80, 85, 102) - 0.32 * _beat(f, 107, 116, 120, 131)
        look = -0.69 * _beat(f, 14, 18, 26, 36) + 0.33 * _beat(f, 62, 65, 69, 77)
        look -= 0.79 * _beat(f, 77, 81, 109, 116) + 0.55 * _beat(f, 137, 140, 151, 166)
        down = 0.37 * _beat(f, 46, 49, 54, 60) + 0.55 * _beat(f, 112, 116, 123, 131)
    else:
        smile = (
            -0.59
            + 0.57 * _beat(f, 39, 58, 72, 92)
            + 1.07 * _beat(f, 103, 119, 130, 146)
        )
        brow = 0.51 * _beat(f, 34, 42, 48, 61) + 0.73 * _beat(f, 98, 108, 113, 125)
        corner = 0.56 * _beat(f, 49, 61, 68, 85) + 0.49 * _beat(f, 111, 119, 122, 135)
        look = -0.63 * _beat(f, 32, 36, 42, 57) + 0.81 * _beat(f, 90, 94, 113, 120)
        look += 0.32 * _beat(f, 119, 121, 128, 133) - 0.74 * _beat(
            f, 138, 142, 152, 167
        )
        down = 0.52 * _beat(f, 81, 85, 90, 96)
    down += 0.86 * _beat(f, 137, 144, 159, 177)
    brow += 0.29 * _beat(f, 135, 143, 148, 158)
    smile += 0.27 * _beat(f, 168, 183, 191, 211)
    return np.column_stack((smile, brow, corner)), np.column_stack(
        (np.maximum(0, look), np.maximum(0, -look), down)
    )


def _follow(target, frequencies, damping):
    # Damped spring per mode. Substeps keep the short curls stable even
    # when head direction changes rapidly during the turn off the grid.
    omega = 2 * np.pi * np.asarray(frequencies)
    state = target[0].copy()
    velocity = np.zeros(3)
    result = np.empty_like(target)
    dt = 1 / (24 * 6)
    for i, goal in enumerate(target):
        for _ in range(6):
            velocity += dt * (
                omega**2 * (goal - state) - 2 * damping * omega * velocity
            )
            state += dt * velocity
        result[i] = state
    return result


def _hair_motion(name, heads, turns):
    # Evaluate a point high on the skull in world space. Measure acceleration
    # there, including the turn applied by GridWalk outside the armature.
    centre, axes = head_frame(name)
    pivot = (centre + 15 * axes[:, 2]) / 100
    turn = np.tile(np.eye(3), (len(heads), 1, 1))
    turn[:, 0, 0] = turn[:, 1, 1] = np.cos(turns)
    turn[:, 1, 0] = np.sin(turns)
    turn[:, 0, 1] = -np.sin(turns)
    world = turn @ heads
    orientation = world[:, :, :3] @ axes
    point = world @ np.append(pivot, 1)
    accel = np.gradient(np.gradient(point, axis=0), axis=0) * 24**2
    lateral, depth, height = np.einsum("nij,ni->nj", orientation, accel).T
    yaw = np.unwrap(np.arctan2(orientation[:, 1, 0], orientation[:, 0, 0]))
    speed = 24 * np.gradient(yaw)
    freq, damping, phase = {
        "amber": ((1.43, 2.64, 1.95), 0.46, 1.21),
        "blue": ((1.55, 2.6, 1.98), 0.49, 0.5),
        "07": ((2.45, 3.35, 2.72), 0.42, 1.8),
        "red": ((2.05, 3.11, 2.34), 0.48, 3.2),
        "pearl": ((1.84, 2.87, 2.21), 0.52, 2.45),
    }[name]
    # A soft irregular crosswind moves the ends between steps. Direction
    # changes and heel strikes dominate once the walk starts.
    t = np.arange(len(heads)) / 24
    breeze = 0.32 * np.sin(4.1 * t + phase) + 0.18 * np.sin(7.6 * t - phase)
    sway = breeze - 0.24 * lateral + 0.15 * speed
    bounce = 0.16 * np.sin(t * 7.1 + phase) - 0.28 * height - 0.10 * depth
    twist = (
        0.19 * np.sin(5.2 * t + phase) - 0.52 * speed - 0.032 * np.gradient(speed) * 24
    )
    # Propagate a fraction of each bend into the next section. Progressively
    # softer springs give the tips a delayed reversal after each heel strike.
    target = np.column_stack((sway, bounce, twist))
    previous = np.tanh(target)
    curves = []
    for s in np.linspace(0, 1, 5):
        flutter = np.sin(12.4 * t + phase - 2.8 * s) * np.sin(3.2 * t + phase)
        goal = np.tanh(target + s * flutter[:, None] * (.12, .08, -.14))
        previous = _follow(
            .65 * goal + .35 * previous,
            np.asarray(freq) * (1.65 - .89 * s),
            damping + .19 * (1 - s),
        )
        curves.append(previous)
    return np.clip(np.stack(curves, axis=1), -1.2, 1.2).astype("f4")


def perform(name, heads, turns, blinks):
    f = np.arange(len(heads)) + 1
    face, eyes = _expression(name, f)
    # Brief lid closure with a softer release, and a slight narrowing
    # of the eyes at the peak of each smile. Never slide a shut iris.
    narrow = 0.16 * np.maximum(0, face[:, 0])
    lids = narrow + (1 - narrow) * np.clip(blinks, 0, 1) ** 1.55
    eyes *= (1 - lids[:, None]) ** 2
    follow = _hair_motion(name, heads, turns)
    acting = np.stack((face, eyes, follow[:, 2]), axis=1).astype("f4")
    return acting, lids.astype("f4"), follow
