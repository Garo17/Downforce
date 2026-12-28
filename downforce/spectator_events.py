"""Brief, local events for spectators, measured on the simulation clock."""

from collections import deque
from itertools import combinations
from math import hypot
from typing import NamedTuple

import numpy as np

MAX_MOMENTS = 32


class Moment(NamedTuple):
    kind: str
    time: float
    x: float
    y: float
    pair: tuple[int, int] | None = None


def _ease(value, start, end):
    u = np.clip((value - start) / (end - start), 0, 1)
    return u * u * (3 - 2 * u)


def battle_strengths(x, y, z, c, s, speed):
    """One score per pair for the stands and press. Exclude opposing
    traffic, different levels of the road and stationary queues."""
    dx, dy = x[:, None] - x, y[:, None] - y
    along = np.abs(dx * c + dy * s)
    across = np.abs(dy * c - dx * s)
    pair = _ease(along, 18, 5) * _ease(across, 7, 3.8)
    pair *= _ease(c[:, None] * c + s[:, None] * s, 0.66, 0.95)
    pair *= _ease(np.abs(z[:, None] - z), 3.5, 1)
    pair *= _ease(np.minimum(speed[:, None], speed), 7, 16)
    np.fill_diagonal(pair, 0)
    return pair


def overtakes(race, cars, running, previous):
    """Track established leads within each racing pair for both sound and animation."""
    timers = getattr(race, "timers", None)
    if timers is None:
        return {}, []
    distance = getattr(race, "progress", getattr(race, "distance", None))
    leaders = {}
    passes = []
    for i, j in combinations(running, 2):
        a, b = cars[i], cars[j]
        gap = distance[i] - distance[j] if distance is not None else race.gap
        if (
            abs(gap) > 25
            or timers[i].invalid
            or timers[j].invalid
            or hypot(a.x - b.x, a.y - b.y) > 25
            or min(a.speed, b.speed) < 5
        ):
            continue
        old = previous.get((i, j))
        ahead = (i if gap > 0 else j) if abs(gap) >= 2.5 else old
        leaders[i, j] = ahead
        if old is not None and ahead != old:
            passes.append((i, j))
    return leaders, passes


class SpectatorEvents:
    """Observe completed physics steps even between frames or during fast-forward."""

    def __init__(self):
        self.recent = deque(maxlen=MAX_MOMENTS)
        self.leaders = {}

    def _add(self, kind, now, x, y, pair=None):
        # Two cars hitting each other, or a slide along one barrier, are one shock.
        for event in reversed(self.recent):
            if now - event.time > 1.25:
                break
            if event.kind == kind and event.pair == pair and hypot(event.x - x, event.y - y) < 14:
                return
        self.recent.append(Moment(kind, now, x, y, pair))

    def impacts(self, now, cars, running):
        while self.recent and now - self.recent[0].time > 5:
            self.recent.popleft()
        for i in running:
            car = cars[i]
            if car.impact and car.impact.speed >= 6:
                self._add("crash", now, car.x, car.y)

    def passed(self, now, a, b, pair=None):
        if pair is not None:
            pair = tuple(sorted(pair))
        self._add("pass", now, (a.x + b.x) * 0.5, (a.y + b.y) * 0.5, pair)

    def contest(self, race, running):
        """Smaller grids have no pass log. Require a clear lead on both sides."""
        active = (i for i in running if race.finish[i] is None)
        self.leaders, passes = overtakes(race, race.cars, active, self.leaders)
        for i, j in passes:
            self.passed(race.elapsed, race.cars[i], race.cars[j], (i + 7, j + 7))
