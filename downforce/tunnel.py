"""Wind tunnel balances for the GP1 wing and underfloor models.

Loads are additional to the bare car, in newtons. Each station samples steady,
level running, without traffic, slip or a bump. Only the instrument's readout
is rounded. Neither the wing coefficients nor the race car are altered.
"""

from dataclasses import asdict, dataclass, field, replace
from math import isfinite

from .aerodynamics import Wing
from .championship import CALENDAR
from .ground_effect import Floor
from .technology import low_rule
from .vehicle import Car

SPEEDS = tuple(range(100, 301, 25))
FEES = (6, 4, 3, 2, 1)
RESOLUTION = (25, 10, 5, 2, 1)
KEEP = 24


@dataclass(frozen=True)
class Balance:
    front: int
    rear: int
    drag: int

    @property
    def load(self):
        return self.front + self.rear

    @property
    def bias(self):
        return 100 * self.front / self.load if self.load else None

    @property
    def efficiency(self):
        return self.load / self.drag if self.drag else None


def measure(wing, speed, floor=None, resolution=1):
    """Use the race car's axle split for the floor load. Speed is in km/h."""
    v = speed / 3.6
    front, rear, drag = wing.front_force(v), wing.rear_force(v), wing.drag(v)
    if floor and floor.active:
        reading = floor.sample(v)
        share = Car.REAR / (Car.FRONT + Car.REAR)
        front += reading.load * share
        rear += reading.load * (1 - share)
        drag += reading.drag

    def display(value):
        return round(value / resolution) * resolution

    return Balance(display(front), display(rear), display(drag))


@dataclass(frozen=True)
class Run:
    year: int
    round_no: int
    track: str
    car: int
    reference: Wing
    candidate: Wing
    level: int | None
    ride: int | None
    laps: tuple[float, float] | None = None

    @property
    def fee(self):
        return 0 if self.level is None else FEES[self.level]

    @property
    def resolution(self):
        return 1 if self.level is None else RESOLUTION[self.level]

    @property
    def floor(self):
        return None if self.ride is None else Floor(self.year, True, self.ride)

    def station(self, speed):
        return tuple(measure(w, speed, self.floor, self.resolution) for w in (self.reference, self.candidate))

    @property
    def period(self):
        return self.year, self.round_no

    def same_test(self, other):
        return replace(self, laps=None) == replace(other, laps=None)

    def check(self, circuits=CALENDAR):
        def integer(v, lo, hi):
            return type(v) is int and lo <= v <= hi

        a, b = self.reference, self.candidate
        if not (
            integer(self.year, 1968, 9999) and integer(self.round_no, 1, len(CALENDAR))
            and integer(self.car, 0, 1) and self.track in circuits and integer(self.level, 0, 4)
            and a.stage and (a.stage == 3) == low_rule(self.year, self.round_no - 1)
            and a != b and (a.stage, a.quality) == (b.stage, b.quality)
        ):
            raise ValueError("Invalid tunnel test.")
        if self.ride is not None:
            Floor(self.year, True, self.ride)
        if self.laps is not None and not (
            len(self.laps) == 2 and all(type(t) is float and isfinite(t) and 0 < t <= 240 for t in self.laps)
        ):
            raise ValueError("Invalid validation laps.")


def current_period(c):
    return c.year, len(c.season.records) + 1


def floor_setting(c, car):
    return c.ground.ride[car] if c and c.ground.tunnels else None


@dataclass
class TunnelLog:
    runs: list[Run] = field(default_factory=list)

    def remaining(self, c):
        used = sum(r.period == current_period(c) for r in self.runs)
        return 1 + c.factory.levels[4] - used

    def find(self, run):
        return next((old for old in reversed(self.runs) if old.same_test(run)), None)

    @staticmethod
    def current(c, run):
        if current_period(c) != run.period or c.season.complete or c.season.checkpoint is not None:
            return False
        if run.track not in c.season.calendar:
            return False
        hardware = c.aero.wings[run.car]
        return ((hardware.stage, hardware.quality) == (run.reference.stage, run.reference.quality)
                and floor_setting(c, run.car) == run.ride)

    def issue(self, c, run):
        if not run.reference.stage:
            return "Build wings in Research from 1968 to test a trim."
        if run.reference == run.candidate:
            return "Change a wing angle to compare two trims."
        if c is None:
            return ""
        if c.season.complete or c.season.checkpoint is not None:
            return "Book the tunnel between race weekends."
        if not self.current(c, run) or run.level != c.factory.levels[4]:
            return "The specification changed. Set up another test."
        if self.find(run):
            return "Already tested. Open the run log."
        if self.remaining(c) <= 0:
            return "No slots left. Race to open the next test window."
        if run.fee > c.available:
            return "Insufficient funds after reserves."
        return ""

    def record(self, c, run):
        reason = self.issue(c, run)
        if reason:
            raise ValueError(reason)
        if c:
            run.check(c.season.calendar)
            if run.laps is not None:
                raise ValueError("Validate the measured setup on track first.")
            c.funds -= run.fee
            team = c.factory.teams[0]
            team.knowledge = min(100, team.knowledge + 2)
            c.journal.append(f"R{run.round_no:02}   Wind tunnel   Car 0{7 + run.car}   "
                             f"F{run.candidate.front} R{run.candidate.rear}   -£{run.fee}k")
            c._bind()
        self.runs.append(run)
        self.runs = self.runs[-KEEP:]

    def validate(self, run, lap_a, lap_b):
        tested = replace(run, laps=(float(lap_a), float(lap_b)))
        self.runs[self.runs.index(run)] = tested
        return tested

    def to_dict(self):
        return [asdict(r) for r in self.runs]

    @classmethod
    def read(cls, data, c):
        if not isinstance(data, list) or len(data) > KEEP:
            raise ValueError("Invalid wind tunnel log.")
        log = cls()
        first_year = c.year - len(c.history)
        calendars = {first_year + i: year.season.calendar for i, year in enumerate(c.history)}
        calendars[c.year] = c.season.calendar
        for row in data:
            item = dict(row)
            item["reference"] = Wing(**item["reference"])
            item["candidate"] = Wing(**item["candidate"])
            if item.get("laps") is not None:
                item["laps"] = tuple(item["laps"])
            run = Run(**item)
            # Older campaign saves could record tests at any original circuit.
            run.check((*CALENDAR, *calendars.get(run.year, ())))
            if (run.period > current_period(c) or run.level > c.factory.levels[4]
                    or (log.runs and (run.period < log.runs[-1].period or run.level < log.runs[-1].level))
                    or sum(r.period == run.period for r in log.runs) >= 1 + run.level
                    or log.find(run)):
                raise ValueError("Inconsistent wind tunnel history.")
            log.runs.append(run)
        return log
