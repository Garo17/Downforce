"""The winter driver market. Money is in thousands of pounds.

Seat numbers identify cars for one season. Driver IDs stay with people across
transfers, gaps in employment and retirement. Only signed deals are binding.
"""

import random
from dataclasses import asdict, dataclass, replace

from .championship import CALENDAR
from .grand_prix import Entry

FIRST = """
Aldo Arno Axel Basil Bruno Carlo Dale Denis Dino Edgar Eli Emil Erik Evan Felix Finn
Franz Gene Gino Grant Gus Henri Hugo Ian Ivo Jack Jan Jules Kai Kurt Lars Leo Leon
Louis Luc Marco Mario Nico Oscar Paul Peter Piet Raul Remy Rex Rolf Roy Sam Theo Tom
Tony Ugo Vic Walt Will Yves Zeno Alba Ana Bea Cleo Eva Jo June Lina Mara Nell Rosa
""".split()  # noqa: SIM905
LAST = """
Aalto Abbot Adler Ames Anders Arlen Aubert Bain Ballard Bauer Beck Bevan Blake Boon
Bowen Brand Braun Brook Calder Campos Carey Carr Casal Chan Cole Costa Crane Cross
Dane Dante Darby Dean Dell Derby Diaz Drake Dubois Ebert Emery Evans Fabre Faria
Ferro Finch Fleming Ford Fox Frost Gallo Garcia Garnier Girard Goto Grant Gray Hardy
Hart Hayes Hill Holm Honda Hurst Ito Kane Keller Kent Klein Laird Lane Laurent Lahti
Leone Lind Lloyd Long Lopez Lowe Mann March Marin Mason Meyer Miles Moore Mori Muir
Navarro Nilsson Nori Novak Oakes Olsen Otto Owen Page Park Piper Price Quinn Reed
Reese Reyes Ritter Roche Rossi Roy Russo Sand Serra Shaw Silva Sloan Soto Stahl
Stein Strand Swift Tani Torres Trent Turner Vale Varga Vogel West Wilde Wood Zeller
""".split()  # noqa: SIM905


def _require(condition):
    if not condition:
        raise ValueError("Invalid driver market data.")


def _integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


@dataclass
class Driver:
    id: int
    name: str
    age: int
    ask: int
    _pace: float
    _scatter: float
    _attack: float
    last_seat: int | None = None
    starts: int = 0
    wins: int = 0
    podiums: int = 0
    poles: int = 0
    fastest: int = 0
    retirements: int = 0
    points: int = 0
    titles: int = 0
    retired: bool = False

    @property
    def entry(self):
        return Entry(self.name, self._pace, self._scatter, self._attack)

    @property
    def report(self):
        if self._pace >= 0.981:
            pace = "Quick on fresh tyres."
        elif self._scatter <= 0.014:
            pace = "Consistent on a run."
        elif self._pace < 0.952:
            pace = "Needs more seat time." if self.age < 26 else "Loses time on entry."
        else:
            pace = "Lap times vary." if self._scatter > 0.020 else "Sound race pace."
        style = (
            "Brakes late."
            if self._attack > 0.68
            else "Waits for a gap."
            if self._attack < 0.5
            else "Picks clean lines."
        )
        return f"{pace} {style}"

    def record_ask(self):
        """GP1 agents price experience and results, independently of latent ability."""
        if not self.starts:
            return 20
        experience = min(10, self.starts // 2)
        honours = min(10, 4 * self.titles + self.wins // 2)
        # A single one-off podium carries less weight than a season of them.
        form = round((18 * self.wins + 16 * self.podiums + 5 * self.poles) / max(6, self.starts))
        return min(70, 25 + experience + honours + form)

    def review(self, rng, *, campaign=False):
        self.age += 1
        # Seat time matters most to young drivers. Veterans trade pace for consistency.
        gain = (0.005 if self.last_seat is not None else 0.002) if self.age <= 27 else 0
        decline = max(0, self.age - 33) * 0.0015
        self._pace = min(0.991, max(0.927, self._pace + gain - decline + rng.uniform(-0.002, 0.002)))
        if self.last_seat is not None:
            self._scatter = max(0.008, self._scatter * 0.96)
        if campaign:
            self.ask = self.record_ask()
        else:
            premium = min(10, 4 * self.titles + self.wins // 2)
            self.ask = min(70, max(20, round(22 + (self._pace - 0.93) * 680) + premium))


@dataclass(frozen=True)
class Deal:
    driver: int
    salary: int
    bonus: int
    years: int

    @property
    def reserve(self):
        return self.salary + len(CALENDAR) * self.bonus


@dataclass(frozen=True)
class Quote:
    accepted: bool
    counter: int
    buyout: int
    severance: int
    reserve: int
    message: str

    @property
    def fee(self):
        return self.buyout + self.severance


class Market:
    def __init__(self, seed):
        _require(_integer(seed, 0, 2**32 - 1))
        self.seed = seed
        self.year = 1967
        self.locked = self.finished = False
        self._leader = -1
        self.drivers: list[Driver] = []
        self.seats: list[Deal | None] = [None] * 6
        self.news: list[str] = []
        rng = random.Random(seed)
        for i in range(12):
            self._recruit(rng, trainee=i < 2, contender=i in (2, 5, 8, 10))
        for i in range(2, 6):
            driver = self.drivers[i + 6]
            self.seats[i] = Deal(driver.id, driver.ask, rng.randrange(2), (2, 1, 3, 1)[i - 2])

    def _recruit(self, rng, trainee=False, contender=False, *, world=None):
        # Distinct surnames on the timing tower. Never reuse an archived full name.
        active = {d.entry.short for d in self.active}
        used = {d.name for d in self.drivers}
        if world:
            used.update(d.name for cup in (world.past, world.academy) for d in cup.people)
            active.update(d.name.split()[-1].upper() for d in world.academy.active)
            if world.academy.races and world.academy.races[-1].titles:
                active.add(world.academy.races[-1].titles[0].split()[-1].upper())
        surname = rng.choice([s for s in LAST if s.upper() not in active])
        name = rng.choice([f"{f} {surname}" for f in FIRST if f"{f} {surname}" not in used])
        age = rng.randint(18, 22) if trainee else rng.randint(23, 36)
        if trainee:
            pace, ask = rng.uniform(0.934, 0.956), 20
        else:
            pace = rng.uniform(0.973, 0.987) if contender else rng.uniform(0.946, 0.971)
            ask = round(22 + (pace - 0.93) * 680) + rng.randint(-3, 5)
        self.drivers.append(
            Driver(
                len(self.drivers),
                name,
                age,
                ask,
                pace,
                rng.uniform(0.009, 0.024),
                rng.uniform(0.33, 0.89),
            )
        )

    @property
    def active(self):
        return [d for d in self.drivers if not d.retired]

    @property
    def entries(self):
        if None in self.seats:
            raise ValueError("The grid still has vacant seats.")
        return tuple(self.drivers[deal.driver].entry for deal in self.seats)

    @property
    def reserve(self):
        return sum(d.reserve for d in self.seats[:2] if d)

    @property
    def leader(self):
        """The contracted number one seat, or -1 for equal status."""
        return self._leader

    @leader.setter
    def leader(self, seat):
        if self.locked:
            raise ValueError("Team status is fixed for the season.")
        _require(_integer(seat, -1, 1))
        self._leader = seat

    def seat(self, driver_id):
        return next((i for i, d in enumerate(self.seats) if d and d.driver == driver_id), None)

    def quote(self, seat, driver_id, salary, bonus, years):
        """Evaluate without committing. An agent values bonuses by career win rate."""
        if self.locked:
            raise ValueError("Contracts are fixed for the season.")
        _require(_integer(seat, 0, 1) and _integer(driver_id, 0, len(self.drivers) - 1))
        _require(_integer(salary, 0, 84) and _integer(bonus, 0, 3) and _integer(years, 1, 3))
        driver = self.drivers[driver_id]
        source = self.seat(driver_id)
        if driver.retired:
            raise ValueError("That driver has retired.")
        if source == 1 - seat:
            return Quote(False, driver.ask, 0, 0, self.reserve, "Already signed for your other car.")
        old = self.seats[seat]
        incoming = self.seats[source] if source is not None else None
        offered = Deal(driver_id, salary, bonus, years)
        reserve = self.reserve + offered.reserve - (old.reserve if old else 0)
        credit = max(1, min(4, round(len(CALENDAR) * driver.wins / max(driver.starts, 1))))
        # A long contract buys security for a veteran but limits a prospect's future earnings.
        target = driver.ask + (years - 1) * (2 if driver.age <= 25 else -2)
        severance = buyout = 0
        if source == seat:
            if years < old.years:
                return Quote(False, old.salary, 0, 0, self.reserve, f"Keep at least {old.years} years.")
            guaranteed = old.salary + old.bonus * credit
            target = guaranteed if years == old.years else max(guaranteed, target)
        else:
            if incoming:
                buyout = (incoming.salary * incoming.years + 1) // 2
                target = max(target, incoming.salary + incoming.bonus * credit)
            if old:
                severance = (old.salary * old.years + 1) // 2
        counter = max(12, target - credit * bonus)
        if counter > 84:
            message = "Keep the existing win bonus."
        elif salary < counter:
            message = f"Agent wants £{counter}k per year."
        else:
            message = "Terms accepted."
        return Quote(salary >= counter, counter, buyout, severance, reserve, message)

    def sign(self, seat, driver_id, salary, bonus, years):
        quote = self.quote(seat, driver_id, salary, bonus, years)
        return self._accept(seat, driver_id, salary, bonus, years, quote)

    def _accept(self, seat, driver_id, salary, bonus, years, quote):
        """Commit the exact validated offer, including a campaign agent's concessions."""
        if not quote.accepted:
            raise ValueError(quote.message)
        source = self.seat(driver_id)
        if source is not None and source != seat:
            self.seats[source] = None
        new = Deal(driver_id, salary, bonus, years)
        if self.seats[seat] != new:
            self._announce(seat, source, driver_id)
            self.seats[seat] = new
        return quote

    def _announce(self, seat, source, driver_id):
        name = self.drivers[driver_id].name
        if source == seat:
            line = f"{name} renews for #{7 + seat:02}."
        elif source is None:
            line = f"{name} signs for #{7 + seat:02}."
        else:
            line = f"{name} moves from #{7 + source:02} to #{7 + seat:02}."
        self.news.insert(0, line)
        del self.news[24:]

    def _fill_rivals(self, rng, priority=()):
        vacancies = [i for i in range(2, 6) if self.seats[i] is None]
        rng.shuffle(vacancies)
        for i in vacancies:
            # Rival principals compete for available talent only. The junior
            # seats remain available at £20k until the player has a full team.
            pool = [d for d in self.active if self.seat(d.id) is None]
            cheap = sorted(pool, key=lambda d: d.ask)[: self.seats[:2].count(None)]
            pool = [d for d in pool if d not in cheap]

            def interest(d):
                score = d._pace + min(d.wins, 5) * 0.002 - d._scatter + rng.uniform(-0.009, 0.009)
                return d.id in priority, score

            recruit = max(pool, key=interest)
            self.seats[i] = Deal(recruit.id, recruit.ask, rng.randrange(2), rng.randint(1, 3))
            if recruit.id in priority:
                self.news.append(f"Rivals approach {recruit.name} after a breakdown in team relations.")
            self._announce(i, recruit.last_seat, recruit.id)

    def lock(self):
        if self.locked:
            raise ValueError("The season has already started.")
        if None in self.seats[:2]:
            raise ValueError("Sign a driver for each car.")
        self._fill_rivals(random.Random((self.seed << 16) + self.year))
        self.locked = True

    def advance(self, season, *, continuation=False, world=None):
        """Bank this championship once, honour guarantees and open the next winter."""
        if (
            not self.locked
            or self.finished
            or not season.complete
            or getattr(season, "year", self.year) != self.year
        ):
            raise ValueError("Finish the current season before opening the market.")
        for d in self.active:
            d.last_seat = None
        for rank, row in enumerate(season.standings()):
            reg = getattr(season, "register", None)
            d = self.drivers[reg.drivers[row.index] if reg else self.seats[row.index].driver]
            d.last_seat = row.index if row.index < 6 else None
            d.starts += getattr(row, "starts", len(season.records))
            d.titles += rank == 0
            for key in ("wins", "podiums", "poles", "fastest", "retirements", "points"):
                setattr(d, key, getattr(d, key) + getattr(row, key))
        if self.year == 1999 and not continuation:
            self.finished = True
            return
        self.news = []
        self.year += 1
        self.locked = False
        self.leader = -1
        politics = getattr(season, "politics_setup", None)
        satisfaction = politics["satisfaction"] if politics else (1, 1)
        dissatisfied = {
            deal.driver: satisfaction[i]
            for i, deal in enumerate(self.seats[:2])
            if satisfaction[i] <= 0.35 and not self.drivers[deal.driver].retired
        }
        rng = random.Random((self.seed << 16) + self.year + 32768)
        for i, deal in enumerate(self.seats):
            if self.drivers[deal.driver].retired:
                self.seats[i] = None
                continue
            self.seats[i] = replace(deal, years=deal.years - 1) if deal.years > 1 else None
            if i < 2 and deal.years == 1:
                self.news.append(f"{self.drivers[deal.driver].name} is out of contract.")
        for d in self.active:
            d.review(rng, campaign=world is not None)
        priorities = set()
        for driver, value in dissatisfied.items():
            d = self.drivers[driver]
            severe = value <= 0.18
            premium = 10 if severe else 6
            d.ask += premium
            self.news.append(f"{d.name} wants £{premium}k more to renew after disputes over team orders.")
            if severe and self.seat(driver) is None:
                priorities.add(driver)
        # Older unsigned drivers retire. Each winter two junior drivers
        # enter the market, taking places otherwise held by inactive reserves.
        leaving = [d for d in self.active if d.age >= 40 and self.seat(d.id) is None]
        bench = [d for d in self.active if d.last_seat is None and d not in leaving and self.seat(d.id) is None]
        leaving.extend(sorted(bench, key=lambda d: -d.age)[: max(0, 2 - len(leaving))])
        for d in leaving:
            d.retired = True
            if d.starts:
                action = "retires" if d.age >= 40 else "leaves GP1"
                self.news.append(f"{d.name} {action} after {d.starts} starts.")
        # In GP1 the remaining place belongs to this year's junior champion.
        while len(self.active) < (11 if world else 12):
            self._recruit(rng, trainee=True, world=world)
        self._fill_rivals(rng, priorities)

    def to_dict(self):
        _require(_integer(self.leader, -1, 1))
        return {
            "seed": self.seed,
            "year": self.year,
            "locked": self.locked,
            "finished": self.finished,
            "leader": self.leader,
            "drivers": [asdict(d) for d in self.drivers],
            "seats": [asdict(d) if d else None for d in self.seats],
            "news": self.news.copy(),
        }

    @classmethod
    def from_dict(cls, raw, *, world=None):
        try:
            m = cls.__new__(cls)
            m.seed, m.year = raw["seed"], raw["year"]
            m.locked, m.finished = raw["locked"], raw["finished"]
            m._leader = raw.get("leader", -1)
            _require(_integer(m.seed, 0, 2**32 - 1) and _integer(m.year, 1967, 9999 if world else 1999))
            _require(type(m.locked) is bool and type(m.finished) is bool)
            _require(_integer(m.leader, -1, 1))
            _require(not m.finished or (m.year == 1999 and m.locked))
            _require(isinstance(raw["news"], list) and len(raw["news"]) <= 24)
            _require(all(isinstance(s, str) and len(s) <= 100 for s in raw["news"]))
            m.news = raw["news"].copy()
            _require(isinstance(raw["drivers"], list) and 12 <= len(raw["drivers"]) <= (50000 if world else 300))
            m.drivers = [Driver(**d) for d in raw["drivers"]]
            expected = 12 + (world.safety.reinforcements if world else 0)
            _require(len(m.active) == expected)
            names = set()
            for i, d in enumerate(m.drivers):
                _require(_integer(d.id, i, i) and type(d.retired) is bool)
                _require(d.name not in names)
                if not world or d.name not in world.config.roster:
                    first, last = d.name.split(" ")
                    _require(first in FIRST and last in LAST)
                names.add(d.name)
                # A principal can keep extending a veteran's deal beyond age forty.
                _require(_integer(d.age, 18, 36 + m.year - 1967) and _integer(d.ask, 20, 80))
                _require(d.last_seat is None or _integer(d.last_seat, 0, 5))
                _require(
                    0.927 <= d._pace <= 0.991
                    and 0.008 <= d._scatter <= 0.024
                    and 0.33 <= d._attack <= 0.89
                )
                _require(_integer(d.starts, 0, 40 + (m.year - 1966) * 12 if world else 396) and _integer(d.podiums, 0, d.starts))
                _require(_integer(d.wins, 0, d.podiums))
                _require(all(_integer(n, 0, d.starts) for n in (d.poles, d.fastest, d.retirements)))
                _require(_integer(d.points, 0, (50 if world else 9) * d.starts) and _integer(d.titles, 0, m.year - 1946 if world else 33))
            _require(len({d.entry.short for d in m.active}) == expected)
            _require(isinstance(raw["seats"], list) and len(raw["seats"]) == 6)
            m.seats = [Deal(**d) if d is not None else None for d in raw["seats"]]
            for i, deal in enumerate(m.seats):
                if deal is None:
                    _require(not m.locked)
                    continue
                _require(
                    _integer(deal.driver, 0, len(m.drivers) - 1) and (not m.drivers[deal.driver].retired
                    or (world and m.locked and deal.driver in world.safety.ended))
                )
                _require(m.seat(deal.driver) == i and _integer(deal.salary, 12, 84))
                _require(_integer(deal.bonus, 0, 3) and _integer(deal.years, 1, 3))
            return m
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            raise ValueError("Damaged driver market.") from exc
