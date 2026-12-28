"""Seasonal research briefs, prototype validation and race sign-off.

Costs in £k. Concepts, dates, gains and risks are game balancing choices.
Recompute results from signed odds. A reload or a staff transfer cannot reroll
a study in progress.
"""
from dataclasses import asdict, dataclass, field
from random import Random

from .engineering import Modification, modified
from .factory import STUDIES, UNITS
from .grand_prix import FIELD
from .wing_trials import Trial

TEST_FEE = 4
METHODS = ("Evolution", "Radical")
RESULTS = ("Setback", "On target", "Breakthrough")
BRIEFS = (
    ((1967, "Tapered tail", "Save weight with a shorter engine cover."),
     (1968, "Ducted nose", "Clean up airflow past the front wheels."),
     (1977, "Waisted sidepods", "Guide cooling air around the rear tyres."),
     (1983, "Coke-bottle tail", "Narrow the body ahead of the rear axle."),
     (1990, "Raised nose", "Feed cleaner air beneath the nose.")),
    ((1967, "Bonded bulkheads", "Replace rows of rivets with bonded joints."),
     (1974, "Honeycomb tub", "Stiffen the cockpit with a lighter core."),
     (1981, "Carbon shell", "Lay fibres along the main load paths."),
     (1990, "One-piece tub", "Remove joints from the composite shell.")),
    ((1967, "Short-skirt pistons", "Cut friction by reducing piston contact."),
     (1977, "Forged crowns", "Run higher loads on a reinforced piston."),
     (1989, "Pneumatic valves", "Keep the valves stable at high revs."),
     (1994, "Lightweight rods", "Reduce inertia at the top of the rev range.")),
    ((1967, "Rising-rate springs", "Add support as the suspension compresses."),
     (1977, "Inboard rockers", "Move the dampers away from the wheels."),
     (1983, "Pushrod linkage", "Control wheel travel through a bell crank."),
     (1990, "Third spring", "Control pitch independently of roll.")),
    ((1967, "Scavenge pump", "Keep oil flowing through long corners."),
     (1977, "Twin oil pickups", "Draw from both sides of the sump."),
     (1989, "Oil separator", "Remove air from the oil return line."),
     (1994, "Compact dry sump", "Shorten the lines and steady oil pressure.")),
)
# Evolution / radical. Bodywork uses a weight saving before the wing era.
TARGETS = (
    (Modification(kg=1, grip=9, wear=1), Modification(kg=2, grip=17, wear=3)),
    (Modification(kg=-6, wear=2), Modification(kg=-12, wear=5)),
    (Modification(hp=10, wear=4), Modification(hp=20, wear=8)),
    (Modification(grip=7), Modification(grip=13, wear=2)),
    (Modification(kg=2, wear=-12), Modification(kg=4, wear=-21)),
)
TAIL = (Modification(kg=-5, wear=1), Modification(kg=-10, wear=3))


def brief(year, i):
    return next((name, aim) for start, name, aim in reversed(BRIEFS[i]) if year >= start)


def _check(ok, reason="Invalid research records."):
    if not ok:
        raise ValueError(reason)


def _index(n, limit=5):
    return type(n) is int and 0 <= n < limit


@dataclass(frozen=True)
class Proposal:
    department: int
    method: int
    skill: int

    @property
    def cost(self):
        return (19, 24, 26, 18, 16)[self.department] + self.method * 14

    @property
    def rounds(self):
        return 1 + self.method

    @property
    def risk(self):
        return 24 + self.method * 22 - self.skill // 5

    @property
    def upside(self):
        return 5 + self.method * 8 + self.skill // 4

    def target(self, year):
        options = TAIL if self.department == 0 and year == 1967 else TARGETS[self.department]
        return options[self.method]

    def outcome(self, c):
        roll = Random(f"{c.seed}/{c.year}/{self.department}/{self.method}").randrange(100)
        return 0 if roll < self.risk else 2 if roll >= 100 - self.upside else 1


@dataclass(frozen=True)
class Test:
    circuit: int
    reference_ms: int
    candidate_ms: int

    @property
    def delta(self):
        return (self.candidate_ms - self.reference_ms) / 1000


@dataclass
class Study:
    plan: Proposal
    ready: int = 0  # first eligible round, one-based, or 0 while the factory works
    test: Test | None = None
    proven: int = 0  # round of first classified finish
    tester: int | None = None

    def modification(self, c):
        _check(self.ready, "Wait for a prototype.")
        target = self.plan.target(c.year)
        result = self.plan.outcome(c)
        scale = (0.5, 1, 1.3)[result]
        # Scale benefits only. A setback retains the full design penalty.
        wear = (0 if self.proven else 3) + (0 if self.test else 4) + (5, 0, -2)[result]
        return Modification(
            hp=round(target.hp * scale),
            kg=round(target.kg * scale) if target.kg < 0 else target.kg,
            grip=round(target.grip * scale),
            wear=wear + (round(target.wear * scale) if target.wear < 0 else target.wear),
        )


def propose(c, i, method):
    _check(_index(i) and _index(method, 2), "Choose a department and design approach.")
    team = c.factory.teams[i]
    leadership = c.technical.design_skill((3, 1, 0, 1, 2)[i])
    staff = (2 * leadership + c.technical.planning) // 3
    skill = staff + (c.factory.rate(i) - 100) // 10 + team.knowledge // 4
    return Proposal(i, method, max(0, min(100, skill)))


def closed(c):
    if c.season.complete:
        return "Open the next season to resume research."
    if c.season.checkpoint is not None:
        return "Finish the weekend before changing the car."
    return ""


@dataclass
class Research:
    studies: list[Study | None] = field(default_factory=lambda: [None] * 5)
    fitted: list[int | None] = field(default_factory=lambda: [None, None])

    def pair(self, c):
        return tuple(self.studies[i].modification(c) if i is not None else None for i in self.fitted)

    def issue(self, c, plan):
        i = plan.department
        if self.studies[i]:
            return "One design per department each year."
        if plan.cost > c.available:
            return "Insufficient funds after reserves."
        return closed(c) or c.project_issue(STUDIES[i], plan.rounds)

    def fund(self, c, plan):
        i = plan.department
        _check(plan == propose(c, i, plan.method), "Review the revised research proposal.")
        reason = self.issue(c, plan)
        _check(not reason, reason)
        self.studies[i] = Study(plan)
        c.funds -= plan.cost
        c.journal.append(f"{brief(c.year, i)[0]}   {METHODS[plan.method]} research   -£{plan.cost}k")
        if c.winter:
            self.deliver(c, i)
            c.factory.complete(STUDIES[i])
        else:
            c.schedule_project(STUDIES[i], plan.rounds)
        c._bind()

    def deliver(self, c, i):
        study = self.studies[i]
        study.ready = len(c.season.records) + 1
        c.season.technical[0] = c.technical.complete()
        c.journal.append(
            f"R{study.ready:02}   {brief(c.year, i)[0]}   {RESULTS[study.plan.outcome(c)]}   Research R"
        )


    def test_issue(self, c, i):
        if not _index(i) or not self.studies[i] or not self.studies[i].ready:
            return "Wait for a prototype."
        if self.studies[i].test:
            return "The track test is complete."
        if c.available < TEST_FEE:
            return "Insufficient funds after reserves."
        return closed(c)

    def _test_designs(self, c, i):
        # Compare both laps on car 07's current tub with no other prototype.
        prototype = self.studies[i].modification(c)
        return tuple(modified(c.designs[0], c.materials.effect(0, mod)) for mod in (None, prototype))

    def track_test(self, c, i, assets):
        reason = self.test_issue(c, i)
        _check(not reason, reason)
        season = c.season
        wing = c.aero.wings[0]
        base, candidate = self._test_designs(c, i)
        return Trial(
            assets, season.calendar[len(season.records)], base, FIELD[0], wing,
            selected=season.circuit(assets) if season.register else None,
            reference=wing, floor=c.ground.floors[0] if c.ground.tunnels else None,
            candidate_design=candidate,
        )

    def validate(self, c, i, trial):
        reason = self.test_issue(c, i)
        _check(not reason, reason)
        n = len(c.season.records)
        _check(trial.fitted and trial.track_name == c.season.calendar[n], "Finish both test laps first.")
        base, candidate = self._test_designs(c, i)
        _check(trial.design == base and trial.reference == trial.wing == c.aero.wings[0]
               and trial.candidate_design == candidate,
               "The test must match this prototype.")
        test = Test(n, round(1000 * trial.bare.lap), round(1000 * trial.fitted.lap))
        self.studies[i].test = test
        c.funds -= TEST_FEE
        group = c.factory.teams[i]
        group.knowledge = min(100, group.knowledge + 2)
        c.journal.append(f"{brief(c.year, i)[0]}   Track test {test.delta:+.3f}s   -£{TEST_FEE}k")
        c._bind()

    def fit_issue(self, c, seat, i):
        if not _index(seat, 2):
            return "Choose car 07 or 08."
        if i is not None:
            if not _index(i) or not self.studies[i] or not self.studies[i].ready:
                return "Wait for a prototype."
            if self.fitted[1 - seat] == i and not self.studies[i].proven:
                return "Finish a GP with this design before fitting both cars."
        return closed(c)

    def fit(self, c, seat, i):
        reason = self.fit_issue(c, seat, i)
        _check(not reason, reason)
        self.fitted[seat] = i
        name = "Standard car" if i is None else brief(c.year, i)[0]
        c.journal.append(f"R{len(c.season.records) + 1:02}   Car 0{7 + seat}   {name}")
        c._bind()

    def finish(self, c, result):
        for seat, i in enumerate(self.fitted):
            if i is None or self.studies[i].proven or result.finish[seat] is None:
                continue
            study = self.studies[i]
            study.proven = len(c.season.records)
            study.tester = seat
            c.journal.append(f"R{study.proven:02}   {brief(c.year, i)[0]} proven   Second build released")


    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, data, c):
        _check(isinstance(data, dict) and data.keys() == cls.__dataclass_fields__.keys())
        rows, fitted = data["studies"], data["fitted"]
        _check(isinstance(rows, list) and len(rows) == len(STUDIES))
        _check(isinstance(fitted, list) and len(fitted) == 2)
        research = cls(fitted=fitted)
        n = len(c.season.records)
        for i, row in enumerate(rows):
            job = next((j for j in c.factory.jobs if j.part == STUDIES[i]), None)
            if row is None:
                _check(not job)
                continue
            study = Study(**row)
            plan = study.plan = Proposal(**study.plan)
            _check(_index(plan.department) and plan.department == i and _index(plan.method, 2))
            _check(_index(plan.skill, 101) and _index(study.ready, min(n + 2, 13)))
            _check(bool(study.ready) != bool(job))
            if job:
                _check(job.work == plan.rounds * UNITS)
            if study.test is not None:
                t = study.test = Test(**study.test)
                _check(study.ready and _index(t.circuit, min(n + 1, 12)) and t.circuit >= study.ready - 1)
                _check(all(_index(ms, 240001) and ms > 0 for ms in (t.reference_ms, t.candidate_ms)))
            _check(_index(study.proven, n + 1))
            if study.proven:
                _check(0 < study.ready <= study.proven and _index(study.tester, 2))
                _check(c.season.records[study.proven - 1].finish[study.tester] is not None)
            else:
                _check(study.tester is None)
            _check(row == asdict(study))
            research.studies[i] = study
        for i in fitted:
            if i is not None:
                _check(_index(i) and research.studies[i] and research.studies[i].ready)
                _check(fitted.count(i) == 1 or research.studies[i].proven)
        return research
