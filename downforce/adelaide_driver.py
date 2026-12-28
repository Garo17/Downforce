"""Dry, solo V10 driver for Adelaide's original clockwise GP layout."""

from pathlib import Path

import numpy as np

from . import driver_variation
from .neural import Driver, clip, predict

MODEL = Path(__file__).with_name("data") / "adelaide_v10.npz"
# Turn centres in metres from the original line. Positive offsets point right.
TURNS = (
    196,
    226,
    344,
    651,
    807,
    956,
    1231,
    1319,
    1437,
    1793,
    2711,
    2868,
    2956,
    3083,
    3294,
    3451,
)


def supports(track):
    return (
        track.adelaide and not track.reverse and track.route[0] == tuple(track._base[0])
    )


def profile(road, plan, ceiling=78):
    """Build a continuous racing line and propagate each braking zone upstream."""
    if (
        plan.shape != (len(TURNS), 5)
        or not np.isfinite(plan).all()
        or (plan[:, :2] <= 0).any()
    ):
        raise ValueError("Invalid Adelaide V10 plan")
    lateral, decel, approach, apex, exit_line = plan.T
    n = road.n
    s = np.arange(n)
    dx, dy = np.asarray(road.tangent).T
    angle = np.arctan2(dy, dx)
    turn = np.roll(angle, -7) - np.roll(angle, 7)
    curve = np.abs(np.arctan2(np.sin(turn), np.cos(turn))) / 14
    points = np.asarray(road.points)
    ds = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1)
    # Select the nearest turn, wrapping the long run back to Senna.
    centres = np.asarray(TURNS)
    gaps = np.diff(np.r_[centres, centres[0] + n])
    zone = np.searchsorted(centres + gaps / 2, s) % len(TURNS)
    speed2 = (lateral[zone] / np.maximum(curve, lateral[zone] / ceiling**2)).tolist()
    braking = (2 * decel[zone] * ds).tolist()
    for i in reversed(range(-n, n)):
        speed2[i] = min(speed2[i], speed2[(i + 1) % n] + braking[i])

    # Keep the knots in order even through the closely spaced Senna chicane.
    width = np.minimum(60, gaps * 0.40)
    knots = np.column_stack((centres - np.roll(width, 1), centres, centres + width))
    offsets = np.column_stack((approach, apex, exit_line))
    lane = np.interp(s, knots.ravel(), offsets.ravel(), period=n)
    return np.sqrt(speed2).tolist(), lane.tolist()


class AdelaideDriver(Driver):
    """Use the general neural steering policy with a learned corner plan."""

    model = MODEL
    ceiling = 78
    throttle = (0, 0.62, 0.80, 1, 1, 1)
    lateral_cut = 0.45
    max_brake = 0.65
    upshift = 0.96
    downshift = 0.82
    preview = 7
    gas_gain = 0.15
    brake_gain = 0.125
    gas_rate = 0.10
    brake_rate = 0.14

    def __init__(self, road, plan=None, *, variation_seed=None):
        if not supports(road.track):
            raise ValueError("Select the clockwise 1995 Adelaide circuit")
        if plan is None:
            with np.load(self.model, allow_pickle=False) as data:
                plan = data["plan"]
        super().__init__(road, variation_seed=variation_seed)
        self.targets, self.offsets = profile(road, plan, self.ceiling)

    def _traffic(self, car, other, j):
        # A solo car uses the network's lane input to aim for its next apex.
        return self.offsets[j], 0.0

    def controls(self, car):
        if self.ticks % 4 == 0:
            v, g = car.speed, car.gear
            if g + 1 in car.REDLINE_SPEED and v > car.REDLINE_SPEED[g] * self.upshift:
                car.shift(1)
            elif g > 1 and v < car.REDLINE_SPEED[g - 1] * self.downshift:
                car.shift(-1)
            inputs = self.policy_inputs(car, None)
            _, _, steer = predict(inputs)
            load = inputs[4]
            diff = self.targets[(self.index + self.preview) % self.road.n] - v
            gas = clip(0.13 + self.gas_gain * diff, 0, self.throttle[g])
            gas *= max(0.32, 1 - self.lateral_cut * load)
            brake = clip(-self.brake_gain * diff, 0, self.max_brake)
            self.command = driver_variation.command(self.variation_seed, self.ticks, (gas, brake, steer))
        self.ticks += 1
        gas, brake, steer = self.command
        self.gas += self.gas_rate * (gas - self.gas)
        self.brake += self.brake_rate * (brake - self.brake)
        self.steer += 0.09 * (steer - self.steer)
        return self.gas, self.brake, self.steer
