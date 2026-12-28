"""Personal records and scouting evidence for GP1 drivers."""

from dataclasses import asdict, dataclass, field
from itertools import pairwise
from random import Random

from ..relationships import INITIAL, PAIRS, Pair
from .records import label, require
from .safety import date

TABS = ("Driver file", "Timesheets", "Paddock ties")
AMBITIONS = ("Fight for the championship", "Build a team around me",
             "Earn a full season", "Race on equal terms")
GOALS = (
    "I want a proper shot at the championship. Let me race while I have a chance.",
    "Give me some time with the engineers. I want to help build a winning car.",
    "What I need is a string of starts. One good Sunday isn't a career.",
    "Give us the same chances and let the stopwatch settle it.",
)
FEARS = ("Standing water", "Mechanical failure", "Close traffic", "Losing a place on orders")
CONCERNS = (
    "On a wet start I want time to find where the grip is.",
    "I listen for every change in the engine note. Tell me if the car is in trouble.",
    "I can race in a pack, but I want to know who's alongside before I turn in.",
    "I'll help the team. I need a straight answer about when I get my place back.",
)
QUESTIONS = ("Career plans", "Race concerns", "Working together")
PARTNERS = (
    "Tell me what the team needs, and tell me before we get to the grid.",
    "If the crew keeps its word, they'll get everything I have.",
    "I can take a difficult call from someone who's spent time with me.",
    "Talk strategy with both of us. I don't want to hear different promises in each garage.",
)
CONFIDENCE = ((.36, "Shaken"), (.53, "Cautious"), (.71, "Settled"), (1.01, "Confident"))


def _unit(value):
    return min(1., max(0., value))


def key(driver):
    # Keep both fields so a conversation can be traced to its original signer.
    return f"{driver.id}/{driver.name}"


def _identity(who):
    prefix, slash, name = who.partition("/")
    valid = slash and 1 <= len(prefix) <= 9 and prefix.isascii() and prefix.isdecimal()
    return valid and prefix == str(int(prefix)) and label(name)


def temperament(seed, name):
    rng = Random(f"GP1 personal file {seed} {name}")
    return rng.randrange(len(AMBITIONS)), rng.randrange(len(FEARS)), rng.uniform(.54, .67)


def _race_time(value):
    return value if type(value) in (int, float) and 0 < value < 1e9 else None


@dataclass(frozen=True)
class Debrief:
    date: int
    lap: float | None
    engineer: str
    note: str
    memory: str

    def validate(self):
        require(self.date > 0 and (self.lap is None or _race_time(self.lap)))
        require(label(self.engineer, 48) and label(self.note, 240) and label(self.memory, 160))


@dataclass(frozen=True)
class Interview:
    date: int
    team: str
    question: int
    answer: str

    def validate(self):
        require(self.date >= 0 and self.question in range(len(QUESTIONS)))
        require(label(self.team, 20) and label(self.answer, 240))


@dataclass
class Person:
    confidence: float
    morale: float = .60
    trust: dict[str, float] = field(default_factory=dict)
    debriefs: list[Debrief] = field(default_factory=list)
    interviews: list[Interview] = field(default_factory=list)

    def validate(self):
        require(0 <= self.confidence <= 1 and 0 <= self.morale <= 1)
        require(all(label(team, 20) and 0 <= val <= 1 for team, val in self.trust.items()))
        for entries in (self.debriefs, self.interviews):
            require(all(a.date < b.date for a, b in pairwise(entries)))

    def conversation(self, now):
        return self.interviews[-1] if self.interviews and self.interviews[-1].date == now else None

    @property
    def confidence_label(self):
        return next(message for ceiling, message in CONFIDENCE if self.confidence < ceiling)


@dataclass
class Bond:
    date: int
    respect: float
    rivalry: float
    battles: int
    clashes: int
    assists: int

    def validate(self):
        require(self.date > 0 and 0 <= self.respect <= 1 and 0 <= self.rivalry <= 1)
        require(all(0 <= value <= 10**7 for value in (self.battles, self.clashes, self.assists)))

    def pair(self, now):
        gap = max(0, now - self.date - 1)
        return Pair(.50 + (self.respect - .50) * .982**gap, self.rivalry * .982**gap,
                    self.battles, self.clashes, self.assists)


def _officials(c):
    for year in c.history:
        yield year.season
    yield c.season


def _ids(register, race):
    return tuple(register.drivers[i] for i in race.entry.people)


def _events(c, uid):
    for year, s in enumerate(_officials(c)):
        for n, race in enumerate(s.records, 1):
            people = _ids(s.register, race)
            if uid in people:
                yield year * 12 + n, s, race, people.index(uid)


def _records(c, driver):
    for cup in (c.world.past, c.world.academy):
        p = next((row for row in cup.people if row.market_id == driver.id and row.name == driver.name), None)
        if p:
            yield cup, p


def _historic_pair(c, a, b):
    if a.name == b.name:
        return Pair()
    p = Pair()
    shared = {id(cup) for cup, _ in _records(c, b)}
    for cup, _ in _records(c, a):
        if id(cup) not in shared:
            continue
        for race in cup.races:
            if a.name not in race.names or b.name not in race.names:
                continue
            i, j = race.names.index(a.name), race.names.index(b.name)
            if race.times[i] is None or race.times[j] is None:
                continue
            if i // 2 == j // 2:
                p.cooperate()
            elif abs(race.order.index(i) - race.order.index(j)) == 1:
                p.clean(False)
        # They have worked together, or raced as rivals. Keep old bonds in proportion.
        p.respect = min(.82, p.respect)
        p.rivalry = min(.67, p.rivalry)
    return p


def _evidence(c, race, gp, i):
    team = race.entry.owners[i]
    gp_team = team == 0
    staff = getattr(gp, "personnel", None)
    engineer = c.season.register.teams[team] + " pit wall"
    if gp_team and staff and i < 2:
        engineer = staff.engineers[i].name
    timer = gp.race.timers[i]
    lap = _race_time(getattr(timer, "best", None))
    if lap is None and race.fastest and race.fastest[0] == i:
        lap = race.fastest[1]
    mate = next((j for j, owner in enumerate(race.entry.owners) if j != i and owner == team), None)
    slot, places = race.order.index(i), race.grid.index(i) - race.order.index(i)
    if race.finish[i] is None:
        reason = race.reasons[i]
        note = "The run ended early. Check the retirement report before judging race pace."
        memory = f"Retired at {race.track}" + (f" ({reason[:64]})" if reason else "")
    elif mate is not None and race.qualifying[i] and race.qualifying[mate]:
        delta = race.qualifying[i] - race.qualifying[mate]
        if abs(delta) < .15:
            note = "Only a fraction split the team in qualifying. Review the cars' settings before drawing conclusions."
        elif delta < 0:
            note = "Led the team on the qualifying sheets. Watch how repeatable that pace is on a longer run."
        else:
            note = "Gave away time to the other car in qualifying. Check traffic and set-up before drawing conclusions."
        memory = f"Took the flag P{slot+1} at {race.track}"
    elif places >= 2:
        note = "Moved forward from the grid. Compare the lap sheet with the finish before judging outright pace."
        memory = f"Gained {places} places at {race.track}"
    else:
        note = "A full classification on file. There is little evidence here for a direct comparison with the other car."
        memory = f"Took the flag P{slot+1} at {race.track}"
    links = getattr(gp, "relationships", None)
    if links:
        memory += {"broken": " · place promised back never returned",
                   "kept": " · teammate returned the place",
                   "help": " · gave up a place for the team",
                   "clash": " · contact on track"}.get(links.signal[i], "")
    return Debrief(date(c), lap, engineer, note, memory)


@dataclass
class Profiles:
    """Attach memories to people, including those currently between contracts."""

    people: dict[str, Person] = field(default_factory=dict)
    bonds: dict[str, dict[str, Bond]] = field(default_factory=dict)
    opened: bool = False

    def validate(self):
        require(all(_identity(k) for k in self.people))
        for a, links in self.bonds.items():
            require(a in self.people and all(a < b and b in self.people for b in links))
        require(self.opened or not (self.people or self.bonds))

    def validate_career(self, c):
        self.validate()
        require(c.world.founded or not self.opened)
        now = date(c)
        for who, person in self.people.items():
            uid = int(who.split("/", 1)[0])
            require(uid < len(c.market.drivers))
            if person.debriefs:
                require(key(c.market.drivers[uid]) == who)
                dates = {stamp for stamp, *_ in _events(c, uid)}
                require(all(d.date in dates for d in person.debriefs))
            require(all(i.date <= now and i.team == c.teams[0] for i in person.interviews))
        require(all(b.date <= now for links in self.bonds.values() for b in links.values()))

    def open_season(self, c):
        self.opened = True
        for p in self.people.values():
            p.confidence = .60 + (p.confidence - .60) * .75
            p.morale = .60 + (p.morale - .60) * .75
            for team in p.trust:
                p.trust[team] = INITIAL + (p.trust[team] - INITIAL) * .86
        for row in self.bonds.values():
            for bond in row.values():
                bond.respect = .50 + (bond.respect - .50) * .92
                bond.rivalry *= .90

    def person(self, c, driver, *, retain=False):
        who = key(driver)
        if who in self.people:
            return self.people[who]
        _, _, confidence = temperament(c.seed, driver.name)
        profile = Person(confidence)
        if retain:
            self.people[who] = profile
        return profile

    def bond(self, a, b):
        first, second = sorted((key(a), key(b)))
        return self.bonds.get(first, {}).get(second)

    def pair(self, c, a, b):
        bond = self.bond(a, b)
        return bond.pair(date(c)) if bond else _historic_pair(c, a, b)

    def specification(self, c):
        s = c.season
        reg = s.register
        sheet = reg.filed
        if not self.opened:
            # Legacy campaigns activate the files when their first updated race is banked.
            return {}
        uids = [reg.drivers[i] for i in sheet.people]
        people = [c.market.drivers[i] for i in uids]
        standings = {row.index: row.points for row in s.standings()}
        former = _ids(reg, s.records[-1]) if s.records else tuple(deal.driver for deal in c.market.seats)
        rows, trust, forms = [], [], []
        for i, d in enumerate(people):
            old = former.index(d.id) if d.id in former else -1
            p = self.person(c, d)
            aim, fear, _ = temperament(c.seed, d.name)
            team = reg.teams[sheet.owners[i]]
            rows.append({"ambition": aim, "fear": fear, "points": standings.get(sheet.people[i], 0)})
            trust.append(p.trust.get(team))
            carry = s.driver_form[old] if old >= 0 and s.driver_form else None
            if p.debriefs:
                # Preserve the latest form across a reserve appearance, transfer or layoff.
                gap = max(0, date(c) - p.debriefs[-1].date)
                carry = [.60 + (v - .60) * .95**gap for v in (p.confidence, p.morale)]
            elif p.interviews or carry is None:
                carry = [p.confidence, p.morale]
            forms.append(list(carry))
        bonds = []
        for i, j in PAIRS:
            pair = self.pair(c, people[i], people[j])
            bonds.append(asdict(pair) if pair != Pair() else None)
        prior_teams = (s.records[-1].entry.owners if s.records else [0, 0, 1, 1, 2, 2])
        return {"driver_profiles": {"people": rows, "trust": trust, "pairs": bonds, "form": forms,
                                    "same_person": [a == b for a, b in zip(uids, former, strict=True)],
                                    "same_team": [a == b for a, b in zip(sheet.owners, prior_teams, strict=True)]}}

    def finish(self, c, gp, race):
        self.opened = True
        reg = c.season.register
        now = date(c)
        drivers = [c.market.drivers[uid] for uid in _ids(reg, race)]
        roster = [self.person(c, d, retain=True) for d in drivers]
        if all(p.debriefs and p.debriefs[-1].date == now for p in roster):
            return
        require(all(not p.debriefs or p.debriefs[-1].date < now for p in roster))
        links = getattr(gp, "relationships", None)
        live = c.season.driver_form if links else None
        settled = links.after_race(race) if links else None
        for i, p in enumerate(roster):
            p.debriefs.append(_evidence(c, race, gp, i))
            if live:
                p.confidence, p.morale = live[i]
            else:
                outcome = -.17 if race.finish[i] is None else (.16, .09, .04, 0, -.04, -.08)[race.order.index(i)]
                p.confidence = _unit(.60 + .67 * (p.confidence - .60) + outcome)
                p.morale = _unit(.60 + .80 * (p.morale - .60) + outcome)
            if links:
                team = reg.teams[race.entry.owners[i]]
                p.trust[team] = links.trust[i]
        for n, (i, j) in enumerate(PAIRS):
            a, b = sorted((key(drivers[i]), key(drivers[j])))
            if settled:
                pair = Pair.read(settled["pairs"][n])
            else:
                pair = self.pair(c, drivers[i], drivers[j])
                if (race.finish[i] is not None and race.finish[j] is not None and
                        abs(race.order.index(i) - race.order.index(j)) == 1):
                    pair.clean(race.entry.owners[i] == race.entry.owners[j])
            if pair.respect >= .74 and pair.rivalry < .58:
                pair.rivalry *= .82
            if pair.clashes and pair.respect < .35:
                pair.rivalry = max(pair.rivalry, .62)
            self.bonds.setdefault(a, {})[b] = Bond(now, **asdict(pair))

    def interview(self, c, driver, question):
        require(self.opened and c.world.founded and not c.season.checkpoint,
                "Hold interviews between race weekends.")
        require(not driver.retired and c.world.safety.fit(c, driver.id), "That driver is unavailable.")
        require(question in range(len(QUESTIONS)), "Choose an interview topic.")
        p = self.person(c, driver, retain=True)
        now = date(c)
        require(not p.conversation(now), "This driver has already been interviewed for this round.")
        aim, fear, _ = temperament(c.seed, driver.name)
        team = c.teams[0]
        trust = p.trust.get(team, INITIAL)
        if question == 0:
            answer = GOALS[aim]
            gain = .034 if aim in (0, 2) else .018
        elif question == 1:
            answer = CONCERNS[fear]
            gain = .046 if p.confidence < .53 else .025
        else:
            answer = ("We need to rebuild trust before I'd agree to hand over a place."
                      if trust < .45 else PARTNERS[aim])
            gain = .053 if aim in (1, 3) else .032
        p.interviews.append(Interview(now, team, question, answer))
        p.trust[team] = _unit(trust + gain)
        if question == 1:
            p.confidence = _unit(p.confidence + .035)
        return f"{driver.name}'s interview was filed."


def fit(run):
    """Correct seat-bound relationship history using the filed driver identities."""
    setup = (run.world_setup or {}).get("driver_profiles")
    if not setup or not hasattr(run, "relationships"):
        return
    relations = run.relationships
    for i, trust in enumerate(setup["trust"]):
        if trust is not None:
            relations.trust[i] = trust
        elif not (setup["same_person"][i] and setup["same_team"][i]):
            relations.trust[i] = INITIAL
    for (i, j), pair in zip(PAIRS, setup["pairs"], strict=True):
        if pair:
            relations.pairs[i, j] = Pair.read(pair)
        elif not (setup["same_person"][i] and setup["same_person"][j]):
            relations.pairs[i, j] = Pair()


def form(season):
    setup = (season.grid_options.get("world_setup") or {}).get("driver_profiles")
    return setup["form"] if setup else season.driver_form


def order_bias(run, i, job):
    setup = (getattr(run, "world_setup", None) or {}).get("driver_profiles")
    if not setup:
        return 0.
    traits = setup["people"][i]
    mind = run.cars[i].mind
    r = run.relationships
    goal = traits["ambition"]
    lead = traits["points"] - setup["people"][1-i]["points"]
    stake = max(mind.stakes, _unit(lead / 15))
    cost = 1. if job == "yield" else .74 if job == "hold" else .54
    bias = (.10 if goal == 1 else .025 if goal == 2 else -.08) * cost
    if goal == 0:
        bias -= .20 * stake * cost
    if traits["fear"] == 3:
        bias -= (.12 if job != "loan" else .045) * (1.25 - r.trust[i])
    return bias


def pressure(run, i):
    setup = (getattr(run, "world_setup", None) or {}).get("driver_profiles")
    if not setup:
        return 0., "Clear track"
    mind = run.cars[i].mind
    traits = setup["people"][i]
    fear = traits["fear"]
    stakes = .10 * mind.stakes * (traits["ambition"] == 0)
    if fear == 0:
        return stakes + .22 * run.weather.rain, "Rain" if run.weather.rain else "Title fight"
    if fear == 1 and hasattr(run, "health"):
        car = run.cars[i]
        concern = run.health[i].urgent or car.thermal.protected or car.lube.warning or car.brakes.failed
        return stakes + .22 * bool(concern), "Car trouble" if concern else "Title fight"
    if fear == 2 and hasattr(run, "relationships"):
        rival = run.relationships.battle[i] >= 0
        return stakes + .14 * rival, "Rival nearby" if rival else "Title fight"
    if fear == 3 and hasattr(run, "relationships") and i < 2:
        distrust = .65 - run.relationships.trust[i]
        load = .27 * max(0., distrust) + .09 * (run.tactics[i] == "yield")
        return stakes + load, "Team dispute" if load else "Title fight"
    return stakes, "Title fight"


def render(b, s, page):
    from .profiles_pages import render as draw

    draw(b, s, page)


def action(b, cmd, page):
    from .profiles_pages import action as select

    return select(b, cmd, page)
