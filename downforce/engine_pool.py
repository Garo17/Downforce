"""Weekend engine stock. Each entry keeps three units and shares a crew with its teammate."""

import re
from copy import deepcopy
from dataclasses import dataclass, field

from .engine_tuning import Tune
from .ignition import Ignition, cylinders
from .internals import CRITICAL, PARTS, WARN, EngineInternals

ROLES = ("Practice", "Qualifying", "Race")
MODES = ("Conservation", "Standard", "Push", "Qualifying")
POWER = (0.85, 1.0, 1.03, 1.06)
WEAR = (0.50, 1.0, 1.65, 3.0)
JOBS = (*PARTS, "Bearings", "Pump", "Engine")

# Weekend workshop prices in game pounds and preparation minutes. These jobs
# are done between sessions, separate from the pit stop clock.
BUDGET, MINUTES = 24_000, 360
COSTS = {
    "Fit": (1200, 30),
    "Pistons": (3500, 55),
    "Rings": (1600, 35),
    "Rods": (4000, 65),
    "Crankshaft": (5500, 75),
    "Valves": (2000, 25),
    "Head gasket": (1200, 30),
    "Bearings": (2100, 40),
    "Pump": (1500, 15),
    "Engine": (9000, 120),
}
_HISTORY = 32
_WIDTH = 52


def _require(ok):
    if not ok:
        raise ValueError("Invalid weekend engine stock.")


def _index(i, n):
    return type(i) is int and 0 <= i < n


def _rows(data, n):
    _require(type(data) is list and len(data) == n)
    return data


@dataclass(slots=True)
class EngineUnit:
    """The metal follows this serial number. Fluids are renewed for each outing."""

    serial: str
    role: str
    internals: EngineInternals = field(default_factory=EngineInternals)
    block: float = 0.0
    bearings: float = 0.0
    pump: float = 0.0
    km: float = 0.0
    seconds: float = 0.0
    overrevs: int = 0
    over_limit: bool = False
    history: list[str] = field(default_factory=list)
    revision: int = 0
    tune: Tune = field(default_factory=Tune)
    ignition: Ignition | None = None

    @property
    def spec(self):
        return chr(65 + self.revision)

    def apply_spec(self, car):
        car.engine_tune = self.tune
        car.tune_heat = self.tune.heat
        car.supplier_wear = car.base_supplier_wear * self.tune.wear

    @property
    def wear(self):
        wear = {**self.internals.wear, "Bearings": self.bearings, "Pump": self.pump, "Engine": self.block}
        if self.ignition:
            wear.update(Plugs=self.ignition.plug_wear, Electrics=self.ignition.electrics)
        return wear

    @property
    def worst(self):
        wear = self.wear
        return max(wear, key=wear.get)

    @property
    def severity(self):
        spark = max(self.ignition.electrics, self.ignition.plug_wear) if self.ignition else 0
        return max(self.internals.severity, self.bearings, self.pump, self.block, spark)

    @property
    def life_km(self):
        """Standard-mode estimate at nominal loads, constrained by the weakest part."""
        return 340.0 * (1.0 - self.severity) / self.tune.wear

    @property
    def failure(self):
        failure = self.internals.failure
        if failure:
            return failure
        if self.pump >= 1:
            return "Oil pump failure"
        if self.bearings >= 1:
            return "Engine seizure"
        if self.block >= 1:
            return "Engine failure"
        return self.ignition.failure if self.ignition else ""

    def log(self, msg):
        self.history.append(msg[:_WIDTH])
        del self.history[:-_HISTORY]

    def tick(self, car, dt):
        if dt <= 0:
            return
        if car.rpm < car.IDLE_RPM * 0.5 or (car.clutch and car.clutch.stalled):
            self.over_limit = False
            return
        self.seconds += dt
        self.km += abs(car.speed) * dt / 1000
        above = car.rpm > car.REDLINE_RPM * 1.01
        if above and not self.over_limit:
            self.overrevs += 1
        self.over_limit = above
        self.pump, self.bearings = car.lube.pump_wear, car.lube.bearing_wear

    def capture(self, car, health=None, failure=""):
        """Take final readings after repairs, retirement or the end of a session."""
        self.internals = car.internals
        self.pump, self.bearings = car.lube.pump_wear, car.lube.bearing_wear
        if health is not None:
            # Reliability pegs the engine gauge at 100% for a failed individual
            # part. A new valve or bearing must still be able to save the block.
            gauge = health.damage["Engine"]
            if gauge < 1:
                self.block = max(0.0, gauge - health.defect_share)
            elif not self.internals.failure and self.bearings < 1:
                self.block = 1.0
        if failure in ("Engine failure", "Overheating", "Oil failure"):
            self.block = 1.0
        if self.failure:
            prefix = f"{self.km:.1f} km  /  Out  /  "
            if not self.history or not self.history[-1].startswith(prefix):
                self.log(prefix + (failure or self.failure))

    def _replace(self, job):
        if self.ignition:
            self.ignition.service((job,))
        if job == "Engine":
            self.block = self.bearings = self.pump = 0.0
        elif job == "Bearings":
            self.bearings = 0.0
        elif job == "Pump":
            self.pump = 0.0
        self.internals.service((job,))

    def to_dict(self):
        data = {key: getattr(self, key) for key in self.__slots__}
        data["history"] = self.history.copy()
        data["internals"] = self.internals.to_dict()
        if self.ignition and self.ignition.recorded:
            data["ignition"] = self.ignition.to_dict()
        else:
            del data["ignition"]
        if self.revision:
            data["tune"] = self.tune.to_dict()
        else:
            del data["revision"], data["tune"]
        return data

    @classmethod
    def from_register(cls, data, team=None, role=None):
        """Season serials can move within a constructor, never across teams."""
        _require(type(data) is dict and type(data.get("serial")) is str)
        serial = data["serial"]
        # Three originals plus at most three new deliveries per car per round.
        _require(re.fullmatch(r"(0[789]|1[012])-([1-9]|[123][0-9])", serial))
        _require(team is None or (int(serial[:2]) - 7) // 2 == team)
        _require(data.get("role") in ROLES)
        unit = cls(serial, role or data["role"])
        unit._load(data)
        return unit

    def _load(self, data):
        _require(type(data) is dict)
        fields = set(self.__slots__) - {"ignition"}
        if "ignition" in data:
            self.ignition = Ignition.from_dict(data["ignition"])
            fields.add("ignition")
        if "revision" in data:
            _require(data.keys() == fields and _index(data["revision"], 6) and data["revision"] > 0)
            self.revision, self.tune = data["revision"], Tune.from_dict(data["tune"])
            _require(self.tune != Tune())
        else:
            _require(data.keys() == fields - {"revision", "tune"})
        _require(data["serial"] == self.serial and data["role"] == self.role)
        for key in ("pump", "bearings", "block", "km", "seconds"):
            value = data[key]
            limit = 1e9 if key in ("km", "seconds") else 1
            _require(type(value) in (float, int) and 0 <= value <= limit)
            setattr(self, key, float(value))
        _require(_index(data["overrevs"], 10**9) and type(data["over_limit"]) is bool)
        self.overrevs, self.over_limit = data["overrevs"], data["over_limit"]
        history = data["history"]
        _require(type(history) is list and len(history) <= _HISTORY)
        _require(all(type(s) is str and 0 < len(s) <= _WIDTH and s.isprintable() for s in history))
        self.history = history.copy()
        self.internals = EngineInternals.from_dict(data["internals"])


class EnginePool:
    """A complete weekend allocation. A restart can clone the pre-session stock."""

    def __init__(self):
        self.units = [
            [EngineUnit(f"{number:02}-{j + 1}", role) for j, role in enumerate(ROLES)]
            for number in range(7, 13)
        ]
        self.fitted = [0] * 6
        self.modes = [1] * 6
        self.trims = [(0, 0)] * 6
        self.funds = [BUDGET] * 3
        self.minutes = [MINUTES] * 3
        self.away = set()

    def copy(self):
        return deepcopy(self)

    def current(self, i):
        _require(_index(i, 6))
        return self.units[i][self.fitted[i]]

    def issue(self, i, j, job):
        if not (_index(i, 6) and _index(j, 3) and type(job) is str and job in COSTS):
            return "Invalid engine order."
        unit = self.units[i][j]
        if unit.serial in self.away:
            return "Away for a factory rebuild."
        if job == "Fit":
            if j == self.fitted[i]:
                return "Already fitted."
            if unit.failure:
                return "Repair this engine before fitting."
        elif not (unit.severity if job == "Engine" else unit.wear[job]):
            return "No wear to repair."
        cost, minutes = COSTS[job]
        if cost > self.funds[i // 2]:
            return "Insufficient workshop funds."
        if minutes > self.minutes[i // 2]:
            return "Not enough preparation time."
        return ""

    def work(self, i, j, job):
        """Validate the entire order before spending shared resources."""
        issue = self.issue(i, j, job)
        if issue:
            raise ValueError(issue)
        cost, minutes = COSTS[job]
        self.funds[i // 2] -= cost
        self.minutes[i // 2] -= minutes
        unit = self.units[i][j]
        if job == "Fit":
            self.current(i).log(f"Removed for {unit.serial}")
            self.fitted[i] = j
            event = "Fitted"
        else:
            unit._replace(job)
            event = "Rebuilt" if job == "Engine" else f"New {job.lower()}"
        unit.log(f"{unit.km:.1f} km  /  {event}  /  £{cost:,}  {minutes}m")

    def _choose(self, i, stage):
        """Reserve the race motor unless neither other unit is safe to run."""
        row = self.units[i]
        role = ROLES.index(stage)
        order = (role, *(j for j in range(3) if j != role))
        choices = [j for j in order if row[j].serial not in self.away and not row[j].failure]
        if not choices:
            return
        if stage == "Race":
            j = min(choices, key=lambda j: row[j].severity)
        else:
            j = next((j for j in choices if row[j].severity < CRITICAL), choices[0])
        if not self.issue(i, j, "Fit"):
            self.work(i, j, "Fit")

    def _rescue(self, i):
        """A driver cannot be stranded after a failure, even on an exhausted budget."""
        row = self.units[i]
        available = (j for j in range(3) if row[j].serial not in self.away)
        j = min(available, key=lambda n: row[n].severity)
        if row[j].failure:
            j, job = self.fitted[i], "Engine"
        else:
            job = "Fit"
        if not self.issue(i, j, job):
            self.work(i, j, job)
        else:
            if job == "Engine":
                row[j]._replace("Engine")
            self.fitted[i] = j
            row[j].log("Emergency rebuild" if job == "Engine" else "Emergency fit")

    def begin(self, stage, *, delegate=False):
        _require(stage in ROLES)
        for i in range(6):
            ai = i >= 2 or delegate
            if ai:
                self._choose(i, stage)
            if self.current(i).failure:
                self._rescue(i)
            unit = self.current(i)
            if ai:
                if stage == "Practice" or unit.severity >= CRITICAL:
                    self.modes[i] = 0
                elif stage == "Qualifying":
                    self.modes[i] = 2 if unit.severity >= WARN else 3
                else:
                    self.modes[i] = 1
            unit.over_limit = False
            if unit.ignition:
                unit.ignition.prepare()
            spec = f"  /  Spec {unit.spec}" if unit.revision else ""
            unit.log(f"{unit.km:.1f} km  /  {stage}  /  {MODES[self.modes[i]]}{spec}")

    def install(self, i, car, health=None):
        """Fit the selected metal to a freshly prepared car, keeping its fluid setup."""
        unit = self.current(i)
        _require(unit.serial not in self.away)
        car.engine_unit, car.engine_mode = unit, self.modes[i]
        count = cylinders(car, i)
        if unit.ignition is None or unit.ignition.count != count:
            unit.ignition = Ignition(count)
        car.ignition = unit.ignition
        car.engine_trim = self.trims[i]
        unit.apply_spec(car)
        car.internals = unit.internals
        car.lube.pump_wear, car.lube.bearing_wear = unit.pump, unit.bearings
        # Restoring a completed qualifying sheet may refit a failed unit for
        # inspection only. A new outing has already been checked by begin().
        if unit.pump >= 1:
            car.lube.failure = "Oil pump failure"
            car.lube.pressure = 0.0
        elif unit.bearings >= 1:
            car.lube.failure = "Engine seizure"
        car.lube._alerts()
        if health is not None:
            health.damage["Engine"], health.damage["Pump"] = unit.block, unit.pump
            health.apply(car)
        else:
            car.drive_factor = 1 - 0.52 * max(0.0, unit.block - 0.16)

    def to_dict(self):
        data = {
            "units": [[unit.to_dict() for unit in row] for row in self.units],
            "fitted": self.fitted.copy(),
            "modes": self.modes.copy(),
            "funds": self.funds.copy(),
            "minutes": self.minutes.copy(),
        }
        if any(pair != (0, 0) for pair in self.trims):
            data["trims"] = [list(pair) for pair in self.trims]
        # Retain the fixed-serial weekend format for unchanged and legacy grids.
        if self.away or any(
            u.serial != f"{i + 7:02}-{j + 1}"
            for i, row in enumerate(self.units) for j, u in enumerate(row)
        ):
            data["away"] = sorted(self.away)
        return data

    @classmethod
    def from_dict(cls, raw):
        pool = cls()
        optional = {"away", "trims"}
        _require(type(raw) is dict and raw.keys() - optional == vars(pool).keys() - optional)
        if "trims" in raw:
            for i, pair in enumerate(_rows(raw["trims"], 6)):
                _require(all(type(v) is int and -2 <= v <= 2 for v in _rows(pair, 2)))
                pool.trims[i] = tuple(pair)
        for key, limit in (("fitted", 3), ("modes", 4), ("funds", BUDGET + 1), ("minutes", MINUTES + 1)):
            values = _rows(raw[key], len(getattr(pool, key)))
            _require(all(_index(v, limit) for v in values))
            setattr(pool, key, values.copy())
        serials = set()
        for i, row in enumerate(_rows(raw["units"], 6)):
            for j, data in enumerate(_rows(row, 3)):
                if "away" in raw:
                    unit = EngineUnit.from_register(data, i // 2, ROLES[j])
                    _require(unit.serial not in serials)
                    serials.add(unit.serial)
                    pool.units[i][j] = unit
                else:
                    pool.units[i][j]._load(data)
        if "away" in raw:
            away = raw["away"]
            _require(type(away) is list and len(away) <= 12)
            _require(all(type(s) is str and s in serials for s in away))
            pool.away = set(away)
            _require(len(pool.away) == len(away))
            _require(all(pool.current(i).serial not in pool.away for i in range(6)))
        return pool
