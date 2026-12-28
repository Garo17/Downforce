"""Cash, ownership and the companies behind the three permanent entries.

All amounts are thousands of game pounds. Payroll already held by Career
cannot be spent a second time. An unpaid compulsory bill becomes an arrear.
"""

from dataclasses import dataclass, field
from random import Random

from .records import label, require

FUNDS = ("Motor Union", "National Bank", "Club Holdings")
CHARTERS = ("Independent", "Coachbuilder", "Engine works")


@dataclass
class Enterprise:
    owner: str
    base: int
    capital: int
    shares: int = 0
    successes: int = 0

    def validate(self):
        require(label(self.owner) and 0 <= self.base < 24 and 0 <= self.shares <= 100)
        require(self.capital >= -5000 and self.successes >= 0)


@dataclass
class Treasury:
    companies: list[Enterprise] = field(default_factory=list)
    founder: int = 100
    backer: int = -1
    debt: int = 0
    arrears: int = 0
    years_due: int = 0
    reserve: int = 0
    prize: int = 0
    payroll: int = 0
    expenses: int = 0
    protection: bool = False
    bankruptcies: int = 0
    goodwill: int = 50
    income: int = 0
    equity_log: list[str] = field(default_factory=list)

    def validate(self):
        require(len(self.companies) in (0, 2) and self.backer in (-1, 0, 1, 2))
        require(10 <= self.founder <= 100 and self.founder % 5 == 0 and (self.founder == 100) == (self.backer == -1))
        require(min(self.debt, self.arrears, self.years_due, self.reserve, self.bankruptcies, self.income,
                    self.payroll, self.expenses, self.prize) >= 0)
        require(self.years_due <= 3 and 0 <= self.goodwill <= 100)

    def found(self, c):
        w = c.world
        self.goodwill = 48 + w.config.countries[w.base].tradition
        rng = Random(c.seed ^ 34821)
        clubs = w.past.survivors()
        self.companies = [Enterprise(t.partner, t.country, 32 + t.cash + rng.randint(3, 30))
                          for t in clubs[:2]]
        self.note(c, f"{c.teams[0]} founded with a {CHARTERS[c.origin].lower()} charter.")
        for team, firm in zip(c.teams[1:], self.companies, strict=True):
            self.note(c, f"{firm.owner} enters {team}.")
        if c.origin == 0:
            c.journal.append("National Bank   Preferential credit while in good standing")
        elif c.origin == 1:
            c.journal.append(f"{self.companies[0].owner} opens the customer chassis register.")
        else:
            c.journal.append(f"{self.companies[1].owner} offers a discounted engine licence.")

    def note(self, c, text):
        self.equity_log.append(f"{c.year}  R{len(c.season.records):02}   {text}")
        c.journal.append(text)

    @property
    def owner(self):
        return "Founder" if self.founder > 50 else FUNDS[self.backer]

    def change(self, amount):
        self.goodwill = min(100, max(0, self.goodwill + amount))

    def draw(self, c, amount, reason, *, mandatory=False):
        require(type(amount) is int and amount >= 0)
        if not amount:
            return
        if not mandatory:
            require(c.available >= amount, "Insufficient funds after reserving wages.")
        covered = min(c.available, amount)
        c.funds -= covered
        self.expenses += amount
        self.arrears += amount - covered
        extra = f"   £{amount-covered}k overdue" if covered < amount else ""
        c.journal.append(f"{reason}   -£{covered}k{extra}")

    def credit(self, c, amount, reason, *, revenue=True):
        require(type(amount) is int and amount >= 0)
        if not amount:
            return
        payment = min(self.arrears, amount)
        self.arrears -= payment
        c.funds += amount - payment
        if revenue:
            self.income += amount
        extra = f"   £{payment}k to creditors" if payment else ""
        c.journal.append(f"{reason}   +£{amount}k{extra}")

    def travel(self, c, host):
        return self.travel_from(c, c.world.base, host)

    def rate(self, c):
        return 9 - 3 * (c.origin == 0) + 3 * (self.goodwill < 33) + 4 * self.bankruptcies

    def bank(self, c, kind):
        require(not c.season.checkpoint, "The bank opens after the weekend.")
        if kind == "borrow":
            require(self.debt < 120 and self.years_due != 1, "Settle the current loan first.")
            self.debt += 40
            self.years_due = 3
            self.credit(c, 40, "Bank loan", revenue=False)
        elif kind == "repay":
            require(self.debt + self.arrears > 0, "No outstanding payments.")
            amount = min(40, self.debt + self.arrears)
            require(c.available >= amount)
            settlement = min(self.arrears, amount)
            self.arrears -= settlement
            self.debt -= amount - settlement
            c.funds -= amount
            if not self.debt:
                self.years_due = 0
            c.journal.append(f"Debt repaid   -£{amount}k")
        elif kind == "reserve":
            require(self.reserve > 0)
            amount = min(40, self.reserve)
            self.reserve -= amount
            self.credit(c, amount, "Capital withdrawn", revenue=False)
        elif kind == "defend":
            require(not self.protection)
            self.draw(c, 12, "Voting agreement")
            self.protection = True
        return c.journal[-1]

    @property
    def ten_percent(self):
        return 12 + self.goodwill // 5 + min(14, self.reserve // 80)

    def equity_quote(self, investor, sell):
        stake = min(10, self.founder-10 if sell else 100-self.founder)
        price = self.ten_percent + investor * 2 + 5 * (not sell)
        return stake, (price*stake+9)//10

    def trade(self, c, investor, sell):
        require(not c.season.checkpoint and investor in range(len(FUNDS)))
        require(self.backer in (-1, investor), "Settle with your current investor first.")
        stake, price = self.equity_quote(investor, sell)
        if sell:
            require(stake > 0, "The founder must retain a stake.")
            self.founder -= stake
            self.backer = investor
            self.credit(c, price, f"{FUNDS[investor]}   {stake}% sold", revenue=False)
        else:
            require(self.founder < 100, "You already own all shares.")
            self.draw(c, price, f"{FUNDS[investor]}   {stake}% repurchased")
            self.founder += stake
            if self.founder == 100:
                self.backer = -1
        self.note(c, f"{FUNDS[investor]} holds {100-self.founder}% of {c.teams[0]}.")
        return f"{self.owner} has control. Founder holds {self.founder}%."

    def bid(self, c, rival, hostile):
        company = self.companies[rival]
        stake = 60 if hostile else 20
        if company.shares >= 60 or (not hostile and company.capital > 85):
            return 0
        return max(12, (45 + company.capital//2 + 2 * company.successes) * stake // 100) + 18 * hostile

    def acquire(self, c, rival, hostile):
        require(c.winter and self.founder > 50, "Only an independent board can bid in winter.")
        company = self.companies[rival]
        name = c.teams[rival+1]
        quote = self.bid(c, rival, hostile)
        require(quote > 0, "The board will not sell at present.")
        self.draw(c, quote, f"{name} share purchase")
        self.change(-8 if hostile else 2)
        company.shares = min(100, company.shares + (60 if hostile else 20))
        if company.shares >= 60:
            company.owner = c.teams[0]
            company.capital += quote//3
            self.note(c, f"{name} merged with {c.teams[0]}. The second constructor keeps its licence.")
            for part in ("chassis", "engine", "reliability"):
                if getattr(c.designs[rival+1], part) > getattr(c.designs[0], part):
                    c._improve(0, part)
                    c.journal.append(f"Acquisition   {name} tooling improves our {part}.")
                    break
        else:
            self.note(c, f"{c.teams[0]} owns {company.shares}% of {name}.")
        return c.journal[-1]

    def finish(self, c, gp, result):
        cfg = c.world.config
        host = cfg.venues[result.track]
        n = len(c.season.records)
        people, freight = self.travel(c, host)
        self.draw(c, people, f"R{n:02}   Travel to {cfg.countries[host].name}", mandatory=True)
        self.draw(c, freight, f"R{n:02}   Freight", mandatory=True)
        damage = sum(min(1, x) for h in getattr(gp, "health", ())[:2] for x in h.damage.values())
        repairs = round(4 * damage) + 2 * sum(t is None for t in result.finish[:2])
        self.draw(c, repairs, f"R{n:02}   Repairs and recovery", mandatory=True)
        placed = result.entry.scoring(result, 0)
        self.change(1 if placed >= result.entry.scale[1] else -1 if not placed else 0)
        if host == c.world.base:
            self.credit(c, cfg.countries[host].tradition, f"R{n:02}   Home appearances")
        if n in (4, 8, 12):
            self.draw(c, (self.debt * self.rate(c) + 299)//300, "Loan interest", mandatory=True)
        for index, firm in enumerate(self.companies, 1):
            staff, shipping = self.travel_from(c, firm.base, host)
            earnings = result.entry.scoring(result, index)
            firm.capital += earnings + 4 - staff - shipping - 4
            firm.successes += int(result.winner is not None and result.entry.owners[result.winner] == index)
            firm.capital -= 3 * sum(result.finish[i] is None for i, team in enumerate(result.entry.owners)
                                    if team == index)
        if n == 12:
            self.settle(c)
        if self.arrears >= 45:
            self.rescue(c)
        if (not self.protection and self.backer >= 0 and 50 < self.founder <= 70 and
                (self.arrears >= 10 or self.goodwill < 30 or self.debt >= 100)):
            self.founder = 40
            self.credit(c, 20, "Takeover capital", revenue=False)
            self.note(c, f"Hostile takeover. {self.owner} now controls the board.")
        if self.arrears:
            self.change(-2)

    @staticmethod
    def travel_from(c, base, host):
        cfg = c.world.config
        km = cfg.distance(base, host)
        return 1 + km // 4500, (km+2399)//2400 + int(not cfg.neighbours(host, base))

    def rescue(self, c):
        self.bankruptcies += 1
        self.backer, self.founder = 1, 25
        self.debt = self.arrears = self.years_due = 0
        self.goodwill = 20
        self.reserve = 0
        self.credit(c, 30, "Rescue loan converted to equity", revenue=False)
        self.note(c, "Bankruptcy. National Bank takes 75% to settle creditors. Your job is retained.")

    def settle(self, c):
        if self.debt:
            self.years_due -= 1
            if self.years_due <= 0:
                self.draw(c, self.debt, "Loan matured", mandatory=True)
                self.debt = 0
        if self.backer >= 0:
            amount = (100-self.founder) * max(0, c.funds-c.due) // 500
            self.draw(c, amount, f"{FUNDS[self.backer]} dividend", mandatory=True)
        if c.origin == 0:
            if self.debt > 80 or self.arrears:
                self.draw(c, 10, "Bank covenant breached", mandatory=True)
            elif self.founder == 100:
                self.change(3)
        if c.origin == 1 and not c.world.chassis.deliveries:
            self.draw(c, 14, "Customer chassis obligation missed", mandatory=True)
        if c.origin == 2 and not c.lab.tests and c.world.motors.mode != "In-house":
            self.draw(c, 12, "Engine royalties", mandatory=True)
        for i, company in enumerate(self.companies, 1):
            dividend = max(0, company.capital - 45) * company.shares // 250
            company.capital -= dividend
            self.credit(c, dividend, f"{c.teams[i]} dividend")
        self.payroll += c.due

    def winter(self, c):
        previous = c.history[-1]
        self.prize += previous.prize
        self.reserve += max(0, previous.balance - 100)
        self.protection = False
        if self.arrears:
            amount = min(self.arrears, c.available)
            self.arrears -= amount
            self.draw(c, amount, "Settlement of outstanding bills")
        for t, company in enumerate(self.companies, 1):
            company.capital -= 52
            company.capital += 18 + 6 * c.world.config.countries[company.base].industry
            company.successes //= 2
            # Periodic entry tenders open the alternate future even in a solvent field.
            if company.capital < -24 or (c.year >= 2000 and (c.year-2000)%4 == 0 and t == 1+c.year//4%2):
                self.successor(c, t)
        if self.founder <= 50:
            c.journal.append(f"{self.owner} controls the board. Regain a majority to buy another team.")

    def successor(self, c, t):
        from ..engineering import Design
        from .series import WORKS

        rng = Random(c.seed ^ (c.year*7267 + t))
        old = c.teams[t]
        used = {name for y in c.history for name in y.season.register.teams} | set(c.teams)
        candidates = [f"{n} {end}" for n in WORKS for end in ("GP", "Auto", "Sport", "Works")
                      if f"{n} {end}" not in used]
        new = rng.choice(candidates) if candidates else f"Racing {c.year}{t}"
        countries = c.world.config.countries
        base = rng.choices(range(len(countries)), [n.industry for n in countries])[0]
        self.companies[t-1] = Enterprise(rng.choice(WORKS), base, 58)
        names = list(c.teams)
        names[t] = new
        c.teams = tuple(names)
        c.designs[t] = Design(rng.randrange(1, 5), rng.randrange(1, 5), rng.randrange(1, 5))
        self.note(c, f"{new} takes over the entry and existing contracts of {old}.")
