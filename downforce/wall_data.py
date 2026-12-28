"""Immutable pit wall readings. Car numbers, not positions, identify a desk."""

from dataclasses import dataclass
from math import inf

from .race_control import ESCORT, HOLD

CALL_TIME = 9.0
REACTION = 3.5
VICTORY = 7.0


@dataclass(frozen=True, slots=True)
class Reading:
    number: int
    position: int
    laps: int
    lap_ms: int | None
    status: str
    age: float
    reason: str = ""
    drill: bool = False

    @property
    def screen(self):
        return self.number, self.position, self.laps, self.lap_ms, self.status

    @property
    def event(self):
        if self.status == "WIN" and self.age < VICTORY:
            return "win"
        if self.status in ("OUT", "BOX", "PASS") and self.age < REACTION:
            return self.status.lower()
        return None


def sample(race, boards, countdown, visits=()):
    """Read past events without polling for edges in a graphics worker.

    A six-car GP supplies its actual pit visits. The exhibition has no stop
    strategy, so only a spectator's explicit call can put a team on standby.
    """
    if not boards and not getattr(race, "retired", None):
        return ()
    grid = hasattr(race, "wall_calls")
    if not grid and not visits:
        return ()
    positions = {b.number: b.position for b in boards}
    now = race.elapsed
    moves = {}
    if grid:
        for move in reversed(race.passes):
            if now - move.time >= REACTION:
                break
            moves.setdefault(move.driver, move.time)
    phase = race.director.phase if grid else "racing"
    result = []
    for i, timer in enumerate(race.timers):
        reason, drill = "", False
        since = 0.0
        if i in race.retired:
            status = "OUT"
            since = race.retired_at[i] if grid else now - REACTION
            reason = race.reasons[i] if grid else ""
        elif race.finish[i] is not None:
            status = "WIN" if i == race.winner else "FIN"
            since = race.finish[i]
        elif countdown:
            status = "GRID"
        elif visits and visits[i] is not None:
            status, since = "BOX", visits[i].arrived
        elif grid and now - race.wall_calls.get(i, -inf) < CALL_TIME:
            status, since, drill = "BOX", race.wall_calls[i], True
        elif phase in HOLD:
            status = "RED"
        elif phase in ESCORT:
            status = "SC"
        elif grid and i in race.director.restricted:
            status = "YEL"
        elif i in moves:
            status, since = "PASS", moves[i]
        else:
            status = "RACE"
        last = round(timer.last * 1000) if timer.last is not None else None
        result.append(
            Reading(
                i + 7,
                positions.get(i + 7, 0),
                timer.laps,
                last,
                status,
                max(0.0, now - since),
                reason,
                drill,
            )
        )
    return tuple(result)


def priority(pair):
    """Select one team reaction while each engineer still tracks their own car."""
    for action in ("win", "out", "box", "pass"):
        matches = [r for r in pair if r.event == action]
        if matches:
            return min(matches, key=lambda r: r.age)
    return None
