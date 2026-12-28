"""Season register for all three teams. Factory quotes use whole thousands of pounds."""

from dataclasses import asdict, dataclass

from .engine_pool import BUDGET, MINUTES, ROLES, EnginePool, EngineUnit

# Days from one round to the next. A factory order placed before a weekend
# cannot be delivered until the cars have returned from that Grand Prix.
GAPS = (14, 7, 14, 14, 7, 14, 7, 14, 14, 7, 14, 0)


def _check(ok, message="Invalid season engine register."):
    if not ok:
        raise ValueError(message)


def day_at(n):
    """Calendar day after n classified rounds, starting on day zero."""
    _check(type(n) is int and 0 <= n <= len(GAPS))
    return sum(GAPS[:n])


ROUNDS_BY_DAY = {day_at(n): n for n in range(len(GAPS))}


@dataclass(frozen=True, slots=True)
class Job:
    serial: str
    kind: str
    due: int
    cost: int


class SeasonEngines:
    """Only a classified weekend advances the register and its factory queue."""

    def __init__(self):
        self.pool = EnginePool()
        self.day = 0
        self.jobs = []
        self.retired = []

    def _slot(self, i, j):
        _check(type(i) is int and 0 <= i < 2, "Choose a team car.")
        _check(type(j) is int and 0 <= j < 3, "Choose an engine.")
        unit = self.pool.units[i][j]
        _check(not any(job.serial == unit.serial for job in self.jobs), "Factory order pending.")
        return unit

    @staticmethod
    def _price(kind, offer):
        if kind == "Rebuild":
            return (5, 7) if offer and offer.works else (7, 10)
        _check(kind == "Replace", "Unknown factory service.")
        return (offer.price, offer.days) if offer else (15, 14)

    def _terms(self, kind, offer):
        cost, days = self._price(kind, offer)
        _check(self.day + days <= sum(GAPS), "Delivery would miss the last Grand Prix.")
        return cost, days

    def validate_orders(self, offers=None):
        """Check outstanding quotes against the contracts in the enclosing save."""
        if offers is None:
            offers = (None,) * 3
        _check(len(offers) == 3)
        for job in self.jobs:
            team = (int(job.serial[:2]) - 7) // 2
            cost, days = self._price(job.kind, offers[team])
            ordered = job.due - days
            _check(job.cost == cost and ordered in ROUNDS_BY_DAY and ordered <= self.day,
                   "Factory order does not match the supplier contract.")

    def quote(self, i, j, kind, offer=None):
        unit = self._slot(i, j)
        if kind == "Rebuild":
            _check(j != self.pool.fitted[i], "Fit another engine before sending this one away.")
            _check(unit.severity, "No wear to repair.")
        return self._terms(kind, offer)

    def _dispatch(self, unit, kind, cost, days):
        job = Job(unit.serial, kind, self.day + days, cost)
        self.jobs.append(job)
        if kind == "Rebuild":
            self.pool.away.add(unit.serial)
        unit.log(f"Day {self.day}  /  {kind}  £{cost}k  /  Due day {job.due}")

    def order(self, i, j, kind, offer=None):
        cost, days = self.quote(i, j, kind, offer)
        self._dispatch(self.pool.units[i][j], kind, cost, days)
        return cost

    def exchange_issue(self, i, j, other_j):
        try:
            a = self._slot(i, j)
            b = self._slot(1 - i, other_j)
        except ValueError as exc:
            return str(exc)
        if (j == self.pool.fitted[i] and b.failure) or (other_j == self.pool.fitted[1 - i] and a.failure):
            return "Cannot fit a failed engine. Choose a spare slot."
        return ""

    def exchange(self, i, j, other_j):
        """The slot determines the suggested use. The serial keeps its full history."""
        issue = self.exchange_issue(i, j, other_j)
        _check(not issue, issue)
        row, sister = self.pool.units[i], self.pool.units[1 - i]
        row[j], sister[other_j] = sister[other_j], row[j]
        for car, slot in ((i, j), (1 - i, other_j)):
            unit = self.pool.units[car][slot]
            unit.role = ROLES[slot]
            unit.log(f"Day {self.day}  /  To car {7 + car:02}  /  {unit.role}")

    def matches(self, pool):
        """A running weekend can fit and repair engines, but cannot trade them."""
        if not isinstance(pool, EnginePool) or pool.away != self.pool.away or len(pool.units) != 6:
            return False
        for before, after in zip(self.pool.units, pool.units):
            if len(after) != 3:
                return False
            for a, b in zip(before, after):
                if (a.serial != b.serial or a.role != b.role
                        or a.revision != b.revision or a.tune != b.tune):
                    return False
                if b.km < a.km or b.seconds < a.seconds or b.overrevs < a.overrevs:
                    return False
                if a.serial in pool.away and b.to_dict() != a.to_dict():
                    return False
        return True

    def _rival(self, i, offer):
        """Service at most one unit per car. A works team intervenes earlier."""
        row = self.pool.units[i]
        pending = {job.serial for job in self.jobs}
        choices = [j for j, u in enumerate(row) if u.serial not in pending]
        if not choices:
            return
        j = max(choices, key=lambda n: row[n].severity)
        unit = row[j]
        if unit.severity < (0.38 if offer and offer.works else 0.54):
            return
        kind = "Replace" if unit.severity >= 0.85 else "Rebuild"
        try:
            cost, days = self._terms(kind, offer)
        except ValueError:
            return  # No remaining round in which to use the delivery.
        if kind == "Rebuild" and self.pool.fitted[i] == j:
            spares = [u for u in row if u is not unit and u.serial not in self.pool.away and not u.failure]
            if not spares:
                return
            spare = min(spares, key=lambda u: u.severity)
            self.pool.fitted[i] = row.index(spare)
            spare.log(f"Day {self.day}  /  Fitted for {unit.serial}")
        self._dispatch(unit, kind, cost, days)

    def _deliver(self):
        slots = {unit.serial: (i, j) for i, row in enumerate(self.pool.units) for j, unit in enumerate(row)}
        built = {*slots, *(u.serial for u in self.retired)}
        for job in self.jobs:
            if job.due > self.day:
                continue
            i, j = slots[job.serial]
            unit = self.pool.units[i][j]
            if job.kind == "Rebuild":
                unit._replace("Engine")
                self.pool.away.remove(job.serial)
                unit.log(f"Day {job.due}  /  Factory rebuild complete")
            else:
                # The trade-in stays available until the replacement actually arrives.
                self.retired.append(unit)
                prefix = f"{7 + i:02}-"
                sequence = 1 + sum(s.startswith(prefix) for s in built)
                serial = prefix + str(sequence)
                built.add(serial)
                unit.log(f"Day {job.due}  /  Retired for {serial}")
                fresh = EngineUnit(serial, ROLES[j], revision=unit.revision, tune=unit.tune)
                fresh.log(f"Day {job.due}  /  New engine for {job.serial}")
                self.pool.units[i][j] = fresh
        self.jobs = [job for job in self.jobs if job.due > self.day]

    def advance(self, pool, round_no, offers=None):
        _check(type(round_no) is int and 1 <= round_no <= len(GAPS))
        _check(self.day == day_at(round_no - 1), "Engine register is on another round.")
        _check(self.matches(pool), "Weekend engines do not match the season register.")
        if offers is None:
            offers = (None,) * 3
        _check(len(offers) == 3)
        self.pool = pool.copy()
        if GAPS[round_no - 1]:
            for i in range(2, 6):
                self._rival(i, offers[i // 2])
        self.day = day_at(round_no)
        self._deliver()
        self.pool.minutes = [MINUTES] * 3
        self.pool.funds = [BUDGET] * 3
        self.pool.modes = [1] * 6
        self.pool.trims = [(0, 0)] * 6

    def to_dict(self):
        return {
            "day": self.day,
            "pool": self.pool.to_dict(),
            "jobs": [asdict(job) for job in self.jobs],
            "retired": [unit.to_dict() for unit in self.retired],
        }

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == {"day", "pool", "jobs", "retired"})
        obj = cls()
        obj.day = raw["day"]
        _check(type(obj.day) is int and obj.day in ROUNDS_BY_DAY)
        rounds = ROUNDS_BY_DAY[obj.day]
        obj.pool = EnginePool.from_dict(raw["pool"])
        active = {u.serial: u for row in obj.pool.units for u in row}
        _check(type(raw["retired"]) is list and len(raw["retired"]) <= 18 * rounds)
        obj.retired = [EngineUnit.from_register(item) for item in raw["retired"]]
        # The complete build sequence must be accounted for, even after trades.
        serials = [*active, *(u.serial for u in obj.retired)]
        for number in range(7, 13):
            seq = sorted(int(s[3:]) for s in serials if s.startswith(f"{number:02}-"))
            _check(3 <= len(seq) <= 3 * (1 + rounds) and seq == list(range(1, len(seq) + 1)))
        _check(type(raw["jobs"]) is list and len(raw["jobs"]) <= 18)
        pending = set()
        for item in raw["jobs"]:
            _check(type(item) is dict and item.keys() == {"serial", "kind", "due", "cost"})
            job = Job(**item)
            _check(type(job.serial) is str and job.serial in active and job.serial not in pending)
            _check(job.kind in ("Rebuild", "Replace"))
            _check(type(job.cost) is int and 1 <= job.cost <= 100)
            _check(type(job.due) is int and obj.day < job.due <= min(sum(GAPS), obj.day + 30))
            if job.kind == "Rebuild":
                _check(active[job.serial].severity and job.cost in (5, 7))
                ordered = job.due - (7 if job.cost == 5 else 10)
                _check(ordered in ROUNDS_BY_DAY and ordered <= obj.day)
            obj.jobs.append(job)
            pending.add(job.serial)
        _check(obj.pool.away == {job.serial for job in obj.jobs if job.kind == "Rebuild"})
        return obj
