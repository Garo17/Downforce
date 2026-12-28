"""Race engineers, pairing history and annual terms. Money is in thousands of pounds."""
from dataclasses import asdict, dataclass, field
from random import Random

NAMES = (
    "Nora Vale", "Theo Lane", "Elio Rota", "Franz Keller", "Celeste Vidal", "Tom Price",
    "Martin Wirth", "Lou Morel", "Ren Ito", "Mick Cole", "Ruth Pearce", "Oscar Reyes",
    "Anna Weiss", "Leo Galli", "Jean Clerc", "Simon Holt", "Ken Tanaka", "Roy Clarke",
    "Isla Webb", "Remy Blin", "Vic Sutton", "Paul Beard", "Marco Poli", "Noel Reed",
    "Sam Mercer", "Clara Haas", "Evan Hughes", "Arne Vogel", "Andre Serra", "Luc Meier",
    "Frank Wells", "Robin Stone",
)
SKILLS = ("technical", "communication", "strategy", "composure", "understanding", "experience")
HOUSE = (0, 1)


def _check(ok):
    if not ok:
        raise ValueError("Invalid race engineer record.")


def _integer(x, lo=0, hi=100):
    return type(x) is int and lo <= x <= hi


def _limit(x):
    return min(100, max(0, x))


@dataclass
class Engineer:
    uid: int
    technical: int
    communication: int
    strategy: int
    composure: int
    understanding: int
    experience: int
    morale: int = 68
    loyalty: int = 56
    salary: int = 0
    years: int = 1
    # One record per driver, not per car number. Survives a change of seats.
    bonds: dict = field(default_factory=dict)

    @property
    def name(self):
        return NAMES[self.uid]

    def chemistry(self, driver):
        if driver is None:
            return 0.5
        # A good listener gets up to speed sooner with a new driver.
        initial = 23 + self.understanding // 3 + (self.uid * 7 + driver * 11) % 13
        return self.bonds.get(driver, initial) / 100

    def record(self):
        data = asdict(self)
        data["bonds"] = [[i, score] for i, score in sorted(self.bonds.items())]
        return data

    @classmethod
    def read(cls, raw):
        _check(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        e = cls(**raw)
        _check(_integer(e.uid, 0, len(NAMES) - 1))
        _check(all(_integer(getattr(e, k)) for k in (*SKILLS, "morale", "loyalty")))
        _check(_integer(e.salary, 0, 40) and _integer(e.years, 0, 3))
        _check(type(e.bonds) is list and len(e.bonds) <= 128)
        pairs = {}
        for pair in e.bonds:
            _check(type(pair) is list and len(pair) == 2)
            i, score = pair
            _check(_integer(i, 0, 999) and i not in pairs and _integer(score))
            pairs[i] = score
        e.bonds = pairs
        return e


def _new(seed, uid, house=False):
    rng = Random(seed ^ (20317 * (uid + 1)))
    ratings = [rng.randint(44, 83) for _ in SKILLS]
    ratings[uid % 5] = rng.randint(86, 96)
    if house:
        ratings = [rng.randint(43, 67) for _ in SKILLS]
        ratings[uid % 5] = 75
        ratings[5] = 26
    e = Engineer(uid, *ratings)
    if not house:
        e.years = 0
        e.salary = 9 + (sum(ratings) - 310) // 13
    return e


@dataclass(frozen=True)
class Offer:
    salary: int = 0
    cost: int = 0
    issue: str = ""


@dataclass
class Crew:
    """Independent session snapshot. Never mutate the factory ledger on a restart."""
    engineers: list
    chemistry: list

    def record(self):
        return {"engineers": [e.record() for e in self.engineers], "chemistry": self.chemistry.copy()}

    @classmethod
    def read(cls, data):
        _check(type(data) is dict and data.keys() == {"engineers", "chemistry"})
        people, pairs = data["engineers"], data["chemistry"]
        _check(type(people) is list and type(pairs) is list and len(people) == len(pairs) == 2)
        _check(all(type(x) in (int, float) and 0 <= x <= 1 for x in pairs))
        active = [Engineer.read(row) for row in people]
        _check(active[0].uid != active[1].uid and all(e.years for e in active))
        return cls(active, pairs.copy())

    def support(self, i):
        """Signed influence on confidence and reluctant orders, capped near a tenth."""
        e = self.engineers[i]
        return (self.chemistry[i] - 0.5) * 0.16 + (e.communication + e.understanding + e.morale - 180) * 0.00045

    def relief(self, i):
        e = self.engineers[i]
        return (e.composure + e.experience - 110) * 0.0007 + self.support(i) * 0.45

    def precision(self, i, skill):
        e = self.engineers[i]
        return (getattr(e, skill) * 0.56 + e.experience * 0.14 + e.communication * 0.1
                + self.chemistry[i] * 20) / 100


def demonstration():
    return Crew([Engineer(0, 94, 89, 81, 93, 85, 92, 82, 78, 21, 2),
                 Engineer(1, 46, 54, 61, 40, 47, 24, 52, 58, 9, 1)], [0.91, 0.32])


class Staff:
    """Two race assignments, four available recruits and returning specialists."""

    def __init__(self, seed):
        self.people = [_new(seed, i, i in HOUSE) for i in range(len(NAMES))]
        self.seats = list(HOUSE)
        self.drivers = [0, 1]
        self.away = {}
        self.refresh(seed)

    @property
    def engineers(self):
        return [self.people[i] for i in self.seats]

    @property
    def candidates(self):
        return [self.people[i] for i in self.shortlist]

    @property
    def chemistry(self):
        return [e.chemistry(self.drivers[i]) for i, e in enumerate(self.engineers)]

    def crew(self):
        return Crew.read(Crew(self.engineers, self.chemistry).record())

    def refresh(self, seed):
        free = [e.uid for e in self.people if e.uid not in self.seats and e.uid not in self.away]
        self.shortlist = Random(seed ^ 104729).sample(free, 4)

    def bind(self, market):
        self.drivers = [d.driver if d else None for d in market.seats[:2]]

    def quote(self, c, i, uid, years):
        if not c.winter:
            return Offer(issue="Recruitment reopens in winter.")
        if not _integer(i, 0, 1) or not _integer(uid, 0, len(NAMES) - 1) or not _integer(years, 1, 3):
            return Offer(issue="Choose an engineer and a one to three year term.")
        old, e = self.engineers[i], self.people[uid]
        if uid != old.uid and uid not in self.shortlist:
            return Offer(issue="Choose an available engineer.")
        if c.year + years > 2000 and not getattr(c, 'world', None):
            return Offer(issue="Contracts must end by 1999.")
        if uid == old.uid:
            if years <= old.years:
                return Offer(issue="Choose a longer term to extend this deal.")
            salary = max(old.salary, 9 + sum(getattr(e, k) for k in SKILLS) // 52)
            salary = min(40, salary + (e.loyalty < 35) * 3)
            cost = salary - (old.salary if old.years else 0)
        else:
            salary = e.salary
            cost = salary + max(0, old.years - 1) * old.salary
        return Offer(salary, cost, "Insufficient funds after driver reserves." if cost > c.available else "")

    def engage(self, c, i, uid, years):
        offer = self.quote(c, i, uid, years)
        if offer.issue:
            raise ValueError(offer.issue)
        old, e = self.engineers[i], self.people[uid]
        if old is not e:
            self.release(old, 1)
            self.seats[i] = uid
            self.shortlist.remove(uid)
            free = [x.uid for x in self.people if x.uid not in self.shortlist + self.seats and x.uid not in self.away]
            self.shortlist.append(Random(c.seed + c.year + uid).choice(free))
        e.years, e.salary = years, offer.salary
        e.loyalty = _limit(e.loyalty + 6)
        c.funds -= offer.cost
        c.journal.append(f"{e.name}   0{7+i}   £{e.salary}k / yr   {years} yr   Paid £{offer.cost}k")
        c._bind()

    def release(self, e, seasons):
        self.away[e.uid] = seasons
        e.years = 0
        e.salary = max(10, e.salary)
        e.loyalty = 48
        if len(self.away) > len(NAMES) - 9:
            self.away.pop(next(iter(self.away)))

    def replace(self, i):
        free = next(e.uid for e in self.people
                    if e.uid not in self.seats and e.uid not in self.shortlist and e.uid not in self.away)
        self.seats[i] = free
        e = self.people[free]
        e.years, e.salary = 1, 0
        e.morale, e.loyalty = 65, 55

    def register(self, c):
        for i, e in enumerate(self.engineers):
            if not e.years:
                self.release(e, 1)
                self.replace(i)
                c.journal.append(f"{e.name} released. {self.engineers[i].name} promoted to car 0{7+i}.")

    def winter(self, c, former):
        """Review approaches after the driver market has placed rival signings."""
        self.away = {k: n - 1 for k, n in self.away.items() if n > 1}
        for i, e in enumerate(self.engineers):
            driver = former.contracts[i]["driver"]
            rival = c.market.seat(driver)
            if e.salary:
                e.years -= 1
                if e.years:
                    c.funds -= e.salary
                    c.journal.append(f"{e.name}   Annual salary   -£{e.salary}k")
                    continue
            follows = rival is not None and rival >= 2 and e.chemistry(driver) >= 0.72
            approached = e.loyalty < 35 or (e.morale < 42 and e.experience >= 50)
            if follows or approached:
                if follows:
                    team = c.teams[rival // 2]
                    c.journal.append(f"{e.name} followed {former.names[i]} to {team}.")
                else:
                    c.journal.append(f"{e.name} left the garage for a rival offer.")
                self.release(e, 2)
                self.replace(i)
                c.journal.append(f"{self.engineers[i].name} promoted to car 0{7+i}.")
            elif not e.years:
                c.journal.append(f"{e.name} out of contract. Renew before registration to retain.")
        self.bind(c.market)
        self.refresh(c.seed + c.year)

    def finish(self, gp, result):
        for i, e in enumerate(self.engineers):
            driver = self.drivers[i]
            p = gp.politics
            bad = p.verdict[i] == "broken" or p.reply[i] in ("late", "abandoned")
            backed = p.verdict[i] == "kept" or p.reply[i] in ("kept", "delivered", "loan")
            neglected = p.queued[i] or p.reply[i] in ("demoted", "spec", "challenger", "passed")
            rank = result.order.index(i)
            outcome = -3 if result.finish[i] is None else 3 if rank < 2 else 1
            e.bonds[driver] = _limit(round(100 * e.chemistry(driver)) + 2 + (outcome > 1)
                                      + 2 * backed - 4 * bad - 2 * neglected)
            e.morale = _limit(e.morale + outcome + 4 * backed - 14 * bad - 5 * neglected)
            e.loyalty = _limit(e.loyalty + 1 + 3 * backed - 11 * bad - 4 * neglected)
            e.experience = _limit(e.experience + 1)
            skill = SKILLS[(e.experience + e.uid) % 5]
            if e.experience < 100:
                setattr(e, skill, _limit(getattr(e, skill) + 1))

    def record(self):
        return {"people": [e.record() for e in self.people], "seats": self.seats.copy(),
                "shortlist": self.shortlist.copy(), "away": [list(x) for x in self.away.items()]}

    @classmethod
    def read(cls, raw):
        _check(type(raw) is dict and raw.keys() == {"people", "seats", "shortlist", "away"})
        _check(all(type(v) is list for v in raw.values()))
        obj = cls.__new__(cls)
        obj.drivers = [0, 1]
        obj.people = [Engineer.read(e) for e in raw["people"]]
        _check([e.uid for e in obj.people] == list(range(len(NAMES))))
        obj.seats, obj.shortlist = raw["seats"].copy(), raw["shortlist"].copy()
        _check(len(obj.seats) == 2 and len(obj.shortlist) == 4)
        obj.away = {}
        for row in raw["away"]:
            _check(type(row) is list and len(row) == 2 and _integer(row[1], 1, 2))
            _check(_integer(row[0], 0, len(NAMES) - 1) and row[0] not in obj.away)
            obj.away[row[0]] = row[1]
        ids = obj.seats + obj.shortlist + list(obj.away)
        _check(all(_integer(i, 0, len(NAMES) - 1) for i in ids))
        _check(len(ids) == len(set(ids)) <= len(NAMES) - 3)
        for e in obj.people:
            if e.uid not in obj.seats:
                _check(e.years == 0 and e.salary > 0)
            elif not e.salary:
                _check(e.years == 1)
        return obj
