"""CPU neural driver. Geometry and traffic provide observations, the trained
policy supplies all three driving controls. No expert code or replay at runtime.
"""

import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import driver_variation
from .driver_learning import adapt, circuit_key
from .track import ROAD

MODEL = Path(__file__).with_name("data") / "driver.npz"
PACES = ("Club", "Sport", "Grand Prix")
MULTIPLIER = (0.64, 0.84, 1.0)
DT = 1 / 120
MAX_TARGET = 48.0  # m/s before driver pace and car condition
RECOVERY_TICKS = 211
_local_weights = None


def clip(x, a, b):
    return min(b, max(a, x))


def load_weights(source):
    shapes = [(6, 40), (40,), (40, 32), (32,), (32, 3), (3,)]
    with np.load(source, allow_pickle=False) as model:
        params = tuple(model[f"p{i}"] for i in range(len(shapes)))
    for param, shape in zip(params, shapes):
        if param.shape != shape or param.dtype != np.float32 or not np.isfinite(param).all():
            raise ValueError("Invalid neural driver policy.")
        param.flags.writeable = False
    return params


@lru_cache(maxsize=1)
def weights():
    return load_weights(MODEL) if _local_weights is None else _local_weights


def use_local_weights(source):
    """Load a trained policy before starting a game in its dedicated profile."""
    global _local_weights
    _local_weights = load_weights(source)
    weights.cache_clear()
    return _local_weights


def _hidden(observation, params):
    w, b, v, c, _, _ = params
    h = np.maximum(0, np.asarray(observation, dtype=np.float32) @ w + b)
    return np.maximum(0, h @ v + c)


def driving_features(observation):
    """Unit-length shared activations for a driver's own value estimates."""
    hidden = _hidden(observation, weights()).tolist()
    norm = max(1e-6, math.hypot(*hidden))
    return [x / norm for x in hidden]


def predict(observation, *, params=None):
    params = weights() if params is None else params
    steer, gas, brake = (_hidden(observation, params) @ params[4] + params[5]).tolist()
    return clip(gas * 0.6, 0, 1), clip(brake * 0.5, 0, 1), clip(steer, -1, 1)


class Road:
    """One-metre samples, tangent, usable lane space and a braking horizon."""

    def __init__(self, track):
        self.track = track
        line = np.array(track.route)
        self.n = len(line)
        for _ in range(2):
            line = sum(np.roll(line, j, axis=0) for j in range(-6, 7)) / 13
        self.points = line.tolist()
        dx, dy = (np.roll(line, -8, axis=0) - np.roll(line, 8, axis=0)).T
        a = np.arctan2(dy, dx)
        self.tangent = np.column_stack((np.cos(a), np.sin(a))).tolist()
        turn = np.roll(a, -7) - np.roll(a, 7)
        curve = np.abs(np.arctan2(np.sin(turn), np.cos(turn))) / 14
        ds = np.linalg.norm(np.roll(line, -1, axis=0) - line, axis=1)
        grip = np.array([min(1, track.grip_at(x, y)) for x, y in self.points])
        cap = grip * 8.6 / np.maximum(curve, 8.6 / MAX_TARGET**2)
        for i in reversed(range(-self.n, self.n)):
            cap[i] = min(cap[i], cap[(i + 1) % self.n] + 11.0 * ds[i] * grip[i])
        self.limits = np.sqrt(cap).tolist()

    def nearest(self, car, previous=None):
        xy = car.x, car.y
        # Stay on this section when two parts of the circuit run close together.
        search = range(self.n) if previous is None else range(previous - 4, previous + 6)
        if previous is None and self.track.decks:
            xyz = (*xy, car.road_height)
            i = min(search, key=lambda k: math.dist((*self.points[k], self.track.route_elevations[k]), xyz))
        else:
            i = min(search, key=lambda k: math.dist(self.points[k % self.n], xy))
        return i % self.n

    def space(self, i, side):
        x, y = self.points[i]
        dx, dy = self.tangent[i]
        height = self.track.route_elevations[i] if self.track.decks else None
        for j in range(1, 11):
            d = j * 0.5
            if self.track.surface_at(x - dy * side * d, y + dx * side * d, height) != 1:
                return max(0.0, d - 1.6)
        return 3.6


class Driver:
    """A fresh control state for each car. Call controls once per physics tick."""

    def __init__(self, road, pace=1.0, policy=predict, *, variation_seed=None):
        self.road, self.pace, self.policy = road, pace, policy
        self.variation_seed = variation_seed
        self.index = None
        self.lane = self.side = 0
        self.gas = self.brake = self.steer = 0.0
        self.command = (0.0, 0.0, 0.0)
        self.ticks = self.reversing = self.stalled = self.recoveries = 0
        self.learning = self.route_policy = None

    def attach_learning(self, learning, *, route_policy=None):
        """Attach a person's saved experience and the current circuit's practice results."""
        if route_policy is not None:
            if not hasattr(self.road, "learning_key"):
                self.road.learning_key = circuit_key(self.road.track)
            if route_policy.circuit != self.road.learning_key:
                raise ValueError("Driver practice belongs to a different circuit.")
        self.learning, self.route_policy = learning, route_policy

    def record_experience(self, car, *, progress=0.0, contact=False, offroad=None, position_gain=0):
        """Score the completed step of an actively competing driver."""
        if self.learning is None:
            return
        if offroad is None:
            offroad = self.road.track.surface_at(car.x, car.y, car.road_height) != ROAD
        self.learning.record(progress, contact, offroad, self.reversing == RECOVERY_TICKS, position_gain)

    def driving_style(self, observation, traffic):
        preferred = (self.route_policy.action(self.index, self.road.n, traffic)
                     if self.route_policy is not None else 0)
        if self.learning is None:
            return preferred
        features = driving_features(observation) if self.learning.needs_decision(traffic) else None
        return self.learning.select(traffic, preferred, features)

    def _adapt_inputs(self, observation, other):
        traffic = (observation[-1] > 0.02 or getattr(self, "ceiling", math.inf) < math.inf
                   or getattr(self, "cooldown", 0) > 0 or other is not None and self.side != 0)
        return adapt(observation, self.driving_style(observation, traffic))

    def _traffic(self, car, other, j):
        # Commit to one side until clear of the other car. Measure clearance
        # relative to the road for passing and to our velocity for closing risk.
        if other is None or abs(car.road_height - other.road_height) > 1.2:
            self.side = 0
            return 0.0, 0.0
        i = self.index
        dx, dy = self.road.tangent[i]
        x, y = self.road.points[i]
        u, v = other.x - car.x, other.y - car.y
        along, across = u * dx + v * dy, v * dx - u * dy
        closing = (car.vx - other.vx) * dx + (car.vy - other.vy) * dy
        reach = clip(17 + 1.65 * closing, 14, 48)
        if not (-8 < along < reach) or abs(across) > 10:
            self.side = 0
            return 0.0, 0.0
        offset = (other.y - y) * dx - (other.x - x) * dy
        if self.side == 0:
            self.side = -1 if (across if along < 9 and abs(across) > 1.5 else offset) > 0 else 1
            if self.road.space(j, self.side) - self.side * offset < 2.4 and along > 9:
                self.side *= -1
        room = min(self.road.space(k, self.side) for k in (i, j))
        lane = self.side * min(room, max(0, 3.5 + self.side * offset))
        lane *= clip((reach - along) / 7, 0, 1)
        # Up to 1 second of projected overlap as an input to the network.
        margin = along - 4.6
        conflict = clip((2.65 - abs(across)) / 0.95, 0, 1)
        risk = conflict * clip((max(0, closing) * 1.15 + 2 - margin) / 6, 0, 1)
        return lane, risk if along > 1 else 0.0

    def observe(self, car, other):
        road = self.road
        i = self.index = road.nearest(car, self.index)
        n = road.n
        x, y = road.points[i]
        ax, ay = road.points[(i + 1) % n]
        dx, dy = ax - x, ay - y
        t = i + (dx * (car.x - x) + dy * (car.y - y)) / max(0.01, dx * dx + dy * dy)
        v = max(0, car.speed)
        look = max(11, 0.70 * v)
        j = math.floor(t + look)
        f = t + look - j
        j %= n
        lane, risk = self._traffic(car, other, j)
        self.lane += clip(lane - self.lane, -0.28, 0.28)
        a, b = road.tangent[j]
        x, y = road.points[j]
        x1, y1 = road.points[(j + 1) % n]
        aim = math.atan2(
            y + f * (y1 - y) + self.lane * a - car.y, x + f * (x1 - x) - self.lane * b - car.x
        )
        course = math.atan2(car.vy, car.vx) if v > 5 else car.heading
        error = math.remainder(aim - course, math.tau)
        j = math.floor(t + 6)
        f = t + 6 - j
        target = ((1 - f) * road.limits[j % n] + f * road.limits[(j + 1) % n]) * self.pace
        if car.wing.fitted:
            target = car.wing.corner_target(
                target, car.MASS, car.REAR / (car.FRONT + car.REAR), MAX_TARGET * self.pace,
                front_factor=car.front_wing_factor, rear_factor=car.rear_wing_factor,
            )
        if car.floor and car.floor.active:
            # The tunnels load both axles in balance. Estimate their grip at
            # corner speed, preserving the wing balance and straight limit.
            load = car.floor_at(target, road.track).load
            target = min(MAX_TARGET * self.pace, target * math.sqrt(1 + load / (car.MASS * 9.81)))
        if abs(error) > 0.55 or road.track.surface_at(car.x, car.y, car.road_height) != 1:
            target = min(target, 8)
        return (
            math.sin(clip(error, -1.45, 1.45)) * 2,
            clip(v / 25 - 1, -1, 1.2),
            clip((target - v) / 10, -1, 1),
            # The policy was trained on gears 1 to 3. Keep higher ratios
            # within the learned range while the gearbox follows actual RPM.
            min(car.gear, 3) - 2,
            min(1.6, abs(car.yaw_rate * v / 9.81)),
            risk,
        )

    def policy_inputs(self, car, other):
        # Vary the completed observation, including any pack-specific limits.
        return driver_variation.wheel_inputs(self.variation_seed, self.ticks, self.observe(car, other))

    @staticmethod
    def shift_for_speed(car, speed):
        gear, tops = car.gear, car.REDLINE_SPEED
        clutch = car.clutch
        if clutch and (clutch.retry or clutch.stalled or clutch.failure):
            return
        lost = clutch.lost if clutch else 0
        mode = clutch.mode if clutch else 1
        if gear < 1:
            car.shift(1)
            return
        if car._shift_time > 0:
            return
        # Leave a gap between the upshift and the return to that gear.
        # Keep the original low-gear points on the standard box. Wide
        # spacing needs more revs so the engine stays on boost after a shift.
        high = gear + (2 if gear + 1 == lost else 1)
        low = gear - (2 if gear - 1 == lost else 1)
        # Short shift under oil protection and move the return threshold
        # with it to avoid toggling gears at a constant road speed.
        ceiling = car.lube.rpm_limit if car.lube else 1.0
        if high in tops:
            target = (25.4 / 29 if gear == 1 else 36.2 / 41 if gear == 2 else 0.95)
            drop = tops[gear] / tops[high]
            target += (-0.055, 0, 0.025)[mode]
            target = min(0.975, target + max(0, 0.69 - drop) * 0.5)
            if speed > tops[gear] * target * ceiling:
                car.shift(1)
                return
        down = (20 / 29 if low == 1 else 31.5 / 41) + (-0.075, 0, 0.035)[mode]
        if low > 0 and speed < tops[low] * down * ceiling:
            car.shift(-1)

    def controls(self, car, other=None):
        # Reverse out of a stalled contact under the same gearbox and tyres.
        v = car.speed
        if self.reversing:
            self.reversing -= 1
            if self.reversing > 70:
                if car.gear > -1:
                    car.shift(-1)
                recovery = (0.50, 0.0, -self.steer)
            else:
                if car.gear < 1 and v > -1:
                    car.shift(1)
                self.ticks = 0
                recovery = (0.0, 0.5, 0)
            return driver_variation.command(self.variation_seed, RECOVERY_TICKS - self.reversing, recovery)
        self.stalled = self.stalled + 1 if abs(v) < 0.85 else 0
        if self.stalled > 240:
            self.stalled = 0
            self.reversing = RECOVERY_TICKS
            self.recoveries += 1
        if self.ticks % 4 == 0:
            self.shift_for_speed(car, v)
            observation = self.policy_inputs(car, other)
            if self.learning is not None or self.route_policy is not None:
                observation = self._adapt_inputs(observation, other)
            target = self.policy(observation)
            self.command = driver_variation.command(self.variation_seed, self.ticks, target)
        self.ticks += 1
        gas, brake, steer = self.command
        condition = getattr(car, "physio", None)
        response = 1.0
        if condition and condition.impairment:
            gas, brake, steer = condition.response(self.ticks, gas, brake, steer)
            response -= 0.40 * condition.impairment
        mind = getattr(car, "mind", None)
        if mind and mind.strain and getattr(self, "risk", 0) <= 0.05:
            gas, brake, steer, attention = mind.controls(
                self.ticks, gas, brake, steer, condition.impairment
            )
            response *= attention
        self.gas += 0.085 * response * (gas - self.gas)
        self.brake += 0.10 * response * (brake - self.brake)
        self.steer += 0.09 * response * (steer - self.steer)
        return self.gas, self.brake, self.steer
