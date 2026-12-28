"""Adelaide grid policy. Only the sensor geometry and actuator lag are fixed.

The spatial network is a periodic radial basis layer with a shared bank of
centres. Cache its activations for the road samples once, then evaluate the
traffic and control networks on each driver's delayed view of the field.
"""

import math
from functools import lru_cache
from pathlib import Path
from random import Random
from typing import NamedTuple

import numpy as np

from . import driver_variation, grid_pedals, grid_racecraft, grid_senses, neural
from .neural import DT, clip

MODEL = Path(__file__).with_name("data") / "grid_road.npz"
DRIVERS = MODEL.with_name("grid_drivers.npz")
PEDAL_HIDDEN = (96, 96)
STEERING_HIDDEN = (80, 64)
STYLES = 6
DECISION_TICKS = 4
MIN_OBSERVATION_MS, MAX_OBSERVATION_MS = 140, 200
MIN_DELAY_TICKS = math.ceil(MIN_OBSERVATION_MS / (1000 * DT))
MAX_DELAY_TICKS = math.floor(MAX_OBSERVATION_MS / (1000 * DT))
REFERENCE_MS = 100
# Retain the fixed delay for repeatable practice and reference runs.
OBSERVATION_MS = REFERENCE_MS
DELAY_FRAMES = round(OBSERVATION_MS / (1000 * DT * DECISION_TICKS))


class DriverNet(NamedTuple):
    pedals: tuple
    steering: tuple


@lru_cache(maxsize=1)
def drivers():
    """Each entry owns a complete set of control weights, keyed by car number."""
    return load_drivers(DRIVERS)


def load_drivers(path):
    """Load a complete grid, including the smaller practice teachers."""
    with np.load(path, allow_pickle=False) as data:
        numbers = data["numbers"].tolist()
        if sorted(numbers) != list(range(7, 33)):
            raise ValueError("Invalid Adelaide driver numbers")

        def shapes(inputs, hidden, outputs):
            first, second = hidden
            return (
                (inputs, first), (first,), (first, second), (second,),
                (second, outputs), (outputs,),
            )

        def layers(key, expected):
            arrays = []
            for i, shape in enumerate(expected):
                a = data[f"{key}{i}"]
                if a.shape != (len(numbers), *shape) or not np.isfinite(a).all():
                    raise ValueError("Invalid Adelaide driver weights")
                a.flags.writeable = False
                arrays.append(a)
            return zip(*arrays, strict=True)

        # The shared networks are still used by solo and teacher sessions.
        if data["p2"].shape == (len(numbers), 48):
            pedal, steer = (48, 48), (40, 32)
        else:
            pedal, steer = PEDAL_HIDDEN, STEERING_HIDDEN
        pedals = layers("p", ((12, 2, 3), *shapes(20, pedal, 2)))
        steering = layers("s", shapes(6, steer, 3))
        return {
            number: DriverNet(p, s)
            for number, p, s in zip(numbers, pedals, steering, strict=True)
        }


class Observation(NamedTuple):
    """Values copied before any driver acts. No references to moving cars."""

    progress: float
    x: float
    y: float
    heading: float
    vx: float
    vy: float
    speed: float
    yaw_rate: float
    long_g: float
    gear: int
    road_height: float
    instruments: tuple

    @classmethod
    def capture(cls, car, progress, pilot):
        return cls(
            progress,
            car.x,
            car.y,
            car.heading,
            car.vx,
            car.vy,
            car.speed,
            car.yaw_rate,
            car._long_g,
            car.gear,
            car.road_height,
            grid_senses.instruments(car, pilot),
        )


class RoadFeatures(NamedTuple):
    """Spatial network outputs for a driver profile at one road sample."""

    outside: float
    free: float
    inside: float
    queue_offset: float
    speed: float
    queue_speed: float
    exit_push: float
    bias: float
    gap: float
    closing: float
    acceleration: float
    velocity: float
    paired_bias: float
    paired_velocity: float

    def line(self, lane, queue):
        # The pair network requests outside (-1), free (0) or inside (+1).
        return self[1 + lane] + queue * self.queue_offset


def hidden(n, units):
    """Sparse Gaussian activations on a ring, including across the finish line."""
    station = np.arange(n)[:, None] * (units / n)
    centres = np.rint(station).astype(int) + np.arange(-3, 4)
    h = np.exp(-0.5 * ((station - centres) / 0.75) ** 2)
    return centres % units, h / h.sum(axis=1, keepdims=True)


@lru_cache(maxsize=1)
def network(n):
    with np.load(MODEL, allow_pickle=False) as model:
        w, gate, style, gains = (
            model[key] for key in ("spatial", "gate", "style", "gains")
        )
        width = len(RoadFeatures._fields)
        if (
            model["samples"].item() != n
            or w.ndim != 3
            or not 0 < len(w) <= n
            or w.shape[1:] != (STYLES, width + 2)
            or gains.shape != (3, width)
            or gate.shape != (2,)
            or style.shape != (STYLES, 5)
            or not all(np.isfinite(p).all() for p in (w, gate, style, gains))
        ):
            raise ValueError("Invalid Adelaide grid network or circuit")
    centres, h = hidden(n, len(w))
    encoded = np.einsum("ij,ijkl->kil", h, w[centres])
    # The final two binary units gate the corner and tight-turn adjustments.
    features = encoded[..., :width] * gains[0]
    for active, gain in zip(encoded[..., width:].transpose(2, 0, 1), gains[1:]):
        features[active > 0] *= gain
    profiles = tuple(tuple(map(RoadFeatures._make, rows)) for rows in features.tolist())
    return profiles, tuple(gate.tolist()), tuple(map(tuple, style.tolist()))


class Pilot:
    """A numbered driver's controls, racecraft and memory of the racing line."""

    def __init__(self, road, index, *, observation_ms=None, personal=True, variation_seed=None):
        self.road = road
        self.variation_seed = variation_seed
        self.net = (
            drivers()[index + 7]
            if personal
            else DriverNet(grid_pedals.weights(), neural.weights())
        )
        if observation_ms is None:
            # Draw once per entry, independently of grid order and sensor noise.
            # Unseeded practice runs keep a repeatable assignment by car number.
            rng = Random(f"{variation_seed}/{index}/reaction")
            self.delay_ticks = rng.randint(MIN_DELAY_TICKS, MAX_DELAY_TICKS)
        else:
            self.delay_ticks = round(observation_ms / (1000 * DT))
        self.delay = self.delay_ticks * DT
        # Trust longitudinal acceleration over 80% of the delay. Reserve
        # the rest as extra following distance when braking in a pack.
        self.forecast = 0.8 * self.delay
        self.margin = 0.2 * self.delay
        # The entry targets were learned at 100 ms. Allow 1.35 m/s per
        # additional tenth of a second for braking on an older observation.
        extra = max(0.0, self.delay - REFERENCE_MS / 1000)
        self.entry_margin = 1.35 * extra * 10
        self.steer_rate = 0.10 if self.delay else 0.09
        features, self.gate, styles = network(road.n)
        k = index % STYLES
        self.features = features[k]
        attack, self.low_gear, self.reaction, self.gas_rate, self.brake_rate = styles[k]
        self.attack = bool(attack)
        self.index = self.mode = None
        self.limit = None
        self.ticks = self.lane = 0
        self.offset = self.check = self.queue = 0.0
        self.gas = self.brake = self.steer = 0.0
        self.command = (0.0, 0.0, 0.0)
        self.intent = None
        self.blend = 0.0
        self.correction_rate = self.steer_rate
        self.yield_until = self.recover_until = 0
        self.closing_risk = False

    def anticipate(self, intent, speed):
        """Fade in memory after launch. The clutch reaction stays independent."""
        # Regressed pedal values can hover just above zero on a straight.
        # Remove that dead band while preserving full pedal travel.
        self.intent = intent._replace(
            gas=max(0.0, intent.gas - 0.02) / 0.98,
            brake=max(0.0, intent.brake - 0.035) / 0.965,
        )
        self.blend = 0.20 * clip(speed / 15, 0, 1)
        self.correction_rate = self.steer_rate + self.blend * 0.16 * intent.correction

    def challenge_gap(self, gap):
        # A committed driver will consider a slightly longer run at a pass.
        return gap - 4 * self.blend * self.intent.commit if self.intent else gap

    def challenge_inputs(self, mid, gap, closing, space):
        # The station selects a passing zone. Only relative measurements vary.
        gap, closing, space = driver_variation.vary(
            self.variation_seed, self.ticks, "traffic", (gap, closing, space)
        )
        return mid, gap, closing, space, self.attack

    def challenge(self, mid, gap, closing, space):
        return grid_racecraft.challenge(*self.challenge_inputs(mid, gap, closing, space))

    def observe_traffic(self, s, gap, car, ahead, lift):
        # Position-conditioned linear neurons with saturating activations.
        # Pool the predicted following pressure with the pair's yield signal.
        row = self.features[round(s) % self.road.n]
        gap, closing, v, accel, ahead_accel = driver_variation.vary(
            self.variation_seed, self.ticks, "traffic",
            (gap, car.speed - ahead.speed, car.speed, car.long_g, ahead.long_g),
        )
        # Use the same delayed, lane-aware rival as the following network.
        self.closing_risk = gap < 100 and (closing > 1 or ahead_accel < -0.5)
        pressure = (
            row.bias
            + row.closing * self.forecast * accel * 9.81
            - row.gap * self.margin * v
            + row.gap * gap
            + row.closing * closing
            + row.acceleration * min(0, ahead_accel)
            + row.velocity * v
            + abs(self.lane) * (row.paired_bias + row.paired_velocity * v)
        )
        # At launch the car ahead can still look stationary after it has
        # moved. Ease the following response until the queue is up to speed.
        if self.delay:
            pressure *= 0.5 + 0.5 * clip(v / 15, 0, 1)
        if self.intent:
            # Feed the predicted queue spacing back into the following neuron.
            spacing = 5 + 20 * self.intent.gap
            pressure -= row.gap * self.blend * clip(spacing - gap, -1, 1)
        self.check = clip(max(pressure, lift), 0, 1)
        self.queue = clip(self.gate[0] + self.gate[1] * gap, 0, 1) * (
            1 - abs(self.lane)
        )

    def inputs(self, car):
        """Construct both control inputs from a single delayed observation."""
        road = self.road
        i = self.index = road.nearest(car, self.index)
        v = car.speed
        dt = self.delay
        x, y = road.points[i]
        dx, dy = road.tangent[i]
        distance = i + dx * (car.x - x) + dy * (car.y - y) + max(11, 0.70 * v)
        # Anticipate travel using only the velocity and turn rate we saw.
        distance += dt * v
        j = math.floor(distance)
        f = distance - j
        j %= road.n
        # The pair network chooses the line head. The following neuron blends
        # the free and queued predictions for both speed and steering.
        target = self.features[j].line(self.lane, self.queue)
        if self.intent:
            # Stay within the lane allocation when two drivers share a turn.
            adjustment = clip(5 * self.intent.line - target, -0.8, 0.8)
            cover = self.intent.defend * self.lane
            target += self.blend * (adjustment + cover)
        self.offset += clip(target - self.offset, -0.28, 0.28)
        a, b = road.tangent[j]
        x, y = road.points[j]
        x1, y1 = road.points[(j + 1) % road.n]
        aim = math.atan2(
            y + f * (y1 - y) + self.offset * a - car.y - car.vy * dt,
            x + f * (x1 - x) - self.offset * b - car.x - car.vx * dt,
        )
        course = math.atan2(car.vy, car.vx) if v > 5 else car.heading
        error = math.remainder(aim - course - dt * car.yaw_rate, math.tau)
        load = min(1.6, abs(car.yaw_rate * v / 9.81))
        side = car.vy * math.cos(car.heading) - car.vx * math.sin(car.heading)
        here = self.features[(i + round(v * dt)) % road.n]
        delta = (
            here.speed
            + self.queue * here.queue_speed
            - v
            - self.forecast * car.long_g * 9.81
        )
        if self.intent:
            # Fade the margin out on fast sections of the circuit.
            delta -= self.entry_margin * clip((72 - here.speed) / 30, 0, 1)
            delta -= self.blend * 3 * self.intent.brake_lead
            # Compare the driver's desired speed 0.4 s from the observation
            # with the speed change expected over that stretch of road.
            if self.intent.entry_speed > 0:
                ahead = self.features[(i + round(0.4 * v)) % road.n]
                slowdown = self.features[i].speed - ahead.speed
                if slowdown > 1:
                    change = 80 * self.intent.entry_speed - v
                    delta += 0.5 * self.blend * clip(change + slowdown, -2, 2)
            if v > 12 and abs(side) > 0.105 * v:
                self.recover_until = self.ticks + round(0.4 / DT)
        pedals = (
            delta,
            v,
            car.gear,
            load,
            self.attack,
            self.low_gear,
            self.check,
            clip(here.exit_push, 0, 1) * (1 - abs(self.lane)),
            abs(side) / max(1, v),
            self.ticks * DT - self.reaction,
        )
        wheel = (
            2 * math.sin(clip(error, -1.45, 1.45)),
            clip(v / 25 - 1, -1, 1.2),
            clip(delta / 10, -1, 1),
            min(car.gear - 2, 1),
            load,
            self.check,
        )
        return pedals, wheel

    def _decide(self, car, gearbox):
        pedals, wheel = self.inputs(car)
        # Keep the gear selector, style settings and reaction clock exact.
        pedals = driver_variation.vary(
            self.variation_seed, self.ticks, "pedals", pedals, fixed=(2, 4, 5, 9)
        )
        wheel = driver_variation.wheel_inputs(self.variation_seed, self.ticks, wheel)
        plan, mix = self.intent, self.blend
        gas, brake, shift = grid_pedals.predict(
            *pedals,
            params=self.net.pedals,
            redline_speeds=gearbox.REDLINE_SPEED,
            shift_bias=2 * mix * plan.shift if plan else 0.0,
        )
        # A delayed view can request the same change several times before
        # seeing it take effect. Only actuate it from the observed gear.
        if car.gear == gearbox.gear:
            gearbox.shift(shift)
        if not self.delay and shift:
            # The original zero-delay controller saw its shift immediately.
            wheel = (*wheel[:3], min(gearbox.gear - 2, 1), *wheel[4:])
        _, _, steer = neural.predict(wheel, params=self.net.steering)
        if plan:
            # Combine the sequence policy with the driver's instantaneous
            # response. Bound disagreements in states absent from practice.
            gas += mix * clip(plan.gas - gas, -0.4, 0.4)
            gas = clip(gas + mix * plan.risk * (1 - self.check) * 0.12, 0, 1)
            brake += mix * clip(plan.brake - brake, -0.25, 0.25)
            steer += mix * clip(plan.steering - steer, -0.15, 0.15)
            # Urgency can only add braking and cut power. Suppress small
            # residual predictions when simply following another car.
            if self.closing_risk and plan.emergency > 0.15:
                urgency = (plan.emergency - 0.15) / 0.85
                gas *= max(0.0, 1 - 2 * urgency)
                brake = max(brake, urgency)
        gas, brake, steer = driver_variation.command(
            self.variation_seed, self.ticks, (gas, brake, steer)
        )
        if self.limit is not None:
            margin = self.limit - car.speed
            gas = min(gas, max(0, 0.19 + 0.16 * margin))
            brake = max(brake, clip(-0.052 * margin, 0, 0.58))
            if self.limit == 0:
                gas, brake = 0.0, max(0.38, brake)
        return gas, brake, steer

    def controls(self, car, observation):
        if self.ticks % DECISION_TICKS == 0:
            self.command = self._decide(observation, car)
        self.ticks += 1
        gas, brake, steer = self.command
        gas_rate, steer_rate = self.gas_rate, self.correction_rate
        if self.intent:
            # Recovery affects pedal pickup only, never how fast the driver
            # lifts. Turn-in authority ends on unwind or opposite lock.
            if gas > self.gas and self.ticks <= self.recover_until:
                gas_rate *= 1 + 4 * self.blend * (self.intent.throttle_recovery - 0.5)
            if (
                abs(steer) > abs(self.steer)
                and steer * self.steer >= 0
                and (abs(observation.yaw_rate) < 0.1 or steer * observation.yaw_rate > 0)
            ):
                steer_rate *= 1 + self.blend * (self.intent.steering_aggression - 0.5)
        self.gas += gas_rate * (gas - self.gas)
        self.brake += self.brake_rate * (brake - self.brake)
        self.steer += steer_rate * (steer - self.steer)
        return self.gas, self.brake, self.steer
