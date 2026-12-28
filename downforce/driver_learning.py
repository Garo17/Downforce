"""Bounded reinforcement of the shared imitation policy."""

import math
from dataclasses import dataclass, field
from hashlib import sha256

import numpy as np

SECTORS = 6
WINDOW_TICKS = 240
FEATURES = 32  # width of the imitation network's last hidden layer
# Speed demand, steering response, overlap sensitivity. The imitation model
# still produces every wheel/pedal command from the resulting observation.
ACTIONS = (
    (0.0, 1.0, 1.0),
    (-0.12, 0.97, 1.24),
    (0.075, 1.03, 0.85),
)


def circuit_key(track):
    """Identify a route, direction, start and physical surface independently of its name."""
    fingerprint = sha256()
    arrays = {
        "route": np.asarray(track.route, dtype="<f8"),
        "cells": track.cells,
        "elevations": track.route_elevations,
        "ground": None if track.ground_cells is track.cells else track.ground_cells,
        **track.layers,
    }
    for name, layer in sorted(arrays.items()):
        if layer is not None:
            fingerprint.update(name.encode("ascii"))
            fingerprint.update(str(layer.shape).encode("ascii"))
            fingerprint.update(memoryview(np.ascontiguousarray(layer)).cast("B"))
    return fingerprint.hexdigest()


def adapt(observation, arm):
    if arm == 0:
        return observation
    bearing, speed, demand, gear, load, risk = observation
    speed_change, steering, caution = ACTIONS[arm]
    # Positive corrections only make a difference on a settled car.
    speed_change *= max(0.0, 1 - abs(bearing) - load * 0.30)
    return (
        max(-2.0, min(2.0, steering * bearing)),
        speed,
        max(-1.0, min(1.0, demand + speed_change)),
        gear,
        load,
        min(1.0, risk * caution),
    )


def reward(progress, contacts, offroad_ticks, recoveries, position_gain):
    """Reward forward progress and clean passes, charging for each incident."""
    return progress + 12 * position_gain - 32 * contacts - 0.2 * offroad_ticks - 42 * recoveries


@dataclass(frozen=True)
class RoutePolicy:
    """Learned action per section in clear air and in traffic."""

    circuit: str
    clear: tuple[int, ...]
    traffic: tuple[int, ...]

    def __post_init__(self):
        for arms in (self.clear, self.traffic):
            if len(arms) != SECTORS or any(type(arm) is not int or not 0 <= arm < len(ACTIONS)
                                          for arm in arms):
                raise ValueError("Invalid circuit policy.")

    def action(self, index, length, in_traffic):
        section = min(SECTORS - 1, index * SECTORS // length)
        return (self.traffic if in_traffic else self.clear)[section]

    def to_dict(self):
        return {"circuit": self.circuit, "clear": list(self.clear), "traffic": list(self.traffic)}

    @classmethod
    def from_dict(cls, data):
        return cls(str(data["circuit"]), tuple(data["clear"]), tuple(data["traffic"]))


@dataclass
class _Experience:
    arm: int = 0
    ticks: int = 0
    progress: float = 0.0
    contacts: int = 0
    offroad: int = 0
    recoveries: int = 0
    passes: int = 0
    touching: bool = False
    features: list[float] = field(default_factory=list)

    def to_list(self):
        data = [self.arm, self.ticks, self.progress, self.contacts, self.offroad,
                self.recoveries, self.passes, self.touching]
        if self.features:
            data.append(self.features.copy())
        return data


def _heads():
    return [[[0.0] * FEATURES for _ in ACTIONS] for _ in range(2)]


def _value(weights, features):
    # The individual estimate can change a close choice, never erase the
    # evidence of repeated crashes or the need for a safe braking margin.
    return max(-8.0, min(8.0, sum(w * x for w, x in zip(weights, features))))


@dataclass
class DriverLearning:
    """A driver's separate clear-air and traffic experience and pending rewards."""

    scores: list[list[float]] = field(default_factory=lambda: [[0.0] * len(ACTIONS) for _ in range(2)])
    visits: list[list[int]] = field(default_factory=lambda: [[0] * len(ACTIONS) for _ in range(2)])
    context: int = 0
    _pending: list[_Experience] = field(default_factory=lambda: [_Experience(), _Experience()])
    _heads: list = field(default_factory=_heads)

    @property
    def windows(self):
        return sum(map(sum, self.visits))

    def reset_experience(self):
        self._pending = [_Experience(), _Experience()]
        self.context = 0

    def new_session(self):
        # A contact ends with the session, the effort expended during a
        # partially completed decision still counts for the driver's career.
        for experience in self._pending:
            experience.touching = False

    def needs_decision(self, in_traffic):
        return not self._pending[int(in_traffic)].ticks

    def select(self, in_traffic, preferred, features=None):
        self.context = int(in_traffic)
        current = self._pending[self.context]
        if current.ticks:
            return current.arm
        current.features = features if features is not None else []
        scores, visits = self.scores[self.context], self.visits[self.context]
        windows = sum(visits)
        if windows % 4 == 3:
            # Keep trying each action occasionally. The rest of a race uses
            # the best observed choice, with a prior from pre-race practice.
            arm = min(range(len(ACTIONS)), key=lambda i: (visits[i], i))
        elif windows:
            arm = max(range(len(ACTIONS)), key=lambda i: (
                (scores[i] if visits[i] else 0.0) + (2.0 if i == preferred else 0.0)
                + _value(self._heads[self.context][i], current.features),
                i == preferred,
            ))
        else:
            arm = preferred
        current.arm = arm
        return arm

    def record(self, progress, contact, offroad, recovery, position_gain):
        current = self._pending[self.context]
        current.ticks += 1
        current.progress += progress
        current.contacts += contact and not current.touching
        current.touching = contact
        current.offroad += offroad
        current.recoveries += recovery
        current.passes += position_gain
        if current.ticks >= WINDOW_TICKS:
            arm = current.arm
            visits, scores = self.visits[self.context], self.scores[self.context]
            visits[arm] += 1
            outcome = reward(current.progress, current.contacts, current.offroad,
                             current.recoveries, current.passes)
            if current.features:
                # Train only the chosen action's value head. Shared driving
                # weights stay immutable across cars. Use a bounded update on
                # the reward relative to this driver's normal progress.
                head = self._heads[self.context][arm]
                baseline = scores[arm] if visits[arm] > 1 else current.progress
                error = outcome - baseline - _value(head, current.features)
                step = .14 * max(-24.0, min(24.0, error))
                for i, x in enumerate(current.features):
                    head[i] = max(-8.0, min(8.0, .995 * head[i] + step * x))
            scores[arm] += (outcome - scores[arm]) / min(8, visits[arm])
            # Preserve contact debouncing and the current command until the
            # next policy observation selects a new action.
            self._pending[self.context] = _Experience(arm=arm, touching=contact)

    def to_dict(self):
        data = {
            "scores": [row.copy() for row in self.scores],
            "visits": [row.copy() for row in self.visits],
            "context": self.context,
            "pending": [experience.to_list() for experience in self._pending],
        }
        if any(any(row) for head in self._heads for row in head):
            data["heads"] = [[row.copy() for row in head] for head in self._heads]
        return data

    @classmethod
    def from_dict(cls, data):
        if not data:
            return cls()
        if not isinstance(data, dict) or data.keys() - {"scores", "visits", "context", "pending", "heads"}:
            raise ValueError("Invalid driver learning state.")
        scores = [[float(value) for value in row] for row in data["scores"]]
        visits = [list(row) for row in data["visits"]]
        context = data["context"]
        pending = [_Experience(*values) for values in data["pending"]]
        heads = data.get("heads", _heads())
        if (len(heads) != 2 or any(len(head) != len(ACTIONS) for head in heads)
                or any(len(row) != FEATURES or any(type(v) not in (int, float) or not -8 <= v <= 8
                                                   for v in row) for head in heads for row in head)):
            raise ValueError("Invalid driver value weights.")
        if (len(scores) != 2 or any(len(row) != len(ACTIONS) for row in scores)
                or any(not math.isfinite(value) for row in scores for value in row)
                or len(visits) != 2 or any(len(row) != len(ACTIONS) for row in visits)
                or any(type(value) is not int or value < 0 for row in visits for value in row)
                or type(context) is not int or context not in (0, 1) or len(pending) != 2):
            raise ValueError("Invalid driver learning state.")
        for exp in pending:
            if (type(exp.arm) is not int or exp.arm not in range(len(ACTIONS))
                    or type(exp.ticks) is not int or exp.ticks not in range(WINDOW_TICKS)
                    or type(exp.touching) is not bool or type(exp.passes) is not int
                    or abs(exp.passes) > 5 * exp.ticks
                    or any(type(n) is not int or not 0 <= n <= exp.ticks
                           for n in (exp.contacts, exp.offroad, exp.recoveries))
                    or type(exp.progress) not in (int, float) or not math.isfinite(exp.progress)
                    or type(exp.features) is not list or len(exp.features) not in (0, FEATURES)
                    or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in exp.features)):
                raise ValueError("Invalid pending driver experience.")
            exp.features = exp.features.copy()
        return cls(scores, visits, context, pending, [[list(row) for row in head] for head in heads])
