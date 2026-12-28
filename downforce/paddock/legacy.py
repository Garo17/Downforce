"""The principal's goals and the record of the whole constructor, including guests.

Results are read from the official classifications at review time. An upheld protest therefore
changes the retrospective exactly as it changes the championship.
"""

from dataclasses import dataclass, field

from .records import require
from .ruleset import AMBITIONS

FIRST = 1967
LAST = 1999
# Default targets for the founding charter. The principal can amend these later.
DEFAULTS = (1, 1, 1, 5, 30, 10, 3)
GOALS = (
    "Win the constructors’ title while holding more than half the shares.",
    "Win Grands Prix in your own car with an engine built in your workshop.",
    "Bring drivers from a junior team you backed to the GP1 drivers’ title in your car.",
    "Fund investigations, secure safer restarts or help pass crash protection rules.",
    "Keep a controlling stake at consecutive season finales.",
    "Win Grands Prix as a constructor, including wins by your guest cars.",
    "Be the first team in GP1 to develop a new engineering concept.",
)


@dataclass
class Legacy:
    """Keep only facts that cannot be recovered from the race and financial ledgers."""

    target: int = 1
    holdings: list[int] = field(default_factory=list)
    own_engine: list[int] = field(default_factory=list)
    retired: bool = False

    def validate(self):
        require(1 <= self.target <= 999)
        require(all(10 <= n <= 100 and n % 5 == 0 for n in self.holdings))

    def validate_career(self, c):
        require(len(self.holdings) == len(c.history) + int(c.season.complete))
        require(self.own_engine == sorted(set(self.own_engine)))
        require(all(FIRST <= y < FIRST+len(self.holdings) for y in self.own_engine))
        if self.retired:
            require(c.year >= LAST and c.season.complete and c.world.founded)
            require(all(case.stage == 3 for case in c.world.tribunal.cases))
            require(all(case.state != "Pending" for case in c.world.contracts.claims))

    def finale(self, c):
        # The title belongs to the owner at the flag, before winter share trading.
        self.holdings.append(c.world.treasury.founder)
        if c.world.motors.mode == "In-house":
            self.own_engine.append(c.year)

    def choose(self, c, ambition, target):
        require(not self.retired and 0 <= ambition < len(AMBITIONS) and 1 <= target <= 999)
        c.world.ambition = ambition
        self.target = target
        note = f"{c.year}   Principal’s objective   /   {AMBITIONS[ambition]}   × {target}"
        c.journal.append(note)
        return note


@dataclass
class Report:
    rounds: int = 0
    seasons: int = 0
    wins: int = 0
    podiums: int = 0
    poles: int = 0
    engine_wins: int = 0
    positions: list[int] = field(default_factory=list)
    teams: list[int] = field(default_factory=list)
    drivers: list[str] = field(default_factory=list)
    graduates: list[str] = field(default_factory=list)
    independent: int = 0
    best_run: int = 0
    patents: int = 0
    firsts: int = 0
    winning_designs: int = 0
    protection: int = 0
    support: int = 0
    injuries: int = 0
    cash: int = 0
    first_win: str = ""
    pending: int = 0

    @property
    def progress(self):
        return (self.independent, self.engine_wins, len(self.graduates), self.protection,
                self.best_run, self.wins, self.firsts)

def assess(c):
    w = c.world
    book = w.legacy
    out = Report()
    run = 0
    years = [*(row.season for row in c.history), c.season]
    for year, season in enumerate(years, FIRST):
        out.rounds += len(season.records)
        reg = season.register
        factory = year in book.own_engine or (year == c.year and w.motors.mode == "In-house")
        for n, race in enumerate(season.records, 1):
            owners = race.entry.owners
            out.podiums += sum(owners[i] == 0 and race.finish[i] is not None for i in race.order[:3])
            out.poles += int(race.pole is not None and owners[race.pole] == 0)
            if race.winner is not None and owners[race.winner] == 0:
                out.wins += 1
                out.engine_wins += int(factory)
                if not out.first_win:
                    driver = reg.names[race.entry.people[race.winner]]
                    out.first_win = f"{year}   {race.track.replace('_',' ')}   /   {driver}"
        if not season.complete:
            continue
        out.seasons += 1
        independent = book.holdings[year-FIRST] > 50
        run = run + 1 if independent else 0
        out.best_run = max(out.best_run, run)
        position = next(i for i, row in enumerate(season.standings(True), 1) if row.index == 0)
        out.positions.append(position)
        if position == 1:
            out.teams.append(year)
            out.independent += int(independent)
        champion = season.standings()[0].index
        if any(team == 0 and person == champion for r in season.records
               for team, person in zip(r.entry.owners, r.entry.people, strict=True)):
            name = reg.names[champion]
            out.drivers.append(name)
            if name in w.academy.proteges and name not in out.graduates:
                out.graduates.append(name)
    patents = [p for p in w.innovation.patents if p.developer == c.teams[0]]
    out.patents = len(patents)
    out.firsts = sum(p.first for p in patents)
    out.winning_designs = sum(p.wins > 0 for p in patents)
    out.protection = w.safety.credits
    out.support = sum(p.carried and p.vote > 0 and p.rule == "Crash protection" for p in w.federation.motions)
    for case in w.safety.cases:
        if case.report.medical:
            i, n = divmod(case.date-1, 12)
            out.injuries += int(years[i].records[n].entry.owners[case.report.car] == 0)
    bank = w.treasury
    out.cash = c.funds - c.due + bank.reserve - bank.debt - bank.arrears
    out.pending = sum(q.stage < 3 for q in w.tribunal.cases)
    return out
