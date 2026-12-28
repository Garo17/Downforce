"""The constituent clubs draw up proposals. Each entrant votes exactly once."""

from dataclasses import dataclass, field
from random import Random

from .records import label, require

MEASURES = ("Crash protection", "Limit engine power", "Permit fuel stops",
            "Ban fuel stops", "Extra test permits", "Restrict testing", "Review a device")


@dataclass
class Motion:
    year: int
    rule: str
    cause: str
    club: int
    device: str = ""
    vote: int = 0
    canvassed: list[str] = field(default_factory=list)
    electorate: list[str] = field(default_factory=list)
    voices: list[int] = field(default_factory=list)
    carried: bool = False

    @property
    def name(self):
        return "Outlaw " + self.device if self.device else self.rule

    @property
    def closed(self):
        return bool(self.voices)

    def validate(self):
        require(self.year >= 1967 and self.rule in MEASURES and label(self.cause, 144))
        require((self.rule == MEASURES[-1]) == bool(self.device))
        require(self.club >= 0 and self.vote in (-1, 0, 1))
        require(len(self.canvassed) == len(set(self.canvassed)))
        require(len(self.electorate) == len(set(self.electorate)) == len(self.voices))
        if self.closed:
            require(self.voices[0] == self.vote and set(self.voices) <= {-1, 0, 1})
            require(self.carried == (sum(self.voices) > 0) and set(self.canvassed) <= set(self.electorate))


@dataclass
class Club:
    name: str
    nation: int
    interest: int
    since: int
    delegate: str
    meetings: int = 0

    def validate(self):
        require(label(self.name, 60) and label(self.delegate, 60))
        require(self.nation >= 0 and -50 <= self.interest <= 50 and self.since >= 1967 and self.meetings >= 0)


@dataclass
class Federation:
    clubs: list[Club] = field(default_factory=list)
    allies: list[int] = field(default_factory=list)
    motions: list[Motion] = field(default_factory=list)
    campaigns: list[str] = field(default_factory=list)
    override: bool | None = None
    extra_tests: int = 0
    power: int = 0
    maximum: float = 0.
    disabled: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    def validate(self):
        require(-3 <= self.extra_tests <= 6 and 0 <= self.power <= 6 and self.maximum >= 0)
        require([club.nation for club in self.clubs] == list(range(len(self.clubs))))
        require(len(self.allies) == len(set(self.allies)) and all(x in range(len(self.clubs)) for x in self.allies))
        require(all(p.club < len(self.clubs) for p in self.motions))
        require(len(self.disabled) == len(set(self.disabled)))
        require(len(self.campaigns) == len(set(self.campaigns)))

    def validate_career(self, c):
        require(len(self.clubs) == (len(c.world.config.countries) if c.world.founded else 0))
        for p in self.motions:
            require(p.year <= c.year and p.closed == (p.year < c.year or c.retired))
            reg = (c.history[p.year-1967].season if p.year < c.year else c.season).register
            require(set(p.canvassed) <= set(reg.teams))
            if p.closed:
                require(p.electorate == reg.teams)

    def open_season(self, c):
        w = c.world
        if not self.clubs:
            for i, country in enumerate(w.config.countries):
                stance = 30 if i == w.base else 14 if w.config.neighbours(w.base, i) else -4
                self.clubs.append(Club(country.name+" Motoring Club", i, stance, c.year, "Pending election"))
        self.maximum = 0.
        self.campaigns = []
        for club in self.clubs:
            if c.year == 1967 or (c.year+club.nation) % 7 == 0:
                from ..market import FIRST, LAST

                rng = Random(c.seed ^ (c.year*727 + club.nation))
                club.delegate = rng.choice(FIRST)+" "+rng.choice(LAST)
                club.since = c.year
                club.interest = max(-40, min(48, club.interest + rng.randint(-6, 6)))
        self.align(c)
        rng = Random(f"agenda/{c.seed}/{c.year}")
        source = rng.choice(self.clubs)
        rule = rng.choice(self.available(c)[:4])
        self.table(c, rule, f"{source.delegate} requests a change for {c.year+1}.", source.nation)

    def align(self, c):
        self.allies = [d.nation for d in self.clubs if d.nation == c.world.base or d.interest >= 12]

    def active(self, c):
        return [p for p in self.motions if p.year == c.year]

    def available(self, c):
        plans = ["Crash protection", "Limit engine power" if self.power < 6 else "Extra test permits",
                 "Ban fuel stops" if c.era.rules.refuelling else "Permit fuel stops",
                 "Restrict testing" if self.extra_tests > 0 else "Extra test permits"]
        if self.extra_tests > -3:
            plans.append("Restrict testing")
        if self.extra_tests < 6:
            plans.append("Extra test permits")
        return list(dict.fromkeys(plans))

    def permits(self, c):
        return max(1, c.world.config.rules.testing_limit+self.extra_tests)

    def host(self, c, team):
        if team == 0:
            return c.world.base
        if team < 3:
            return c.world.treasury.companies[team-1].base
        reg = c.season.register
        for r in reversed(c.season.records):
            if team in r.entry.owners:
                return c.world.config.venues[r.track]
        return sum(map(ord, reg.teams[team])) % len(self.clubs)

    def table(self, c, rule, cause, club, device=""):
        for motion in self.active(c):
            if motion.rule == rule and motion.device == device:
                if "requests a change" in motion.cause:
                    motion.cause = cause
                    motion.club = club
                return motion
        motion = Motion(c.year, rule, cause, club, device)
        motion.validate()
        self.motions.append(motion)
        c.journal.append(f"UBV vote   {motion.name}   /   {cause}")
        return motion

    def propose(self, c, rule):
        require(not c.season.checkpoint and rule in self.available(c), "The plenary is closed.")
        require(not any(p.rule == rule for p in self.active(c)), "This motion is on the order paper.")
        c.world.treasury.draw(c, 3, "Regulation submission")
        return self.table(c, rule, f"Motion by {c.teams[0]} and its national club.", c.world.base)

    def persuade(self, c, nation):
        club = self.clubs[nation]
        require(not c.season.checkpoint and club.name not in self.campaigns,
                "You can invite each delegation once per year.")
        c.world.treasury.draw(c, 4, "Host a club delegation")
        club.interest = min(50, club.interest+16+c.world.treasury.goodwill//10)
        club.meetings += 1
        self.campaigns.append(club.name)
        self.align(c)
        state = "joins the alliance." if nation in self.allies else "will consider joining next winter."
        return f"{club.delegate} {state}"

    @staticmethod
    def cast(c, p, direction):
        require(p in c.world.federation.active(c) and not c.season.checkpoint and direction in (-1, 0, 1))
        require(not p.canvassed or direction == p.vote, "Your team has already canvassed for this position.")
        p.vote = direction
        return f"{p.name}   /   {('Abstain', 'For', 'Against')[direction]} recorded."

    def lobby(self, c, p, team):
        require(not c.season.checkpoint and p in self.active(c) and p.vote,
                "Record a position before seeking support.")
        require(team in range(1, len(c.season.register.teams)))
        name = c.season.register.teams[team]
        require(name not in p.canvassed, "This team has already heard your case.")
        cost = 2 if self.host(c, team) in self.allies else 5
        c.world.treasury.draw(c, cost, f"{name} talks")
        p.canvassed.append(name)
        return f"{name} has heard the proposal. Its vote remains independent."

    def votes(self, c, p):
        if p.closed:
            return p.voices.copy()
        votes = [p.vote]
        for team, name in enumerate(c.season.register.teams[1:], 1):
            rng = Random(f"{c.seed}/vote/{p.year}/{p.name}/{name}")
            home = self.host(c, team)
            stance = rng.randint(-40, 40)
            stance += 22 * (home == p.club)
            stance += 12 * c.world.config.neighbours(home, p.club)
            if home in self.allies:
                stance += 11 * p.vote
            if p.rule == "Crash protection":
                stance += min(22, 5 + len(c.world.safety.cases))
            elif p.rule == "Limit engine power":
                stance += 14 if team >= 3 or c.designs[team].engine <= 3 else -8
            elif p.rule == "Extra test permits":
                stance -= 21 if team >= 3 else 0
            elif p.rule == MEASURES[-1]:
                fitted = getattr(c.world, "innovation", None)
                stance += -28 if fitted and fitted.uses(c, team, p.device) else 14
            if name in p.canvassed:
                stance += 36*p.vote
            votes.append(1 if stance >= 0 else -1)
        return votes

    def close(self, c, *, retire=False):
        """Apply the approved amendments at the next scrutineering."""
        for p in self.active(c):
            if p.closed:
                continue
            p.electorate = c.season.register.teams.copy()
            p.voices = self.votes(c, p)
            p.carried = sum(p.voices) > 0
            verdict = "Carried" if p.carried else "Defeated"
            count = f"{p.voices.count(1)} to {p.voices.count(-1)}"
            self.log.append(f"{c.year}   {p.name}   {verdict}   {count}")
            if not p.carried:
                continue
            if p.rule == "Crash protection":
                c.world.safety.voted += 1
                if p.vote > 0:
                    c.world.safety.credits += 1
            elif retire:
                # The archive describes the formula actually raced in the final year.
                continue
            elif p.rule == "Limit engine power":
                self.power = min(6, self.power+1)
            elif p.rule in ("Permit fuel stops", "Ban fuel stops"):
                self.override = p.rule == "Permit fuel stops"
            elif p.rule in ("Extra test permits", "Restrict testing"):
                self.extra_tests = min(6, max(-3, self.extra_tests+(1 if p.rule == "Extra test permits" else -1)))
            elif p.device and p.device not in self.disabled:
                self.disabled.append(p.device)

    def finish(self, c, gp, race):
        host = c.world.config.venues[race.track]
        control = getattr(gp, "control", None)
        if control and (control.reports or control.boycotts):
            self.table(c, "Crash protection", f"Safety inquiry after {race.track.replace('_',' ')}.", host)
        if race.fastest and hasattr(getattr(gp, "track", None), "length"):
            speed = gp.track.length * 3.6/race.fastest[1]
            self.maximum = max(self.maximum, speed)
            if speed > min(208, 154 + (c.year-1967)*.45):
                self.table(c, "Limit engine power", f"Lap average {speed:.1f} km/h at {race.track}.", host)
        last = c.season.records[-3:]
        if len(last) == 3 and all(event.winner is not None for event in last):
            winners = {event.entry.owners[event.winner] for event in last}
            if len(winners) == 1:
                team = next(iter(winners))
                cause = f"Three successive victories for {c.season.register.teams[team]}."
                tech = getattr(c.world, "innovation", None)
                target = tech.leading(c, team) if tech else ""
                if target and target not in self.disabled:
                    self.table(c, MEASURES[-1], cause, host, target)
                else:
                    self.table(c, "Limit engine power", cause, host)

    def specification(self, c):
        return {"power_rule": self.power}


def fit(run):
    limit = run.world_setup.get("power_rule", 0)
    if limit:
        for car in run.cars:
            car.rated_power *= 1 - limit*.015
