"""The 1967 GP1 championship. The signed-off classifications are the source of both tables."""

import json
import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import mkstemp

from . import gear_setup as gears
from . import (
    mechanics,
    personnel,
    politics,
    psychology,
    relationships,
    strategists,
    technical,
)
from .brake_setup import BrakeSetup, read_setup, setup_entry
from .brake_setup import check_pair as check_brakes
from .engine_pool import BUDGET
from .grand_prix import DISTANCES, FIELD, POINTS, TEAMS, GrandPrix
from .ground_effect import FloorGrid
from .paddock.entries import EntrySheet, Register
from .paddock.records import load as read_record
from .season_engines import SeasonEngines, day_at
from .suspension import Suspension, check_pair
from .technology import standard
from .turbo_era import BAN, DEBUT, EraGrid
from .weather import MODES

CALENDAR = (
    "Goldstone",
    "Aleph_Park",
    "Farang",
    "Villa",
    "Clementine",
    "Sandwort",
    "Mozarelli",
    "Marin_Beach",
    "Azelia",
    "Del_Lago",
    "Mizuki",
    "Jasmine",
)
COUNTING_ROUNDS = len(CALENDAR) - 2
VERSION = 1
DRIVERS = range(len(FIELD))


def suspension_entry(pair):
    """Keep car-number order, including the stock car in a mixed entry."""
    return [setup.to_dict() if setup is not None else None for setup in pair]


def read_suspension(raw, ground=None):
    if type(raw) is not list or len(raw) != 2:
        raise ValueError("Invalid suspension entry.")
    pair = tuple(Suspension.from_dict(item) if item is not None else None for item in raw)
    check_pair(pair, ground)
    return pair


@dataclass(frozen=True)
class RaceRecord:
    """Grid and order contain driver indices. Each remaining column is indexed by driver."""

    track: str
    seed: int
    weather: str
    grid: tuple[int, ...]
    qualifying: tuple[float | None, ...]
    order: tuple[int, ...]
    finish: tuple[float | None, ...]
    laps: tuple[int, ...]
    reasons: tuple[str, ...]
    fastest: tuple[int, float] | None
    suspension: tuple[Suspension | None, Suspension | None] | None = None
    brake_setup: tuple[BrakeSetup, BrakeSetup] | None = None
    gear_setup: tuple[gears.GearSetup, gears.GearSetup] | None = None
    entry: EntrySheet | None = None

    def to_dict(self):
        data = asdict(self)
        if self.entry is None:
            del data["entry"]
        for key, pair, encode in (
            ("suspension", self.suspension, suspension_entry),
            ("brake_setup", self.brake_setup, setup_entry),
            ("gear_setup", self.gear_setup, gears.setup_entry),
        ):
            if pair is None:
                del data[key]
            else:
                data[key] = encode(pair)
        return data

    @property
    def winner(self):
        return self.order[0] if self.finish[self.order[0]] is not None else None

    @property
    def pole(self):
        return self.grid[0] if self.qualifying[self.grid[0]] is not None else None

    @property
    def points(self):
        scale = self.entry.scale if self.entry else POINTS
        return tuple(scale[self.order.index(i)] if self.finish[i] is not None else 0 for i in DRIVERS)

    def validate(self, track, seed, laps):
        if self.track != track or type(self.seed) is not int or self.seed != seed:
            raise ValueError("This result is for a different championship round.")
        if self.weather not in ("DRY", "MIXED", "RAIN"):
            raise ValueError("Unknown race conditions.")
        for positions in (self.order, self.grid):
            if not all(type(i) is int for i in positions) or sorted(positions) != list(DRIVERS):
                raise ValueError("Each driver must appear exactly once.")
        for column in (self.finish, self.laps, self.reasons, self.qualifying):
            if len(column) != len(FIELD):
                raise ValueError("Missing a driver's race data.")
        if any(type(n) is not int or not 0 <= n <= laps for n in self.laps):
            raise ValueError("Invalid lap count.")
        if not all(isinstance(reason, str) for reason in self.reasons):
            raise ValueError("Invalid retirement reason.")
        if any(t is not None and not _valid_time(t) for t in self.finish + self.qualifying):
            raise ValueError("Invalid timing data.")
        if self.fastest is not None and (
            len(self.fastest) != 2
            or type(self.fastest[0]) is not int
            or self.fastest[0] not in DRIVERS
            or not _valid_time(self.fastest[1])
        ):
            raise ValueError("Invalid fastest lap.")
        # The highest remaining finisher can be a lap down after a retrospective exclusion.
        if (
            self.winner is not None
            and self.laps[self.winner] != laps
            and (self.entry is None or not any(
                distance == laps and reason == "Disqualified"
                for distance, reason in zip(self.laps, self.reasons, strict=True)
            ))
        ):
            raise ValueError("Race winner did not cover the race distance.")
        finishers = [i for i in self.order if self.finish[i] is not None]
        finishers.sort(key=lambda i: (-self.laps[i], self.finish[i]))
        if tuple(finishers) != self.order[: len(finishers)]:
            raise ValueError("Classification disagrees with finish times or lap counts.")
        if sorted(self.grid, key=lambda i: self.qualifying[i] or math.inf) != list(self.grid):
            raise ValueError("Grid order disagrees with qualifying times.")


def _valid_time(t):
    return type(t) in (float, int) and 0 < t < 1e9


@dataclass
class Standing:
    index: int
    points: int
    gross: int
    scores: list[int]
    dropped: tuple[int, ...]
    wins: int
    podiums: int
    poles: int
    fastest: int
    retirements: int


class Season:
    def __init__(self, seed, laps=5, weather="random", reliability="normal", *, career_year=None):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("Invalid season seed.")
        if type(laps) is not int or laps not in DISTANCES:
            raise ValueError("Invalid race distance.")
        if weather not in MODES or reliability not in ("normal", "off"):
            raise ValueError("Invalid championship settings.")
        self.seed = seed
        self.laps = laps
        self.weather = weather
        self.reliability = reliability
        self.records: list[RaceRecord] = []
        self.checkpoint = None
        self.recovered = False
        # Career entries are bound by the owning career after loading a season.
        self.grid_options = {}
        self.register = None
        self.circuit_home = None
        self.ironman = False
        self.driver_form = None
        self.relationship_setup = None
        self.politics_setup = None
        self.staff = personnel.Staff(seed)
        self.mechanics = mechanics.build(seed)
        self.strategist = strategists.build(seed)
        self.technical = technical.offices(seed)
        self.team_terms = None  # Bound by Career from the signed deals.
        self.stock = SeasonEngines()
        self.workshop_limit = BUDGET
        self._career_year = career_year
        self._formula = None
        self._ground = None
        self._suspension = None
        self._brake_setup = None
        self._gear_setup = None

    @property
    def gear_year(self):
        # Winter selections and archived rounds have no registered grid.
        if self._career_year is not None:
            return min(self._career_year, 1999)
        return self.formula.year if self.formula else 1967

    @property
    def formula(self):
        """Standalone historical seasons register their engines once for all twelve rounds."""
        return self._formula

    @property
    def ground(self):
        return self.grid_options.get("ground", self._ground)

    @property
    def suspension(self):
        return self._suspension

    @property
    def brake_setup(self):
        return self._brake_setup

    @property
    def gear_setup(self):
        return self._gear_setup

    @property
    def suspension_locked(self):
        # Between practice runs the manager can revise the setup. Pre-formula
        # weekends finish on the same physics with which they were started.
        return self.complete or bool(
            self.checkpoint and self.checkpoint.keys() & {"timed", "grid", "race", "legacy_ground", "legacy_formula"}
        )

    brake_setup_locked = gear_setup_locked = suspension_locked

    def _update_checkpoint(self, key, pair, encode):
        if self.checkpoint is not None:
            if pair is None:
                self.checkpoint.pop(key, None)
            else:
                self.checkpoint[key] = encode(pair)

    def set_brake_setup(self, pair):
        if self.brake_setup_locked:
            raise ValueError("This weekend's brake setup is locked.")
        check_brakes(pair)
        self._brake_setup = pair
        self._update_checkpoint("brake_setup", pair, setup_entry)

    def check_brake_setup(self):
        cp = self.checkpoint
        if cp is None:
            return
        saved = read_setup(cp["brake_setup"]) if "brake_setup" in cp else None
        if saved != self.brake_setup or (saved and cp.keys() & {"legacy_ground", "legacy_formula"}):
            raise ValueError("The weekend does not match the brake setup.")

    def set_gear_setup(self, pair):
        if self.gear_setup_locked:
            raise ValueError("This weekend's gearbox setup is locked.")
        gears.check_pair(pair, self.gear_year)
        self._gear_setup = pair
        self._update_checkpoint("gear_setup", pair, gears.setup_entry)

    def check_gear_setup(self):
        cp = self.checkpoint
        if cp is None:
            return
        saved = gears.read_setup(cp["gear_setup"], self.gear_year) if "gear_setup" in cp else None
        if saved != self.gear_setup or (saved and cp.keys() & {"legacy_ground", "legacy_formula"}):
            raise ValueError("The weekend does not match the gearbox setup.")

    def _setup_floor(self):
        # A v0.14.13 historical season can have a year without a floor entry.
        return self.ground or (FloorGrid(self.formula.year, False) if self.formula else None)

    def set_suspension(self, pair):
        if self.suspension_locked:
            raise ValueError("This weekend's suspension setup is locked.")
        check_pair(pair, self._setup_floor())
        self._suspension = pair
        self._update_checkpoint("suspension", pair, suspension_entry)

    def check_suspension(self):
        cp = self.checkpoint
        if cp is None:
            return
        if (
            ("suspension" in cp) != (self.suspension is not None)
            or ("suspension" in cp and read_suspension(cp["suspension"], self._setup_floor()) != self.suspension)
            or (self.suspension and cp.keys() & {"legacy_ground", "legacy_formula"})
        ):
            raise ValueError("The weekend does not match the suspension setup.")

    def set_formula(self, grid, ground=None):
        if (
            self._career_year is not None or self.formula or self.records
            or self.checkpoint is not None or self.grid_options
        ):
            raise ValueError("Choose the engine formula before registering a new championship.")
        if type(grid) is not EraGrid or not DEBUT <= grid.year <= BAN:
            raise ValueError("Choose a historical championship from 1977 to 1989.")
        if any(grid.suppliers):
            raise ValueError("Supplier contracts belong to a career.")
        if ground is not None and (type(ground) is not FloorGrid or ground.year != grid.year):
            raise ValueError("The floors and engines must use the same championship year.")
        check_pair(self.suspension, ground or FloorGrid(grid.year, False))
        self._formula = grid
        self._ground = ground

    def _check_formula(self):
        if self.formula is None or self.checkpoint is None:
            return
        cp = self.checkpoint
        if (
            "legacy_formula" in cp
            or "turbo" in cp
            or cp.get("era") != self.formula.registration
            or type(cp["era"]["year"]) is not int
            or type(cp["era"]["turbo"]) is not bool
        ):
            raise ValueError("The weekend does not match the championship engine formula.")

    def check_ground(self):
        cp = self.checkpoint
        if cp is None:
            return
        if "legacy_ground" in cp and (
            self.formula or not self.ground or cp["legacy_ground"] is not True
        ):
            raise ValueError("Invalid legacy weekend.")
        ground = self.race_options().get("ground")
        if (
            ("ground" in cp) != (ground is not None)
            or ("ground" in cp and FloorGrid.from_dict(cp["ground"]) != ground)
        ):
            raise ValueError("The weekend does not match the championship floors.")

    @property
    def calendar(self):
        return self.register.calendar if self.register else CALENDAR

    def circuit_path(self, assets, i):
        from .paddock.ruleset import circuit_path

        if self.register:
            return circuit_path(assets, self.calendar[i], self.circuit_home)
        return assets / (self.calendar[i] + ".png")

    def circuit(self, assets, index=None):
        from .track import Track

        i = len(self.records) if index is None else index
        track = Track(self.circuit_path(assets, i))
        if self.register:
            from .paddock.venues import prepare

            prepare(track, self.register.layouts.get(self.calendar[i], 0))
        return track

    def race_options(self):
        options = self.grid_options.copy()
        if self.formula and not options:
            options.update(era=self.formula, wings=(standard(3),) * 6)
            if self.ground is not None:
                options["ground"] = self.ground
        if self.suspension is not None:
            options["suspension"] = self.suspension
        if self.brake_setup is not None:
            options["brake_setup"] = self.brake_setup
        if self.gear_setup is not None:
            options["gear_setup"] = self.gear_setup
        if self.formula:
            return options
        # A weekend already underway before the engine rules arrived finishes
        # under its original formula. Sign-off and Restart both clear this marker.
        if self.checkpoint and self.checkpoint.get("legacy_formula") is True:
            options.pop("era", None)
        if self.checkpoint and self.checkpoint.get("legacy_ground") is True:
            options.pop("ground", None)
        return options

    @property
    def complete(self):
        return len(self.records) == len(CALENDAR)

    def round_seed(self, index=None):
        if index is None:
            index = len(self.records)
        if type(index) is not int or index not in range(len(CALENDAR)):
            raise ValueError("No such championship round.")
        return (self.seed + 1009 * index) % (2**32)

    def engine_allocation(self):
        """Keep the factory ledger unchanged until the round is signed off."""
        pool = self.stock.pool.copy()
        pool.funds[0] = self.workshop_limit
        return pool

    def _return_engines(self, gp, qualifying):
        pool = getattr(gp, "engines", None)
        for entry in (pool, getattr(qualifying, "engines", None)):
            if entry is not None and (
                not self.stock.matches(entry) or not 0 <= entry.funds[0] <= self.workshop_limit
            ):
                raise ValueError("Race engines do not match the season inventory.")
        n = len(self.records) + 1
        if pool is None and not self.stock.jobs:
            # Classifications imported without engine telemetry keep the existing readings.
            self.stock.day = day_at(n)
            return
        era = self.race_options().get("era")
        self.stock.advance(pool or self.stock.pool, n, era.contracts if era else None)

    def record(self, gp, qualifying=None):
        """Commit exactly one finished round. Validation precedes all season changes."""
        if self.complete:
            raise ValueError("The championship is complete.")
        race = gp.race
        if not race.done:
            raise ValueError("The race is still in progress.")
        if self.formula and any(
            run is not None and getattr(run, "era", None) != self.formula
            for run in (gp, qualifying)
        ):
            raise ValueError("The grid does not match the championship engine formula.")
        if self.formula and any(
            run is not None and getattr(run, "ground", None) != self.ground
            for run in (gp, qualifying)
        ):
            raise ValueError("The grid does not match the championship floors.")
        if any(
            run is not None and getattr(run, "suspension", None) != self.suspension
            for run in (gp, qualifying)
        ):
            raise ValueError("Qualifying and race suspension must match the registered setup.")
        if any(
            run is not None and getattr(run, "brake_setup", None) != self.brake_setup
            for run in (gp, qualifying)
        ):
            raise ValueError("Qualifying and race brakes must match the registered setup.")
        if any(
            run is not None and getattr(run, "gear_setup", None) != self.gear_setup
            for run in (gp, qualifying)
        ):
            raise ValueError("Qualifying and race gearboxes must match the registered setup.")
        if (gp.laps, gp.weather.mode, gp.reliability.mode) != (
            self.laps,
            self.weather,
            self.reliability,
        ):
            raise ValueError("Race settings differ from the championship.")
        if qualifying is not None and (
            not qualifying.qualifying
            or not qualifying.done
            or qualifying.seed != gp.seed
            or qualifying.track.path.stem != gp.track.path.stem
            or tuple(qualifying.order) != tuple(gp.start)
        ):
            raise ValueError("Qualifying does not match this Grand Prix.")
        result = RaceRecord(
            track=gp.track.path.stem,
            seed=gp.seed,
            weather="MIXED" if gp.weather.forecast.events else "RAIN" if gp.weather.wet else "DRY",
            grid=tuple(gp.start),
            qualifying=tuple(qualifying.best) if qualifying is not None else (None,) * len(FIELD),
            order=tuple(race.order),
            finish=tuple(race.finish),
            laps=tuple(t.laps for t in race.timers),
            reasons=tuple(gp.reasons),
            fastest=tuple(gp.fastest) if gp.fastest is not None else None,
            suspension=self.suspension,
            brake_setup=self.brake_setup,
            gear_setup=self.gear_setup,
            entry=self.register.filed if self.register else None,
        )
        if self.register:
            self.register.check(result.entry)
        result.validate(self.calendar[len(self.records)], self.round_seed(), self.laps)
        form = psychology.after_race(gp, result) if isinstance(gp, GrandPrix) else self.driver_form
        history = gp.relationships.after_race(result) if isinstance(gp, GrandPrix) else self.relationship_setup
        self._return_engines(gp, qualifying)
        self.driver_form = form
        self.relationship_setup = history
        if isinstance(gp, GrandPrix):
            self.politics_setup = gp.politics.record()
            self.staff.finish(gp, result)
            if gp.crews:
                self.mechanics = mechanics.Crew.read(gp.crews[0].record(), live=True)
        self.mechanics.between()
        self.strategist = self.strategist.after_rounds(1)
        self.records.append(result)
        self.checkpoint = None
        return result

    def standings(self, teams=False, through=None):
        """Count the best ten per driver and all finishes for both nominated team cars.

        Break ties by finish counts using every round, then by recent round scores,
        then by original entry number. All statistics include discarded results.
        """
        if through is None:
            through = len(self.records)
        if type(through) is not int or not 0 <= through <= len(self.records):
            raise ValueError("Choose a completed round.")
        races = self.records[:through]
        if self.register:
            return self.register.standings(teams, races)
        rows = []
        for index in range(len(TEAMS) if teams else len(FIELD)):
            cars = (2 * index, 2 * index + 1) if teams else (index,)
            scores = [sum(r.points[i] for i in cars) for r in races]
            # A tied score always keeps the earlier round. No discard until round eleven.
            worst = sorted(range(through), key=lambda k: -scores[k])[COUNTING_ROUNDS:]
            dropped = () if teams else tuple(sorted(worst))
            totals = sum(scores)
            counts = [0] * len(FIELD)
            for race in races:
                for i in cars:
                    if race.finish[i] is not None:
                        counts[race.order.index(i)] += 1
            row = Standing(
                index=index,
                points=totals - sum(scores[k] for k in dropped),
                gross=totals,
                scores=scores,
                dropped=dropped,
                wins=counts[0],
                podiums=sum(counts[:3]),
                poles=sum(r.pole in cars for r in races),
                fastest=sum(r.fastest is not None and r.fastest[0] in cars for r in races),
                retirements=through * len(cars) - sum(counts),
            )
            rows.append(((row.points, counts, scores[::-1], -index), row))
        return [row for _, row in sorted(rows, reverse=True)]

    def to_dict(self):
        if self.checkpoint is not None and (not isinstance(self.checkpoint, dict) or self.complete):
            raise ValueError("No active weekend for this checkpoint.")
        self._check_formula()
        self.check_ground()
        self.check_suspension()
        self.check_brake_setup()
        self.check_gear_setup()
        data = {
            "version": VERSION,
            "seed": self.seed,
            "laps": self.laps,
            "weather": self.weather,
            "reliability": self.reliability,
            "records": [r.to_dict() for r in self.records],
            "engine_stock": self.stock.to_dict(),
            "staff": self.staff.record(),
            "mechanics": self.mechanics.record(),
            "strategist": self.strategist.record(),
            "technical": [office.record() for office in self.technical],
            "checkpoint": self.checkpoint,
        }
        if self.register:
            data["register"] = asdict(self.register)
        if self.politics_setup is not None:
            data["politics"] = politics.History.read(self.politics_setup).record()
        if self.relationship_setup is not None:
            data["relationships"] = relationships.History(self.relationship_setup).record()
        if self.driver_form is not None:
            data["driver_form"] = [list(row) for row in self.driver_form]
        if self.formula is not None:
            data["formula"] = self.formula.registration
            if self.ground is not None:
                data["ground"] = self.ground.to_dict()
        if self.suspension is not None:
            data["suspension"] = suspension_entry(self.suspension)
        if self.brake_setup is not None:
            data["brake_setup"] = setup_entry(self.brake_setup)
        if self.gear_setup is not None:
            data["gear_setup"] = gears.setup_entry(self.gear_setup)
        return data

    def save(self, path):
        """Replace the save only after the complete new file and recovery copy are ready."""
        path = Path(path)
        backup = path.with_suffix(".bak")
        data = json.dumps(self.to_dict(), allow_nan=False, indent=2).encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            old = path.read_bytes()
            previous = self._decode(old)
        except (FileNotFoundError, ValueError):
            # Never copy a corrupt main file over a working recovery file.
            if not backup.exists():
                _replace(backup, data)
        else:
            # A new championship starts its own recovery chain.
            same = (previous.seed, previous.formula, previous.ground) == (
                self.seed, self.formula, self.ground
            )
            _replace(backup, old if same else data)
        _replace(path, data)
        self.recovered = False

    @classmethod
    def load(cls, path):
        path = Path(path)
        try:
            return cls._decode(path.read_bytes())
        except (FileNotFoundError, ValueError) as error:
            try:
                season = cls._decode(path.with_suffix(".bak").read_bytes())
            except FileNotFoundError:
                raise error from None
            season.recovered = True
            return season

    @classmethod
    def _decode(cls, data):
        try:
            return cls.from_dict(json.loads(data))
        except RecursionError as exc:
            raise ValueError("Invalid championship save.") from exc

    @classmethod
    def from_dict(cls, obj, *, career=False, career_year=None):
        try:
            if type(obj["version"]) is not int or obj["version"] != VERSION:
                raise ValueError("Unknown championship version.")
            career = career or career_year is not None
            season = cls(
                obj["seed"], obj["laps"], obj["weather"], obj["reliability"], career_year=career_year
            )
            if "register" in obj:
                if not career:
                    raise ValueError("Unexpected campaign register.")
                season.register = read_record(Register, obj["register"])
            if "technical" in obj:
                season.technical = technical.read_grid(obj["technical"])
            if "strategist" in obj:
                season.strategist = strategists.Strategist.read(obj["strategist"])
            if "mechanics" in obj:
                season.mechanics = mechanics.Crew.read(obj["mechanics"])
            if "staff" in obj:
                season.staff = personnel.Staff.read(obj["staff"])
                if career_year is None and any(not e.years for e in season.staff.engineers):
                    raise ValueError("Missing championship engineer.")
            if "politics" in obj:
                season.politics_setup = politics.History.read(obj["politics"]).record()
            if "relationships" in obj:
                season.relationship_setup = relationships.History(obj["relationships"]).record()
            if "driver_form" in obj:
                season.driver_form = psychology.read_setup(obj["driver_form"], 2)
            if "formula" in obj:
                if career or not isinstance(obj["formula"], dict):
                    raise ValueError("Unexpected engine formula.")
                ground = FloorGrid.from_dict(obj["ground"]) if "ground" in obj else None
                season.set_formula(EraGrid(**obj["formula"]), ground)
            elif "ground" in obj:
                raise ValueError("A historical floor requires a championship year.")
            if "suspension" in obj:
                season.set_suspension(read_suspension(obj["suspension"], season._setup_floor()))
            if "brake_setup" in obj:
                season.set_brake_setup(read_setup(obj["brake_setup"]))
            if "gear_setup" in obj:
                season.set_gear_setup(gears.read_setup(obj["gear_setup"], season.gear_year))
            records = obj["records"]
            if not isinstance(records, list) or len(records) > len(CALENDAR):
                raise ValueError("Invalid championship calendar.")
            if season.politics_setup:
                for due in season.politics_setup["due"]:
                    if due and not (career and len(records) < due <= len(records) + 3):
                        raise ValueError("Invalid engine promise deadline.")
            for index, item in enumerate(records):
                item = dict(item)
                if "suspension" in item:
                    item["suspension"] = read_suspension(item["suspension"], season._setup_floor())
                if "brake_setup" in item:
                    item["brake_setup"] = read_setup(item["brake_setup"])
                if "gear_setup" in item:
                    item["gear_setup"] = gears.read_setup(item["gear_setup"], season.gear_year)
                for key in ("grid", "qualifying", "order", "finish", "laps", "reasons", "fastest"):
                    if key == "fastest" and item[key] is None:
                        continue
                    if not isinstance(item[key], list):
                        raise TypeError("Invalid result column.")
                    item[key] = tuple(item[key])
                if season.register:
                    item["entry"] = read_record(EntrySheet, item["entry"])
                    season.register.check(item["entry"])
                elif "entry" in item:
                    raise ValueError("Missing championship register.")
                result = RaceRecord(**item)
                result.validate(season.calendar[index], season.round_seed(index), season.laps)
                season.records.append(result)
            if "strategist" not in obj:
                season.strategist = season.strategist.after_rounds(len(records))
            if "engine_stock" in obj:
                season.stock = SeasonEngines.from_dict(obj["engine_stock"])
                if season.stock.day != day_at(len(records)):
                    raise ValueError("Factory calendar disagrees with championship results.")
            else:
                # Earlier versions only saved engine telemetry for the open weekend.
                season.stock.day = day_at(len(records))
            checkpoint = obj["checkpoint"]
            if checkpoint is not None:
                if not isinstance(checkpoint, dict) or season.complete:
                    raise ValueError("Invalid season checkpoint.")
                json.dumps(checkpoint, allow_nan=False)
            season.checkpoint = checkpoint
            season._check_formula()
            season.check_suspension()
            season.check_brake_setup()
            season.check_gear_setup()
            if not career:
                season.stock.validate_orders((None,) * 3)
                season.check_ground()
            return season
        except (KeyError, TypeError, ValueError, RecursionError) as exc:
            raise ValueError("Damaged or unsupported championship save.") from exc


def _replace(path, data):
    fd, name = mkstemp(dir=path.parent)
    source = Path(name)
    try:
        with os.fdopen(fd, "wb") as temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        source.replace(path)
    finally:
        source.unlink(missing_ok=True)
