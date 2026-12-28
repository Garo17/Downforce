"""End-of-walk props and the actions that return the tray and shopper to idle."""

from functools import lru_cache
from math import pi, sin

import numpy as np

from . import drink_handover as hands
from . import pedestrian_mesh as people
from .car_mesh import _Mesh
from .scene3d import rotation

REFILL = 3.25
DISCARD = 1.85
_BIN = (0.24, 0.54, 0.84)


@lru_cache(maxsize=1)
def basket():
    m = _Mesh()
    x, y, z = _BIN
    for a, b, r, colour in (
        (-0.04, 0.09, 0.197, 0x263D3C),
        (0.09, z - 0.04, 0.209, 0x28654E),
        (0.58, 0.63, 0.211, 0xF5D35B),
        (z - 0.045, z, 0.22, 0xC7C4AC),
        (z, z + 0.002, 0.185, 0x182325),
    ):
        m.rod((x, y, a), (x, y, b), r, colour, n=16, caps=True)
    return m.finish()


@lru_cache(maxsize=1)
def cooler():
    """A red and white insulated drinks cart. The origin is its front cup slot."""
    m = _Mesh()
    for x in (-0.245, 0.245):
        for y in (0.098, 0.315):
            m.rod((x, y, -1.27), (x, y, -0.43), 0.025, 0x9AABA8, n=6)
    # Recess the body so the tray can swing past it during a turn.
    # The pickup ledge projects above the tray, at the seller's reach.
    m.box((0, 0.21, -0.94), (0.52, 0.30, 0.05), 0x427465)
    m.box((0, 0.21, -0.33), (0.598, 0.31, 0.535), 0xC53832)
    m.box((0, 0.21, -0.16), (0.604, 0.318, 0.055), 0xF5C141)
    m.box((0, 0.21, -0.048), (0.62, 0.33, 0.096), 0xFCF5DD)
    m.box((0, 0.055, -0.008), (0.10, 0.20, 0.019), 0x3A4E4D)
    for i, x in enumerate((-0.212, -0.105, 0, 0.105, 0.212)):
        for row, y in enumerate((0.11, 0.23)):
            if x == 0 and not row:
                continue
            people._drink(
                m,
                x,
                y,
                0,
                (people._GOLD, people._RED, people._TEAL)[(i + row) % 3],
                people._GOLD,
            )
    return m.finish()


def refill(variant, buyer, elapsed, clock):
    """Reach out empty-handed, take a fresh cup, lower it into the tray and regrip."""
    beat = 6 - min(2.4, elapsed)
    vendor, _, cup, _ = hands.pose(variant, buyer, beat, clock)
    if elapsed >= 2.4:
        rest = people.pose(variant, "vendor", 0, 0, clock)
        weight = people._smooth((elapsed - 2.4) / (REFILL - 2.4))
        for key in ("tray", "head"):
            vendor[key] = hands._mix(vendor[key], rest[key], weight)
        size = people._LOOKS[variant].size
        for prefix, side in people._SIDES:
            palm = hands._mix(vendor[prefix + "hand"], rest[prefix + "hand"], weight)
            hands._arm(vendor, size, prefix, side, palm)
        cup = vendor["tray"] @ hands._placed(people.SALE_SLOT)
    return vendor, cup if elapsed >= 1 else None


def discard(variant, elapsed, clock):
    """Release over the opening, then let gravity take the cup past the rim."""
    target = np.array(_BIN) + (0, 0, 0.19)
    up = people._smooth(min(1, elapsed / 0.92))
    down = people._smooth(max(0, (elapsed - 0.92) / (DISCARD - 0.92)))
    pitch = -0.42 * (up - down)
    bones = people.pose(variant, "customer", 0, 0, clock, pitch=pitch)
    cup = bones.pop("drink")
    cup[:3, 3] += up * (target - cup[:3, 3])
    cup[2, 3] += 0.07 * sin(pi * up)
    palm = bones["right_hand"]
    palm[:3, 3] = cup[:3, 3] - people._CUP_HAND
    if elapsed > 0.92:
        released = elapsed - 0.92
        empty = people.pose(variant, "fan", 0, 0, clock, pitch=pitch)
        palm = hands._mix(palm, empty["right_hand"], down)
        bones = empty
        fall = 4.905 * released**2
        if fall > 0.405:
            cup = None
        else:
            cup[2, 3] -= fall
            cup[:3, :3] = rotation(x=0.8 * released)[:3, :3]
    hands._arm(bones, people._LOOKS[variant].size, "right_", 1, palm)
    return bones, cup
