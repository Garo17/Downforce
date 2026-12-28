"""One season's engine drawings, dynamometer results and production orders."""

from dataclasses import dataclass, field
from functools import lru_cache

from .engine_tuning import Tune, dyno
from .turbo_era import EraGrid

TEST_COST, FIT_COST = 1, 2  # Thousands of game pounds.
MAX_SPECS, MAX_TESTS = 6, 16
STOCK = Tune()


def _check(condition, reason="Invalid engine development record."):
    if not condition:
        raise ValueError(reason)


def _index(n, size):
    return type(n) is int and 0 <= n < size


def letter(index):
    return chr(65 + index)


@lru_cache(maxsize=128)
def _curve(era, engine, reliability, tune, mode):
    return dyno(
        era.engines[0], (440 + 8 * engine) * era.power_factor(0), tune, mode=mode,
        wear=(1 - 0.07 * reliability) * era.wear_factor(0),
    )


@dataclass(frozen=True)
class Test:
    """Record inputs, not editable output figures. Later upgrades never rewrite a pull."""

    era: EraGrid
    engine: int
    reliability: int
    tune: Tune
    mode: int
    round_no: int

    @property
    def layout(self):
        return self.era.engines[0].code

    @property
    def base_hp(self):
        return (440 + 8 * self.engine) * self.era.power_factor(0)

    @property
    def report(self):
        return _curve(self.era, self.engine, self.reliability, self.tune, self.mode)

    @property
    def baseline(self):
        return _curve(self.era, self.engine, self.reliability, STOCK, self.mode)

    def to_dict(self):
        return {
            "engine": self.engine, "reliability": self.reliability, "tune": self.tune.to_dict(),
            "mode": self.mode, "round": self.round_no, "turbo": self.era.turbo,
            "supplier": self.era.suppliers[0],
        }

    @classmethod
    def read(cls, raw, era, design, completed):
        _check(type(raw) is dict and set(raw) == {
            "engine", "reliability", "tune", "mode", "round", "turbo", "supplier"
        })
        _check(_index(raw["engine"], design.engine + 1))
        _check(_index(raw["reliability"], design.reliability + 1))
        _check(_index(raw["mode"], 4) and _index(raw["round"], min(13, completed + 2)))
        _check(raw["round"] > 0 and raw["supplier"] in (None, era.suppliers[0]))
        grid = EraGrid(era.year, raw["turbo"], (raw["supplier"], None, None))
        return cls(grid, raw["engine"], raw["reliability"], Tune.from_dict(raw["tune"]),
                   raw["mode"], raw["round"])


@dataclass(frozen=True)
class Build:
    test: Test
    due: int

    @property
    def tune(self):
        return self.test.tune


def _test(c, tune, mode):
    d = c.designs[0]
    grid = EraGrid(c.formula_year, c.turbo, (c.supplier_keys[0], None, None))
    return Test(grid, d.engine, d.reliability, tune, mode, len(c.season.records) + 1)


def reference(c, mode=1):
    return _test(c, STOCK, mode).baseline


def lab_locked(c):
    return bool(c.lab.pending or c.lab.proofs)


def rival_update(c, team, completed):
    """Supplier teams run a proving pull and convert available units at the factory."""
    if not c.supplier:
        return
    revision = completed // 4
    tune = Tune(revision, 1, 0) if team == 1 else Tune(-1, 0, -revision)
    era, design = c.era, c.designs[team]
    test = dyno(era.engines[team], design.hp * era.power_factor(team), tune,
                wear=design.wear * era.wear_factor(team))
    if not test.safe:
        return
    waiting = {job.serial for job in c.stock.jobs}
    fitted = 0
    for row in c.stock.pool.units[2 * team:2 * team + 2]:
        for unit in row:
            if unit.serial in waiting or unit.failure:
                continue
            unit.revision, unit.tune = revision, tune
            unit.log(f"R{completed + 1:02}   Factory spec {letter(revision)}")
            fitted += 1
    if fitted:
        c.journal.append(f"R{completed + 1:02}   {c.teams[team]}   Spec {letter(revision)}   {test.peak.hp:.0f} hp")


def _closed(c):
    if c.season.complete:
        return "Development reopens in winter."
    if c.season.checkpoint is not None:
        return "Finish the current weekend before changing engines."
    return ""


def test_issue(c, tune, mode):
    if not isinstance(tune, Tune) or not _index(mode, 4):
        return "Select valid settings and an engine mode."
    if c.available < TEST_COST:
        return "Insufficient funds after reserving driver pay."
    return _closed(c)


def build_terms(c, tune):
    works = c.supplier and c.supplier.works
    tooling = sum(abs(n) for n in (tune.cam, tune.compression, tune.friction, tune.mixture, tune.ignition))
    return 16 + 4 * tooling - (4 if works else 0), 0 if c.winter else 1 if works else 2


def build_issue(c, test):
    if reason := _closed(c):
        return reason
    if not isinstance(test, Test) or test not in c.lab.tests:
        return "Run a dyno test before commissioning this design."
    if test.tune in c.lab.specs:
        return "This specification is already available."
    if c.lab.pending:
        return "Another specification is in production."
    if len(c.lab.specs) >= MAX_SPECS:
        return "All six drawings are in use this season."
    if test.mode == 0:
        return "Test in Standard, Push or Qualifying to approve a design."
    now = _test(c, test.tune, test.mode)
    if test.era != now.era or test.engine != now.engine or test.reliability != now.reliability:
        return "Test again on the current engine and reliability package."
    if not test.report.safe:
        return test.report.warning or "The design failed its dyno test."
    cost, delay = build_terms(c, test.tune)
    if delay + len(c.season.records) >= 12:
        return "Production would finish after the last race."
    if c.available < cost:
        return "Insufficient funds after reserving driver pay."
    return ""


def fit_issue(c, i, j, revision):
    if reason := _closed(c):
        return reason
    if not (_index(i, 2) and _index(j, 3) and _index(revision, len(c.lab.specs))):
        return "Choose a team engine and an available specification."
    unit = c.stock.pool.units[i][j]
    if any(job.serial == unit.serial for job in c.stock.jobs):
        return "Wait for the factory order to arrive."
    if unit.failure:
        return "Repair this engine first."
    if unit.revision == revision:
        return "This engine already has that specification."
    if c.available < FIT_COST:
        return "Insufficient funds after reserving driver pay."
    return ""


@dataclass
class EngineLab:
    tests: list = field(default_factory=list)
    proofs: list = field(default_factory=list)
    pending: Build | None = None

    @property
    def specs(self):
        return [STOCK, *(proof.tune for proof in self.proofs)]

    def run(self, c, tune, mode):
        issue = test_issue(c, tune, mode)
        _check(not issue, issue)
        test = _test(c, tune, mode)
        peak = test.report.peak
        c.funds -= TEST_COST
        self.tests.append(test)
        del self.tests[:-MAX_TESTS]
        status = "Pass" if test.report.safe else "Fail"
        c.journal.append(f"R{test.round_no:02}   {test.layout} dyno   {peak.hp:.0f} hp   {status}   -£{TEST_COST}k")
        c._bind()
        return test

    def commission(self, c, test):
        issue = build_issue(c, test)
        _check(not issue, issue)
        fee, delay = build_terms(c, test.tune)
        c.funds -= fee
        self.pending = Build(test, len(c.season.records) + delay)
        rev = letter(len(self.specs))
        c.journal.append(f"Spec {rev} production   Ready R{self.pending.due + 1:02}   -£{fee}k")
        self.deliver(c)
        c._bind()

    def deliver(self, c):
        if self.pending and self.pending.due == len(c.season.records):
            self.proofs.append(self.pending.test)
            self.pending = None
            c.journal.append(f"Spec {letter(len(self.proofs))} ready for installation")

    def fit(self, c, i, j, revision):
        issue = fit_issue(c, i, j, revision)
        _check(not issue, issue)
        unit = c.stock.pool.units[i][j]
        unit.revision, unit.tune = revision, self.specs[revision]
        c.funds -= FIT_COST
        note = f"R{len(c.season.records) + 1:02}   {unit.serial}   Fit spec {letter(revision)}   -£{FIT_COST}k"
        unit.log(note)
        c.journal.append(note)
        c._bind()

    def to_dict(self):
        data = {"tests": [t.to_dict() for t in self.tests], "proofs": [t.to_dict() for t in self.proofs]}
        if self.pending:
            data["build"] = {"test": self.pending.test.to_dict(), "due": self.pending.due}
        return data

    @classmethod
    def read(cls, data, era, design, season):
        n = len(season.records)

        def read_test(raw):
            return Test.read(raw, era, design, n)

        lab = cls()
        if data is not None:
            _check(type(data) is dict and data.keys() - {"build"} == {"tests", "proofs"})
            _check(type(data["tests"]) is list and len(data["tests"]) <= MAX_TESTS)
            _check(type(data["proofs"]) is list and len(data["proofs"]) < MAX_SPECS)
            lab.tests = [read_test(t) for t in data["tests"]]
            _check(lab.tests)
            lab.proofs = [read_test(t) for t in data["proofs"]]
            checks = lab.proofs.copy()
            if "build" in data:
                item = data["build"]
                _check(type(item) is dict and set(item) == {"test", "due"})
                delay = 1 if era.contracts[0] and era.contracts[0].works else 2
                _check(_index(item["due"], 12) and n < item["due"] <= n + delay)
                lab.pending = Build(read_test(item["test"]), item["due"])
                _check(lab.pending.test.round_no <= item["due"] - delay + 1)
                checks.append(lab.pending.test)
            _check(len(checks) < MAX_SPECS)
            _check(len({STOCK, *(t.tune for t in checks)}) == len(checks) + 1)
            for t in checks:
                _check(t.era.turbo == era.turbo and t.era.suppliers[0] == era.suppliers[0])
                _check(t.mode != 0 and t.report.safe)
        specs = lab.specs
        for row in (*season.stock.pool.units[:2], season.stock.retired):
            for unit in row:
                if unit.serial[:2] in ("07", "08"):
                    _check(_index(unit.revision, len(specs)) and unit.tune == specs[unit.revision])
        return lab
