"""Timing and driver communication available to the GP1 pit wall."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Equipment:
    name: str
    paper: bool = False
    radio: bool = True
    telemetry: bool = False


STOPWATCH = Equipment("Stopwatch lap chart", paper=True, radio=False)
RADIO = Equipment("Radio lap chart", paper=True)
COMPUTER = Equipment("Computer timing")
TELEMETRY = Equipment("Live telemetry", telemetry=True)
MODES = ((1991, TELEMETRY), (1984, COMPUTER), (1977, RADIO), (1967, STOPWATCH))
TACTICS = ("race", "defend", "hold", "yield")


class RaceTiming:
    def __init__(self, year, start):
        self.year = year
        self.equipment = next((mode for first, mode in MODES if year >= first), STOPWATCH)
        self.start = tuple(start)
        self.crossings = [{} for _ in self.start]
        self.pending = [{}, {}]

    def defer(self, gp, i, command, value, current):
        """Pre-race instructions are briefed on the grid. Board calls wait for the line."""
        if self.equipment.radio or gp.countdown:
            return False
        row = self.pending[i]
        if value == current:
            row.pop(command, None)
        else:
            row[command] = value
        return True

    def at_line(self, race, i, event):
        """Observe valid completed laps. A forward invalid crossing can still read a board."""
        timer = race.timers[i]
        if event in ("lap", "best"):
            self.crossings[i][timer.laps] = race.elapsed - timer.elapsed
        return event in ("start", "lap", "best") or (
            event == "invalid" and timer.active and not timer.invalid
        )

    def take_orders(self, i):
        row = self.pending[i]
        self.pending[i] = {}
        return row

    def order(self, race):
        """Rank by completed laps and the order in which those laps were logged."""
        return sorted(
            self.start,
            key=lambda i: (
                i in race.retired,
                -race.timers[i].laps,
                self.crossings[i].get(race.timers[i].laps, float("inf")),
            ),
        )

    def gap(self, race, i, leader):
        if i in race.retired:
            return "OUT"
        lap = race.timers[i].laps
        if not lap:
            return "GRID" if not race.elapsed else "—"
        if i == leader:
            return "LEAD"
        stamp = self.crossings[i].get(lap)
        lead_stamp = self.crossings[leader].get(lap)
        return f"{stamp - lead_stamp:+.1f}" if stamp is not None and lead_stamp is not None else "—"

    def record(self, active):
        return {
            "crossings": [[list(item) for item in row.items()] for row in self.crossings],
            "pending": [
                {kind: list(value) if kind == "tactic" else value for kind, value in row.items()}
                if i in active else {}
                for i, row in enumerate(self.pending)
            ],
        }

    def restored(self, raw, rows, gates):
        """Decode a checkpoint into new state so a failed read cannot mutate the race."""
        copy = RaceTiming(self.year, self.start)
        if raw is None:
            for i, stamps in enumerate(rows["race"]["_stamps"]):
                laps = rows["timers"][i]["laps"]
                copy.crossings[i] = {
                    lap: stamps[lap * gates] for lap in range(1, laps + 1) if lap * gates in stamps
                }
            return copy
        _require(type(raw) is dict and raw.keys() == {"crossings", "pending"})
        _require(type(raw["crossings"]) is list and len(raw["crossings"]) == len(self.start))
        _require(type(raw["pending"]) is list and len(raw["pending"]) == 2)
        for i, entries in enumerate(raw["crossings"]):
            _require(type(entries) is list)
            lap, stamp = 0, -1
            for entry in entries:
                _require(type(entry) is list and len(entry) == 2)
                number, time = entry
                _require(type(number) is int and lap < number <= rows["timers"][i]["laps"])
                _require(type(time) in (int, float) and isfinite(time))
                _require(0 <= time <= rows["race"]["elapsed"] and time > stamp)
                lap, stamp = number, time
                copy.crossings[i][lap] = stamp
        for i, row in enumerate(raw["pending"]):
            _require(type(row) is dict and row.keys() <= {"pace", "mix", "tactic", "revs"})
            _require(not row or (
                not self.equipment.radio and not rows["director"]["countdown"] and i in rows["race"]["active"]
            ))
            for kind, value in row.items():
                if kind == "tactic":
                    _require(type(value) is list and len(value) == 2 and value[0] in TACTICS)
                    _require(type(value[1]) is bool and (not value[1] or value[0] == "yield"))
                    value = tuple(value)
                elif kind == "revs":
                    _require(type(value) is bool)
                else:
                    _require(type(value) is int and 0 <= value < 3)
                copy.pending[i][kind] = value
        return copy


def _require(condition):
    if not condition:
        raise ValueError("Invalid period timing state.")
