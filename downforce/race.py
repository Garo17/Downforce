"""Two-car race classification. Advance once per physics step after both cars move."""

from __future__ import annotations

import math

from .track import LapTimer, Track


def _sectors(track: Track):
    """Group route segments between consecutive gates, including the home straight."""
    sectors = []
    distance = 0.0
    points = track.route
    for a, b in zip(points, points[1:] + points[:1]):
        # Track places each gate at an actual centreline sample. Consume them
        # in order so a reused point on a manually traced course is unambiguous.
        if len(sectors) < len(track.gates) and a == track.gates[len(sectors)].center:
            sectors.append([])
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length:
            sectors[-1].append((a[0], a[1], dx / length, dy / length, length, distance))
            distance += length
    # Sampling trims tiny amounts off corners. Keep the distance shown on the
    # garage sheet exact at the completion of each lap.
    return sectors, track.length / distance


def _project(sector, x, y):
    """Arc distance to the nearest point on this sector, clamped at its gates."""
    nearest = math.inf
    result = 0.0
    for ax, ay, tx, ty, length, start in sector:
        dx, dy = x - ax, y - ay
        along = dx * tx + dy * ty
        if along < 0:
            along = 0.0
        elif along > length:
            along = length
        dx -= tx * along
        dy -= ty * along
        squared = dx * dx + dy * dy
        if squared < nearest:
            nearest = squared
            result = start + along
    return result


class Race:
    """Index 0 is the player. Race times include the run from grid to timing line."""

    def __init__(self, track: Track, laps: int, player, rival):
        if laps < 1:
            raise ValueError("A race needs at least one lap.")
        self.laps = laps
        self.cars = player, rival
        self.timers = LapTimer(track), LapTimer(track)
        self.finish = [None, None]
        self.winner = None
        self.elapsed = 0.0
        self._length = track.length
        self._sectors, self._scale = _sectors(track)
        self._classify()

    def _progress(self, i):
        timer = self.timers[i]
        completed = timer.laps * self._length
        if self.finish[i] is not None or timer.invalid:
            return completed
        # Project only between the last earned gate and the next required one.
        # This prevents jumps to the other side of a hairpin or across laps.
        # Before the first pass, next_gate is zero and sector -1 is the grid.
        sector = self._sectors[timer.next_gate - 1]
        car = self.cars[i]
        offset = _project(sector, car.x, car.y) * self._scale
        if not timer.active:
            return offset - self._length
        return completed + offset

    def _classify(self):
        self.gap = self._progress(0) - self._progress(1)
        if self.winner is None:
            self.leader = int(self.gap < 0)
        else:
            self.leader = self.winner

    def step(self, old_player_xy, old_rival_xy, dt):
        """Return the two LapTimer events. Freeze each clock as its car finishes."""
        if None not in self.finish:
            return None, None
        self.elapsed += dt
        events = [None, None]
        for i, old in enumerate((old_player_xy, old_rival_xy)):
            if self.finish[i] is not None:
                continue
            car, timer = self.cars[i], self.timers[i]
            events[i] = timer.step(old, (car.x, car.y), dt, car.road_height)
            if timer.laps >= self.laps:
                # LapTimer starts the next lap at the interpolated crossing.
                # Subtract its leftover fraction of this tick for a photo finish.
                self.finish[i] = self.elapsed - timer.elapsed

                if self.winner is None or self.finish[i] < self.finish[self.winner]:
                    self.winner = i
        if None not in self.finish:
            self.elapsed = max(self.finish)
        self._classify()
        return tuple(events)
