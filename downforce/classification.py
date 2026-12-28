"""Live GP running order, split times and chequered-flag classification."""

from __future__ import annotations

import math
from bisect import bisect_right

from .race import _project, _sectors
from .track import LapTimer

DT = 1 / 120


def _gate_tiles(gates):
    """Conservative 4 m tiles around every timing line, including both endpoints."""
    tiles = set()
    for gate in gates:
        ax, ay = gate.a
        bx, by = gate.b
        steps = max(1, math.ceil(math.dist(gate.a, gate.b) / 4))
        # Any crossing is within 2 m of a sample. Include all adjacent tiles
        # so a car can move another metre on this tick without missing it.
        for j in range(steps + 1):
            x = math.floor((ax + (bx - ax) * j / steps) * 0.25)
            y = math.floor((ay + (by - ay) * j / steps) * 0.25)
            for u in (x - 1, x, x + 1):
                for v in (y - 1, y, y + 1):
                    tiles.add((u, v))
    return tiles


class Classification:
    """Car indices are stable. Advance once per physics tick after resolving contact."""

    def __init__(self, track, laps, cars):
        if laps < 1 or not cars:
            raise ValueError("A Grand Prix needs cars and a positive lap count.")
        self.cars = cars
        self.laps = laps
        self.elapsed = 0.0
        self.timers = [LapTimer(track) for _ in cars]
        self.sectors = [[None] * 3 for _ in cars]
        self._last_sectors = [row.copy() for row in self.sectors]
        self._stamps = [{} for _ in cars]
        self.finish = [None] * len(cars)
        self.winner = None
        self.retired = set()
        self.disqualified = set()
        self.active = tuple(range(len(cars)))
        self.order = list(self.active)
        self._length = track.length
        self._count = len(track.gates)
        self._tiles = _gate_tiles(track.gates)
        self._split = round(self._count / 3), round(2 * self._count / 3)
        self._arcs, self._scale = _sectors(track)
        self._starts = [[segment[-1] for segment in arc] for arc in self._arcs]
        self._marks = [row[0] * self._scale for row in self._starts] + [self._length]
        self._near = [None] * len(cars)
        self.distance = [self._progress(i) for i in self.active]
        self._limit = laps * (track.length / 6 + 120)
        self._grace = track.length / 6 + 60
        self._deadline = self._grace
        self._sort()

    @property
    def done(self):
        return not self.active

    def _progress(self, i):
        timer, car = self.timers[i], self.cars[i]
        base = timer.laps * self._length
        if timer.invalid:
            return base
        # Search only the interval between the last earned gate and the next.
        # At 120 Hz, a car normally moves less than one centreline sample.
        section = (timer.next_gate - 1) % self._count
        arc = self._arcs[section]
        near = self._near[i]
        if near is None or near[0] != section:
            s = _project(arc, car.x, car.y)
        else:
            j = near[1]
            lo, hi = max(0, j - 3), min(len(arc), j + 3)
            s = _project(arc[lo:hi], car.x, car.y)
            # Recover from large displacements or a spin near a tight bend.
            if (lo and s <= arc[lo][-1] + 1e-6) or (
                hi < len(arc) and s >= arc[hi][-1] - 1e-6
            ):
                s = _project(arc, car.x, car.y)
        self._near[i] = section, bisect_right(self._starts[section], s)
        return base + s * self._scale - (0.0 if timer.active else self._length)

    def _sort(self):
        # Stable for a side-by-side grid. A lapped finisher behind a car that
        # has completed more laps cannot win a place merely by finishing first.
        self.order.sort(
            key=lambda i: (
                i != self.winner,
                i in self.disqualified,
                i in self.retired,
                -self.distance[i],
                self.finish[i] if self.finish[i] is not None else math.inf,
                i if self.finish[i] is not None else 0,
            )
        )

    def retire(self, i, *, disqualified=False):
        """Remove a car immediately, without changing an existing finish."""
        if i in self.active:
            self.retired.add(i)
            self.active = tuple(j for j in self.active if j != i)
        elif i not in self.retired or not disqualified:
            return
        if disqualified:
            self.disqualified.add(i)
        self._sort()

    def flag_reached(self, i):
        """Whether the most recent completed lap reached the race finish."""
        laps = self.timers[i].laps
        if laps >= self.laps:
            return True
        if self.winner is None or not laps:
            return False
        return self._stamps[i].get(laps * self._count, -math.inf) >= self.finish[self.winner]

    def _timing(self, i, old, new, previous_gate, event):
        """Record interpolated times at the last gate and at each third of a lap."""
        timer = self.timers[i]
        base = timer.laps * self._count
        stamps = self._stamps[i]
        splits = self.sectors[i]
        if event == "invalid":
            splits[:] = self._last_sectors[i]
            # Discard only the invalid attempt's intermediate readings.
            for k in range(base + 1, base + self._count):
                stamps.pop(k, None)
        if timer.invalid:
            return
        completed = event in ("lap", "best")
        if completed:
            base -= self._count
        elif event:
            # The remaining fraction of this tick belongs to the new lap.
            stamps[base] = self.elapsed - timer.elapsed
            previous_gate = 1

        # Normally a single gate. Close-together gates on tiny custom layouts
        # can both be swept in one step after a collision.
        end = self._count if completed else timer.next_gate or self._count
        for k in range(previous_gate or self._count, end):
            fraction, _ = timer.gates[k].crossing(old, new)
            stamp = self.elapsed - (1 - fraction) * DT
            stamps[base + k] = stamp
            if k == self._split[0]:
                splits[0] = stamp - stamps[base]
            elif k == self._split[1]:
                splits[1] = stamp - stamps[base + self._split[0]]
        if completed:
            stamp = self.elapsed - timer.elapsed
            stamps[base + self._count] = stamp
            splits[2] = stamp - stamps[base + self._split[1]]
            self._last_sectors[i] = splits.copy()

    def step(self, old_xy, *, ineligible=(), review=None):
        """Advance from lights out. Resolve finish-line crossings in time order."""
        events = [None] * len(self.cars)
        if self.done:
            return events
        self.elapsed += DT
        crossings = []
        for i in self.active:
            car, timer = self.cars[i], self.timers[i]
            old = old_xy[i]
            dx, dy = car.x - old[0], car.y - old[1]
            tile = math.floor(car.x * 0.25), math.floor(car.y * 0.25)
            missed_checkpoint = False
            if dx * dx + dy * dy > 1 or tile in self._tiles:
                previous = timer.next_gate
                new = car.x, car.y
                event = events[i] = timer.step(old, new, DT, car.road_height)
                missed_checkpoint = timer.missed_checkpoint
                if event or previous != timer.next_gate:
                    self._timing(i, old, new, previous, event)
                if event in ("lap", "best"):
                    crossings.append((self.elapsed - timer.elapsed, i))
            elif timer.active:
                timer.elapsed += DT
            if dx or dy:
                self.distance[i] = self._progress(i)
            if review is not None:
                review(i, missed_checkpoint)

        # A lapped car just ahead of the flag must still come around again.
        # Resolve the exact time of the flag before considering any finishers.
        if crossings:
            if self.winner is None:
                target = [
                    (stamp, i) for stamp, i in crossings
                    if i not in ineligible and self.timers[i].laps == self.laps
                ]
                if target:
                    stamp, self.winner = min(target)
                    self.finish[self.winner] = stamp
                else:
                    stamp = max(crossings)[0]
                self._deadline = min(self._limit, stamp + self._grace)
            if self.winner is not None:
                for stamp, i in crossings:
                    if i not in ineligible and stamp >= self.finish[self.winner]:
                        self.finish[i] = stamp
                        self.distance[i] = self.timers[i].laps * self._length
                self.active = tuple(i for i in self.active if self.finish[i] is None)
        if self.done:
            self.elapsed = max(crossings)[0]
        elif self.elapsed >= self._deadline:
            self.retired.update(self.active)
            self.active = ()
        self._sort()
        return events

    def gap(self, i):
        """A tower interval to the leader at equal distance, or a status label."""
        if i in self.retired:
            return "OUT"
        leader = self.order[0]
        if i == leader:
            return "LEADER"
        behind = self.distance[leader] - self.distance[i]
        lost = int((behind + 1e-6) // self._length)
        if lost:
            return f"+{lost} LAP" + ("S" if lost != 1 else "")
        if self.finish[i] is not None:
            return f"+{self.finish[i] - self.finish[leader]:.2f}"

        # Interpolate the leader's passage at this car's position from real
        # gate timestamps. Use the current point for an incomplete interval.
        timer = self.timers[i]
        if not timer.active or timer.invalid:
            return "--"
        k = (timer.next_gate - 1) % self._count
        gate = timer.laps * self._count + k
        stamps = self._stamps[leader]
        if gate not in stamps:
            return "--"
        start = timer.laps * self._length + self._marks[k]
        if gate + 1 in stamps:
            end_time = stamps[gate + 1]
            span = self._marks[k + 1] - self._marks[k]
        else:
            end_time = self.elapsed
            span = self.distance[leader] - start
        fraction = min(1.0, max(0.0, (self.distance[i] - start) / max(1e-6, span)))
        passed = stamps[gate] + fraction * (end_time - stamps[gate])
        return f"+{max(0.0, self.elapsed - passed):.2f}"
