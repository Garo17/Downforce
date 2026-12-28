"""Adelaide ticket holders, aisle access and staggered journeys on the scene clock."""

from dataclasses import dataclass
from itertools import accumulate
from math import ceil, floor
from random import Random

import numpy as np

from .adelaide_grandstands import FRONT, TREAD, plan
from .spectators import POSES
from .terrace_walk import Journey


@dataclass(frozen=True, slots=True)
class Ticket:
    seat: int
    path: Journey
    period: float
    departure: float
    absence: float
    arrival_hour: float
    exit_hour: float

    def hours(self, start, rate):
        # Snap the first and last trips to THIS fan's slots in the aisle.
        # The sun can move faster in a short race, but footsteps never do.
        offset = self.departure + self.absence
        first = (
            offset
            + ceil(((self.arrival_hour - start) * 3600 / rate - offset) / self.period)
            * self.period
        )
        last = (
            self.departure
            + floor(
                ((self.exit_hour - start) * 3600 / rate - self.departure) / self.period
            )
            * self.period
        )
        return first, last + self.path.duration


def _aisle(rng, seats, bank, x, indices, terrain):
    rng.shuffle(indices)
    routes = [Journey(bank, x, seats[i], terrain, rng) for i in indices]
    if not routes:
        return
    # Alternating departure / return slots reserve the stairs in both
    # directions. While one person is away a different person can come back.
    widths = [path.duration + rng.uniform(6, 37) for path in routes]
    slots = [
        v for k, w in enumerate(widths) for v in (w, widths[k - 1] + rng.uniform(0, 17))
    ]
    marks = tuple(accumulate(slots, initial=0.0))
    period = marks[-1]
    phase = rng.uniform(0, period)
    for k, (i, path) in enumerate(zip(indices, routes, strict=True)):
        outward = marks[2 * k]
        inward = marks[(2 * k + 3) % len(slots)]
        yield Ticket(
            i,
            path,
            period,
            outward - phase,
            (inward - outward) % period,
            rng.uniform(6.75, 12.4),
            rng.uniform(16.75, 20.5),
        )


def tickets(seats, track, terrain):
    # Use final, levelled crowd anchors from the scenery cache. Only the
    # open side of each flight has access to the benches without a handrail.
    adults = (seats[:, 13] == -1) & (seats[:, 15] < POSES) & (seats[:, 16] <= 0)
    for bank in plan(track):
        if bank.code == "Paddock":
            continue
        dx, dy = seats[:, 0] - bank.x, seats[:, 1] - bank.y
        along = bank.vy * dx - bank.vx * dy
        depth = FRONT - (bank.vx * dx + bank.vy * dy)
        depth_error = (depth - 0.64) / TREAD
        inside = (
            adults
            & (depth > 0)
            & (depth < bank.rows * TREAD)
            & (abs(depth_error - np.rint(depth_error)) < 0.105)
        )
        for j, x in enumerate(bank.bays[1:-1]):
            ids = np.flatnonzero(inside & (along > x - 1.50) & (along < x - 0.88))
            yield from _aisle(
                Random(f"{bank.code}/aisle/{j}"), seats, bank, x, ids.tolist(), terrain
            )


class Attendance:
    """Regulars and day visitors, with a fresh sample on every seek."""

    def __init__(self, seats, track, terrain):
        self.seats = seats
        self.tickets = tuple(tickets(seats, track, terrain))
        self.ids = np.array([t.seat for t in self.tickets], dtype=np.intp)
        self.period = np.array([t.period for t in self.tickets])
        self.depart = np.array([t.departure for t in self.tickets])
        self.away = np.array([t.absence for t in self.tickets])
        self.duration = np.array([t.path.duration for t in self.tickets])
        self.present = np.ones(len(seats), dtype=bool)
        # Positive links include both types of family. Negative links are
        # paired adults who can still make independent trips to the concourse.
        phase = np.where(seats[:, 16] != 0, abs(seats[:, 16]), seats[:, 7])
        self.admission = np.mod(phase.astype(float) * 931.327, 1.0)
        self.admission[(seats[:, 13] == -2) | (seats[:, 13] >= 0)] = 0
        self.links = seats[:, 16].copy()
        linked = np.flatnonzero(self.links < 0)
        order = linked[np.argsort(self.links[linked])]
        self.peers = order.reshape(-1, 2)
        self.session = None
        self.now = None
        self.moving = ()

    def prepare(self, now, start, rate):
        if self.session != (start, rate):
            self.session = start, rate
            # Regular ticketholders stay for the session. The busiest
            # grandstands are those of the afternoon Grand Prix.
            density = np.interp(
                start, [9, 13, 15, 17, 18.5], [0.61, 0.86, 0.98, 0.81, 0.54]
            )
            self.present[:] = self.admission < density
            hours = np.array([t.hours(start, rate) for t in self.tickets]).reshape(
                -1, 2
            )
            self.first, self.last = hours.T
        elif self.now == now:
            return
        self.now = now
        phase = (now - self.depart) % self.period
        here = (now >= self.first) & (now < self.last)
        self.present[self.ids] = here & (phase >= self.away + self.duration)
        # Ordinary adults have no flag aspect ratio. Reserve negative
        # values here to settle the arms and gaze before standing up.
        rest = np.minimum(phase - self.away - self.duration, self.period - phase)
        settle = np.clip(rest / 0.58, 0.0, 1.0)
        self.seats[self.ids, 14] = settle * settle * (3 - 2 * settle) - 1
        outbound = phase < self.duration
        moving = here & (
            outbound | ((phase >= self.away) & (phase < self.away + self.duration))
        )
        self.moving = tuple(
            (
                self.tickets[k],
                bool(outbound[k]),
                float(phase[k] if outbound[k] else phase[k] - self.away[k]),
            )
            for k in np.flatnonzero(moving)
        )
        # Stop conversations with vacant chairs, including a mid-conversation exit.
        a, b = self.peers.T
        both = self.present[a] & self.present[b]
        for side in (a, b):
            self.seats[side, 16] = self.links[side] * both
