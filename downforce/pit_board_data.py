"""Read-only pit board snapshots for the Adelaide circuit renderer."""

from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True, slots=True)
class Board:
    """Unsigned intervals to the adjacent places, and the car's world position."""

    number: int
    position: int
    ahead: str
    behind: str
    remaining: int
    x: float
    y: float


def _interval(race, front, back, distance, length):
    """Use measured metres like the Adelaide tower, or whole laps if lapped."""
    if race.timers[front].invalid or race.timers[back].invalid:
        return "--"
    gap = max(0.0, distance[front] - distance[back])
    laps = int((gap + 1e-6) // length)
    if laps:
        return f"{laps}L"
    # Two finishers covering the same distance no longer have a live metre gap.
    if race.finish[front] is not None and race.finish[back] is not None:
        return "--"
    return f"{gap:.0f}M"


def sample(race) -> tuple[Board, ...]:
    """Freeze the running order in car-number order, independent of camera focus."""
    if not getattr(race, "cars", None):
        return ()

    duel = not hasattr(race, "order")
    final_pass = False
    if duel:
        # In a duel the car indices are 0 and 1, but their numbers are 07 and 09.
        # The signed gap is car 0's projected race distance minus car 1's.
        order = (race.leader, 1 - race.leader)
        length, distance = race._length, (race.gap, 0.0)
    elif hasattr(race, "progress"):
        # GridRace continues to drive the cool-down lap after the timers stop.
        order = [i for i in race.order if i not in race.retired]
        length = race.distance
        distance = [
            timer.laps * length if race.finish[i] is not None else race.progress[i]
            for i, timer in enumerate(race.timers)
        ]
    else:
        # Grand Prix classification already freezes finishers at the line.
        order = [i for i in race.order if i not in race.retired]
        length, distance = race._length, race.distance
        # In this format the winner ends the race for lapped cars at their
        # next crossing. The duel and DF-89 grid run everyone to full distance.
        final_pass = race.winner is not None

    gaps = ["--"]
    for front, back in pairwise(order):
        gaps.append(_interval(race, front, back, distance, length))
    gaps.append("--")
    boards = []
    for rank, i in enumerate(order):
        car = race.cars[i]
        remaining = max(0, race.laps - race.timers[i].laps)
        if race.finish[i] is not None:
            remaining = 0
        elif final_pass:
            remaining = min(1, remaining)
        number = (7, 9)[i] if duel else i + 7
        boards.append(
            Board(number, rank + 1, gaps[rank], gaps[rank + 1], remaining, car.x, car.y)
        )
    return tuple(sorted(boards, key=lambda board: board.number))
