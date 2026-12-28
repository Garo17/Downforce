"""GP1 history and support championships run the actual race controller.

A cup owns entries, finances and season standings. A session owns the temporary
cars. Only a complete classification crosses from the session into the cup.
"""

from dataclasses import dataclass, field, replace
from random import Random
from threading import Event, Lock, Thread

from .. import race_save
from ..driver_learning import circuit_key
from ..engineering import Design
from ..grand_prix import Entry, GrandPrix
from ..market import FIRST, LAST, Deal, Driver
from ..practice import Practice
from ..track import Track
from . import handover
from .records import label, require
from .ruleset import circuit_path

OPENING = 1947
JUNIOR_ROUNDS = (2, 6, 10)
WORKS = ("Argent", "Marlow", "Coburn", "Oriel", "Lion", "Sable", "Ibis", "Kite", "Calder", "Linden")
CREWS = ("Mora", "Bell", "Lake", "Grant", "Bain", "Tate", "Lane", "Yu", "Perez", "Holt")
WORKSHOP = ("engine", "chassis", "reliability")


def newcomer(rng, taken, racing=()):
    used = {name.split()[-1] for name in taken}
    available = [s for s in LAST if s.upper() not in racing]
    names = [s for s in available if s not in used] or available
    require(names, "No unused racing name available.")
    for _ in range(400):
        name = rng.choice(FIRST) + " " + rng.choice(names)
        if name not in taken:
            return name
    raise ValueError("No unused racing name available.")


@dataclass
class Record:
    """One licensed driver, including service before the player arrives."""

    name: str
    country: int
    born: int
    skill: float
    scatter: float
    attack: float
    market_id: int = -1
    starts: int = 0
    wins: int = 0
    podiums: int = 0
    points: int = 0
    titles: int = 0
    accidents: int = 0
    last_team: str = ""

    def validate(self):
        require(label(self.name) and 0 <= self.country < 24 and 1880 <= self.born)
        require(self.market_id >= -1)
        require(0.80 <= self.skill <= 1.10 and 0 <= self.scatter <= 0.04 and 0 <= self.attack <= 1)
        require(0 <= self.wins <= self.podiums <= self.starts and min(self.points, self.titles) >= 0)


@dataclass
class Club:
    name: str
    country: int
    manager: str
    engineer: str
    cash: int
    engine: int
    chassis: int
    reliability: int
    members: list[int] = field(default_factory=list)
    contract: list[int] = field(default_factory=list)
    titles: int = 0
    partner: str = ""

    def validate(self):
        require(label(self.name, 14) and label(self.engineer) and label(self.manager))
        require(label(self.partner) and 0 <= self.country < 24 and self.titles >= 0)
        require(all(0 <= val <= 8 for val in (self.engine, self.chassis, self.reliability)))
        require(len(self.members) == len(self.contract) == 2 and all(1 <= n <= 3 for n in self.contract))

    def response(self, opponent):
        """An engineer first tackles the largest technical deficit to the benchmark car."""
        craft = Random(f"Speciality {self.engineer}")
        gaps = [getattr(opponent, key)-getattr(self, key) for key in WORKSHOP]
        return max(range(3), key=lambda k: gaps[k] + craft.random())


@dataclass(frozen=True)
class Rivalry:
    years: int
    close: int
    ahead: int
    behind: int

    @property
    def score(self):
        return f"{self.ahead}–{self.behind} in {self.years} seasons"


@dataclass(frozen=True)
class Meeting:
    year: int
    track: str
    names: list[str]
    teams: list[str]
    order: list[int]
    times: list[float | None]
    scores: list[int]
    laps: list[int]
    clocks: int
    seed: int
    contacts: int
    titles: list[str] = field(default_factory=list)

    def validate(self):
        require(len(self.teams) == 3 and len(set(self.names)) == len(self.names) == 6)
        require(sorted(self.order) == list(range(6)) and self.clocks > 0)
        require(len(self.times) == len(self.scores) == len(self.laps) == 6)
        require(all(v is None or v > 0 for v in self.times) and all(n >= 0 for n in self.scores))

    @property
    def winner(self):
        i = self.order[0]
        return self.names[i] if self.times[i] is not None else "No finisher"


@dataclass
class Cup:
    seed: int
    junior: bool
    people: list[Record] = field(default_factory=list)
    clubs: list[Club] = field(default_factory=list)
    races: list[Meeting] = field(default_factory=list)
    news: list[str] = field(default_factory=list)
    patron: int = -1
    proteges: list[str] = field(default_factory=list)
    grids: list[list[Club]] = field(default_factory=list)

    @property
    def opening(self):
        return 1967 if self.junior else OPENING

    @property
    def rounds(self):
        return len(JUNIOR_ROUNDS) if self.junior else 2

    @property
    def year(self):
        return self.opening + len(self.races) // self.rounds

    @property
    def slot(self):
        return len(self.races) % self.rounds

    @property
    def active(self):
        return [self.people[i] for club in self.clubs for i in club.members]

    @property
    def done(self):
        return not self.junior and self.year >= 1967

    def validate(self):
        require(0 <= self.seed < 2**32 and (self.junior or len(self.races) <= 40))
        require(len(self.clubs) == 3 and self.patron in range(-1, 3))
        require(len({p.name for p in self.people}) == len(self.people))
        require(all(0 <= uid < len(self.people) for club in self.clubs for uid in club.members))
        require(len({d.name for d in self.active}) == 6)
        require(len(self.grids) == (len(self.races) + self.rounds - 1) // self.rounds)
        require(len({club.name for club in self.clubs}) == 3)
        require(set(self.proteges) <= {p.name for p in self.people} and len(set(self.proteges)) == len(self.proteges))
        if self.junior:
            require(not any(d.market_id >= 0 for d in self.active))
        for i, race in enumerate(self.races):
            grid = self.grids[i // self.rounds]
            require(len(grid) == len({t.name for t in grid}) == 3)
            require(all(0 <= j < len(self.people) for t in grid for j in t.members))
            require([self.people[j].name for t in grid for j in t.members] == race.names)
            require([t.name for t in grid] == race.teams)
            require(race.year == self.opening + i // self.rounds and race.seed == (self.seed + i*7103) % 2**32)
            if (i+1) % self.rounds:
                require(not race.titles)
            else:
                require(len(race.titles) == 2 and race.titles[0] in race.names and race.titles[1] in race.teams)

    @classmethod
    def found(cls, career, config, junior=False, *, exclude=()):
        cup = cls(career.seed ^ (93281 if junior else 418383), junior)
        rng = Random(cup.seed)
        blocked = set(career.teams) | set(config.rivals)
        for _ in range(3):
            club = cup.make_club(rng, config, blocked)
            cup.clubs.append(club)
            blocked.add(club.name)
        if not junior:
            for d in career.market.drivers[2:]:
                cup.people.append(Record(d.name, config.nation(career.seed, d.id), 1967 - d.age,
                                         d._pace, d._scatter, d._attack, d.id))
        for i in range(6):
            club = cup.clubs[i // 2]
            uid = cup.recruit(rng, config, career, veteran=not junior, exclude=exclude)
            club.members.append(uid)
            club.contract.append(rng.randint(1, 3))
        return cup

    def make_club(self, rng, cfg, blocked):
        country = rng.randrange(len(cfg.countries))
        nation = cfg.countries[country]
        group = ("Academy", "Club", "Junior") if self.junior else ("GP", "Motors", "Auto")
        choices = [f"{brand} {suffix}" for brand in WORKS for suffix in group
                   if len(f"{brand} {suffix}") <= 14 and f"{brand} {suffix}" not in blocked]
        name = rng.choice(choices) if choices else next(
            f"Works {self.year} {i}" for i in range(1, 10) if f"Works {self.year} {i}" not in blocked
        )
        manager, engineer = rng.sample(CREWS, 2)
        staff = Random(f"Workshop {self.seed}/{name}/{self.year}")
        manager = f"{staff.choice(FIRST)} {manager}"
        engineer = f"{staff.choice(FIRST)} {engineer}"
        return Club(name, country, manager, engineer, rng.randint(10, 30), nation.industry // 2,
                    rng.randint(0, 2), rng.randint(0, 2), partner=rng.choice(WORKS))

    def recruit(self, rng, cfg, career, veteran=False, *, exclude=()):
        taken = {d.name for d in self.people} | {d.name for d in career.market.drivers} | set(exclude)
        if career.world:
            other = career.world.past if self.junior else career.world.academy
            taken.update(d.name for d in other.people)
        # Never collide on a timing tower with current GP1 or fellow cup entrants.
        racing = {d.entry.short for d in career.market.active}
        racing.update(d.name.split()[-1].upper() for d in self.active)
        country = rng.choices(range(len(cfg.countries)), weights=[n.tradition for n in cfg.countries])[0]
        age = rng.randint(22, 35) if veteran else rng.randint(17, 20) if self.junior else rng.randint(21, 27)
        self.people.append(Record(
            newcomer(rng, taken, racing), country, self.year - age,
            rng.uniform(.937, .97) + cfg.countries[country].tradition * .002,
            rng.uniform(.010, .023), rng.uniform(.37, .83),
        ))
        return len(self.people) - 1

    def venue(self, calendar):
        if self.junior:
            return calendar[JUNIOR_ROUNDS[self.slot] - 1]
        # Two short championship heats each year. Reverse venue priority after winter.
        return ("Goldstone", "Clementine", "Villa", "Mozarelli")[(self.year + self.slot * 2) % 4]

    def standings(self, year):
        scores = {}
        for race in self.races:
            if race.year != year:
                continue
            for i, name in enumerate(race.names):
                scores[name] = scores.get(name, 0) + race.scores[i]
        return sorted(scores.items(), key=lambda item: -item[1])

    def rivalry(self, first, second):
        """Compare annual two-car scores only in years contested by both workshops."""
        margins = {}
        for event in self.races:
            if first not in event.teams or second not in event.teams:
                continue
            a, b = 2*event.teams.index(first), 2*event.teams.index(second)
            margin = sum(event.scores[a:a+2])-sum(event.scores[b:b+2])
            margins[event.year] = margins.get(event.year, 0) + margin
        return Rivalry(len(margins), sum(abs(x) <= 5 for x in margins.values()),
                       sum(x > 0 for x in margins.values()), sum(x < 0 for x in margins.values()))

    def bank(self, event, career, config):
        """Keep the order supplied by the chequered flag, including retirements."""
        require(not self.done and event.year == self.year)
        require([d.name for d in self.active] == event.names)
        require([c.name for c in self.clubs] == event.teams)
        require(event.seed == self.race_seed)
        event.validate()
        if not self.slot:
            # Freeze the opening books, including staff of clubs later wound up.
            self.grids.append([replace(t, members=t.members.copy(), contract=t.contract.copy()) for t in self.clubs])
        self.races.append(event)
        for i, d in enumerate(self.active):
            d.starts += 1
            d.last_team = self.clubs[i // 2].name
            d.accidents += int(event.times[i] is None)
            d.wins += int(d.name == event.winner)
            d.points += event.scores[i]
            d.podiums += int(event.order.index(i) < 3 and event.times[i] is not None)
            if self.junior:
                if self.patron == i // 2 and d.name not in self.proteges:
                    self.proteges.append(d.name)
                d.skill = min(.988, d.skill + (.003 if event.times[i] else .0005) + .001 * (i // 2 == self.patron))
        for i, club in enumerate(self.clubs):
            earnings = sum(event.scores[2*i:2*i+2])
            club.cash += earnings + (3 if self.patron == i else 0) - 9
        if self.slot:
            return
        year = event.year
        scores = dict(self.standings(year))
        champ = next(iter(scores))
        next(p for p in self.active if p.name == champ).titles += 1
        ranks = sorted(self.clubs, key=lambda c: -sum(scores[self.people[i].name] for i in c.members))
        ranks[0].titles += 1
        ranks[0].cash += 5
        event.titles.extend([champ, ranks[0].name])
        self.news.append(f"{year}   {champ} wins the title. {ranks[0].name} takes the team prize.")
        if not self.done:
            self.winter(career, config, year, ranks)

    def winter(self, career, config, year, ranks):
        rng = Random(self.seed + year * 883)
        occupied = {i for c in self.clubs for i in c.members}
        for club in ranks:
            index = self.clubs.index(club)
            if club.cash < 0:
                if self.junior and self.patron == index:
                    club.cash += 12
                if club.cash < 0:
                    blocked = ({name for r in self.races for name in r.teams} | set(career.teams)
                               | set(config.rivals) | {c.name for c in self.clubs})
                    club2 = self.make_club(rng, config, blocked)
                    club2.members, club2.contract = club.members, [1, 1]
                    self.news.append(f"{year}   {club.name} folds. {club2.name} buys the workshop.")
                    if self.patron == index:
                        self.patron = -1
                    self.clubs[index] = club = club2
            if club.cash >= 16:
                part = rng.choice(WORKSHOP)
                # Try to catch the winner. Leaders invest in the engineer's own
                # speciality. The season file records the actual car they faced.
                target = next(t for t in self.grids[-1] if t.name == ranks[0].name)
                if club.name != target.name or getattr(club, part) == 8:
                    part = WORKSHOP[club.response(target)]
                if getattr(club, part) < 8:
                    setattr(club, part, getattr(club, part) + 1)
                    club.cash -= 6
            for k, uid in enumerate(club.members):
                d = self.people[uid]
                club.contract[k] -= 1
                if (club.contract[k] and self.year - d.born <= (22 if self.junior else 40)
                        and not (self.junior and d.titles)):
                    continue
                occupied.remove(uid)
                if self.junior:
                    if self.year - d.born > 21 or d.titles:
                        uid = self.recruit(rng, config, career)
                else:
                    pool = [j for j, p in enumerate(self.people)
                            if j not in occupied and 19 <= self.year - p.born <= 39]
                    if len(pool) < 3:
                        pool.append(self.recruit(rng, config, career))
                    def bid(j, club=club):
                        p = self.people[j]
                        loyalty = .01 if p.last_team == club.name else 0
                        form = p.points / max(p.starts, 1) * .002
                        youth = .05 if not p.starts and p.market_id >= 0 else 0
                        return p.skill + loyalty + form + youth + rng.uniform(-.015, .015)
                    uid = max(pool, key=bid)
                club.members[k] = uid
                club.contract[k] = rng.choice((1, 1, 2, 3))
                occupied.add(uid)
                if self.people[uid] is not d:
                    self.news.append(f"{self.year}   {self.people[uid].name} replaces {d.name} at {club.name}.")

    @property
    def race_seed(self):
        return (self.seed + len(self.races) * 7103) % 2**32

    def survivors(self):
        latest = dict(self.standings(1966))
        return sorted(self.clubs, key=lambda club: (
            -sum(latest[self.people[i].name] for i in club.members), -club.cash))

    def legacy(self, career, cfg):
        """Transfer the surviving teams and their actual drivers to the 1967 entry."""
        require(self.done)
        best = self.survivors()
        latest = dict(self.standings(1966))
        rivals = cfg.rivals or [c.name for c in best[:2]]
        require(career.teams[0] not in rivals, "The constructor name is already registered.")
        career.teams = (career.teams[0], *rivals)
        market = career.market
        for driver in self.people:
            if driver.market_id < 0:
                continue
            person = market.drivers[driver.market_id]
            for key in ("starts", "wins", "podiums", "points", "titles"):
                setattr(person, key, getattr(driver, key))
            person.retirements = driver.accidents
            person.ask = person.record_ask()
        taken = set()
        for i, club in enumerate(best[:2]):
            career.designs[i + 1] = Design(club.engine // 2, club.chassis // 2, club.reliability // 2)
            for k, uid in enumerate(club.members):
                d = self.people[uid]
                if d.market_id >= 0:
                    who = d.market_id
                else:
                    continue
                taken.add(who)
                person = market.drivers[who]
                market.seats[2 + i * 2 + k] = Deal(who, person.ask, 1, club.contract[k])
        for i, club in enumerate(best[:2]):
            for k, uid in enumerate(club.members):
                if self.people[uid].market_id >= 0:
                    continue
                # Unlicensed veterans retire. Teams sign the best available recent prospect.
                member = max((p for p in market.active[2:] if p.id not in taken),
                             key=lambda d: (latest.get(d.name, 0), d.starts, d._pace))
                taken.add(member.id)
                market.seats[2 + 2*i + k] = Deal(member.id, member.ask, 0, 1)
                self.news.append(f"1967   {member.name} succeeds {self.people[uid].name} at {rivals[i]}.")
        self.news.append(f"1967   {best[2].name} releases its entry. {career.teams[0]} joins GP1.")

    def promote(self, career):
        """Offer the previous season's junior champion a real slot on the open market."""
        if not self.junior or not self.races or self.races[-1].year != career.year - 1:
            return None
        champion = self.races[-1].titles[0]
        prospect = next(d for d in self.people if d.name == champion)
        m = career.market
        if prospect.market_id >= 0:
            return None
        d = Driver(len(m.drivers), prospect.name, max(18, career.year - prospect.born), 20,
                   prospect.skill, prospect.scatter, prospect.attack)
        require(d.name not in {p.name for p in m.drivers} and d.entry.short not in {p.entry.short for p in m.active})
        m.drivers.append(d)
        prospect.market_id = d.id
        self.news.append(f"{career.year}   {d.name} graduates to GP1. Available in the driver market.")
        return d


class SupportRace:
    """An isolated classification. The UI thread alone can bank its result."""

    def __init__(self, cup, assets, calendar, memories, home=None, *, layouts=None, saved=None):
        require(not cup.done)
        self.year = cup.year
        self.track = cup.venue(calendar)
        self.path = circuit_path(assets, self.track, home)
        self.layout = (layouts or {}).get(self.track, 0)
        self.seed = cup.race_seed
        self.teams = [team.name for team in cup.clubs]
        self.designs = [Design(c.engine, c.chassis, c.reliability) for c in cup.clubs]
        self.field = [Entry(d.name, d.skill, d.scatter, d.attack) for d in cup.active]
        self.training = [memories.get(d.name) for d in cup.active]
        self.scores = [9, 6, 4, 3, 2, 1]
        self.junior = cup.junior
        self.cancel = Event()
        self.done = Event()
        self.error = ""
        self.entry = None
        self.progress = 0
        self.updates = {}
        self.saved = saved
        self.marker = None
        self._grid = None
        self._guard = Lock()
        self._free = Event()
        self._free.set()

    def checkpoint(self):
        """Let the current batch finish. Never read a partly updated car."""
        self._free.clear()
        try:
            with self._guard:
                gp = self._grid
                if gp is None:
                    return self.saved
                if not gp.race.done:
                    return {"kind": "heat", "seed": gp.seed, "circuit": circuit_key(gp.track),
                            "race": race_save.snapshot(gp)}
            # Classification is pending on the main thread. It supersedes
            # any earlier snapshot, even when Save coincides with the flag.
            self.done.wait()
            return None
        finally:
            self._free.set()

    def start(self):
        Thread(target=self.run, daemon=True, name=f"GP1 {self.year} at {self.track}").start()

    def run(self, prepared=None):
        try:
            if prepared is None:
                from .venues import prepare

                track = Track(self.path)
                prepare(track, self.layout)
                prepared = Practice(track)
                prepared.cancel = self.cancel
                prepared.run()
            if self.cancel.is_set():
                return
            if prepared.error:
                raise ValueError(prepared.error)
            require(prepared.road.track.path.stem == self.track)
            race = GrandPrix(
                prepared, 1, self.seed, field=self.field, teams=self.teams, designs=self.designs,
                weather="random", training=self.training, support=True, delegate=True,
            )
            # The junior formula limits power. Earlier machinery gains horsepower
            # over two decades. Every car still earns every gate on its own tyres.
            for car in race.cars:
                car.rated_power *= .76 if self.junior else .72 + .014 * (self.year - OPENING)
            if self.saved:
                handover.resume(race, self.saved)
            with self._guard:
                self._grid = race
            while not race.race.done:
                self._free.wait()
                with self._guard:
                    if self.cancel.is_set():
                        return
                    for _ in range(48):
                        race.step()
                        if race.race.done:
                            break
                    self.marker = self.seed, race.steps // 3600
                    self.progress = max(0, min(99, int(100 * max(race.race.distance) / race.track.length)))
            r = race.race
            names = [d.name for d in self.field]
            self.entry = Meeting(
                self.year, self.track, names, self.teams, list(r.order), list(r.finish),
                [self.scores[r.order.index(i)] if t is not None else 0 for i, t in enumerate(r.finish)],
                [t.laps for t in r.timers], race.steps, self.seed, race.contacts,
            )
            self.updates = {n: p.to_dict() for n, p in zip(names, race.training, strict=True)}
            self.progress = 100
        except (OSError, ValueError, ArithmeticError, RuntimeError, TypeError, IndexError, KeyError) as exc:
            self.error = f"{self.track}   {type(exc).__name__}   {exc}"
        finally:
            self.done.set()
