"""The GP1 archive joins its original sources by round, entrant and chassis number."""

from dataclasses import dataclass, field
from math import inf

from ..technical import TITLES
from .archive_photo import Exposure, capture
from .records import label, require
from .sponsors import started

FIRST, ROUNDS = 1967, 12
TABS = ("GP1 results", "Chassis register", "Photographs", "Personnel", "Constructors", "Contracts", "Pre-1967")


@dataclass(frozen=True)
class StaffPosting:
    name: str
    team: str
    role: str
    salary: int = 0
    term: int = 0

    def validate(self):
        require(all(label(v) for v in (self.name, self.team, self.role)))
        require(0 <= self.salary <= 40 and 0 <= self.term <= 3)


@dataclass(frozen=True)
class StaffRoll:
    year: int
    round: int
    people: list[StaffPosting]

    def validate(self):
        require(FIRST <= self.year and 0 <= self.round <= ROUNDS)
        require(len({(p.team, p.role) for p in self.people}) == len(self.people))


@dataclass(frozen=True)
class CompanyRoll:
    year: int
    teams: list[str]
    owners: list[str]
    countries: list[int]

    def validate(self):
        require(FIRST <= self.year and len(self.teams) == len(self.owners) == len(self.countries) == 3)
        require(len(set(self.teams)) == 3 and all(label(n) for n in self.teams + self.owners))
        require(all(0 <= i < 24 for i in self.countries))


@dataclass(frozen=True)
class RaceFile:
    year: int
    round: int
    seed: int
    engines: list[str]
    exposures: list[Exposure]

    def validate(self):
        require(FIRST <= self.year and 1 <= self.round <= ROUNDS and 0 <= self.seed < 2**32)
        require(len(self.engines) == 6 and all(label(name, 72) for name in self.engines))
        require(len(self.exposures) in (0, 6))


def staff_postings(season, teams):
    people = [StaffPosting(p.name, teams[0], f"Race engineer {7+i:02}", p.salary, p.years)
              for i, p in enumerate(season.staff.engineers)]
    for team, office in zip(teams, season.technical, strict=True):
        for key, role in TITLES.items():
            people.append(StaffPosting(getattr(office, key).name, team, role))
    people.append(StaffPosting(season.strategist.name, teams[0], "Race strategist"))
    return people


@dataclass
class Archive:
    races: list[RaceFile] = field(default_factory=list)
    companies: list[CompanyRoll] = field(default_factory=list)
    staff: list[StaffRoll] = field(default_factory=list)

    def validate(self):
        for items in (self.races, self.staff):
            dates = [(r.year, r.round) for r in items]
            require(dates == sorted(set(dates)))
        years = [r.year for r in self.companies]
        require(years == sorted(set(years)))

    def validate_career(self, c):
        ensure = {s.year: s for s in seasons(c)}
        require(c.world.founded or not (self.races or self.companies or self.staff))
        for row in self.races:
            require(row.year in ensure and row.round <= len(ensure[row.year].records))
            require(ensure[row.year].records[row.round-1].seed == row.seed)
        for row in self.companies:
            require(row.year in ensure and ensure[row.year].register is not None)
            require(row.teams == ensure[row.year].register.teams[:3])
            require(all(i < len(c.world.config.countries) for i in row.countries))
        for row in self.staff:
            require(row.year in ensure and row.round <= len(ensure[row.year].records))
            reg = ensure[row.year].register
            require(reg is not None and all(p.team in reg.teams[:3] for p in row.people))

    def open_season(self, c):
        bank = c.world.treasury
        self.companies.append(CompanyRoll(c.year, list(c.teams), [bank.owner] + [x.owner for x in bank.companies],
                                          [c.world.base] + [x.base for x in bank.companies]))
        self._staff(c)

    def _staff(self, c):
        people = staff_postings(c.season, c.teams)
        last = self.staff[-1] if self.staff else None
        if last is None or last.year != c.year or last.people != people:
            self.staff.append(StaffRoll(c.year, len(c.season.records), people))

    def finish(self, c, gp, record):
        s = c.season
        colours = [s.register.colours[i] for i in record.entry.owners]
        garage = c.world.chassis
        engines = [garage.frames[i].engine.name for i in garage.starts[-1]]
        self.races.append(RaceFile(c.year, len(s.records), record.seed, engines, capture(gp, colours)))
        self._staff(c)

    def race(self, year, round_number):
        return next((r for r in reversed(self.races) if (r.year, r.round) == (year, round_number)), None)


@dataclass(frozen=True)
class Start:
    year: int
    round: int
    race: object
    seat: int
    frame: int
    driver: str
    entrant: str

    @property
    def result(self):
        if self.race.finish[self.seat] is not None:
            return f"P{self.race.order.index(self.seat)+1}"
        return self.race.reasons[self.seat] or "Retired"


@dataclass(frozen=True)
class SeasonFile:
    year: int
    season: object

    @property
    def records(self):
        return self.season.records

    @property
    def register(self):
        return self.season.register

    @property
    def complete(self):
        return self.season.complete

    def standings(self, teams=False):
        return self.season.standings(teams)


def seasons(c):
    return [SeasonFile(year, season) for year, season in
            enumerate([*(y.season for y in c.history), c.season], FIRST)]


def staff_rolls(c):
    archive = c.world.archive.staff
    known = {roll.year for roll in archive}
    older = [StaffRoll(s.year, len(s.records), staff_postings(s.season, s.register.teams[:3]))
             for s in seasons(c) if s.register and s.year < c.year and s.year not in known]
    live = staff_postings(c.season, c.teams) if c.world.founded else []
    if live and (not archive or archive[-1].people != live or archive[-1].year != c.year):
        return [*older, *archive, StaffRoll(c.year, len(c.season.records), live)]
    return [*older, *archive]


def meeting_starts(c, s, n):
    race = s.records[n-1]
    frame_ids = c.world.chassis.starts[(s.year-FIRST)*ROUNDS + n-1]
    reg = s.register
    return [Start(s.year, n, race, i, frame_ids[i], reg.names[race.entry.people[i]],
                  reg.teams[race.entry.owners[i]]) for i in range(6)]


def starts(c, *, frame=None, driver=None, team=None):
    for s in seasons(c):
        reg = s.register
        offset = (s.year-FIRST)*ROUNDS
        for n, race in enumerate(s.records, 1):
            ids = c.world.chassis.starts[offset+n-1]
            for i, uid in enumerate(ids):
                if (frame is not None and frame != uid) or not started(race, i):
                    continue
                name = reg.names[race.entry.people[i]]
                entrant = reg.teams[race.entry.owners[i]]
                if (driver is None or driver == name) and (team is None or team == entrant):
                    yield Start(s.year, n, race, i, uid, name, entrant)


def first_win(c):
    return next((p for p in starts(c, team=c.teams[0]) if p.race.winner == p.seat), None)


def course_records(c, track):
    """Official fastest qualifying and race laps for each homologated layout."""
    records = {}
    for s in seasons(c):
        for n, race in enumerate(s.records, 1):
            if race.track != track:
                continue
            current = records.setdefault(s.register.layouts.get(track, 0), [None, None])
            candidates = [(race.pole, race.qualifying[race.pole]) if race.pole is not None else None,
                          race.fastest]
            for i, statistic in enumerate(candidates):
                if statistic and statistic[1] < (current[i][1] if current[i] else inf):
                    seat, time = statistic
                    current[i] = (meeting_starts(c, s, n)[seat], time)
    return records


def render(b, s, page):
    from .archive_pages import render as draw

    draw(b, s, page)


def action(b, cmd, page):
    from .archive_pages import action as choose

    choose(b, cmd, page)
