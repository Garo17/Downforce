"""Pneumatic feeds above the 1989 pit box and the four moving gun lines."""

from math import cos, pi, sin

import numpy as np

from .vehicle import Car

# The paired reels stay on the tool wall. Each light tubular arm carries
# one drop short of the car and a second one clear across the pit box.
# In the Jerez overhead view both spars sit just ahead of the axle
# they serve. The hose hangs to one side of the kneeling mechanic.
BOOMS = (Car.FRONT + 0.46, -Car.REAR + 0.45)
DROP = 3.10
HEIGHT = 2.90


def boom(m, x):
    """Extension, compression strut, feed from the drum and brass unions."""
    steel, brass, rubber = 0x384553, 0xD7A34B, 0x191C22
    z = HEIGHT + 0.115
    m.rod((x, -4.19, 2.28), (x, -4.19, z + 0.04), 0.034, steel, caps=True)
    m.rod((x, -4.19, z), (x, DROP + 0.06, z), 0.022, steel, caps=True)
    m.rod((x, -4.19, 2.32), (x, -2.55, z), 0.014, steel)
    m.rod((x, -3.644, 2.11), (x, -3.644, z), 0.014, rubber)
    # Take the far feed over the box on clips. The unsupported lengths
    # dip under their own weight between the saddles.
    spans = 4
    for k in range(spans + 1):
        y = -DROP + 2 * DROP * k / spans
        m.rod((x, y - 0.039, z), (x, y + 0.039, z), 0.033, 0x98A2AA, caps=True)
        if k == spans:
            break
        start = (x, y, z - 0.014)
        for j in range(1, 7):
            t = j / 6
            end = (x, y + 2 * DROP / spans * t, z - 0.014 - 0.43 * t * (1 - t))
            m.rod(start, end, 0.011, rubber, n=6)
            start = end
    for y in (-DROP, DROP):
        m.rod((x, y - 0.054, z), (x, y + 0.054, z), 0.029, rubber, caps=True)
        m.rod((x, y, z), (x, y, HEIGHT), 0.017, steel, caps=True)
        m.rod((x, y, HEIGHT + 0.065), (x, y, HEIGHT), 0.023, brass, caps=True)


def hose_links(outlet, corner, phase, stand, joints, retry):
    """Run down the open stance, over the slab and up behind the heels.

    Use the current boot and knee centres to guide the low part. A travelling
    bend lags each lunge up the free span as the drum takes up slack. Sample
    by phase so seeking backwards in a replay gives the same pose.
    """
    axle = corner // 2
    side = -1 if corner % 2 else 1
    end = side * (BOOMS[axle] - (Car.FRONT if not axle else -Car.REAR))
    x, y, z = outlet
    knee = sum(joints[s + "_shin"][0, 3] for s in ("left", "right")) * 0.5
    heels = sum(joints[s + "_shoe"][0, 3] for s in ("left", "right")) * 0.5
    toe = heels
    # On the diagonal pair the remover steps across the line. The front
    # loop stays down at the hub, the rear one comes away with the tool.
    pull = 0
    crossing = (phase - 0.24) / 0.026
    if abs(crossing) < 1 and corner in (1, 2):
        travel = 0.5 + 0.5 * cos(pi * crossing)
        if corner == 1:
            toe -= 0.096 * travel
            pull = 0.156 * travel
        else:
            pull = -0.156 * travel
    floor = 0.018
    h = z - floor
    wrist = x + (knee - x) * (0.24 + 0.56 * stand + 0.5 * retry)
    bow = (0.155 + 0.135 * retry) * stand
    guide = 0.28 * knee + 0.72 * toe
    run = y - 0.15 + pull
    bend = -2.52 - 0.53 * stand
    points = np.empty((17, 3))
    points[:8] = (
        outlet,
        (wrist, y + bow + 0.5 * pull, z - 0.26 * h),
        (guide, y + 0.14 * stand - 0.012 + 0.92 * pull, z - 0.56 * h),
        (0.5 * (guide + toe), run + 0.125, floor + 0.19 * h),
        (toe, run + 0.074, floor + 0.044 * h),
        (toe, run, floor),
        (0.5 * (heels + toe), run + (bend - run) * 0.53, floor),
        (heels, bend, floor),
    )
    # A small sweep onto the concrete eases the turn into the drop.
    swing = 0.0
    for start, direction in ((-0.128, 1), (0.239, -1), (0.732, 1), (1.205, -1)):
        t = (phase - start - corner * 0.005) / 0.22
        if 0 < t < 1:
            swing = direction * sin(2 * pi * t) * sin(pi * t)
    sweep = -2.94 - 0.40 * stand + 0.083 * swing
    reach = end * (0.53 + 0.14 * stand)
    points[8:12] = (
        (heels + 0.18 * reach, bend + (sweep - bend) * 0.5, floor),
        (heels + 0.47 * reach, sweep + 0.073, 0.038),
        (heels + 0.75 * reach, sweep + 0.018, 0.118),
        (heels + 0.92 * reach, sweep, 0.254),
    )
    for i, u in enumerate((0.092, 0.25, 0.48, 0.74, 1), 12):
        sway = sin(pi * u) * swing
        # The line trails the operator. Keep a hanging bow at rest,
        # with more slack when he stands up beside the supply.
        bow = (0.105 + 0.086 * stand) * sin(pi * u)
        points[i] = (
            (1 - u) * (heels + reach) + u * end + side * (0.096 * sway - bow),
            (1 - u) * sweep - u * DROP - 0.096 * sway - 0.48 * bow,
            0.254 + u * (HEIGHT - 0.254),
        )
    # A transverse basis referenced to X stays continuous even when the
    # upper hose hangs plumb. Only the local Z axis of a link is scaled.
    span = np.diff(points, axis=0)
    radial = np.column_stack((np.zeros(16), span[:, 2], -span[:, 1]))
    radial /= np.linalg.norm(radial, axis=1)[:, None]
    links = np.tile(np.eye(4), (16, 1, 1))
    links[:, :3, 0] = radial
    links[:, :3, 1] = np.cross(span / np.linalg.norm(span, axis=1)[:, None], radial)
    links[:, :3, 2] = span
    links[:, :3, 3] = points[:-1]
    return links
