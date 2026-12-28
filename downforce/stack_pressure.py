"""Visits on foot to the exposed valve of a pair of stacked slicks."""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from math import asin, atan2, pi, sin

import numpy as np

from . import garage_mesh as cart
from . import pedestrian_mesh as people
from . import pressure_gauge, tyre_delivery, tyre_lift, wheel_1989_mesh
from .car_mesh import tyre_half_width
from .crew_motion import ease
from .drink_handover import _mix
from .pressure import cold_psi
from .scene3d import rotation


@dataclass(frozen=True, slots=True)
class Visit:
    # Seconds from the start of the empty trolley's return leg.
    times: tuple[float, ...]
    psi: float
    twist: float

    def phase(self, elapsed):
        k = bisect_right(self.times, elapsed) - 1
        if k < 0 or k == len(self.times) - 1:
            return None
        return k + (elapsed - self.times[k]) / (self.times[k + 1] - self.times[k])


def plan(rng, leg, distance):
    between = rng.uniform

    def walk():
        step = between(0.37, 0.56)
        across = between(0.76, 1.02)
        along = 0.22 + (distance + tyre_delivery._FEET) / between(1.17, 1.62)
        return [step, across, step, along, step, across, step]

    def dock():
        return [between(0.42, 0.64), between(0.4, 0.68), between(0.54, 0.81)]

    # Equal timestamps skip the optional second application of the gauge.
    retry = (
        [between(0.67, 1.03), between(0.55, 1.45)] if rng.random() < 0.36 else [0, 0]
    )
    bend = [
        between(0.85, 1.28),
        between(0.39, 0.66),
        between(0.88, 2.36),
        *retry,
        between(0.38, 0.67),
        between(0.78, 1.19),
        between(0.52, 1.86),
        between(0.45, 0.85),
    ]
    start = leg.duration + between(1.15, 6.5)
    times = tuple(
        accumulate([*dock(), *walk(), *bend, *walk(), *dock()], initial=start)
    )
    return Visit(times, cold_psi(rng.randrange(3))[2], between(-0.47, 0.47))


def _carry(body, clock):
    """Keep the gauge upright with a little swing at the hip."""
    sway = sin(clock * 3.1)
    gauge = rotation(-0.17, y=0.13, x=0.12 + 0.06 * sway)
    gauge[:3, 3] = body["torso"][:3, 3] + (0.224, 0.18 + 0.024 * sway, -0.075)
    return gauge


def _grasp(body, size, gauge, grip=1.0, lean=0.0):
    wrist = gauge @ rotation(y=pi / 2)
    wrist[:3, 3] += gauge[:3, :3] @ (0.033, -0.019, 0.103)
    if grip < 1:
        wrist = _mix(body["right_hand"], wrist, grip)
        wrist[0, 3] += 0.052 * sin(grip * pi)
    cart._arm(
        body,
        size,
        "right_",
        1,
        wrist,
        (0.29 + 0.56 * lean, -0.80 + 0.55 * lean, -0.72 + 0.65 * lean),
    )


def _dock(bones, variant, clock, beat):
    """Reach down from the bar, lift the chuck clear, draw back to the hip."""
    tyre_delivery._handle(bones, variant, clock, ease(beat, 0, 1))
    if beat <= 1:
        return
    grip = ease(beat, 1, 2)
    gauge = _mix(bones["gauge"], _carry(bones, clock), ease(beat, 2.26, 3))
    gauge[2, 3] += 0.054 * ease(beat, 2, 2.32) * ease(beat, 3, 2.42)
    look = grip * ease(beat, 3, 2)
    # Lean in from the hips so the taller mechanics can reach the holder.
    size = people._LOOKS[variant].size
    torso = bones["torso"]
    bones["torso"] = torso @ rotation(x=-0.21 * look)
    delta = bones["torso"][:3, :3] - torso[:3, :3]
    for name in ("left_upper_arm", "left_forearm", "left_hand"):
        bones[name][:3, 3] += delta @ size.shoulder(-1)
    bones["head"] = bones["head"] @ rotation(-0.28 * look, x=-0.74 * look)
    bones["head"][:3, 3] += delta @ size.neck
    _grasp(bones, size, gauge, grip)
    bones["gauge"] = gauge
    bones["needle"] = gauge @ pressure_gauge.needle_pose(0)


def _socket(variant, rear, twist):
    """Seat the chuck on the actual angled valve between two spokes."""
    number = cart.RIM_NUMBERS[variant % len(cart.RIM_NUMBERS)]
    rim = wheel_1989_mesh.rim_for(number)
    _, shoulder, tip = wheel_1989_mesh.valve(rim, tyre_half_width(False, True))
    axis = rear[:3, :3] @ np.subtract(tip, shoulder)
    axis /= np.linalg.norm(axis)
    seat = rotation(y=atan2(axis[0], axis[2]), x=-asin(axis[1])) @ rotation(twist)
    seat[:3, 3] = rear[:3, 3] + rear[:3, :3] @ tip - 0.006 * axis
    return seat


def _inspect(visit, variant, clock, beat, rear):
    size = people._LOOKS[variant].size
    body = people.pose(variant, "fan", 0, 0, clock)
    carry = _carry(body, clock)
    seat = _socket(variant, rear, visit.twist)
    lean = ease(beat, 10, 11) * ease(beat, 17, 16)
    raising = ease(beat, 16, 17) * ease(beat, 19, 18)
    reseat = sin(pi * (beat - 13)) ** 2 if 13 < beat < 14 else 0
    contact = ease(beat, 11, 12) * ease(beat, 16, 15)
    # Rest the free glove on the sidewall while pressing the chuck down.
    torso = body["torso"]
    hips = torso[:3, 3] + (0, -0.048 * lean, -0.202 * lean * size.leg)
    pitch = atan2(torso[2, 1], torso[2, 2]) - lean * (0.93 + 0.05 * contact)
    tyre_lift.bend(body, size, hips, pitch, lean)
    head = rotation(-0.13 * raising, x=-0.79 * lean - 0.57 * raising + 0.11 * reseat)
    head[:3, 3] = hips + body["torso"][:3, :3] @ size.neck
    body["head"] = head
    left = cart._placed(rear[:3, 3] + (-0.205, -0.175, 0.250), pitch=-0.07)
    hand = _mix(body["left_hand"], left, lean)
    hand[2, 3] += 0.11 * sin(pi * lean)
    cart._arm(
        body,
        size,
        "left_",
        -1,
        hand,
        (-0.29 - 0.46 * lean, -0.80 + 0.45 * lean, -0.72 + 0.68 * lean),
    )

    # Withdraw on the stem axis before straightening up to read the dial.
    seat[:3, 3] += seat[:3, 2] * (0.123 * (1 - contact) + 0.059 * reseat)
    reading = cart._placed(
        (0.112, 0.358, hips[2] + 0.113), yaw=visit.twist * 0.65, pitch=-0.12
    )
    gauge = _mix(_mix(carry, reading, raising), seat, lean)
    gauge[2, 3] += 0.145 * sin(pi * lean)
    _grasp(body, size, gauge, lean=lean)
    # A hold gauge retains the reading until the mechanic clears it.
    value = visit.psi / 40 * ease(beat, 11.96, 12.17) * ease(beat, 18.62, 18.19)
    value *= 1 - ease(reseat, 0.23, 0.65)
    body["gauge"] = gauge
    body["needle"] = gauge @ pressure_gauge.needle_pose(value)
    return body


def handle(bones, variant, clock, side, visit, beat, mark, rear):
    """Leave the empty trolley parked at home while the mechanic walks back."""
    if beat < 3 or beat >= 26:
        _dock(bones, variant, clock, min(beat, 29 - beat))
        return
    stance = mark @ cart._placed((0, tyre_delivery._FEET, 0))
    if 10 <= beat < 19:
        frame = stance
        body = _inspect(visit, variant, clock, beat, rear)
    else:
        returning = beat >= 19
        distance = float(stance[1, 3])
        frame, body = tyre_delivery._walk(
            variant,
            clock,
            side,
            beat - (19 if returning else 3),
            0,
            returning,
            distance=distance,
        )
        # Blend the two apron slopes from the trolley to the original delivery mark.
        weight = float(frame[1, 3]) / distance
        level = _mix(rotation(), stance, weight)
        frame[1, 3] = 0
        frame = level @ frame
        gauge = _carry(body, clock)
        _grasp(body, people._LOOKS[variant].size, gauge)
        body["gauge"] = gauge
        body["needle"] = gauge @ pressure_gauge.needle_pose(0)
    for name, local in body.items():
        bones[name] = frame @ local
