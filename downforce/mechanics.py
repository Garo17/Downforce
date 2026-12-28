"""Pit personnel and the work clock for a shared two-car box.

All skill scales, timing and probabilities are game calibrations. Stops draw
from an independent event seed. Reading the board consumes no random numbers.
"""
from dataclasses import asdict, dataclass, field
from math import isfinite
from random import Random

ROLES = ("Chief", "Front wheels", "Rear wheels", "Jacks", "Fuel", "Release", "Reserve A", "Reserve B")
COSTS = {"drill": 4, "checks": 3, "rest": 0}
MODES = ("careful", "normal", "attack")
NAMES = (
    "Don Marsh", "Pip Cooper", "Enzo Serra", "Trevor Neal", "Nico Rosa", "Alain Picot",
    "June Ellis", "Marco Lent", "Matteo Sala", "Colin Wren", "Gary Hunt", "Kurt Hahn",
    "Ivo Roth", "Rudy Pitt", "Ivan Duval", "David Craig", "Ernie Ross", "Tom Wilkes",
    "Henry Moore", "Milo Evans", "Roy Lambert", "Hugo Bell", "Ian Scott", "Ben Martin",
)
ERRORS = ("Repair recheck", "Front wheel nut", "Rear wheel nut", "Jack reset", "Fuel coupling", "Release check")


def _check(ok):
    if not ok:
        raise ValueError("Invalid pit crew record.")


def _int(x, hi=100):
    return type(x) is int and 0 <= x <= hi


def _bound(x):
    return min(100, max(0, x))


@dataclass
class Mechanic:
    name: str
    specialty: int
    speed: int
    precision: int
    composure: int
    fitness: int
    fatigue: int
    experience: int
    morale: int
    stops: int = 0
    errors: int = 0

    @classmethod
    def read(cls, raw):
        _check(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        m = cls(**raw)
        _check(m.name in NAMES and _int(m.specialty, 5))
        _check(all(_int(getattr(m, k)) for k in (
            "speed", "precision", "composure", "fitness", "fatigue", "experience", "morale"
        )))
        _check(_int(m.stops, 100000) and _int(m.errors, m.stops))
        return m


def ability(m, role):
    """Suitability for the current duty including freshness and specialty."""
    value = (0.30 * m.speed + 0.25 * m.precision + 0.16 * m.composure + 0.12 * m.experience
             + 0.09 * m.morale + 0.08 * m.fitness - 0.34 * m.fatigue)
    return _bound(round(value + (6 if m.specialty == role else -9)))


@dataclass
class StopReport:
    car: int
    lap: int
    mode: str
    start: float
    wait: float
    base: float
    service: float
    risk: float
    roles: list
    delay: float = 0.0
    error: str = ""
    mechanic: str = ""
    trigger: float = 0.0
    revealed: bool = False
    done: bool = False
    skipped: float = 0.0

    def progress(self, age):
        """Elapsed fraction of the work, frozen during a correction."""
        pause = min(self.delay, max(0.0, age - self.trigger))
        return min(1.0, max(0.0, (age - pause) / (self.service - self.delay)))

    def delayed(self, now):
        return self.revealed and self.start + self.trigger <= now < self.start + self.trigger + self.delay


@dataclass
class Crew:
    members: list
    cohesion: int = 64
    mode: str = "normal"
    trained: bool = False
    history: list = field(default_factory=list)

    def record(self):
        return asdict(self)

    def change(self, i, j):
        _check(_int(i, 7) and _int(j, 7) and i != j)
        self.members[i], self.members[j] = self.members[j], self.members[i]

    def train(self, job):
        _check(not self.trained and job in COSTS)
        self.trained = True
        if job == "drill":
            self.cohesion = _bound(self.cohesion + 4)
        for m in self.members:
            if job == "rest":
                m.fatigue = _bound(m.fatigue - 30)
                m.morale = _bound(m.morale + 6)
            elif job == "drill":
                m.speed = _bound(m.speed + 3)
                m.fatigue = _bound(m.fatigue + 12)
            else:
                m.precision = _bound(m.precision + 3)
                m.composure = _bound(m.composure + 2)
                m.fatigue = _bound(m.fatigue + 5)

    def between(self, winter=False):
        self.trained = False
        self.mode = "normal"
        self.history.clear()
        for i, m in enumerate(self.members):
            m.fatigue = 0 if winter else _bound(m.fatigue - (18 if i >= 6 else 6))
            if winter:
                m.morale = _bound(round((m.morale + 70) / 2))

    def latest(self, car):
        return next((r for r in reversed(self.history) if r.car == car), None)

    def visible_wait(self, car, wait):
        """Estimate the queue using only work the first car has reported."""
        first = self.latest(car ^ 1)
        if wait and first and not first.done and not first.revealed:
            return max(0, wait - first.delay)
        return wait

    def estimate(self, mode, base, roles, wet=False, rushed=False):
        strengths = [ability(self.members[k], k) for k in roles]
        mean = sum(strengths) / len(roles)
        score = 0.60 * mean + 0.23 * min(strengths) + 0.17 * self.cohesion
        factor = 1 + (68 - score) * 0.004 + 0.035 * wet + 0.03 * rushed
        clean = base * factor * {"careful": 1.12, "normal": 1.0, "attack": 0.89}[mode]
        # More people on the job means more opportunities to make a mistake.
        weights = []
        for k, skill in zip(roles, strengths, strict=True):
            m = self.members[k]
            focus = 0.38 * m.precision + 0.28 * m.composure + 0.34 * skill
            weights.append(max(0.02, 1.03 - focus / 100 + m.fatigue * 0.004))
        risk = sum(weights) * 0.043 + (100 - self.cohesion) * 0.00055
        risk += 0.043 * wet + 0.075 * rushed + min(0.09, max(0, base - 8) * 0.003)
        risk *= {"careful": 0.35, "normal": 1.0, "attack": 2.25}[mode]
        return round(clean, 3), min(0.85, risk), weights

    def book(self, gp, i, stop, start, wait, base, added, repairs):
        from .strategy import tyre_seconds

        roles = tasks(stop.compound, added, repairs)
        previous = self.history[-1] if self.history else None
        rushed = wait > 0 or bool(previous and start - previous.start - previous.service + previous.skipped < 12)
        clean, risk, weights = self.estimate(self.mode, base, roles, gp.weather.wet, rushed)
        report = StopReport(i, stop.lap, self.mode, start, wait, base, clean, risk, roles)
        # Same underlying draw on a retry or a change of pace. No traffic RNG draws.
        rng = Random((gp.seed << 20) + ((i // 2) << 16) + (stop.lap << 8) + len(self.history))
        if rng.random() < risk:
            role = rng.choices(roles, weights)[0]
            m = self.members[role]
            report.mechanic, report.error = m.name, ERRORS[role]
            # A good chief catches the slip and gets the car cleared sooner.
            chief = self.members[0]
            duration = (4.2, 3.4, 3.4, 2.6, 3.8, 1.9)[role] * rng.uniform(0.8, 1.25)
            report.delay = round(duration * (1.47 - (chief.composure + chief.experience) * 0.0035), 2)
            report.service = round(clean + report.delay, 3)
            wheels = tyre_seconds(stop.compound, added > 0)
            onset = (repairs * 0.62, repairs + wheels * 0.42, repairs + wheels * 0.71,
                     repairs + wheels * 0.12, repairs + wheels + (base - repairs - wheels) * 0.46,
                     base * 0.94)[role]
            report.trigger = clean * onset / base
        self.history.append(report)
        return report.service

    def update(self, gp, i, visit, age):
        report = self.latest(i)
        if not report or report.lap != visit.stop.lap or report.done:
            return age / visit.service, visit.service - age
        if report.error and not report.revealed and age >= report.trigger:
            report.revealed = True
            gp.post(f"{7+i:02}  {report.error}  +{report.delay:.1f}s", "pit")
        if age >= report.service:
            self.complete(report)
        remaining = report.service - age - (0 if report.revealed else report.delay)
        return report.progress(age), remaining

    def missed_wheel(self, seed, i, lap):
        """An undetected fastening error uses a separate replayable draw."""
        report = self.latest(i)
        if not report or report.lap != lap or report.error or 1 not in report.roles:
            return None
        rng = Random((seed << 20) + (i << 16) + (lap << 8) + 0x71005E)
        if rng.random() < min(0.055, 0.13 * report.risk):
            from .incidents import CORNERS

            return rng.choice(CORNERS)
        return None

    def complete(self, report):
        report.done = True
        self.cohesion = _bound(self.cohesion + (-2 if report.error else 1))
        for k in {0, *report.roles}:
            m = self.members[k]
            m.stops += 1
            m.experience = _bound(m.experience + 1)
            exertion = 9 + min(10, report.base * 0.35) + 4 * (report.wait > 0)
            exertion += {"careful": -2, "normal": 0, "attack": 4}[report.mode]
            m.fatigue = _bound(m.fatigue + round(exertion * (1.3 - m.fitness / 160)))
            if report.mechanic == m.name:
                m.errors += 1
                m.morale = _bound(m.morale - 9)
            else:
                m.morale = _bound(m.morale + (0 if report.error else 1))

    @classmethod
    def read(cls, raw, team=0, live=False):
        _check(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        c = cls(**raw)
        _check(type(c.members) is list and len(c.members) == 8)
        c.members = [Mechanic.read(m) for m in c.members]
        _check({m.name for m in c.members} == set(NAMES[team * 8:team * 8 + 8]))
        _check(_int(c.cohesion) and type(c.trained) is bool and c.mode in MODES)
        _check(type(c.history) is list and len(c.history) <= (100 if live else 0))
        c.history = [_report(row, c, team) for row in c.history]
        _check(all(a.start + a.service - a.skipped <= b.start + 1e-6 for a, b in zip(c.history, c.history[1:])))
        return c


def build(seed, team=0):
    rng = Random(seed ^ (7483 + 271 * team))
    members = []
    for i, name in enumerate(NAMES[team * 8:team * 8 + 8]):
        members.append(Mechanic(name, i if i < 6 else (1, 3)[i - 6],
                                rng.randint(50, 90), rng.randint(53, 90), rng.randint(45, 90),
                                rng.randint(55, 92), 0, rng.randint(30, 80), 70))
    return Crew(members)


def tasks(compound, added, repairs):
    roles = [0] if repairs else []
    if compound is not None:
        roles.extend((1, 2, 3))
    if added:
        roles.append(4)
    return [*roles, 5]


def current(w):
    if w.phase in ("live", "result") and w.gp.crews:
        return w.gp.crews[0]
    return w.crew


def preview(w, mode):
    clean, risk, _ = current(w).estimate(mode, 7.0, [1, 2, 3, 5])
    return clean, risk


def allowed(w):
    return w.phase in ("entry", "briefing", "times") or (
        w.phase == "live" and any(i in w.gp.race.active for i in (0, 1))
    )


def order(w, mode):
    if mode not in MODES or not allowed(w) or current(w).mode == mode:
        return False
    current(w).mode = mode
    if w.phase == "live":
        w.gp.post(f"Next stop   Crew pace {mode}", "team")
    return True


def _report(raw, crew, team):
    if isinstance(raw, dict):
        raw = {"skipped": 0.0, **raw}
    _check(type(raw) is dict and raw.keys() == StopReport.__dataclass_fields__.keys())
    r = StopReport(**raw)
    _check(_int(r.car, 5) and r.car // 2 == team and _int(r.lap, 50) and r.mode in MODES)
    for n in (r.start, r.base, r.wait, r.service, r.delay, r.risk, r.trigger, r.skipped):
        _check(type(n) in (float, int) and isfinite(n) and 0 <= n < 1000000)
    _check(0 < r.risk <= 0.85 and r.base >= 1.5 and 0 < r.service - r.delay < r.base * 2)
    _check(type(r.done) is bool and type(r.revealed) is bool)
    if r.skipped:
        _check(r.skipped < r.service and r.revealed and r.error in ("Front wheel nut", "Rear wheel nut"))
    _check(type(r.roles) is list and r.roles and all(_int(x, 5) for x in r.roles))
    _check(r.roles == tasks(1 if 1 in r.roles else None, 4 in r.roles, 0 in r.roles))
    if r.error:
        _check(r.error in ERRORS and ERRORS.index(r.error) in r.roles)
        _check(r.mechanic == crew.members[ERRORS.index(r.error)].name)
        _check(0 < r.trigger < r.service - r.delay and 0 < r.delay <= 10 and (r.revealed or not r.done))
    else:
        _check(r.error == r.mechanic == "" and r.delay == r.trigger == 0 and not r.revealed)
    return r


def grid(seed, setup):
    if setup is None:
        return []  # Unstaffed timing rigs use the published standard labour times.
    return [Crew.read(setup), build(seed, 1), build(seed, 2)]


def trial():
    c = build(1995)
    c.cohesion = 55
    for k in (1, 2, 3):
        c.members[k].fatigue = 42
    return c


def correction(gp, i):
    """The visible hold only. Avoid disclosing a future slip to the pit wall."""
    if not getattr(gp, "crews", None):
        return None
    visits = getattr(getattr(gp, "pits", None), "visits", ())
    jam = getattr(visits[i], "jam", None) if i < len(visits) else None
    if jam and jam.decision == "release":
        return None
    report = gp.crews[i // 2].latest(i)
    return report if report and report.delayed(gp.race.elapsed) else None


def restore(gp, data, pits, now):
    """Validate against the grid, work orders and receipts before changing the race."""
    from .strategy import service_time

    expected = [Crew.read(raw, k) for k, raw in enumerate(gp.mechanics_setup)]
    if "crews" not in data:
        # Old saves may already have receipts or a stop in progress. Leave
        # those timings alone and start logging the next booked service.
        return expected
    saved = data["crews"]
    _check(type(saved) is dict and saved.keys() == {"grid", "state"} and len(expected) == 3)
    _check(all(type(v) is list and len(v) == 3 for v in saved.values()))
    _check([Crew.read(row, k) for k, row in enumerate(saved["grid"])] == expected)
    saved_crews = [Crew.read(row, k, live=True) for k, row in enumerate(saved["state"])]
    for team, crew in enumerate(saved_crews):
        baseline = expected[team]
        seen = set()
        for r in crew.history:
            _check((r.car, r.lap) not in seen)
            seen.add((r.car, r.lap))
            visit = pits["visits"][r.car]
            if visit and visit.stop.lap == r.lap:
                _check(visit.fitted == r.done and visit.service == r.service)
                _check(r.start >= visit.arrived + visit.wait + visit.tyre_wait - 1e-6)
                _check(not r.revealed or r.start + r.trigger <= now + 1e-5)
                work, tyre = visit, visit.stop.compound
            else:
                work = next((x for x in pits["history"][r.car] if x.lap == r.lap), None)
                _check(work is not None and r.done)
                skipped = work.jam.skipped if work.jam else 0
                _check(work.loss >= r.service + r.wait + work.tyre_wait - skipped - 1e-6)
                tyre = 0 if skipped else work.compound
            if work.jam:
                axle = "Front" if work.jam.corner.startswith("F") else "Rear"
                _check(r.error == f"{axle} wheel nut" and (not work.jam.pending or r.revealed))
            _check(r.skipped == (work.jam.skipped if work.jam else 0.0))
            _check(work.wait == r.wait and r.roles == tasks(tyre, work.added, work.repair_seconds))
            _check(abs(service_time(tyre, work.added) + work.repair_seconds - r.base) < 1e-6)
            if r.done:
                baseline.complete(r)
        _check(crew.members == baseline.members and crew.cohesion == baseline.cohesion)
        _check(crew.trained == baseline.trained)
    return saved_crews
