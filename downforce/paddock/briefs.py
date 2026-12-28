"""Commissioned design studies, matched flying laps and works hardware."""

from dataclasses import asdict, dataclass, field, replace
from math import isclose, sqrt
from random import Random

import pygame as pg

from ..aerodynamics import Wing
from ..boost import torque_factor
from ..engineering import Design
from ..grand_prix import FIELD
from ..suspension import LIMITS, Suspension
from ..suspension import factory as stock_suspension
from ..technology import low_rule
from ..vehicle import Car
from ..wing_trials import SAMPLES, Trial
from .records import label, load, require
from .safety import ADAPTED_KG

TABS = ("Design brief", "Track trials", "Prototypes")
TARGETS = ("Quick through fast bends", "Grip over bumps", "Keep straight-line speed")
PARTS = ("Rear aerofoil", "Damper and spring kit")
APPROVED = "Approved"
REJECTED = "Rejected"
PENDING = "Awaiting decision"
STUDY_COST = 8
ROUNDS = 12
FIRST = 1967
WORKS = (0, 1)
SPEED = 200 / 3.6


def _clock(c):
    return (c.year - FIRST) * ROUNDS + len(c.season.records)


def due_label(clock):
    year, round_ = divmod(clock, ROUNDS)
    return f"{FIRST+year} R{round_+1:02}"


def _between(c):
    require(c.world and c.world.founded and c.season.register, "Found the constructor first.")
    require(c.season.checkpoint is None, "Wait until the current weekend is signed off.")


@dataclass(frozen=True)
class Drawing:
    title: str
    author: str
    mass: int
    cost: int
    lead: int
    spare: int
    stage: int = 0
    trim: int = 0
    quality: int = 100
    spring: int = 0
    bump: int = 0
    rebound: int = 0
    grip: int = 0

    def validate(self):
        require(self.title in PARTS and label(self.author))
        require(1 <= self.mass <= 12 and 10 <= self.cost <= 35 and 1 <= self.lead <= 3)
        require(4 <= self.spare < self.cost)
        if self.title == PARTS[0]:
            require(self.stage in (1, 3) and self.trim in (1, 2, 3) and 75 <= self.quality <= 125)
            require(self.spring == self.bump == self.rebound == self.grip == 0)
        else:
            require(self.stage == self.trim == 0 and self.quality == 100)
            require(self.spring in (-10, -5, 0, 5, 10))
            require(100 <= self.bump <= 1000 and 100 <= self.rebound <= 1500)
            require(self.bump % 100 == self.rebound % 100 == 0 and 5 <= self.grip <= 32)

    @property
    def wing(self):
        return Wing(self.stage, 0, self.trim, self.quality)

    def aero(self, incumbent):
        if not self.stage:
            return incumbent
        stage = max(self.stage, incumbent.stage)
        return Wing(stage, incumbent.front, self.trim, self.quality)

    def street_legal(self, c):
        if not self.stage:
            return True
        return c.year >= 1968 and low_rule(c.year, len(c.season.records)) == (self.stage == 3)

    def install(self, car):
        car.dry_inertia *= 1 + self.mass / car.dry_mass
        car.dry_mass += self.mass
        if not self.stage:
            original = car.suspension.setup if car.suspension else stock_suspension(car.floor)

            def axle(rates):
                low, high, _ = LIMITS["spring"]
                return replace(rates, spring=max(low, min(high, rates.spring + self.spring)),
                               bump=min(LIMITS["bump"][1], rates.bump + self.bump),
                               rebound=min(LIMITS["rebound"][1], rates.rebound + self.rebound))

            car.fit_suspension(replace(original, front=axle(original.front), rear=axle(original.rear)))
            # Revised pick-up bushes retain more contact area under load.
            car.chassis_grip += self.grip / 1000
            car.corner_factor = sqrt(car.chassis_grip)


@dataclass
class Proposal:
    drawing: Drawing
    decision: str = PENDING

    def validate(self):
        require(self.decision in (PENDING, APPROVED, REJECTED))


@dataclass(frozen=True)
class Lap:
    lap: float
    top: float
    corner: float
    sectors: list[float]
    trace: list[float]

    @classmethod
    def measured(cls, m):
        return cls(m.lap, m.top, m.corner, list(m.sectors), list(m.trace))

    def validate(self):
        require(0 < self.lap < 240 and 0 < self.corner <= self.top < 700)
        require(len(self.sectors) == 3 and all(n > 0 for n in self.sectors))
        require(isclose(sum(self.sectors), self.lap, abs_tol=1e-6))
        require(len(self.trace) == SAMPLES and all(0 < n <= self.top + 1e-6 for n in self.trace))


@dataclass(frozen=True)
class Observation:
    proposal: int
    timed: Lap
    drag: float
    driver: str
    engineer: str

    def validate(self):
        require(self.proposal in (0, 1) and -12000 <= self.drag <= 12000)
        require(label(self.driver, 120) and label(self.engineer, 120))


@dataclass
class CircuitTest:
    track: str
    control: Lap
    observations: list[Observation]

    def validate(self):
        require(label(self.track, 36) and 1 <= len(self.observations) <= 2)
        unique = sorted({o.proposal for o in self.observations})
        require(unique == [o.proposal for o in self.observations])


@dataclass(frozen=True)
class Comparison:
    year: int
    seat: int
    driver: str
    engineer: str
    chassis: str
    engine: str
    courses: list[CircuitTest]

    def validate(self):
        require(self.year >= FIRST and self.seat in WORKS and label(self.driver) and label(self.engineer))
        require(label(self.chassis, 36) and label(self.engine, 44))
        require(len(self.courses) == len({o.track for o in self.courses}) == 2)
        a, b = self.courses
        require([o.proposal for o in a.observations] == [o.proposal for o in b.observations])


@dataclass(frozen=True)
class Appearance:
    year: int
    round: int
    seat: int
    track: str
    driver: str
    chassis: str
    position: int
    fastest: float | None
    lost: bool

    def validate(self):
        require(self.year >= FIRST and 1 <= self.round <= ROUNDS and self.seat in WORKS)
        require(label(self.track, 36) and label(self.driver) and label(self.chassis, 36))
        require(0 <= self.position <= 6 and (self.fastest is None or self.fastest > 0))


@dataclass
class Batch:
    proposal: int
    delivery: int
    stock: int = 0
    spare_due: int = -1
    starts: list[Appearance] = field(default_factory=list)

    def validate(self):
        require(self.proposal in (0, 1) and self.delivery >= 0 and 0 <= self.stock <= 2)
        require(self.spare_due == -1 or (self.spare_due >= self.delivery and self.stock < 2))
        dates = [(v.year, v.round) for v in self.starts]
        require(dates == sorted(set(dates)))
        require(all((year - FIRST) * ROUNDS + round_ - 1 >= self.delivery for year, round_ in dates))

    def deliver(self, now):
        if self.stock == 0 and self.delivery == now and not self.starts:
            self.stock = 1
        if self.spare_due != -1 and self.spare_due <= now:
            self.spare_due = -1
            self.stock += 1


@dataclass
class Brief:
    year: int
    target: int
    proposals: list[Proposal]
    tests: list[Comparison] = field(default_factory=list)
    batch: Batch | None = None

    def validate(self):
        require(self.year >= FIRST and self.target in range(len(TARGETS)))
        require([p.drawing.title for p in self.proposals] == list(PARTS))
        require(all(t.year >= self.year for t in self.tests))
        if self.tests:
            require(all(p.decision != PENDING for p in self.proposals))
            require(all([o.proposal for o in t.courses[0].observations] == self.approved for t in self.tests))
        if self.batch:
            require(self.batch.proposal in self.approved and bool(self.tests))
            require(self.batch.delivery >= (self.year - FIRST) * ROUNDS)

    @property
    def approved(self):
        return [i for i, p in enumerate(self.proposals) if p.decision == APPROVED]

    @property
    def number(self):
        return f"DF-{self.year % 100:02}"

    def sheet(self, i):
        return f"{self.number}-{chr(65+i)}"

    @property
    def race_drawing(self):
        return self.proposals[self.batch.proposal].drawing


@dataclass
class Briefs:
    files: list[Brief] = field(default_factory=list)
    assigned: int = 0             # issue year, or zero when both cars are standard
    seat: int = -1

    def validate(self):
        years = [p.year for p in self.files]
        require(years == sorted(set(years)))
        require((self.assigned == 0 and self.seat == -1)
                or (self.assigned in years and self.seat in WORKS))
        if self.assigned:
            batch = self.active.batch
            require(batch and batch.stock > 0)

    @property
    def active(self):
        return next((brief for brief in reversed(self.files) if brief.year == self.assigned), None)

    def _filed(self, brief):
        return any(f is brief for f in self.files)

    def file(self, c, target):
        _between(c)
        require(not self.files or self.files[-1].year < c.year, "The workshop has a brief for this season.")
        require(type(target) is int and target in range(len(TARGETS)))
        office = c.season.technical[0]
        aero, dampers = c.staff.engineers
        rng = Random(c.seed ^ (7919 * c.year + 251 * target))
        quality = max(91, min(118, 81 + (office.design_skill(3) + aero.technical) // 6 + rng.randint(-3, 3)))
        grip = 5 + (office.design_skill(1) + dampers.technical) // 24 + (1, 2, 0)[target]
        self.files.append(Brief(c.year, target, [
            Proposal(Drawing(PARTS[0], aero.name, (6, 4, 3)[target], 19, 2, 11,
                             1 if c.year < 1969 else 3, (2, 2, 1)[target], quality)),
            Proposal(Drawing(PARTS[1], dampers.name, 4, 14, 1, 7, spring=(5, -10, 0)[target],
                             bump=(500, 300, 400)[target], rebound=(700, 1000, 600)[target], grip=grip)),
        ]))
        brief = self.files[-1]
        c.journal.append(f"{brief.number}   {TARGETS[target]}   Two proposals submitted")
        return f"{brief.number} opened. Both engineering stations have submitted a drawing."

    def decide(self, c, brief, i, approve):
        _between(c)
        require(i in (0, 1) and self._filed(brief))
        p = brief.proposals[i]
        require(p.decision == PENDING, "This drawing has already been signed off.")
        if approve:
            c.world.treasury.draw(c, STUDY_COST, f"{brief.sheet(i)}   Test article")
        p.decision = APPROVED if approve else REJECTED
        if not approve:
            c.journal.append(f"{brief.sheet(i)}   Proposal declined")
        return f"{brief.sheet(i)} {p.decision.lower()}. Review the drawing on the brief."

    def build(self, c, brief, i):
        _between(c)
        require(self._filed(brief) and i in brief.approved and brief.tests, "Complete the matched tests first.")
        require(brief.batch is None, "This brief has already been released to production.")
        drawing = brief.proposals[i].drawing
        require(not (drawing.stage == 1 and low_rule(c.year, len(c.season.records))),
                "This rear mount no longer meets the regulations.")
        now = _clock(c)
        # A winter release has the off-season window. Late 1967 studies are for
        # the 1968 car. No round has to be run in winter to advance the calendar.
        arrival = max(ROUNDS, now if c.winter or c.season.complete else now + drawing.lead)
        c.world.treasury.draw(c, drawing.cost, f"{brief.sheet(i)}   First race article")
        brief.batch = Batch(i, arrival)
        brief.batch.deliver(now)
        if brief.batch.stock:
            return f"{brief.sheet(i)} ready for allocation."
        return f"{brief.sheet(i)} booked for {due_label(arrival)}."

    def order_spare(self, c, brief):
        _between(c)
        require(self._filed(brief))
        batch = brief.batch
        now = _clock(c)
        require(batch and now >= batch.delivery, "Wait for the first article to arrive.")
        require(batch.spare_due == -1 and batch.stock < 2, "The spare rack is already provisioned.")
        drawing = brief.race_drawing
        c.world.treasury.draw(c, drawing.spare, f"{brief.sheet(batch.proposal)}   Spare article")
        batch.spare_due = now if c.winter else now + 1
        batch.deliver(now)
        return f"Spare ready by {due_label(now if c.winter else now+1)}."

    def assign(self, c, brief, seat):
        _between(c)
        if seat == -1:
            self.assigned, self.seat = 0, -1
            c.journal.append("Drawing office prototype returned to stores.")
            return "Both works cars will run the standard package."
        require(seat in WORKS and self._filed(brief) and brief.batch and brief.batch.stock > 0,
                "Wait for a serviceable prototype.")
        require(c.year >= 1968 and brief.race_drawing.street_legal(c), "This drawing cannot be raced under the current rules.")
        self.assigned, self.seat = brief.year, seat
        name = brief.sheet(brief.batch.proposal)
        c.journal.append(f"{name}   Allocated to number 0{seat+7}")
        return f"{name} allocated to number 0{seat+7}."

    def _deliver(self, c):
        for brief in self.files:
            if brief.batch:
                brief.batch.deliver(_clock(c))
        if self.assigned and not self.active.race_drawing.street_legal(c):
            c.journal.append("Drawing office aerofoil withdrawn under the wing height rule.")
            self.assigned, self.seat = 0, -1

    def open_season(self, c):
        self._deliver(c)

    def validate_career(self, c):
        now = _clock(c)
        require(all(brief.year <= c.year for brief in self.files))
        for brief in self.files:
            require(all(t.year <= c.year for t in brief.tests))
            if brief.batch is None:
                continue
            batch = brief.batch
            require(batch.delivery <= now or batch.stock == 0)
            require(batch.spare_due == -1 or batch.spare_due > now)
            for start in batch.starts:
                year = start.year - FIRST
                require(0 <= year <= len(c.history))
                season = c.history[year].season if year < len(c.history) else c.season
                require(start.round <= len(season.records))
                result = season.records[start.round-1]
                require(result.track == start.track and result.entry.owners[start.seat] == 0)
                require(season.register.names[result.entry.people[start.seat]] == start.driver)
        require(not self.active or self.active.race_drawing.street_legal(c))

    def specification(self, c):
        brief = self.active
        if not brief or c.season.register.filed.owners[self.seat] != 0:
            return {}
        return {"engineering_brief": {"year": brief.year, "seat": self.seat, "drawing": asdict(brief.race_drawing)}}

    def finish(self, c, gp, result):
        spec = (getattr(gp, "world_setup", None) or {}).get("engineering_brief")
        if spec:
            brief = next(f for f in self.files if f.year == spec["year"])
            batch, seat = brief.batch, spec["seat"]
            n, reg = len(c.season.records), c.season.register
            health = getattr(gp, "health", None)
            damage = health[seat].damage if health else {}
            regions = ("Rear",) if brief.race_drawing.stage else ("Front", "Rear")
            lost = any(damage.get(p, 0) >= .65 for p in regions)
            fastest = getattr(gp.race.timers[seat], "best", None)
            frame = c.world.chassis.frames[c.world.chassis.starts[-1][seat]].serial
            batch.starts.append(Appearance(c.year, n, seat, result.track, reg.names[result.entry.people[seat]],
                                           frame, 1+result.order.index(seat) if result.finish[seat] else 0,
                                           fastest, lost))
            if lost:
                batch.stock -= 1
                c.journal.append(f"{brief.sheet(batch.proposal)}   Damaged beyond reuse")
        self._deliver(c)
        if self.assigned and self.active.batch.stock == 0:
            self.assigned, self.seat = 0, -1


def fit(run):
    """Install the approved, frozen article on one works car."""
    spec = (run.world_setup or {}).get("engineering_brief")
    if spec:
        seat = spec["seat"]
        drawing = load(Drawing, spec["drawing"])
        car = run.cars[seat]
        drawing.install(car)
        car.wing = drawing.aero(car.wing)


def _entry(c, seat):
    contract = c.market.seats[seat]
    return c.market.drivers[contract.driver].entry if contract else replace(FIELD[0], name="Works test driver")


@dataclass(frozen=True)
class _Control:
    design: Design
    era: object
    setup: object
    floor: object
    wing: Wing
    engine: str
    chassis: str
    mass: int
    grip: int
    hp: int
    condition: int
    seat: int
    regulation: int
    wear: int

    @classmethod
    def from_career(cls, c, seat):
        w = c.world
        frame = w.chassis.frames[w.chassis.fleet[seat]]
        components = w.config.components
        hp, mass, grip, wear = w.innovation.effects(w.innovation.labs[0].fitted)
        return cls(c.design_for(seat), c.era, c.suspension[seat] if c.suspension else None,
                   c.ground.floors[seat] if c.ground else None, c.aero.wings[seat],
                   w.motors.designation(c), frame.serial, components["mass_kg"]+mass,
                   components["grip_per_mille"]+grip, w.motors.specification(c)["motor_hp"]+hp,
                   frame.condition, seat, w.federation.power, wear)

    def fit(self, car):
        self.design.fit(car)
        self.era.apply(car, self.seat)
        car.rated_power = (car.rated_power + self.hp * 745.7) * (1 - self.regulation*.015)
        car.wear_factor *= (1 + self.wear/100) * (1 + (100-self.condition)*.002)
        car.dry_inertia *= 1 + self.mass / car.dry_mass
        car.dry_mass += self.mass
        car.chassis_grip = car.chassis_grip * (1 - (100-self.condition)*.0002) + self.grip / 1000
        car.corner_factor = sqrt(car.chassis_grip)
        car.fit_floor(self.floor)
        car.fit_suspension(self.setup or stock_suspension(car.floor))


@dataclass(frozen=True)
class _Candidate:
    control: _Control
    drawing: Drawing

    def fit(self, car):
        self.control.fit(car)
        self.drawing.install(car)


@dataclass(frozen=True)
class WorksCar:
    """The fitted build, independent of fuel, transient damage and the next race entry."""

    design: Design
    wing: Wing
    setup: Suspension | None
    article: str
    kg: int
    peak: int
    wear: float


def works_pair(c):
    """Use the drawing office's reference build and apply each allocation once."""
    office = c.world.briefs
    entry = c.season.grid_options.get("world_setup") or {}
    adapted = entry.get("adapted", (False, False))
    turbo = c.era.engines[0].turbo
    gain = torque_factor(turbo.boost) if turbo else 1
    wear = c.world.motors.engine(c, 0).wear * (c.era.fatigue if turbo else 1)
    builds = []
    for seat in WORKS:
        reference = _Control.from_career(c, seat)
        car = Car(0, 0, 0)
        car.wing = reference.wing
        reference.fit(car)
        article, setup = "", reference.setup
        if office.active and office.seat == seat:
            brief = office.active
            drawing = brief.race_drawing
            drawing.install(car)
            car.wing = drawing.aero(car.wing)
            article = brief.sheet(brief.batch.proposal)
            if not drawing.stage:
                setup = car.suspension.setup
        mass = round(car.dry_mass) + (ADAPTED_KG if adapted[seat] else 0)
        builds.append(WorksCar(reference.design, car.wing, setup, article, mass,
                               round(car.rated_power / 745.7 * gain), car.wear_factor * wear))
    return tuple(builds)


class TrialJob:
    """Two-circuit comparison. Wait for every run before banking any reports."""

    def __init__(self, c, brief, assets, circuits, seat):
        _between(c)
        require(c.world.briefs._filed(brief))
        require(seat in WORKS and len(set(circuits)) == len(circuits) == 2
                and all(i in range(len(c.season.calendar)) for i in circuits), "Choose two different circuits.")
        require(all(p.decision != PENDING for p in brief.proposals) and brief.approved,
                "Sign off both proposals and approve at least one for the track.")
        self.career, self.season, self.clock = c, c.season, _clock(c)
        self.brief, self.assets, self.seat = brief, assets, seat
        self.circuits = tuple(circuits)
        self.layouts = tuple((self.season.calendar[i], self.season.register.layouts.get(self.season.calendar[i], 0))
                             for i in circuits)
        self.control = _Control.from_career(c, seat)
        self.driver = _entry(c, seat)
        self.engineer = c.staff.engineers[seat].name
        self.queue = [(track, i) for track in circuits for i in brief.approved]
        self.completed = 0
        self.track = self.trial = None
        self.report = Comparison(c.year, seat, self.driver.name, self.engineer,
                                 self.control.chassis, self.control.engine, [])

    def current(self, c):
        return (c is self.career and c.season is self.season and _clock(c) == self.clock
                and c.season.checkpoint is None and c.world.briefs._filed(self.brief)
                and self.control == _Control.from_career(c, self.seat) and self.driver == _entry(c, self.seat)
                and self.engineer == c.staff.engineers[self.seat].name
                and self.layouts == tuple((c.season.calendar[i], c.season.register.layouts.get(c.season.calendar[i], 0))
                                          for i in self.circuits))

    @property
    def status(self):
        if self.completed == len(self.queue):
            return "All flying laps complete"
        circuit, i = self.queue[self.completed]
        phase = self.trial.status if self.trial else "Preparing circuit"
        phase = phase.replace("A reference", "Control").replace("B candidate", "Prototype")
        return f"{self.season.calendar[circuit].replace('_', ' ')}  /  {PARTS[i]}  /  {phase}"

    @property
    def progress(self):
        return (self.completed + (self.trial.progress if self.trial else 0)) / len(self.queue)

    def run_slice(self, seconds=0.012):
        if self.completed == len(self.queue):
            return True
        stage, i = self.queue[self.completed]
        drawing = self.brief.proposals[i].drawing
        reference = self.control.wing
        wing = drawing.aero(reference)
        name = self.season.calendar[stage]
        if self.trial is None:
            if self.track is None or self.track.path.stem != name:
                self.track = self.season.circuit(self.assets, stage)
                require(self.track.spawn is not None, f"{name} needs a complete timing route.")
            self.trial = Trial(self.assets, name, self.control, self.driver, wing, selected=self.track,
                               reference=reference, floor=self.control.floor,
                               candidate_design=_Candidate(self.control, drawing))
        if not self.trial.run_slice(seconds):
            return False
        bare, timed = Lap.measured(self.trial.bare), Lap.measured(self.trial.fitted)
        if not self.report.courses or self.report.courses[-1].track != name:
            self.report.courses.append(CircuitTest(name, bare, []))
        course = self.report.courses[-1]
        require(course.control == bare, "Reference telemetry changed during the comparison.")
        drag = wing.drag(SPEED) - reference.drag(SPEED)
        if i == 0 and drag > 20:
            speed = timed.corner / 3.6
            rear_bias = wing.rear_force(speed) / .58 > 1.1 * wing.front_force(speed) / .42
            feedback = "The nose feels light in the quick stuff." if rear_bias else "More support as the speed builds."
        elif timed.corner > bare.corner + .1:
            feedback = "I can lean on it earlier in the bend."
        else:
            feedback = "I still have to wait for the front to settle."
        if timed.lap < bare.lap - .03:
            analysis = ("Faster overall despite a lower speed-trap reading." if timed.top < bare.top - .1
                        else "Gained time on a clean flying lap.")
        elif timed.lap > bare.lap + .03:
            analysis = "The change gives away time over the full lap."
        else:
            analysis = "Within three hundredths of the control lap."
        course.observations.append(Observation(i, timed, drag, feedback, analysis))
        self.trial = None
        self.completed += 1
        return self.completed == len(self.queue)


def stop(b):
    job = getattr(b, "brief_job", None)
    if job:
        if job.trial:
            job.trial.cancel()
        b.brief_job = None


def update(b):
    job = getattr(b, "brief_job", None)
    if job is None:
        return
    if not job.current(b.career):
        stop(b)
        b.notice = "The test was stopped when the entry or workshop specification changed."
        return
    try:
        if not job.run_slice():
            return
    except (ValueError, OSError, pg.error) as exc:
        stop(b)
        b.notice = str(exc)
        return
    b.brief_job = None
    job.brief.tests.append(job.report)
    b.knobs["brief-report"] = 0
    b.career.journal.append(f"{job.brief.number}   Matched flying laps filed by {job.engineer}")
    b.save()
    b.notice = "Both circuits signed off. Track trials has the lap and balance reports."


def render(b, sheet, page):
    from .briefs_pages import render as draw

    return draw(b, sheet, page)


def action(b, cmd, page):
    from .briefs_pages import action as change

    return change(b, cmd, page)
