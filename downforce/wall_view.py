"""Camera positions shared with the pit wall renderer. Local +Y faces the track."""

import numpy as np

from .adelaide import PIT_WALL
from .incident_camera import IncidentCamera
from .pit_boards import station
from .wall_data import CALL_TIME, priority


def anchor(first, size, road, normal, terrain, *, bay=False):
    """Centre a team between the two board operators without using race order."""
    a, b = station(first, size), station(first + 1, size)
    s, half = divmod(a + b, 2)
    point = (road[s] + road[s + half]) / 2
    right = normal[s] + normal[s + half]
    right = right / np.linalg.norm(right)
    x, y = point + (18.7 if bay else PIT_WALL + 1.67) * right
    vx, vy = -right
    z = terrain.sample(x, y) + (0.0 if bay else 0.54)
    return np.array(((vy, vx, 0, x), (-vx, vy, 0, y), (0, 0, 1, z), (0, 0, 0, 1)), "f4")


def _shot(pair, driver, age, timing):
    """Cut on a team event. A manually selected CRT stays in shot until released."""
    x = -0.625 if driver == 0 else 0.625
    side = -1 if driver == 0 else 1
    recent = priority(pair)
    if timing:
        return "LIVE TIMING", (x, 0.32, 1.245), (-side * 0.06, -0.35, 0.04), 0.91
    called = next((r for r in pair if r.status == "BOX" and r.age < CALL_TIME), None)
    if recent and (recent.event in ("out", "win") or not called):
        return "PIT WALL", (0, 0, 1.34), (0.15, 5.85, 1.18), 5.28
    if called is not None:
        if 1.96 <= called.age < 7.13:
            return "PIT CREW", (0, 2.67, 0.88), (0.78, 5.8, 0.99), 5.77
        return "PIT CALL", (-0.69, 0, 1.38), (-1.05, 4.65, 0.72), 4.35
    t = age % 18
    if t < 5.8:
        return "PIT WALL", (0, 0, 1.22), (0.34 - 0.12 * t, 6.1, 1.48), 5.57
    if t < 9.1:
        return "LIVE TIMING", (0, 0.32, 1.25), (0, -0.57, 0.22), 2.25
    if t < 12.5:
        return "TIMEKEEPER", (1.84, 0.21, 1.17), (0.84, -0.14, 1.16), 1.13
    return "RACE ENGINEER", (x, 0.01, 1.44), (side * 1.66, 3.63, 1.14), 2.39


class TeamCamera(IncidentCamera):
    def __init__(self, size, signals, path, number, since, timing):
        road, normal, _, terrain = path
        first = (number - 7) // 2 * 2 + 7
        self.pair = signals.wall[first - 7 : first - 5]
        self.number = number
        self.stage, aim, offset, span = _shot(
            self.pair, number - first, signals.elapsed - since, timing
        )
        base = anchor(
            first,
            len(signals.wall),
            road,
            normal,
            terrain,
            bay=self.stage == "PIT CREW",
        )
        self._compose(size, base, aim, offset, span, base[:3, 3])
