"""Adelaide pit signallers. +Y reaches over the wall, +X faces approaching cars.

Feet stay on the pit-side step. One hand braces the handle while the other
works across the trays. Both hands follow the handle over the wall.
"""

from dataclasses import replace
from functools import lru_cache
from math import cos, pi, sin, tau
from random import Random
from typing import NamedTuple

from . import crew_heads, crew_mesh, crew_rig
from .car_1989_mesh import GOLD, NAVY, _number
from .crew_motion import _at, ease
from .human_mesh import INK, IVORY, Shoes, Uniform
from .pit_board_mesh import HAND_SPACING, ROWS
from .scene3d import rotation
from .trackside_idle import idle


class Motion(NamedTuple):
    amount: float  # Swing out over the wall
    lift: float  # Tip the trays upright
    grasp: float  # Return the working hand to the handle
    work: float  # Seat the cards in successive rows
    look: float  # Look from the approaching car to the trays
    elapsed: float


@lru_cache(maxsize=26)
def _style(index):
    # Local, repeatable biases keep the same operator in every camera.
    rng = Random(1989 + index)
    return (
        rng.uniform(-0.045, 0.045),  # Grip height
        rng.uniform(-0.036, 0.018),  # Reach
        rng.uniform(0.14, 0.27),  # Face angle to the straight
        rng.uniform(-0.055, 0.045),  # Droop at the far end
        rng.uniform(0, tau),
    )


def _board(index, approach, motion):
    height, reach, angle, droop, phase = _style(index)
    t = motion.elapsed
    swing = ease(motion.amount, 0.13, 1)
    down = 1 - motion.lift
    # Small, uncorrelated corrections under the weight of the extended frame.
    sway = sin(2.1 * t + phase)
    settle = cos(3.7 * t - phase)
    yaw = pi / 2 + swing * (angle - pi / 2 + 0.024 * sway)
    tilt = (1.32 + 0.10 * sin(phase)) * down
    roll = swing * (droop + 0.015 * settle + 0.008 * sway)
    frame = rotation(approach * yaw, y=-approach * tilt, x=roll)
    # Lift the near end first so even a low, drooping frame clears the steel rail.
    raised = 0.20 * ease(motion.lift, 0, 0.78)
    frame[:3, 3] = (
        approach * 0.12 * down + swing * 0.018 * sway,
        0.45 - 0.055 * down + swing * (0.31 + reach + 0.009 * settle),
        1.06 + height + raised + swing * (0.07 + 0.013 * sway),
    )
    return frame, yaw, tilt, roll


def _working_hand(frame, approach, work):
    # Slide a card home, lift the glove clear of the rail and press the next
    # row. All contacts are in tray coordinates, even on a reversed circuit.
    _, ahead, behind, laps = ROWS
    row = ahead + (behind - ahead) * ease(work, 0.23, 0.46)
    row += (laps - behind) * ease(work, 0.66, 0.91)
    slide = sin(tau * work)
    depth = 0.08 + 0.075 * slide**2
    return (frame @ (approach * depth, 0.64 + 0.10 * slide, row, 1))[:3]


def pose(index, approach, motion, *, attention=None):
    """Solve body, gloves and rigid frame together in station coordinates."""
    frame, angle, tilt, roll = _board(index, approach, motion)
    amount, _, grasp, work, look, elapsed = motion
    wait = (1 - grasp) * (1 - ease(work, 0, 0.23))
    rest = idle(f"board/{index}", elapsed)
    bend = ease(work, 0, 0.46) * (1 - grasp)
    hips = (
        wait * rest.shift - approach * 0.048 * bend,
        0.055 * bend,
        0.90 - 0.030 * amount,
    )
    lean = 0.16 + 0.36 * amount + 0.22 * bend + wait * rest.lean
    twist = approach * (0.31 * bend - 0.08 * amount)
    yaw = approach * (-0.99 + 2.10 * look) + 0.12 * cos(_style(index)[-1])
    pitch = -0.10 - (0.47 + 0.29 * work) * look * (1 - grasp)
    # Glance back into the garage or down at the trays between passes.
    glance = wait * rest.strength
    yaw += (
        wait * 0.6 * rest.yaw
        + approach * glance * (1.47, 0.84, 0, 0.3, 0.93, 0)[rest.gesture]
    )
    pitch += wait * rest.pitch - 0.47 * glance * (rest.gesture in (1, 4))
    if attention is not None and (attention.weight or attention.flinch):
        # Looking down helps seat a card. Keep the tray and both grip targets
        # in place even if a nearby incident draws the operator's attention.
        editing = (1 - grasp) * ease(work, 0, 0.45)
        focus = attention.weight * (1 - 0.74 * editing * (1 - attention.alert))
        yaw += focus * (attention.yaw - yaw)
        pitch += focus * (attention.pitch - pitch)
        brace = attention.flinch * (1 - 0.74 * amount)
        inspection = (0.10, 0.04, -0.06, 0.09, -0.07, 0.07)[attention.style]
        lean += inspection * attention.alert * (1 - amount) - 0.19 * brace
        hips = hips[0], hips[1] - 0.037 * brace, hips[2] - 0.026 * brace
        pitch -= (0.09 + 0.034 * attention.style) * attention.flinch
    listen = glance if rest.gesture == 0 and index % 5 != 4 else 0
    hands, wrists, feet = [], [], []
    for side in (-1, 1):
        feet.append(_at(side * 0.205, -0.054 + 0.117 * side, yaw=-side * 0.24))
        upper = side == -approach
        handle = frame[:3, 3] + (0.5 if upper else -0.5) * HAND_SPACING * frame[:3, 2]
        free = 1 - grasp if upper else 0
        # Follow the tilted bar but keep the knuckles facing the wall as it swings.
        wrist = rotation(approach * angle, y=-approach * tilt * (1 - free), x=roll)
        wrist @= rotation(
            side * (0.63 - 1.77 * free) - approach * angle, x=-0.43 * free
        )
        palm = handle - 0.028 * wrist[:3, 1]
        if free:
            palm += free * (_working_hand(frame, approach, work) - palm)
            palm[2] += 0.14 * sin(pi * free)
            if listen:
                chin = hips + rotation(twist, x=-lean)[:3, :3] @ crew_rig.STANDARD.neck
                ear = chin + rotation(yaw, x=pitch)[:3, :3] @ (side * 0.165, 0, 0.114)
                palm += listen * (ear - palm)
                palm[0] += side * 0.115 * sin(pi * listen)
                wrist = rotation(
                    -1.14 * side * (1 - listen),
                    side * 1.43 * listen,
                    -0.43 + 0.71 * listen,
                )
        hands.append(palm)
        wrists.append(wrist[:3, :3])
    bones = crew_rig.pose(
        "operator",
        hips,
        lean,
        yaw,
        pitch,
        feet,
        hands,
        twist=twist,
        wrists=wrists,
    )
    return bones, frame


def operator(index, colour, accent):
    """Build the independent limbs and numbered kit for car 07 + index."""
    role = ("chief", "gun", "carrier", "jack")[index % 4]
    head = replace(
        crew_heads.profile(role, colour, accent),
        sunglasses=index % 3 == 0,
        cap=(1, 0, -1, 1, 0)[index % 5],
        headset=index % 5 != 4,
    )
    clothes = Uniform(colour, accent, shoes=Shoes(stripe=colour, heel=accent))

    def insignia(m):
        # Match the slanted car numbers. Keep the Wren wordmark on its own kit.
        if (colour, accent) == (NAVY, GOLD):
            crew_mesh._branding(m)
        else:
            _number(
                m,
                index + 7,
                lambda u, v: (-u * 0.099, -0.145, 0.403 + v * 0.08),
                INK,
                (0, -1, 0),
            )
        m.box((-0.076, 0.146, 0.403), (0.08, 0.005, 0.065), INK, 0.08)
        _number(
            m,
            index + 7,
            lambda u, v: (-0.076 + u * 0.062, 0.15, 0.403 + v * 0.05),
            IVORY,
            (0, 1, 0),
        )

    return tuple(crew_rig.parts("operator", head, clothes, insignia).values())
