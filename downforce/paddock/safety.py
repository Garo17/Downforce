"""GP1 safety commission, medical decisions and temporary seat substitutions."""

from dataclasses import dataclass, field
from random import Random

from .control import ABSENCE, MEDICAL, Report
from .records import require

ADAPTED_KG = 2


def date(c):
    """Base zero, one step per championship round, including the winter boundary."""
    return (c.year-1967)*12 + len(c.season.records)


@dataclass
class Case:
    driver: int
    date: int
    venue: str
    protection: int
    facilities: int
    report: Report

    @property
    def permanent(self):
        return ABSENCE[self.report.medical] < 0

    @property
    def clearance(self):
        return self.date + ABSENCE[self.report.medical]

    def validate(self):
        require(self.driver >= 0 and self.date > 0 and self.protection in range(1, 6))
        require(self.facilities in range(4))


@dataclass
class Safety:
    cases: list[Case] = field(default_factory=list)
    minutes: int = 0
    disruptions: list[str] = field(default_factory=list)
    petitions: int = 0
    boycotts: int = 0
    withdrawn: int = 0
    research: int = 0
    funded: list[int] = field(default_factory=list)
    credits: int = 0
    reinforcements: int = 0
    reserve: list[int] = field(default_factory=lambda: [-1, -1])
    voted: int = 0

    def validate(self):
        require(min(self.minutes, self.petitions, self.boycotts, self.withdrawn, self.reinforcements,
                    self.research, self.credits, self.voted) >= 0)
        require(len(self.reserve) == 2 and self.funded == sorted(set(self.funded)))
        require(all(a.date <= b.date for a, b in zip(self.cases, self.cases[1:])))

    def validate_career(self, c):
        require(all(1967 <= year <= c.year for year in self.funded))
        require(all(-1 <= i < len(c.market.drivers) for i in self.reserve))
        for case in self.cases:
            require(case.date <= date(c) and case.driver < len(c.market.drivers))
            idx, n = divmod(case.date-1, 12)
            season = c.history[idx].season if idx < len(c.history) else c.season
            race = season.records[n]
            require(race.track == case.venue)
            require(season.register.drivers[race.entry.people[case.report.car]] == case.driver)
            require(not case.permanent or c.market.drivers[case.driver].retired)
        if c.season.register and not (c.winter or c.season.complete):
            reg = c.season.register
            require(all(self.fit(c, reg.drivers[i]) for i in reg.filed.people))

    def level(self, c):
        floor = c.world.config.rules.safety + (c.year - 1967)//8
        contribution = min(2, (self.research+self.voted)//3)
        return min(5, floor + contribution)

    def sponsor(self, c):
        require(not c.season.checkpoint and not c.season.complete and c.year not in self.funded,
                "Support one investigation programme per season, between weekends.")
        c.world.treasury.draw(c, 12, "Accident research grant")
        self.funded.append(c.year)
        self.research += 1
        self.credits += 1
        return f"Independent safety research funded. Protection level {self.level(c)}."

    def latest(self, driver):
        return next((r for r in reversed(self.cases) if r.driver == driver and r.report.medical), None)

    def fit(self, c, driver):
        r = self.latest(driver)
        return r is None or (not r.permanent and r.clearance <= date(c))

    def summary(self, c, driver):
        r = self.latest(driver)
        if not r:
            return "Cleared"
        kind = MEDICAL[r.report.medical]
        if r.permanent:
            return kind
        if r.clearance > date(c):
            return f"{kind}   /   out for {r.clearance-date(c)} GP"
        if any(k.driver == driver and k.report.medical == 3 for k in self.cases):
            return "Cleared with adapted controls"
        return "Cleared to return"

    @property
    def ended(self):
        return {r.driver for r in self.cases if r.permanent}

    def caution(self, c, uid):
        current = self.latest(uid)
        care = 10 if current and date(c) - current.clearance < 10 else 0
        return care + (c.seed ^ ((uid+1) * 29)) % 36

    def specification(self, c, people, venue):
        return {"safety": self.level(c), "facilities": c.world.venues.safety(c, venue),
                "caution": [self.caution(c, uid) for uid in people],
                "adapted": [any(k.driver == uid and k.report.medical == 3 for k in self.cases)
                            for uid in people]}

    def reserves(self, c):
        # The original deals remain binding while the principal honours sick pay.
        # Only the filed competition number changes hands.
        plan = c.world.invitation
        free = [p for p in plan.candidates(c) if p.id != plan.driver]
        cover = {i: uid for i, uid in enumerate(c.world.contracts.substitutes) if uid >= 0}
        for seat, deal in enumerate(c.market.seats):
            if seat in cover:
                continue
            if seat == 5 and plan.kind != "Regular":
                continue
            if self.fit(c, deal.driver):
                continue
            require(free, "The medical commission needs a substitute.")
            choice = self.reserve[seat] if seat < 2 else -1
            best = max(free, key=lambda d: (d.id == choice, d.podiums, d.starts, -d.ask, -d.id))
            free.remove(best)
            cover[seat] = best.id
        return cover

    def replenish(self, c):
        """Maintain a reserve roll even if several drivers are on medical leave."""
        m = c.market
        rng = Random((c.seed << 20) + date(c) + 402)
        missing = sum(not self.fit(c, d.driver) for d in m.seats if d)
        free = len(c.world.invitation.candidates(c))
        minimum = missing + 2 + m.seats[:2].count(None)
        while free < minimum or len(m.active) < 12:
            m._recruit(rng, trainee=True, world=c.world)
            free += 1
        self.reinforcements = len(m.active) - 12

    def winter(self, c):
        self.reserve = [-1, -1]
        self.replenish(c)

    def finish(self, c, gp, race):
        when = date(c)
        order = getattr(gp, "control", None)
        reg = c.season.register
        for seat in (0, 1):
            uid = reg.drivers[race.entry.people[seat]]
            if uid != c.market.seats[seat].driver:
                c.world.treasury.draw(c, 3, f"Relief driver   {c.market.drivers[uid].name}", mandatory=True)
            self.reserve[seat] = -1
        for r in self.cases:
            if not r.permanent and r.report.medical and r.clearance == when:
                c.journal.append(f"{c.market.drivers[r.driver].name} cleared to return.")
        if order is None:
            return
        tag = f"{c.year} R{len(c.season.records):02}"
        self.petitions += order.disputes
        self.minutes += order.minutes
        self.boycotts += len(order.boycotts)
        self.withdrawn += len(order.withdrawn)
        self.credits += order.conceded
        self.disruptions.extend(f"{tag}   {x}" for x in order.interventions)
        for i in order.boycotts:
            self.disruptions.append(f"{tag}   {reg.names[race.entry.people[i]]} refused the restart.")
        if order.reports or order.boycotts:
            scale = max([.3 if order.boycotts else .0] + [
                min(1., .38*r.severity + r.medical*.17) for r in order.reports])
            c.world.venues.investigate(c, race.track, scale)
        for hit in order.reports:
            uid = reg.drivers[race.entry.people[hit.car]]
            driver = c.market.drivers[uid]
            case = Case(uid, when, race.track, gp.world_setup["safety"], gp.world_setup["facilities"], hit)
            self.cases.append(case)
            if case.permanent:
                driver.retired = True
            if hit.medical:
                c.journal.append(f"{tag}   {driver.name}   {self.summary(c, uid)}")
            if race.entry.owners[hit.car] == 0 and hit.medical:
                c.world.treasury.draw(c, min(15, 3*hit.medical), "Medical support", mandatory=True)
        if order.reports:
            self.replenish(c)
