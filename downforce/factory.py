"""Factory payroll, facilities and engineering work, in £k and race rounds."""

from dataclasses import asdict, dataclass, field, replace

from . import technical

DEPARTMENTS = ("Aerodynamics", "Chassis", "Powertrain", "Suspension", "Reliability")
GRADES = ("Junior", "Engineer", "Senior")
FACILITIES = (
    "Design office", "Machine shop", "Fabrication", "Materials lab",
    "Wind tunnel", "Engine dyno", "Suspension rig",
)
BENEFITS = (
    "Staff capacity and parallel builds", "Chassis and powertrain pace", "Chassis pace",
    "Tub quality, carbon and reliability pace", "Wing quality and aero pace", "Powertrain pace", "Suspension pace",
)
MAX_LEVEL = 4
OPEN = (1967, 1967, 1967, 1978, 1990)
CAPACITY = (14, 26, 50, 105, 210)
PRICES = (32, 24, 18, 19, 32, 28, 18)
SALARIES = (1, 2, 3)
SIGNING = (3, 6, 10)
CORE_GRANT = 15
UNITS = 100  # Work per round for a department running at 100%.
GROUPS = {"aero": (0,), "aero-rig": (0,), "chassis": (1, 3), "engine": (2,), "reliability": (4,)}

TUB = "monocoque"
GROUPS[TUB] = (1, 4)
STUDIES = tuple(f"study-{i}" for i in range(len(DEPARTMENTS)))
GROUPS.update({part: (i,) for i, part in enumerate(STUDIES)})
PRODUCTION = ("gear-sets", "uprights", "discs", "wing-sets")
GROUPS.update(zip(PRODUCTION, ((2,), (3,), (4,), (0,)), strict=True))


def _check(ok):
    if not ok:
        raise ValueError("Invalid factory records.")


def _number(n, limit=100):
    return type(n) is int and 0 <= n <= limit


def label(part):
    if part in STUDIES:
        return "Research"
    if part in PRODUCTION:
        return ("Gearbox", "Suspension", "Brakes", "Wing parts")[PRODUCTION.index(part)]
    return "Wings" if part.startswith("aero") else part.title()


@dataclass
class Team:
    staff: list = field(default_factory=lambda: [1, 1, 0])
    morale: int = 75
    fatigue: int = 0
    knowledge: int = 0

    @property
    def count(self):
        return sum(self.staff)

    def pace(self, equipment):
        junior, engineer, senior = self.staff
        effort = 40 * junior + 65 * engineer + 110 * senior
        condition = (self.morale - 75) // 4 - self.fatigue // 4 + self.knowledge // 2
        return min(300, max(25, effort + condition + equipment))

    def between(self, busy):
        if busy:
            self.fatigue = min(100, self.fatigue + max(5, 16 - 2 * self.count))
            self.morale = max(0, self.morale - (4 if self.fatigue > 55 else 1))
        else:
            self.fatigue = max(0, self.fatigue - 16)
            self.morale = min(90, self.morale + 2) if self.morale < 90 else self.morale

    def complete(self):
        self.knowledge = min(100, self.knowledge + 5)
        self.morale = min(100, self.morale + 4)


@dataclass
class Job:
    part: str
    work: int
    done: int = 0
    quote: technical.Quote | None = None
    # A parallel delivery can improve both leaders before this order arrives.
    # Validate the signed price against their skills at the time of the order.
    office: technical.Office | None = None


@dataclass(frozen=True)
class Plan:
    title: str
    detail: str
    cost: int
    annual: int
    issue: str = ""
    forecast: str = ""


@dataclass
class Factory:
    teams: list = field(default_factory=lambda: [Team() for _ in DEPARTMENTS])
    levels: list = field(default_factory=lambda: [0] * len(FACILITIES))
    jobs: list = field(default_factory=list)

    @staticmethod
    def era(year):
        if year < 1978:
            return "Drawing boards"
        if year < 1990:
            return "Computer aided"
        return "Digital design"

    @property
    def capacity(self):
        return CAPACITY[self.levels[0]]

    @property
    def slots(self):
        return min(4, self.levels[0] + 1)

    @property
    def count(self):
        return sum(t.count for t in self.teams)

    @property
    def annual(self):
        wages = sum(n * wage for t in self.teams for n, wage in zip(t.staff, SALARIES))
        return wages + sum(self.levels)

    @property
    def overhead(self):
        return max(0, self.annual - CORE_GRANT)

    @property
    def wing_bonus(self):
        return self.levels[4]

    def equipment(self, i):
        office, machine, fabrication, lab, tunnel, dyno, rig = self.levels
        bonus = (25 * tunnel, 15 * machine + 30 * fabrication, 15 * machine + 25 * dyno,
                 30 * rig, 30 * lab)
        return bonus[i] + 5 * office

    def rate(self, i):
        return self.teams[i].pace(self.equipment(i))

    def active(self, i):
        return next((job for job in self.jobs if i in GROUPS[job.part]), None)

    def speed(self, part):
        if part == TUB:
            return (self.rate(1) + self.rate(4)) // 2
        if part == "chassis":
            return (7 * self.rate(1) + 3 * self.rate(3)) // 10
        return self.rate(GROUPS[part][0])

    def duration(self, part, work):
        """Use the same fatigue model for forecasts as for actual deliveries."""
        trial = replace(self, teams=[replace(t) for t in self.teams])
        rounds = 0
        while work > 0:
            work -= trial.speed(part)
            rounds += 1
            for i in GROUPS[part]:
                trial.teams[i].between(True)
        return rounds

    def eta(self, job):
        return self.duration(job.part, job.work - job.done)

    def between(self):
        completed = []
        for job in self.jobs:
            job.done += self.speed(job.part)
            if job.done >= job.work:
                completed.append(job)
        for i, team in enumerate(self.teams):
            team.between(self.active(i) is not None)
        self.jobs = [job for job in self.jobs if job.done < job.work]
        return completed

    def complete(self, part):
        for i in GROUPS[part]:
            self.teams[i].complete()

    def winter(self):
        for team in self.teams:
            team.fatigue = 0
            team.morale = min(100, team.morale + 12)

    def proposal(self, kind, index, grade, target, year):
        """Return an independent preview. Only the career can pay and commit it."""
        upgrade = kind == "upgrade"
        _check(upgrade or kind in ("move", "hire", "dismiss"))
        _check(_number(index, len(FACILITIES if upgrade else DEPARTMENTS) - 1))
        _check(_number(grade, 2) and _number(target, 4))
        trial = replace(self, teams=[replace(t, staff=t.staff.copy()) for t in self.teams],
                        levels=self.levels.copy())
        issue = ""
        cost = 0
        if upgrade:
            level = self.levels[index]
            title = "Upgrade " + FACILITIES[index].lower()
            detail = BENEFITS[index]
            if level == MAX_LEVEL:
                issue = "Already at maximum level."
            elif year < OPEN[level + 1]:
                issue = f"Level {level + 1} opens in {OPEN[level + 1]}."
            else:
                cost = PRICES[index] + 12 * level
                trial.levels[index] += 1
                detail = f"Level {level} to {level+1}   /   {detail}"
                if index == 0:
                    detail = f"Room for {trial.capacity} engineers and {trial.slots} concurrent builds"
        else:
            origin = trial.teams[index]
            verb = "Transfer" if kind == "move" else kind.title()
            title = f"{verb}   /   {GRADES[grade]}"
            detail = f"{DEPARTMENTS[index]}   /   £{SALARIES[grade]}k annual salary"
            if kind == "hire":
                if self.count >= self.capacity:
                    issue = "Upgrade the design office to hire more staff."
                else:
                    cost = SIGNING[grade]
                    origin.staff[grade] += 1
            elif origin.staff[grade] == 0:
                issue = "No engineer of this grade is assigned here."
            elif origin.count == 1:
                issue = "Each department needs at least one engineer."
            elif kind == "move" and target == index:
                issue = "Choose another department."
            else:
                origin.staff[grade] -= 1
                origin.morale = max(0, origin.morale - (3 if kind == "move" else 8))
                if kind == "move":
                    trial.teams[target].staff[grade] += 1
                    detail = f"{DEPARTMENTS[index]} to {DEPARTMENTS[target]}"
        return trial, Plan(title, detail, cost, trial.annual, issue)

    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, raw, c):
        _check(isinstance(raw, dict) and raw.keys() == cls.__dataclass_fields__.keys())
        levels = raw["levels"]
        _check(isinstance(levels, list) and len(levels) == len(FACILITIES))
        _check(all(_number(level, MAX_LEVEL) and OPEN[level] <= c.year for level in levels))
        teams = raw["teams"]
        _check(isinstance(teams, list) and len(teams) == len(DEPARTMENTS))
        factory = cls(teams=[], levels=levels)
        for group in teams:
            team = Team(**group)
            _check(group == asdict(team) and isinstance(team.staff, list) and len(team.staff) == 3)
            _check(all(_number(n, factory.capacity) for n in team.staff) and team.count >= 1)
            _check(all(_number(v) for v in (team.morale, team.knowledge, team.fatigue)))
            factory.teams.append(team)
        _check(factory.count <= factory.capacity)
        jobs = raw["jobs"]
        _check(isinstance(jobs, list) and len(jobs) <= factory.slots and not (jobs and c.winter))
        for data in jobs:
            _check(isinstance(data, dict) and data.keys() == Job.__dataclass_fields__.keys())
            job = Job(**data)
            _check(job.part in GROUPS and not any(factory.active(i) for i in GROUPS[job.part]))
            # Production work is checked against its signed order by Stores.read.
            _check(type(job.work) is int and job.work > 0)
            if job.part not in PRODUCTION:
                _check(job.work in (UNITS, 2 * UNITS))
            else:
                _check(job.work <= 3 * UNITS)
            _check(_number(job.done, job.work - 1) and (not job.done or c.season.records))
            if job.part in technical.PARTS:
                job.office = technical.Office.read(job.office)
                for role in technical.TITLES:
                    old, new = getattr(job.office, role), getattr(c.technical, role)
                    _check(old.name == new.name and old.ratings == new.ratings
                           and old.projects <= new.projects and old.experience <= new.experience)
                q = technical.quote(job.office, c.designs[0], c.year, job.part, job.quote["method"], False)
                _check(job.quote == asdict(q) and job.work == UNITS * q.rounds)
                _check(all(type(job.quote[k]) is int for k in
                           ("levels", "rounds", "cost", "difference", "conversion")))
                _check(getattr(c.designs[0], job.part) + q.levels <= 8)
                job.quote = q
            elif job.part in STUDIES or job.part in PRODUCTION or job.part == TUB:
                _check(job.quote is None and job.office is None)
            else:
                _check(c.year >= 1968 and job.quote is None and job.office is None and job.work == 2 * UNITS)
            _check(len(c.season.records) + factory.eta(job) < 12)
            factory.jobs.append(job)
        return factory
