"""Carry two loose slicks between a parked trolley and the garage apron.

All motion is local to the trolley, with +Y along the bed. A return visit
starts with the top tyre of the pile, reversing the order of the delivery.
"""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from math import pi, remainder, sin, tau

from . import garage_mesh as cart
from . import pedestrian_mesh as people
from . import tyre_lift
from .crew_motion import ease
from .drink_handover import _mix

_FEET = cart.LOAD_Y + 0.74
STACK_Y = _FEET + 0.70
_STACK = {"front_slick": 0.15, "rear_slick": 0.50}


@dataclass(frozen=True, slots=True)
class Transfer:
    collect: bool
    beats: tuple[float, ...]

    @property
    def end(self):
        return self.beats[-1]

    def phase(self, t):
        """Fractional beat from the start of the trip, including the approach."""
        k = bisect_right(self.beats, t) - 1
        if k < 0 or k == len(self.beats) - 1:
            return k
        return k + (t - self.beats[k]) / (self.beats[k + 1] - self.beats[k])


def plan(rng, start, collect):
    """Independent pace, footwork, grip, lifting and settling times per visit."""
    between = rng.uniform

    def walk():
        step = between(0.43, 0.61)
        across = between(0.85, 1.13)
        return [step, across, step, between(1.63, 2.04), step, across, step]

    def carry(front):
        # Crouch and grip, raise clear, pivot, lower, release.
        effort = 1 if front else 1.13
        return [
            between(0.63, 1.01),
            effort * between(0.72, 1.12),
            between(1.18, 1.59),
            effort * between(0.80, 1.21),
            between(0.62, 0.98),
        ]

    durations = [
        between(0.38, 0.64),
        *walk(),
        *carry(not collect),
        between(1.21, 2.25),
        *carry(collect),
        *walk(),
        between(0.44, 0.71),
    ]
    return Transfer(collect, tuple(accumulate(durations, initial=start)))


def _handle(bones, variant, clock, free):
    """Let go of the push bar or take it again without changing the stance."""
    rest = people.pose(variant, "fan", 0, 0, clock)
    size = people._LOOKS[variant].size
    for name in ("torso", "head"):
        bones[name] = _mix(bones[name], rest[name], free)
    for prefix, side in cart._SIDES:
        # Ease from the trolley's cached breathing cycle into the exact
        # planted pose used for the first step around the handle.
        for leg in ("thigh", "shin"):
            name = prefix + leg
            bones[name] = _mix(bones[name], rest[name], free)
        wrist = prefix + "hand"
        hand = _mix(bones[wrist], rest[wrist], free)
        hand[1, 3] -= 0.08 * sin(pi * free)
        hand[2, 3] += 0.066 * sin(pi * free)
        bend = ((0.18 + 0.11 * free) * side, -0.53 - 0.27 * free, -1.0 + 0.28 * free)
        cart._arm(bones, size, prefix, side, hand, bend)


def _walk(variant, clock, side, beat, facing, returning, *, distance=_FEET):
    """Step out past the handles, follow the clear side, then step in at the toe."""
    start, finish = (distance, 0) if returning else (0, distance)
    edge = side * 0.83
    path = ((0, start), (edge, start), (edge, finish), (0, finish))
    angles = (
        facing if returning else 0,
        -side * pi / 2,
        -side * pi if returning else 0,
        side * pi / 2,
        0 if returning else facing,
    )
    k = int(beat)
    t = beat - k
    i = k // 2
    x, y = path[i]
    yaw = angles[i + 1]
    if k % 2 == 0:
        turn = remainder(yaw - angles[i], tau)
        yaw = angles[i] + turn * people._smooth(t)
        body = people.pose(
            variant, "fan", 0, 0, clock, yaw=0.21 * turn * sin(t * pi), pivot=(turn, t)
        )
    else:
        # Integrate a short acceleration and braking ramp for planted steps.
        ramp = 0.22
        tail = min(t, 1 - t)
        motion = min(1, tail / ramp)
        fraction = (tail * tail / (2 * ramp) if tail < ramp else tail - ramp / 2) / (
            1 - ramp
        )
        u = fraction if t < 0.5 else 1 - fraction
        dx, dy = path[i + 1][0] - x, path[i + 1][1] - y
        x, y = x + dx * u, y + dy * u
        body = people.pose(
            variant, "fan", u * (abs(dx) + abs(dy)), motion, clock, pitch=-0.16 * motion
        )
    return cart._placed((x, y, 0), yaw=yaw), body


def _carry(variant, clock, side, name, beat, collect, floor):
    """The tyre's transform follows the same rotating grip as both gloves."""
    start, end = (0, -side * pi) if collect else (-side * pi, 0)
    yaw = start
    pivot = None
    if 2 <= beat < 3:
        pivot = (end - start, beat - 2)
        yaw += (end - start) * people._smooth(beat - 2)
    elif beat >= 3:
        yaw = end
    frame = cart._placed((0, _FEET, 0), yaw=yaw)
    on_apron = collect if beat < 3 else not collect
    reach = STACK_Y - _FEET if on_apron else _FEET - cart.LOAD_Y
    height = _STACK[name] + floor if on_apron else cart.LOAD[name]
    grip = min(1, beat, 5 - beat)
    lift = max(0, min(1, beat - 1, 4 - beat))
    body, centre = tyre_lift.pose(
        variant, clock, name == "front_slick", reach, height, grip, lift, pivot=pivot
    )
    wheel = frame @ cart._placed(centre, yaw=pi, pitch=pi / 2)
    return frame, body, wheel


def stack(floor):
    return {
        name: cart._placed((0, STACK_Y, floor + z), yaw=pi, pitch=pi / 2)
        for name, z in _STACK.items()
    }


def handle(bones, variant, clock, side, beat, collect, floor):
    """Modify just the mechanic and slicks. The parked frame and casters stay put."""
    ground = stack(floor)
    first, second = (
        ("rear_slick", "front_slick") if collect else ("front_slick", "rear_slick")
    )
    if (beat < 13) == collect:
        bones[first] = ground[first]
    if (beat < 19) == collect:
        bones[second] = ground[second]
    if beat < 1 or beat >= 26:
        _handle(bones, variant, clock, ease(min(beat, 27 - beat), 0, 1))
        return

    source, dest = (0, -side * pi) if collect else (-side * pi, 0)
    if beat < 8:
        frame, body = _walk(variant, clock, side, beat - 1, source, False)
    elif beat < 13:
        frame, body, bones[first] = _carry(
            variant, clock, side, first, beat - 8, collect, floor
        )
    elif beat < 14:
        # Turn empty-handed for the next one.
        turn = source - dest
        angle = dest + turn * people._smooth(beat - 13)
        frame = cart._placed((0, _FEET, 0), yaw=angle)
        body = people.pose(variant, "fan", 0, 0, clock, pivot=(turn, beat - 13))
    elif beat < 19:
        frame, body, bones[second] = _carry(
            variant, clock, side, second, beat - 14, collect, floor
        )
    else:
        frame, body = _walk(variant, clock, side, beat - 19, dest, True)
    for name, local in body.items():
        bones[name] = frame @ local
