"""Signed driver schedules, race duties, transfers and breach proceedings."""

from dataclasses import dataclass, field, replace
from random import Random

from ..market import Deal
from ..relationships import INITIAL
from .profiles import temperament
from .records import label, require
from .safety import date
from .sponsors import started

STATUS = ("At discretion", "Equal terms", "Number one", "Supporting")
TARGETS = ("No target", "2 podiums   £5k", "2 wins   £8k", "Title   £12k")
PRIZES = (0, 5, 8, 12)
STARTS = (0, 6, 9, 12)
TESTING = (0, 3, 6, 12)
EQUIPMENT = ("Open allocation", "First prototype")
AGENTS = ("Cora Trent", "Bill Croft", "Rene Kean", "Jules Arlen", "Celia Ruiz", "Ada Shaw", "Erik Linn", "Guy Moss")
INTERESTS = ("Race security", "Sporting status", "Development work", "Prize bonuses")
CLAIMS = ("Team status", "Equipment priority", "Guaranteed starts", "Test laps")


def agent(c, driver):
    rng = Random(f"agent/{c.seed}/{driver.name}")
    i = rng.randrange(len(AGENTS))
    return AGENTS[i], i % len(INTERESTS)


@dataclass(frozen=True)
class Clauses:
    starts: int = 0
    status: int = 0
    tests: int = 0
    first: bool = False
    target: int = 0

    def validate(self):
        require(self.starts in STARTS and self.status in range(4) and self.tests in TESTING)
        require(type(self.first) is bool and self.target in range(4))

    def role(self, seat):
        return (None, -1, seat, 1-seat)[self.status]

    def value(self, c, driver):
        """Annual wage concession for benefits the driver and agent value."""
        interest = agent(c, driver)[1]
        aim = temperament(c.seed, driver.name)[0]
        secure = self.starts//4
        status = (0, 1, 3, -2)[self.status]
        work = self.tests//4 + int(self.first)*2
        money = int(bool(self.target)) + int(self.target == 1 and driver.podiums > 0)
        preferences = (secure, status, work, money)
        personal = (int(self.status == 2), int(self.first), int(self.starts == 12), int(self.status == 1))
        return min(11, sum(preferences) + min(2, preferences[interest]) + 2*personal[aim])

    def summary(self):
        text = f"{self.starts} starts   ·   {self.tests} test laps   ·   {STATUS[self.status]}"
        return f"{text}   ·   {EQUIPMENT[self.first]}   ·   {TARGETS[self.target]}"


@dataclass
class Agreement:
    year: int
    seat: int
    driver: int
    name: str
    agent: str
    salary: int
    bonus: int
    years: int
    terms: Clauses
    state: str = "Signed"
    starts: int = 0
    excused: int = 0
    laps: int = 0
    award: int = 0

    def validate(self):
        require(self.year >= 1967 and self.driver >= 0 and self.seat in (0, 1))
        require(label(self.name) and self.agent in AGENTS and self.years in (1, 2, 3))
        require(12 <= self.salary <= 84 and self.bonus in range(4))
        require(self.state in ("Signed", "Superseded", "Released", "Transferred", "Closed"))
        require(0 <= self.starts <= 12 and 0 <= self.excused <= 12-self.starts)
        require(self.laps >= 0 and self.award in (0, PRIZES[self.terms.target]))

    def matches(self, d):
        return bool(d and d == Deal(self.driver, self.salary, self.bonus, self.years))


@dataclass
class Claim:
    agreement: int
    round: int
    reason: str
    amount: int
    state: str = "Pending"
    paid: int = 0

    def validate(self):
        require(self.agreement >= 0 and self.round in range(13) and self.reason in CLAIMS)
        require(1 <= self.amount <= 60 and 0 <= self.paid <= self.amount)
        require(self.state in ("Pending", "Settled", "Mediated", "Awarded"))
        require((self.state == "Pending") == (self.paid == 0))


@dataclass
class Bid:
    year: int
    driver: int
    seat: int
    destination: int
    salary: int
    years: int
    fee: int
    state: str = "Open"
    countered: bool = False

    def validate(self):
        require(self.year >= 1968 and self.driver >= 0 and self.seat in (0, 1) and self.destination in range(2, 6))
        require(12 <= self.salary <= 84 and self.years in range(1, 4) and self.fee > 0)
        require(self.state in ("Open", "Accepted", "Rejected", "Withdrawn", "Expired"))


@dataclass
class Contracts:
    agreements: list[Agreement] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    bids: list[Bid] = field(default_factory=list)
    substitutes: list[int] = field(default_factory=lambda: [-1, -1])

    def validate(self):
        require(len(self.substitutes) == 2 and min(self.substitutes) >= -1)
        require(self.substitutes[0] < 0 or self.substitutes[0] != self.substitutes[1])
        require(all(k.agreement < len(self.agreements) for k in self.claims))
        require(len({(v.agreement, v.reason) for v in self.claims}) == len(self.claims))
        require(len({(v.year, v.driver) for v in self.bids}) == len(self.bids))

    def active(self, seat):
        return next((a for a in reversed(self.agreements) if a.seat == seat and a.state == "Signed"), None)

    def validate_career(self, c):
        if not c.world.founded:
            require(not (self.agreements or self.claims or self.bids) and self.substitutes == [-1, -1])
            return
        signed = [a for a in self.agreements if a.state == "Signed"]
        rows = signed
        if c.retired:
            require(not signed)
            rows = [a for a in self.agreements if a.year == c.year and a.state == "Closed"]
        require(len(rows) == sum(d is not None for d in c.market.seats[:2]))
        for seat, deal in enumerate(c.market.seats[:2]):
            a = next((a for a in rows if a.seat == seat), None)
            require(not deal or a and a.matches(deal) and a.year == c.year)
        for a in self.agreements:
            require(a.year <= c.year and a.driver < len(c.market.drivers))
            require(c.market.drivers[a.driver].name == a.name)
            if a.state == "Closed" and a.year == c.year:
                require(c.retired)
            elif a.state == "Closed":
                require(a.year < c.year and c.history[a.year-1967].contracts[a.seat]["driver"] == a.driver)
            if a.state in ("Signed", "Closed"):
                season = c.season if a.year == c.year else c.history[a.year-1967].season
                registered = season.register.drivers
                assigned = [r for r in season.records if registered[r.entry.people[a.seat]] == a.driver]
                require(a.starts == sum(bool(started(r, a.seat)) for r in assigned))
                require(a.excused <= len(season.records) - len(assigned))
            else:
                require(a.starts == a.excused == a.laps == a.award == 0)
        for bid in self.bids:
            require(bid.year <= c.year and bid.driver < len(c.market.drivers))
            if bid.state == "Open":
                require(c.winter and bid.year == c.year and c.market.seat(bid.driver) == bid.seat)
        for claim in self.claims:
            a = self.agreements[claim.agreement]
            require(claim.state != "Pending" or a.state == "Signed")
            require(a.year < c.year or claim.round <= len(c.season.records))
        for uid in self.substitutes:
            if uid >= 0:
                require(not c.winter and not c.season.complete and uid != c.world.invitation.driver)
                require(uid < len(c.market.drivers) and c.market.seat(uid) is None)
                require(not c.market.drivers[uid].retired and c.world.safety.fit(c, uid))

    def terms_for(self, seat, uid):
        old = self.active(seat)
        return old.terms if old and old.driver == uid else Clauses()

    def quote(self, c, seat, uid, salary, bonus, years, terms):
        base = c.market.quote(seat, uid, salary, bonus, years)
        terms.validate()

        def reject(note):
            return replace(base, accepted=False, message=note)

        old = self.active(seat)
        driver = c.market.drivers[uid]
        current = bool(old and old.driver == uid)
        if c.market.seat(uid) == 1-seat or (current and years < old.years):
            return base
        if any(b.year == c.year and b.driver == uid and b.state == "Accepted" for b in self.bids):
            return reject("The transfer is binding this winter.")
        other = self.active(1-seat)
        if other:
            role = terms.role(seat)
            peer = other.terms.role(1-seat)
            if role is not None and peer is not None and role != peer:
                return reject("Conflicts with the other driver's status.")
            if other.terms.first and terms.first:
                return reject("The other driver has first choice of prototypes.")
        old_value = old.terms.value(c, driver) if current else 0
        credit = terms.value(c, driver)
        severance = base.severance
        if old and not current:
            severance += old.terms.starts//2 + old.terms.tests//3 + 3*old.terms.first
        counter = max(12, base.counter + old_value - credit)
        if current and terms == old.terms:
            counter = base.counter
        if counter > 84:
            text = "Improve the benefits or retain the win bonus."
        elif salary < counter:
            text = f"{agent(c, driver)[0]} asks for £{counter}k a year."
        else:
            text = "The agent accepts these terms."
        return replace(base, accepted=salary >= counter, counter=counter, severance=severance, message=text)

    def sign(self, c, seat, terms):
        old = self.active(seat)
        d = c.market.seats[seat]
        driver = c.market.drivers[d.driver]
        if old:
            if old.matches(d) and old.terms == terms:
                return
            old.state = "Superseded" if old.driver == d.driver else "Released"
            for offer in self.bids:
                if offer.driver == old.driver and offer.state == "Open":
                    offer.state = "Withdrawn"
        a = Agreement(c.year, seat, d.driver, driver.name, agent(c, driver)[0],
                      d.salary, d.bonus, d.years, terms)
        self.agreements.append(a)
        new = terms.role(seat)
        if new is not None:
            c.market.leader = new
        elif old and old.terms.status:
            peer = self.active(1-seat)
            expected = peer.terms.role(1-seat) if peer else None
            c.market.leader = -1 if expected is None else expected

    def open_season(self, c):
        if c.year == 1967:
            return
        rng = Random(f"{c.seed}/{c.year}/approaches")
        for seat, d in enumerate(c.market.seats[:2]):
            if not d:
                continue
            last = next(a for a in reversed(self.agreements) if a.driver == d.driver and a.state == "Closed")
            self.sign(c, seat, last.terms)
            if not c.world.safety.fit(c, d.driver):
                continue
            driver = c.market.drivers[d.driver]
            # Rival board approval depends on cash after the release fee for
            # their own incumbent. Each bench gets at most one bid a winter.
            team = 1 + (seat + c.year + c.seed) % 2
            target = min((team*2, team*2+1), key=lambda i: self.exit_cost(c.market.seats[i]))
            firm = c.world.treasury.companies[team-1]
            fee = self.exit_cost(d) + rng.randint(4, 10) + min(12, driver.wins)
            if firm.capital + 30 < fee + self.exit_cost(c.market.seats[target]):
                continue
            salary = min(84, max(driver.ask, d.salary) + rng.randint(1, 7))
            self.bids.append(Bid(c.year, d.driver, seat, target, salary, rng.randint(1, 3), fee))
            c.journal.append(f"{c.teams[team]} offers £{fee}k to buy {driver.name} out of the contract.")

    @staticmethod
    def exit_cost(deal):
        return (deal.salary * deal.years + 1)//2 if deal else 0

    def answer(self, c, bid, reply):
        m = c.market
        require(c.winter and bid in self.bids and bid.state == "Open" and bid.year == c.year)
        require(reply in ("accept", "reject", "counter"))
        a = self.active(bid.seat)
        require(a and a.driver == bid.driver, "That driver has changed teams.")
        team = bid.destination//2
        other = c.teams[team]
        manager = c.world.treasury
        firm = manager.companies[team-1]
        outgoing = m.seats[bid.destination]
        release = self.exit_cost(outgoing)
        if reply == "counter":
            require(not bid.countered)
            bid.countered = True
            if firm.capital-release-bid.fee >= 10 or c.market.drivers[a.driver].titles:
                bid.fee += 6
                text = f"{other} raises the offer for {a.name} to £{bid.fee}k."
            else:
                bid.state = "Withdrawn"
                text = f"{other} withdraws the bid for {a.name}."
        elif reply == "reject":
            bid.state = "Rejected"
            text = f"{other} turned down. {a.name} stays for another season."
            if bid.salary >= a.salary+6:
                self.change_trust(c, a, -.06)
        else:
            bid.state = "Accepted"
            a.state = "Transferred"
            m.seats[bid.seat] = None
            m.seats[bid.destination] = Deal(bid.driver, bid.salary, a.bonus, bid.years)
            firm.capital -= bid.fee+release
            manager.credit(c, bid.fee, f"{a.name}   Transfer to {other}", revenue=False)
            if outgoing:
                c.journal.append(f"{other} releases {m.drivers[outgoing.driver].name} for £{release}k.")
            text = f"{a.name} joins {other} for £{bid.fee}k. Sign a replacement for 0{7+bid.seat}."
            peer = self.active(1-bid.seat)
            if not peer or not peer.terms.status:
                m.leader = -1
        c.journal.append(text)
        return text

    def register(self, c):
        for b in self.bids:
            if b.state == "Open":
                b.state = "Expired"
        for i in range(2):
            a = self.active(i)
            require(a and a.matches(c.market.seats[i]))
            if a.terms.role(i) not in (None, c.market.leader):
                self.dispute(c, a, 0, 12)

    def relief(self, c, seat):
        free = c.world.invitation.candidates(c, include_duty=True)
        unavailable = (c.world.invitation.driver, self.substitutes[1-seat])
        return [p for p in free if p.id not in unavailable]

    def rotate(self, c, seat, uid):
        require(not c.winter and not c.season.complete and not c.season.checkpoint and seat in (0, 1),
                "File the race duties before the weekend opens.")
        require(uid == -1 or uid in {d.id for d in self.relief(c, seat)}, "That reserve is unavailable.")
        self.substitutes[seat] = uid
        if uid < 0:
            return "Standard crew restored, subject to medical clearance."
        name = c.market.drivers[uid].name
        return f"{name} takes car 0{7+seat} for the next Grand Prix. £3k due after the race."

    def change_trust(self, c, a, change):
        profile = c.world.profiles.person(c, c.market.drivers[a.driver], retain=True)
        team = c.teams[0]
        profile.trust[team] = max(0., min(1., profile.trust.get(team, INITIAL) + change))
        profile.morale = max(0., min(1., profile.morale + .6*change))

    def dispute(self, c, a, cause, amount):
        index = self.agreements.index(a)
        if any(q.agreement == index and q.reason == CLAIMS[cause] for q in self.claims):
            return
        q = Claim(index, len(c.season.records), CLAIMS[cause], amount)
        self.claims.append(q)
        self.change_trust(c, a, -.14)
        c.journal.append(f"{a.agent} claims £{amount}k for {a.name} over {q.reason.lower()}.")

    def resolve(self, c, q, mediate=False):
        require(not c.season.checkpoint and q in self.claims and q.state == "Pending",
                "No open claim. Resolve disputes between weekends.")
        a = self.agreements[q.agreement]
        require(a.year == c.year)
        manager = c.world.treasury
        paid = q.amount
        state = "Settled"
        if mediate:
            manager.draw(c, 3, "Independent contract mediation")
            # The panel can reduce compensation, but cannot undo a proven breach.
            rng = Random(f"{c.seed}/{a.year}/{a.name}/{q.reason}")
            if rng.randrange(100) < 45 + int(manager.goodwill//5):
                paid, state = (q.amount+1)//2, "Mediated"
            else:
                state = "Awarded"
                manager.change(-2)
        manager.draw(c, paid, f"{a.name}   {q.reason}", mandatory=True)
        q.paid, q.state = paid, state
        self.change_trust(c, a, .09 if not mediate else -.02)
        return f"{a.name}   /   {state}. Compensation £{paid}k."

    @staticmethod
    def test_laps(c, a):
        total = a.laps
        for brief in c.world.briefs.files:
            for trial in brief.tests:
                if trial.year == a.year and trial.driver == a.name:
                    total += sum(1+len(course.observations) for course in trial.courses)
        return total

    def finish(self, c, gp, race, qualifying):
        reg = c.season.register
        setup = getattr(gp, "world_setup", None) or c.season.grid_options["world_setup"]
        prototype = setup.get("engineering_brief")
        laps = getattr(qualifying, "learned", None)
        self.substitutes = [-1, -1]
        for i in range(2):
            a = self.active(i)
            t = a.terms
            who = reg.drivers[race.entry.people[i]]
            case = c.world.safety.latest(a.driver)
            if who == a.driver:
                if started(race, i):
                    a.starts += 1
                if laps:
                    a.laps += laps[i]
            if who != a.driver and case and (case.permanent or case.clearance > date(c)-1):
                a.excused += 1
            if t.first and prototype and prototype["seat"] != i and who == a.driver:
                brief = next(f for f in c.world.briefs.files if f.year == prototype["year"])
                if not brief.batch.starts:
                    self.dispute(c, a, 1, 9)
            if not c.season.complete:
                continue
            missed = t.starts - a.excused - a.starts
            untested = t.tests - self.test_laps(c, a)
            if missed > 0:
                self.dispute(c, a, 2, missed*4)
            if untested > 0 and not a.excused and not c.market.drivers[a.driver].retired:
                self.dispute(c, a, 3, untested*2)

    def settle(self, c):
        # The final classification includes the decisions of the sporting tribunal.
        for q in self.claims:
            if q.state == "Pending":
                self.resolve(c, q)
        table = c.season.standings()
        reg = c.season.register
        for i in range(2):
            a = self.active(i)
            row = next((r for r in table if reg.drivers[r.index] == a.driver), None)
            if row and a.starts:
                met = (False, row.podiums >= 2, row.wins >= 2, row == table[0])
                if met[a.terms.target]:
                    a.award = PRIZES[a.terms.target]
                    c.world.treasury.draw(c, a.award, f"{a.name}   Performance bonus", mandatory=True)
                    self.change_trust(c, a, .06)
                if not any(q.agreement == self.agreements.index(a) for q in self.claims):
                    self.change_trust(c, a, .035)
            a.state = "Closed"
