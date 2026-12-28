"""One-year branding rights with explicit obligations and performance clauses."""

from dataclasses import dataclass, field

from .records import label, require

PANELS = ("Nose", "Side panels", "Tail")
BONUS = ("Retainer", "Podiums", "Wins")


@dataclass(frozen=True)
class Deal:
    sponsor: int
    panel: int
    exclusive: bool
    bonus: int
    condition: str
    demand: str
    retainer: int
    target: int
    year: int

    def validate(self):
        require(self.sponsor >= 0 and self.panel in range(3) and self.bonus in range(3))
        require(self.condition in ("entry", "supplier", "person", "driver", "appearance"))
        require(label(self.demand, 96) and self.retainer > 0 and self.target >= 0)


@dataclass
class Sponsors:
    contracts: list[Deal] = field(default_factory=list)
    active: list[Deal] = field(default_factory=list)
    reputation: dict[str, int] = field(default_factory=dict)
    visits: list[int] = field(default_factory=list)
    fulfilled: list[int] = field(default_factory=list)
    earnings: int = 0

    def validate(self):
        require(len(self.active) <= 3 and len({x.panel for x in self.active}) == len(self.active))
        require(len({x.sponsor for x in self.active}) == len(self.active))
        require(all(x in self.contracts for x in self.active))
        require(all(-40 <= v <= 40 for v in self.reputation.values()) and self.earnings >= 0)

    def winter(self):
        self.active.clear()
        self.visits.clear()
        self.fulfilled.clear()

    def quote(self, c, sponsor, panel, exclusive, bonus, alternative=False):
        cfg = c.world.config
        who = cfg.sponsors[sponsor]
        favoured = who.nation == c.world.base
        related = cfg.neighbours(who.nation, c.world.base)
        reputation = self.reputation.get(who.name, 0) + c.world.treasury.goodwill - 50
        amount = max(4, who.retainer + 7*favoured + 2*related + reputation//6
                     + (0, 9, -2)[panel] + 6*exclusive - (0, 5, 9)[bonus])
        kind = who.condition
        if alternative:
            kind = "entry" if kind == "appearance" else "appearance"
            amount = max(4, amount*3//4)
        if kind == "entry":
            tracks = c.season.calendar
            target = next((k for k, t in enumerate(tracks) if cfg.venues[t] == who.nation), sponsor%12)
            desc = f"Start both cars at {tracks[target].replace('_',' ')}"
        elif kind == "supplier":
            suppliers = c.world.motors.suppliers(c)
            target = (who.nation+c.year) % len(suppliers)
            desc = f"Use {suppliers[target].name} engines"
        elif kind in ("driver", "person"):
            available = sorted(c.market.active,
                               key=lambda d: (c.world.nation(c, d.id) != who.nation, -d.podiums, d.ask))
            driver = available[0]
            if kind == "person":
                desc, target = f"Enter {driver.name}", driver.id
            else:
                target = c.world.nation(c, driver.id)
                desc = f"Enter a driver from {cfg.countries[target].name}"
        else:
            target = 1 + int(exclusive)
            desc = "Attend one appearance" if target == 1 else "Attend two appearances"
        return Deal(sponsor, panel, exclusive, bonus, kind, desc, amount, target, c.year)

    def issue(self, c, offer):
        cfg = c.world.config
        who = cfg.sponsors[offer.sponsor]
        if c.season.records or c.season.checkpoint:
            return "The advertising book reopens next winter."
        if c.world.motors.sponsor_rights and offer.panel == 2:
            return "Tail reserved by the works engine supplier."
        if self.reputation.get(who.name, 0) <= -30:
            return "The sponsor has suspended talks over missed obligations."
        for deal in self.active:
            if offer.sponsor == deal.sponsor:
                return "Contract already signed for this year."
            if offer.panel == deal.panel:
                return "Panel already occupied."
            if (deal.exclusive or offer.exclusive) and cfg.sponsors[deal.sponsor].trade == who.trade:
                return f"Exclusive {who.trade} rights conflict."
        return ""

    def sign(self, c, offer):
        issue = self.issue(c, offer)
        require(not issue, issue)
        self.active.append(offer)
        self.contracts.append(offer)
        sponsor = c.world.config.sponsors[offer.sponsor]
        self.earnings += offer.retainer
        c.world.treasury.credit(c, offer.retainer, f"{sponsor.name}   {PANELS[offer.panel]}")
        return f"{sponsor.name}   +£{offer.retainer}k   /   {offer.demand}."

    def attend(self, c, sponsor):
        require(not c.season.complete and not c.season.checkpoint)
        require(any(d.sponsor == sponsor for d in self.active), "Sign a contract before the appearance.")
        require(self.visits.count(sponsor) < 2, "Two appearances completed.")
        name = c.world.config.sponsors[sponsor].name
        c.world.treasury.draw(c, 2, f"{name}   Appearance costs")
        self.visits.append(sponsor)
        self.change(name, 3)
        c.world.treasury.change(1)
        return f"{name} press day completed."

    def change(self, name, amount):
        self.reputation[name] = min(40, max(-40, self.reputation.get(name, 0)+amount))

    def met(self, c, d, result):
        w = c.world
        if d.condition == "appearance":
            return self.visits.count(d.sponsor) >= d.target
        if d.condition == "entry":
            return len(c.season.records)-1 == d.target and all(started(result, k) for k in (0, 1))
        if d.condition == "supplier":
            return c.supplier and c.supplier.name == w.motors.suppliers(c)[d.target].name
        for k in result.entry.indices(0, True):
            if not started(result, k):
                continue
            driver = c.season.register.drivers[result.entry.people[k]]
            if (d.condition == "person" and driver == d.target or
                    d.condition == "driver" and w.nation(c, driver) == d.target):
                return True
        return False

    def finish(self, c, result):
        w = c.world
        for d in self.active:
            name = w.config.sponsors[d.sponsor].name
            if d.sponsor not in self.fulfilled and self.met(c, d, result):
                self.fulfilled.append(d.sponsor)
            for k in result.entry.indices(0, True):
                rank = result.order.index(k)
                if result.finish[k] and (d.bonus == 1 and rank <= 2 or d.bonus == 2 and rank == 0):
                    bonus = 1 if d.bonus == 1 else 4
                    self.earnings += bonus
                    w.treasury.credit(c, bonus, f"{name}   {BONUS[d.bonus]}")
            if c.season.complete:
                if d.sponsor not in self.fulfilled:
                    cost = (d.retainer*2+2)//3
                    self.change(name, -18)
                    w.treasury.draw(c, cost, f"{name} breach   {d.demand}", mandatory=True)
                    w.treasury.change(-4)
                else:
                    self.change(name, 6)
                    w.treasury.change(2)
        if c.season.complete:
            for name, sentiment in list(self.reputation.items()):
                if sentiment < -5 and not any(w.config.sponsors[d.sponsor].name == name for d in self.active):
                    self.change(name, 5)

    def panels(self, c):
        result = ["", "", c.supplier.name if c.world.motors.sponsor_rights and c.supplier else ""]
        for deal in self.active:
            result[deal.panel] = c.world.config.sponsors[deal.sponsor].name
        return result


def started(result, i):
    return result.finish[i] is not None or result.laps[i] or result.reasons[i] not in (
        "Boycott", "Withdrawn", "No start", "DNS")
