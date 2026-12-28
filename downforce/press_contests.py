"""Two-car subjects for the Adelaide photographers, measured in simulation time."""

from math import cos, hypot, sin
from random import Random
from typing import NamedTuple

import numpy as np

from .media_tracking import AIM_HEIGHT
from .spectator_events import battle_strengths


class Contest(NamedTuple):
    numbers: tuple[int, int]
    kind: str
    started: float | None
    point: tuple[float, float, float]
    cars: tuple

    @property
    def key(self):
        return self.numbers, self.kind, self.started


def contests(poses, passes, now):
    """Prefer a confirmed change of lead over another nearby car in a pack."""
    if len(poses) < 2:
        return {}
    cars = sorted(poses, key=lambda p: p.number)
    x, y, z, heading, speed = np.array(
        [(p.x, p.y, p.z, getattr(p, "heading", 0), p.speed) for p in cars]
    ).T
    strength = battle_strengths(x, y, z, np.cos(heading), np.sin(heading), speed)
    strength = np.minimum(strength, strength.T)
    recent = [e for e in passes if e.kind == "pass" and 0 <= now - e.time < 0.95]
    best = {}
    subjects = {}
    for i, j in zip(*np.nonzero(np.triu(strength > 0.04, 1)), strict=True):
        a, b = cars[i], cars[j]
        numbers = a.number, b.number
        px, py = (a.x + b.x) / 2, (a.y + b.y) / 2
        # The cars continue moving after the race records a pass. Only
        # follow that pair, and only while still local to the manoeuvre.
        passed = None
        for event in recent:
            # A position-only report is unambiguous in a two-car race.
            if event.pair != numbers and (event.pair or len(cars) != 2):
                continue
            if passed is not None and event.time <= passed:
                continue
            travel = (now - event.time) * max(a.speed, b.speed)
            if hypot(event.x - px, event.y - py) <= min(48, travel + 6):
                passed = event.time
        score = strength[i, j]
        if passed is None and score < 0.53:
            continue
        kind = "overtake" if passed is not None else "battle"
        point = px, py, (a.z + b.z) / 2 + AIM_HEIGHT
        duel = Contest(numbers, kind, passed, point, (a, b))
        rank = (passed is not None, passed, score)
        for number in numbers:
            if number not in best or rank > best[number]:
                subjects[number], best[number] = duel, rank
    return subjects


class Release:
    """One photographer's timing and framing choice for a particular approach."""

    def __init__(self, person, duel, now):
        self.key = duel.key
        start = duel.started if duel.started is not None else now
        rng = Random(f"press/{person.idle_key}/{duel.numbers}/{duel.kind}/{start:.2f}")
        if duel.kind == "overtake":
            self.ready = start + rng.uniform(0.045, 0.23)
            self.trigger = (
                rng.uniform(-46, -32) if person.long_lens else rng.uniform(-29, -14)
            )
        else:
            self.ready = start + rng.uniform(0.08, 0.27)
            self.trigger = (
                rng.uniform(-35, -23) if person.long_lens else rng.uniform(-10, 1)
            )
        # Keep a short motor-drive interval in reserve for the decisive shot.
        self.recycle = (
            rng.uniform(0.18, 0.29)
            if duel.kind == "overtake"
            else rng.uniform(0.31, 0.48)
        )
        self.spacing = rng.uniform(0.11, 0.21)
        self.margin = rng.uniform(1.08, 1.23)


# Check a snug box around each car in the actual camera frame. Lens zoom
# cannot save a composition when the cars are too close to the photographer.
_CORNERS = np.array(
    [(x, y, z) for x in (-2.3, 2.6) for y in (-1.05, 1.05) for z in (0, 1.22)]
)


def framing(person, duel, margin):
    """Width in metres at focus, or None while one car would be hidden or cut off."""
    ahead = duel.point - person.eye
    distance = ahead @ person.lens[:3, 1]
    if distance < 4 or ahead[:2] @ person.front < 1.5:
        return None
    if distance < 0.9998 * np.linalg.norm(ahead):
        return None
    slopes = []
    centres = []
    for car in duel.cars:
        angle = getattr(car, "heading", 0)
        c, s = cos(angle), sin(angle)
        centre = (car.x, car.y, car.z) - person.eye
        box = _CORNERS @ ((c, s, 0), (-s, c, 0), (0, 0, 1)) + centre
        x, depth, z = (box @ person.lens[:3, :3]).T
        if depth.min() < 1:
            return None
        slopes.append((np.maximum(np.abs(x), 1.5 * np.abs(z)) / depth).max())
        lateral, forward, _ = centre @ person.lens[:3, :3]
        centres.append(lateral / forward)
    if abs(centres[0] - centres[1]) * distance < 1.65:
        return None
    required = 2 * max(slopes)
    if required * person.zoom[0] > 35:
        return None
    return max(8.5, distance * required * margin)
