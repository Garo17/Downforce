"""Weekend tyre stock. Codes are local to a driver, never shared between cars."""

from copy import deepcopy
from dataclasses import dataclass, field

from .pressure import Pressure, valid_setup
from .rubber import Rubber
from .stint import CYCLE_DRY, CYCLE_WET, LIFE, WET, cycle_loss, scrubbed
from .tread import Tread

COUNTS = (3, 4, 3, 3)
COMPOUND = {
    f"{prefix}{n:02}": compound
    for compound, prefix in enumerate(("H", "S", "SS", "W"))
    for n in range(1, COUNTS[compound] + 1)
}
CODES = tuple(COMPOUND)
SESSIONS = ("practice", "qualifying", "race")
RESERVES = ("", "qualifying", "race")


def _require(condition):
    if not condition:
        raise ValueError("Invalid tyre allocation.")


def _driver(i):
    _require(type(i) is int and 0 <= i < 6)


def _distance(value):
    _require(type(value) in (int, float) and 0 <= value < 1e9)
    return float(value)


@dataclass(slots=True)
class TyreSet:
    """The last run's readings are retained for inspection after removal."""

    code: str
    reserve: str = ""
    history: list[str] = field(default_factory=list)
    cycles: int = 0
    heated: bool = False
    age: float = 0.0
    km: float = 0.0
    setup: int | tuple = 1
    tread: Tread = field(default_factory=lambda: Tread.uniform(58, 0))
    rubber: Rubber = field(default_factory=Rubber)
    pressure: Pressure = field(default_factory=lambda: Pressure(1))

    @property
    def compound(self):
        return COMPOUND[self.code]

    @property
    def life(self):
        return 1.0 - self.tread.peak

    @property
    def grip_loss(self):
        return cycle_loss(self.cycles)

    @property
    def scrubbed(self):
        return scrubbed(self.cycles, self.age)

    @property
    def damage(self):
        if 0 in self.pressure.psi:
            return "Puncture"
        if any(self.pressure.leak):
            return "Air leak"
        if self.tread.peak >= 1:
            return "Worn out"
        if max(self.rubber.risk) >= 1:
            return "Casing"
        return ""

    @property
    def usable(self):
        return not self.damage

    @property
    def status(self):
        if self.damage:
            return self.damage
        if self.scrubbed:
            return "Scrubbed"
        return "Used" if self.age or self.tread.peak or self.cycles else "New"

    def available(self, session):
        """A qualifying reservation is also released if qualifying is skipped."""
        return self.usable and RESERVES.index(self.reserve) <= SESSIONS.index(session)

    def to_dict(self):
        return {
            "reserve": self.reserve,
            "history": self.history.copy(),
            "cycles": self.cycles,
            "heated": self.heated,
            "age": self.age,
            "km": self.km,
            "setup": self.setup if type(self.setup) is int else list(self.setup),
            "tread": self.tread.to_dict(),
            "rubber": self.rubber.to_dict(),
            "pressure": self.pressure.to_dict(),
        }

    @classmethod
    def from_dict(cls, code, data):
        _require(type(data) is dict and data.keys() == set(cls.__slots__) - {"code"})
        reserve, history = data["reserve"], data["history"]
        _require(reserve in RESERVES)
        _require(type(history) is list and all(item in SESSIONS for item in history))
        cycles, heated = data["cycles"], data["heated"]
        _require(type(cycles) is int and 0 <= cycles < 1e9 and type(heated) is bool)
        setup = data["setup"]
        if type(setup) is list:
            setup = tuple(setup)
        _require(valid_setup(setup))
        return cls(
            code,
            reserve,
            history.copy(),
            cycles,
            heated,
            _distance(data["age"]),
            _distance(data["km"]),
            setup,
            Tread.from_dict(data["tread"]),
            Rubber.from_dict(data["rubber"]),
            Pressure.from_dict(data["pressure"], setup),
        )


class Allocation:
    """One detached store per weekend or race attempt.

    Mounted tyres advance in the ordinary Stint, including during service.
    Keep the pre-run record until the car returns so a queued driver can
    abandon a run without losing a reservation or the last hot readings.
    """

    def __init__(self):
        self.sets = [{code: TyreSet(code) for code in CODES} for _ in range(6)]
        self.fitted = [None] * 6
        self._live = [None] * 6

    def copy(self):
        return deepcopy(self)

    def choose(self, i, compound, session, code=None, exclude=(), laps=0):
        """Suggest stock without spending it. Explicit requests never substitute."""
        _driver(i)
        _require(session in SESSIONS)

        def eligible(item):
            return (
                item.compound == compound
                and item.code != self.fitted[i]
                and item.code not in exclude
                and item.available(session)
            )

        if code is not None:
            if type(code) is not str:
                return None
            item = self.sets[i].get(code)
            return item if item and eligible(item) else None

        def rank(item):
            # Use a sound, previously run set in practice if it can cover
            # the distance. Protect new rubber for qualifying and race day.
            risk = max(
                max(item.rubber.risk), max(item.rubber.blister), max(item.rubber.spots)
            )
            suitable = risk < 0.65 and item.life * LIFE[compound] >= laps
            reuse = session == "practice" and suitable and item.age > 0
            return (
                suitable,
                item.reserve == session,
                reuse,
                item.life - risk,
                -item.cycles,
                -item.age,
            )

        return max(filter(eligible, self.sets[i].values()), key=rank, default=None)

    def fit(self, i, stint, code, session):
        """Fit to a prepared stint. Detached sets cool and get a new cold charge."""
        _driver(i)
        _require(self.fitted[i] is None and code is not None)
        item = self.choose(i, stint.compound, session, code)
        if item is None:
            raise ValueError("Choose an available set of this compound.")
        stint.set_id = code
        stint.age, stint.km = item.age, item.km
        stint.cycles, stint.heated = item.cycles, False
        # Ordinary service supplies fresh air and a warmed tread. Keep its
        # temperatures while restoring only the wear and lasting defects.
        stint.tread.wear[:] = item.tread.wear
        stint.rubber = deepcopy(item.rubber)
        stint.rubber.lock[:] = [0.0] * 4
        stint.set_water(stint.water, stint._speed, stint.film)
        item.history.append(session)
        self.fitted[i], self._live[i] = code, stint
        return item

    def current(self, i, stint):
        """A detached, up-to-date record, including a partial stint."""
        _driver(i)
        code = self.fitted[i]
        _require(
            code is not None
            and code == stint.set_id
            and COMPOUND[code] == stint.compound
        )
        return TyreSet(
            code,
            "",
            self.sets[i][code].history.copy(),
            stint.cycles,
            stint.heated,
            stint.age,
            stint.km,
            stint.setup,
            deepcopy(stint.tread),
            deepcopy(stint.rubber),
            deepcopy(stint.pressure),
        )

    def store(self, i, stint, session):
        """Return a set to its driver without changing live results or their readings."""
        item = self.current(i, stint)
        _require(item.history and item.history[-1] == session)
        old = self.sets[i][item.code]
        if (
            session == "practice"
            and item.age == old.age
            and item.km == old.km
            and item.tread.wear == old.tread.wear
            and all(
                getattr(item.rubber, field) == getattr(old.rubber, field)
                for field in ("grain", "blister", "spots", "risk")
            )
            and not item.damage
        ):
            old.history.pop()
            item = old
        else:
            # The interval off the car represents a full cooldown. Store
            # the hot report unchanged, including any terminal puncture.
            # The set may have crossed the threshold since the last 10 Hz sample.
            hot, _ = CYCLE_WET if item.compound == WET else CYCLE_DRY
            if item.heated or sum(item.pressure.carcass) * 0.25 >= hot:
                item.cycles += 1
                item.heated = False
            self.sets[i][item.code] = item
        self.fitted[i] = self._live[i] = None
        return item

    def load_report(self, i, stint, code):
        """Rebuild last session readings without fitting or using another set."""
        _driver(i)
        _require(type(code) is str and code in COMPOUND)
        item = deepcopy(self.sets[i][code])
        stint.set_id, stint.compound, stint.setup = code, item.compound, item.setup
        stint.age, stint.km = item.age, item.km
        stint.cycles, stint.heated = item.cycles, item.heated
        stint.tread, stint.rubber, stint.pressure = (
            item.tread,
            item.rubber,
            item.pressure,
        )
        stint.set_water(stint.water, stint._speed, stint.film)

    def adopt(self, i, stint, session="race", length=0.0):
        """Assign an ID to an older live set, even if the tyre has already failed."""
        _driver(i)
        _require(self.fitted[i] is None and session in SESSIONS)
        code = next(code for code in CODES if COMPOUND[code] == stint.compound)
        stint.set_id = code
        stint.km = stint.age * length / 1000
        stint.cycles, stint.heated = 0, False
        stint.sample_cycle()
        self.fitted[i], self._live[i] = code, stint
        self.sets[i][code].history.append(session)
        self.sets[i][code] = self.current(i, stint)
        return self.sets[i][code]

    def to_dict(self, stints=None):
        records = []
        for i, row in enumerate(self.sets):
            active = self.fitted[i]
            live = stints[i] if stints is not None else self._live[i]
            record = {code: item.to_dict() for code, item in row.items()}
            if active is not None and live is not None:
                record[active] = self.current(i, live).to_dict()
            records.append(record)
        return {"fitted": self.fitted.copy(), "sets": records}

    @classmethod
    def from_dict(cls, data):
        _require(type(data) is dict and data.keys() == {"sets", "fitted"})
        _require(all(type(row) is list and len(row) == 6 for row in data.values()))
        result = cls()
        for i, (row, active) in enumerate(zip(data["sets"], data["fitted"])):
            _require(type(row) is dict and row.keys() == COMPOUND.keys())
            _require(active is None or (type(active) is str and active in COMPOUND))
            for code in CODES:
                item = TyreSet.from_dict(code, row[code])
                if code == active:
                    _require(not item.reserve and item.history)
                else:
                    _require(not item.heated)
                result.sets[i][code] = item
            result.fitted[i] = active
        return result

    def validate(self, i, row):
        """Check both halves of a live checkpoint before mutating the grid."""
        _driver(i)
        code = self.fitted[i]
        _require(code is not None and row.get("set_id", code) == code)
        item = self.sets[i][code]
        for attr in ("compound", "setup", "age", "tread", "rubber", "pressure"):
            _require(getattr(item, attr) == row[attr])

    def restore(self, i, stint):
        self.validate(i, vars(stint))
        item = self.sets[i][self.fitted[i]]
        stint.set_id, stint.km = item.code, item.km
        stint.cycles, stint.heated = item.cycles, item.heated
        self._live[i] = stint
