"""Independent lines of research and the transfer of workshop knowledge in GP1."""

from dataclasses import dataclass, field
from random import Random

from .records import label, require
from .ruleset import TARGETS, Device
from .safety import date

BUDGETS = ("Small study", "Development", "Full works")
CHANNELS = ("Study on track", "Hire chief designer", "Supplier briefing",
            "Pay informant", "Bribe inspector", "Stolen blueprints")
COST = (4, 29, 9, 12, 17, 24)
ADVANTAGE = (26, 66, 44, 57, 76, 96)
EXPOSURE = (0, 0, 0, 14, 41, 67)
MODULES = (
    ("Intake", "Valve gear", "Crankshaft", "Exhaust", "Injector", "Cam drive"),
    ("Wheel hub", "Upright", "Wishbone", "Dive plane", "Pull rod", "Side duct"),
    ("Scavenge pump", "Oil trap", "Heat shield", "Fuel rail", "Pump drive", "Radiator"),
)
METHODS = ("Split", "Cast", "Dual", "Forged", "Variable", "Modular", "Tapered", "Ceramic")
FOCUS = {"Power": 0, "Corners": 1, "Endurance": 2}


@dataclass
class Project:
    part: str
    author: str
    source: str
    supplier: str
    cost: int
    target: int
    started: int
    progress: int = 0
    lead: int = 0

    def validate(self):
        require(label(self.author, 48) and label(self.part, 24))
        require(self.source in ("Original", *CHANNELS))
        require(not self.supplier or label(self.supplier, 32))
        require(0 <= self.cost <= 90 and 120 <= self.target <= 440)
        require(self.started >= 0 and 0 <= self.progress <= self.target and 0 <= self.lead <= 100)


@dataclass
class Patent:
    part: str
    developer: str
    author: str
    origin: str
    parent: str
    year: int
    round: int
    first: bool
    quality: int
    actual: Device
    starts: int = 0
    wins: int = 0

    def validate(self):
        require(self.year >= 1967 and 0 <= self.round <= 12 and self.part == self.actual.name)
        require(label(self.developer, 20) and label(self.author, 48) and self.origin in ("Original", *CHANNELS))
        require(0 <= self.quality <= 130 and 0 <= self.wins <= self.starts)

    @property
    def effective(self):
        v = self.actual
        return (1.15*v.hp + .78*v.grip - .84*v.kg - .60*v.wear)


@dataclass
class Lab:
    constructor: str
    target: int
    funding: int
    fitted: int = -1
    testing: int = 0
    drafts: list[str] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    job: Project | None = None
    roster: list[int] = field(default_factory=list)

    def validate(self):
        require(self.target in range(3) and self.funding in range(3))
        require(label(self.constructor, 20) and self.fitted in [-1, *self.roster])
        require(0 <= self.testing <= 26 and len(set(self.drafts)) == len(self.drafts) <= 3)
        require(len(set(self.roster)) == len(self.roster))


@dataclass
class Operation:
    year: int
    round: int
    buyer: str
    seller: str
    part: str
    route: int
    exposed: bool

    def validate(self):
        require(self.year >= 1967 and self.round in range(13) and self.route in range(len(CHANNELS)))
        require(label(self.buyer, 20) and label(self.seller, 20) and label(self.part, 24))


def faculty(c, team):
    office = c.season.technical[team]
    lead = office.designer
    intelligence = (sum(lead.ratings) + 2*office.planning) // 6
    creativity = 20 + Random(f"{c.seed}/{lead.name}/creative").randrange(75)
    experience = min(100, lead.experience + lead.projects//3)
    return intelligence, creativity, experience


def _device(c, used):
    """A new research direction has a benefit, a penalty and a choice of mechanism."""
    rng = Random(f"{c.seed}/{c.year}/direction")
    target = rng.randrange(3)
    candidates = [f"{m} {part.lower()}" for m in METHODS for part in MODULES[target]]
    rng.shuffle(candidates)
    name = next((v for v in candidates if v not in used), f"{MODULES[target][0]} {c.year}")
    lift = rng.randint(9, 25)
    cost = rng.randrange(2, 9)
    changes = ((lift, cost, -3, rng.randint(3, 13)), (-4, cost, lift, rng.randint(-2, 6)),
               (-cost, 1, rng.randint(1, 6), -lift))
    return Device(name, TARGETS[target], *changes[target])


def _quality(spec, strength, rng):
    # A weak design can entirely lose its expected benefit and still weigh more.
    factor = max(-.32, (strength-37)/68)

    def effect(x, benefit):
        raw = x*factor if benefit else x
        return min(35, max(-35, round(raw)))

    return Device(spec.name, spec.target, effect(spec.hp, spec.hp > 0), effect(spec.kg, spec.kg < 0),
                  effect(spec.grip, spec.grip > 0), min(35, effect(spec.wear, spec.wear < 0)
                  + (rng.randrange(4, 10) if strength < 57 else 0)))


@dataclass
class Innovation:
    concepts: list[Device] = field(default_factory=list)
    labs: list[Lab] = field(default_factory=list)
    patents: list[Patent] = field(default_factory=list)
    operations: list[Operation] = field(default_factory=list)
    bulletins: list[str] = field(default_factory=list)
    costs: int = 0
    hire_year: int = 0
    wing_pioneers: list[int] = field(default_factory=list)
    deployments: list[list[int]] = field(default_factory=list)

    def validate(self):
        names = {p.name for p in self.concepts}
        require(len(names) == len(self.concepts) and len(self.labs) in (0, 3))
        require(self.costs >= 0 and self.hire_year >= 0)
        require(all(p.part in names for p in self.patents))
        require(all(a.part in names for a in self.operations))
        require(all(team in (1, 2) for team in self.wing_pioneers))
        for lab in self.labs:
            require(all(0 <= k < len(self.patents) for k in lab.roster))
            require(set(lab.drafts+lab.discarded) <= names)
            require(not lab.job or lab.job.part in names)
        require(all(len(s) == 6 and all(-1 <= k < len(self.patents) for k in s) for s in self.deployments))

    def validate_career(self, c):
        require(len(self.deployments) == date(c))
        require(bool(self.labs) == c.world.founded)
        if not self.labs:
            return
        require([lab.constructor for lab in self.labs] == list(c.teams))
        require(all(t.year <= c.year for t in self.patents))
        require(all(frame.invention < len(self.patents) for frame in c.world.chassis.frames))
        seen = set()
        for item in self.patents:
            require(item.first == (item.part not in seen))
            seen.add(item.part)
        starts = [0]*len(self.patents)
        wins = starts.copy()
        races = [r for y in c.history for r in y.season.records] + c.season.records
        for race, models in zip(races, self.deployments, strict=True):
            for i, model in enumerate(models):
                if model >= 0:
                    starts[model] += 1
                    wins[model] += int(race.winner == i)
        require(all(p.starts == starts[i] and p.wins == wins[i] for i, p in enumerate(self.patents)))
        require(all(lab.job is None or lab.job.started <= date(c) for lab in self.labs))
        require(not any(self.leading(c, i) in c.world.federation.disabled for i in range(3)))
        require(self.concepts[:len(c.world.config.technology)] == c.world.config.technology)

    def concept(self, name):
        return next(p for p in self.concepts if p.name == name)

    def uses(self, c, team, name):
        return self.leading(c, team) == name

    def leading(self, c, team):
        if team >= len(self.labs) or team < 0:
            return ""
        i = self.labs[team].fitted
        return "" if i < 0 else self.patents[i].part

    def news(self, c, text):
        item = f"{c.year} R{len(c.season.records):02}   {text}"
        self.bulletins.append(item)
        c.journal.append(item)

    def open_season(self, c):
        if not self.concepts:
            self.concepts.extend(c.world.config.technology)
        if (c.year > 1967 and c.year % 2 == 0) or c.year > 1999:
            idea = _device(c, {p.name for p in self.concepts})
            self.concepts.append(idea)
            self.news(c, f"The engineering institutes report new work on {idea.name.lower()}.")
        rng = Random(c.seed ^ (c.year * 881))
        for i, team in enumerate(c.teams):
            if i == len(self.labs):
                self.labs.append(Lab(team, rng.randrange(3) if i else 1, 1))
            elif self.labs[i].constructor != team:
                prior = self.labs[i]
                self.labs[i] = Lab(team, rng.randrange(3), 1, roster=prior.roster[-2:])
            lab = self.labs[i]
            lab.testing = 0
            lab.discarded.clear()
            if self.leading(c, i) in c.world.federation.disabled:
                self.news(c, f"{team} withdraws the {self.leading(c, i)} under the new formula.")
                lab.fitted = -1
            if lab.job and lab.job.part in c.world.federation.disabled:
                self.news(c, f"{team} cancels the {lab.job.part} project.")
                lab.job = None
            if i:
                lab.funding = 2 if c.world.treasury.companies[i-1].capital > 63 else rng.randrange(2)
                lab.target = rng.randrange(3)
                if c.year == 1967:
                    finalists = c.world.past.survivors()
                    club, other = finalists[i-1], finalists[2-i]
                    contest = c.world.past.rivalry(club.name, other.name)
                    lab.target = club.response(other)
                    if contest.close >= 2:
                        lab.funding = min(2, lab.funding+1)
                    self.news(c, f"{team} targets {TARGETS[lab.target].lower()} against {c.teams[3-i]}. "
                              f"{club.engineer}'s workshop finished {contest.score}.")
            self.suggest(c, i)
            if i and c.year == 1967:
                intellect, creativity, experience = faculty(c, i)
                chance = (intellect+creativity+experience)//4 + 5*lab.funding
                if rng.randrange(100) < chance:
                    self.wing_pioneers.append(i)
        for i in (1, 2):
            self.auto(c, i)

    def suggest(self, c, team):
        lab = self.labs[team]
        brains, imagination, experience = faculty(c, team)
        rng = Random(f"{c.seed}/{c.year}/{lab.constructor}/{lab.target}/{lab.funding}")
        seen = {self.patents[i].part for i in lab.roster}
        blocked = set(c.world.federation.disabled+lab.discarded)
        if lab.job:
            blocked.add(lab.job.part)
        choices = []
        for spec in self.concepts:
            if spec.name in blocked or spec.name in seen:
                continue
            novelty = not any(p.part == spec.name for p in self.patents)
            grade = rng.uniform(0, 50)
            grade += 32*(FOCUS[spec.target] == lab.target)
            grade += (imagination*.25+lab.funding*6)*novelty
            grade += .35*experience*(not novelty)
            grade += brains * (spec.hp-spec.kg+spec.grip-spec.wear)/85
            choices.append((grade, spec.name))
        count = 1 + int(imagination+experience+brains+lab.funding*25 >= 140)
        count += int(lab.funding == 2 and imagination >= 49)
        lab.drafts = [name for _, name in sorted(choices, reverse=True)[:count]]

    def set_brief(self, c, target, funding):
        lab = self.labs[0]
        require(not c.season.checkpoint and not lab.job and target in range(3) and funding in range(3))
        lab.target, lab.funding = target, funding
        self.suggest(c, 0)
        return f"{BUDGETS[funding]}   /   New proposals for {TARGETS[target].lower()}."

    def dismiss(self, c, name):
        lab = self.labs[0]
        require(name in lab.drafts and not lab.job and not c.season.checkpoint)
        lab.discarded.append(name)
        self.suggest(c, 0)
        return f"{name} set aside until winter."

    def quotation(self, c, team, name, channel=None, donor=-1):
        lab = self.labs[team]
        spec = self.concept(name)
        charge = (9, 17, 28)[lab.funding]
        cost = charge if channel is None else COST[channel] + charge//2
        effort = min(405, 206+abs(spec.hp)+abs(spec.grip)+abs(spec.wear)+3*abs(spec.kg))
        advantage = 0 if channel is None else ADVANTAGE[channel]
        if channel == 2 and (c.world.motors.customer == donor or donor == 0 and team == c.world.motors.customer):
            advantage += 14
        progress = int(effort * .009 * advantage)
        lead = c.season.technical[team].designer
        return Project(name, lead.name, "Original" if channel is None else CHANNELS[channel],
                       "" if donor < 0 else c.teams[donor], cost, effort, date(c), progress, advantage)

    def public(self, c, team):
        lab = self.labs[team]
        return [i for i in reversed(lab.roster) if self.patents[i].starts
                and self.patents[i].part not in c.world.federation.disabled]

    def start(self, c, team, name, channel=None, donor=-1):
        lab = self.labs[team]
        require(not c.season.checkpoint and lab.job is None, "The research bench is occupied.")
        require(name not in c.world.federation.disabled, "The device is no longer permitted.")
        if channel is None:
            require(name in lab.drafts, "Request a current proposal.")
        else:
            require(channel in range(len(CHANNELS)) and donor in range(3) and donor != team)
            require(any(self.patents[i].part == name for i in self.public(c, donor)),
                    "Wait for the other workshop to race its invention.")
            require(not any(self.patents[i].part == name for i in lab.roster), "This design is already on file.")
            if channel == 1:
                require(team == 0 and c.year != self.hire_year and not c.season.records,
                        "Recruit a rival chief once each winter, before the first Grand Prix.")
        q = self.quotation(c, team, name, channel, donor)
        if team == 0:
            c.world.treasury.draw(c, q.cost, f"{name}   {q.source}")
            self.costs += q.cost
        else:
            c.world.treasury.companies[team-1].capital -= q.cost
        if channel is not None:
            if channel == 1:
                # The vacated team picks up the outgoing chief. Only one team
                # can employ the same person. Existing signed briefs retain authorship.
                staff = c.season.technical
                outgoing, recruited = staff[0].designer, staff[donor].designer
                staff[0], staff[donor] = staff[0].hire(recruited), staff[donor].hire(outgoing)
                q.author = recruited.name
                self.hire_year = c.year
                self.news(c, f"{recruited.name} leaves {c.teams[donor]} to join {c.teams[0]}.")
            self.transfer(c, team, donor, name, channel)
        lab.job = q
        self.suggest(c, team)
        return f"{q.author} begins work on {name}. Progress is reviewed after each race."

    def transfer(self, c, team, donor, name, channel):
        n = len(c.season.records)
        rng = Random(f"plans/{c.seed}/{c.year}/{n}/{name}/{channel}/{team}")
        exposed = rng.randrange(100) < EXPOSURE[channel]
        o = Operation(c.year, n, c.teams[team], c.teams[donor], name, channel, exposed)
        self.operations.append(o)
        if team == 0 or exposed or channel < 3:
            self.news(c, f"{o.buyer} studies {o.seller}'s {name}.")
        if exposed:
            proof = min(100, (0, 0, 0, 42, 60, 78)[channel] + rng.randrange(30))
            reason = ("An informant supplied a confidential notebook." if channel == 3
                      else "The inspector's accounts show an undeclared payment." if channel == 4
                      else "The recovered drawings carry another constructor's stamp.")
            c.world.tribunal.investigate(c, team, proof, reason, device=name)

    def expedite(self, c):
        lab = self.labs[0]
        require(not c.season.checkpoint and lab.job, "Start a research project first.")
        require(lab.testing < c.world.federation.permits(c), "No extra tests until next season.")
        c.world.treasury.draw(c, 6, "Bench evaluation")
        self.costs += 6
        lab.testing += 1
        self.work(c, 0, extra=True)
        return "Bench work complete. The production file lists all released drawings."

    def work(self, c, team, *, extra=False):
        lab = self.labs[team]
        q = lab.job
        if q is None:
            return
        intellect, creativity, experience = faculty(c, team)
        resources = c.factory.rate((2, 1, 4)[lab.target]) if not team else 100
        pace = 16 + (intellect+experience)//5 + 16*lab.funding + (resources-100)//6
        q.progress += 55 if extra else max(21, pace)
        if q.progress < q.target:
            return
        rng = Random(f"prototype/{c.seed}/{q.started}/{q.author}/{q.part}/{lab.constructor}")
        first = not any(p.part == q.part for p in self.patents)
        quality = (13 + .36*intellect + .33*creativity + .31*experience + 9*lab.funding
                   + .17*q.lead + rng.randint(-41, 31))
        quality = min(130, max(0, round(quality)))
        actual = _quality(self.concept(q.part), quality, rng)
        index = len(self.patents)
        item = Patent(q.part, lab.constructor, q.author, q.source, q.supplier, c.year, len(c.season.records),
                      first, quality, actual)
        self.patents.append(item)
        lab.roster.append(index)
        lab.job = None
        if first:
            self.news(c, f"{q.author} at {lab.constructor} develops the first {q.part.lower()}.")
        elif team == 0:
            self.news(c, f"{q.author} releases the {q.part.lower()} for manufacture.")
        if team:
            if item.effective <= 0:
                self.news(c, f"{lab.constructor} shelves the {q.part.lower()} after poor results.")
            elif lab.fitted < 0 or self.patents[lab.fitted].effective < item.effective:
                lab.fitted = index
        c.season.technical[team] = c.season.technical[team].complete()
        self.suggest(c, team)

    def auto(self, c, team):
        lab = self.labs[team]
        firm = c.world.treasury.companies[team-1]
        if lab.job or firm.capital < 15:
            return
        rng = Random(f"ideas/{c.seed}/{date(c)}/{lab.constructor}")
        _, originality, _ = faculty(c, team)
        known = {self.patents[i].part for i in lab.roster}
        rivals = [(i, self.patents[k]) for i in range(3) if i != team and i < len(self.labs)
                  for k in self.public(c, i) if self.patents[k].part not in known]
        if rivals and (not lab.drafts or rng.randrange(125) > originality):
            donor, best = max(rivals, key=lambda pair: (pair[1].wins, pair[1].effective))
            route = rng.choices((0, 2, 3, 4, 5), weights=(6, 5, 2, 1, 1))[0]
            if self.quotation(c, team, best.part, route, donor).cost <= firm.capital:
                self.start(c, team, best.part, route, donor)
                return
        if lab.drafts:
            name = lab.drafts[0]
            if self.quotation(c, team, name).cost <= firm.capital:
                self.start(c, team, name)

    def install(self, c, index):
        lab = self.labs[0]
        require(not c.season.checkpoint and not c.season.complete, "Wait for an open entry.")
        require(index == -1 or index in lab.roster)
        require(lab.fitted != index, "That specification is already fitted.")
        if index == -1:
            lab.fitted = -1
            return "Works cars returned to the standard specification."
        item = self.patents[index]
        require(item.part not in c.world.federation.disabled, "Banned by the federation.")
        c.world.treasury.draw(c, 12, f"Manufacture   {item.part}")
        self.costs += 12
        lab.fitted = index
        return f"{item.part} released for the works cars. The new equipment travels to the next race."

    def effects(self, i):
        if i < 0:
            return [0, 0, 0, 0]
        part = self.patents[i].actual
        return [part.hp, part.kg, part.grip, part.wear]

    def specification(self, c):
        owners = c.season.register.filed.owners
        ids = [self.labs[i].fitted if i < len(self.labs) else -1 for i in owners]
        if owners[5] >= 3:
            garage = c.world.chassis
            key = garage.additional(c)
            if key in garage.delivered:
                device = garage.frames[garage.delivered[key]].invention
                if device >= 0 and self.patents[device].part not in c.world.federation.disabled:
                    ids[5] = device
        return {"invention_ids": ids, "inventions": [self.effects(i) for i in ids]}

    def amend(self, c, n, previous, winner):
        installed = self.deployments[(c.year-1967)*12+n]
        for i, delta in ((previous, -1), (winner, 1)):
            if i is not None and installed[i] >= 0:
                self.patents[installed[i]].wins += delta

    def finish(self, c, gp, result):
        spec = getattr(gp, "world_setup", None) or c.season.grid_options["world_setup"]
        deployed = spec["invention_ids"].copy()
        self.deployments.append(deployed)
        for seat, i in enumerate(deployed):
            if i >= 0:
                self.patents[i].starts += 1
                self.patents[i].wins += int(result.winner == seat)
        order = [0, 1, 2]
        Random(f"development/{c.seed}/{date(c)}").shuffle(order)
        for i in order:
            self.work(c, i)
        if not c.season.complete:
            for i in (1, 2):
                self.auto(c, i)


def fit(run):
    spec = run.world_setup.get("inventions")
    if not spec:
        return
    for car, (hp, kg, grip, wear) in zip(run.cars, spec, strict=True):
        car.rated_power += hp*745.7
        car.dry_inertia *= 1 + kg/car.dry_mass
        car.dry_mass += kg
        car.chassis_grip += grip/1000
        car.wear_factor *= 1 + wear/100
