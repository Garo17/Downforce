"""The six grid licences, loan entries and the two GP1 championships.

Number, person and constructor are different identities. Number 12, for example,
can be leased by a customer for a single race. It carries that entrant's points.
"""

from dataclasses import dataclass, field
from random import Random

from .records import label, require

NUMBERS = range(6)
KIND = ("Regular", "Guest", "Customer", "Local", "Factory")
INKS = ((110, 73, 127), (94, 110, 45), (127, 76, 31), (81, 61, 100))


@dataclass(frozen=True)
class EntrySheet:
    people: list[int]       # championship driver indices by competition number
    owners: list[int]       # registered constructor indices by number
    nominated: list[bool]
    scale: list[int]
    kind: str = "Regular"

    def validate(self):
        require(len(set(self.people)) == len(self.people) == len(self.owners) == 6)
        require(len(self.nominated) == len(self.scale) == 6 and min(self.people + self.owners) >= 0)
        require(self.kind in KIND and 1 <= self.scale[0] <= 50 and self.scale[-1] >= 0)
        require(self.scale == sorted(self.scale, reverse=True))
        for team in set(self.owners):
            chosen = sum(i == team and vote for i, vote in zip(self.owners, self.nominated, strict=True))
            require(chosen == min(2, self.owners.count(team)), "Nominate two scoring cars before qualifying.")

    def indices(self, index, constructors):
        if constructors:
            return [i for i in NUMBERS if self.nominated[i] and self.owners[i] == index]
        return [self.people.index(index)] if index in self.people else []

    def scoring(self, race, team):
        return sum(race.points[i] for i in self.indices(team, True))


@dataclass
class Register:
    """Keeps the opening names and each meeting's entry intact after a transfer."""

    calendar: list[str]
    scale: list[int]
    drop: int
    teams: list[str]
    colours: list[list[int]]
    drivers: list[int] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    filed: EntrySheet | None = None
    layouts: dict[str, int] = field(default_factory=dict)
    excluded: list[int] = field(default_factory=list)

    def validate(self):
        require(len(self.calendar) == 12 and all(label(t, 36) for t in self.calendar))
        require(0 <= self.drop < 12 and len(self.scale) == 6 and self.scale == sorted(self.scale, reverse=True))
        require(0 <= self.scale[-1] and 1 <= self.scale[0] <= 50)
        require(3 <= len(self.teams) <= 32 and len(set(self.teams)) == len(self.teams) == len(self.colours))
        require(all(label(name, 20) for name in self.teams))
        require(all(len(c) == 3 and all(0 <= x <= 255 for x in c) for c in self.colours))
        require(len(set(self.drivers)) == len(self.drivers) == len(self.names) == len(set(self.names)))
        require(all(label(n) for n in self.names))
        require(all(t in self.calendar and 0 <= level <= 3 for t, level in self.layouts.items()))
        require(self.excluded == sorted(set(self.excluded)) and all(0 <= i < len(self.teams) for i in self.excluded))
        if self.filed:
            self.check(self.filed)

    def check(self, sheet):
        require(sheet and sheet.scale == self.scale)
        sheet.validate()
        require(max(sheet.people) < len(self.names) and max(sheet.owners) < len(self.teams))

    def driver(self, person):
        if person.id not in self.drivers:
            self.drivers.append(person.id)
            self.names.append(person.name)
        return self.drivers.index(person.id)

    def team(self, name):
        if name not in self.teams:
            self.colours.append(list(INKS[(len(self.teams) - 3) % len(INKS)]))
            self.teams.append(name)
        return self.teams.index(name)

    def field(self, market):
        return tuple(market.drivers[self.drivers[i]].entry for i in self.filed.people)

    def team_for(self, i, races):
        for r in reversed(races):
            if i in r.entry.people:
                return r.entry.owners[r.entry.people.index(i)]
        if self.filed and i in self.filed.people:
            return self.filed.owners[self.filed.people.index(i)]
        return min(2, i // 2)

    def standings(self, teams, races):
        from ..championship import Standing

        entrants = set(range(3 if teams else 6))
        for race in races:
            entrants.update(race.entry.owners if teams else race.entry.people)
        rows = []
        for index in sorted(entrants):
            counts = [0] * 6
            scores = []
            poles = fastest = retired = starts = 0
            for race in races:
                numbers = race.entry.indices(index, teams)
                score = 0
                for i in numbers:
                    starts += 1
                    if race.finish[i] is None:
                        retired += 1
                    else:
                        counts[race.order.index(i)] += 1
                        score += race.points[i]
                    poles += race.pole == i
                    fastest += bool(race.fastest and race.fastest[0] == i)
                scores.append(score)
            keep = len(self.calendar) - self.drop
            drops = () if teams else tuple(sorted(sorted(range(len(scores)), key=lambda k: -scores[k])[keep:]))
            gross = sum(scores)
            excluded = teams and index in self.excluded
            points = 0 if excluded else gross - sum(scores[i] for i in drops)
            row = Standing(index, points, gross, scores, drops, counts[0], sum(counts[:3]),
                           poles, fastest, retired)
            row.starts = starts
            rows.append(((not excluded, points, counts, scores[::-1], -index), row))
        return [row for _, row in sorted(rows, reverse=True)]


@dataclass
class Invitation:
    kind: str = "Regular"
    driver: int = -1
    omitted: int = 5
    privateer: str = ""
    supported: bool = False

    def validate(self):
        require(self.kind in KIND and self.driver >= -1 and self.omitted in (0, 1, 5))
        require(self.kind != "Customer" or label(self.privateer, 20))

    @staticmethod
    def candidates(career, *, include_duty=False):
        m = career.market
        exclude = () if include_duty else career.world.contracts.substitutes
        return [p for p in m.active if m.seat(p.id) is None and p.id not in exclude
                and career.world.safety.fit(career, p.id)]

    def default(self, career, cfg, host):
        """One-off hosts bid for number 12. Other rounds keep the factory licence."""
        self.kind, self.driver, self.omitted, self.privateer = "Regular", -1, 5, ""
        n = len(career.season.records)
        if n not in (2, 5, 8, 11):
            return
        rng = Random(career.season.round_seed() + host * 19)
        drivers = self.candidates(career)
        if not drivers:
            return
        home = [p for p in drivers if career.world.nation(career, p.id) == host]
        self.driver = rng.choice(home or drivers).id
        if n in (2, 8) and home:
            self.kind = "Local"
        else:
            self.kind = "Customer"
            self.privateer = ("Palmer Sport", "Fjord Club")[n % 2]

    def file(self, career, cfg, reserves=None):
        market, reg = career.market, career.season.register
        people = [reg.driver(market.drivers[d.driver]) for d in market.seats]
        owners = [0, 0, 1, 1, 2, 2]
        nominated = [True] * 6
        if self.kind != "Regular":
            require(self.driver in [d.id for d in self.candidates(career)], "That guest is unavailable.")
            if self.kind == "Local":
                host = cfg.venues[reg.calendar[len(career.season.records)]]
                require(career.world.nation(career, self.driver) == host, "The local driver must represent the host club.")
            people[5] = reg.driver(market.drivers[self.driver])
            if self.kind == "Guest":
                owners[5] = 0
                nominated[self.omitted] = False
            elif self.kind == "Factory":
                owners[5] = 1
                nominated[5] = False
            else:
                if self.kind == "Customer":
                    name = self.privateer
                else:
                    host = cfg.venues[reg.calendar[len(career.season.records)]]
                    name = cfg.countries[host].name[:13] + " Club"
                if name in reg.teams[:3]:
                    name = name[:14] + " II"
                owners[5] = reg.team(name)
        for seat, uid in (reserves or {}).items():
            people[seat] = reg.driver(market.drivers[uid])
        sheet = EntrySheet(people, owners, nominated, reg.scale.copy(), self.kind)
        reg.check(sheet)
        return sheet
