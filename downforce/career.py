"""A private two-car constructor, annual contracts and a shared engineering budget.

All sums use whole thousands of pounds. A seat belongs to one driver for a
whole championship. The archive keeps that year's line-up beside its results.
"""

import json
import random
import re
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from . import engine_lab, mechanics, strategists, technical
from .championship import CALENDAR, Season, _replace
from .engine_pool import BUDGET
from .engineering import Design, modified, with_prototypes
from .factory import DEPARTMENTS as FACTORY_TEAMS
from .factory import GROUPS, PRODUCTION, STUDIES, TUB, UNITS, Factory, Job, label
from .ground_effect import BAN as FLAT_BOTTOM
from .ground_effect import DEBUT as FIRST_FLOOR
from .ground_effect import RIDES, FloorGrid
from .market import Market
from .materials import Materials
from .personnel import Staff
from .production import Stores, distance_readings
from .research import Research
from .suppliers import lookup, rivals
from .suspension import check_pair, minimum_height
from .technology import BARE, PROJECTS, Programme, decode_rounds, encode_grid
from .tunnel import TunnelLog
from .turbo_era import EraGrid, rules

FIRST, LAST = 1967, 1999
DEPARTMENTS = technical.PARTS
# Opening funds, then the initial engine, chassis and durability programmes.
ORIGINS = (
    ("Privateer", 345, (0, 0, 0)),
    ("Coachbuilder", 290, (0, 2, 0)),
    ("Engine works", 280, (2, 0, 1)),
)
PRIZES = (90, 55, 30)
SPONSOR = 240
CARRY_LIMIT = 100
VACANCY = 20
STANDARD = (None, None, None)
NAMES = (
    "Halden",
    "Orsin",
    "Lynx",
    "Verdi",
    "Merle",
    "Argo",
    "Quill",
    "Atla",
    "Osprey",
    "Mistral",
    "Kestel",
    "Neris",
    "Doran",
    "Corvo",
    "Renaud",
    "Bex",
)


def _check(ok, reason="Invalid career data."):
    if not ok:
        raise ValueError(reason)


def _int(n, lo=0, hi=100000):
    return type(n) is int and lo <= n <= hi


def _name(name):
    return (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 &'.,-]{1,13}", name)
        and name == name.strip()
    )


def _teams(rng, team):
    rivals = [f"{n} {rng.choice(('GP', 'Racing', 'Sport', 'Corse'))}" for n in NAMES]
    return (team, *rng.sample([n for n in rivals if n.lower() != team.lower()], 2))


def _designs(rows):
    _check(isinstance(rows, list) and len(rows) == 3)
    _check(
        all(set(row) == set(DEPARTMENTS) and all(_int(x, 0, 8) for x in row.values()) for row in rows)
    )
    return [Design(**row) for row in rows]


def _turbo_history(year, rows, count):
    """None marks a result from a save that did not record engines."""
    _check(isinstance(rows, list) and len(rows) == count)
    known = False
    for value in rows:
        if value is None:
            _check(not known)
        else:
            EraGrid(min(year, LAST), value)
            known = True
    return rows


def _read_suppliers(obj, season, year, turbo_rounds):
    if "suppliers" not in obj:
        return STANDARD
    keys = obj["suppliers"]
    _check(isinstance(keys, list) and len(keys) == 3 and all(type(k) is str for k in keys))
    year = min(year, LAST)
    _check(tuple(keys[1:]) == rivals(year, season.seed))
    supplier = lookup(year, keys[0])
    _check(all(t is supplier.turbo for t in turbo_rounds))
    _check("engine_stock" in obj["season"])
    return tuple(keys)


def _ground_history(year, obj, count):
    """Round entries before the first recorded floor stay unknown."""
    if "ground_rounds" not in obj:
        return [None] * count
    rows = obj["ground_rounds"]
    _check(FIRST_FLOOR <= year <= FLAT_BOTTOM and isinstance(rows, list) and len(rows) == count)
    result = []
    for row in rows:
        if row is None:
            _check(not result or result[-1] is None)
            result.append(None)
        else:
            floor = FloorGrid.from_dict(row)
            _check(floor.year == year)
            result.append(floor)
    return result


def _encode_floors(rounds):
    return [floor.to_dict() if floor else None for floor in rounds]


def _check_suspension(season, year):
    # Career years are stored in the market and archive, outside Season.
    ground = FloorGrid(min(year, LAST), False)
    check_pair(season.suspension, ground)
    for result in season.records:
        check_pair(result.suspension, ground)


def _raise_axles(setup, floor):
    if setup is None:
        return None
    limit = minimum_height(floor)
    return replace(
        setup,
        front=replace(setup.front, height=max(setup.front.height, limit)),
        rear=replace(setup.rear, height=max(setup.rear.height, limit)),
    )


@dataclass(frozen=True)
class Year:
    season: Season
    names: tuple
    contracts: tuple
    designs: tuple
    prize: int
    balance: int
    journal: tuple
    fitments: tuple
    turbo_rounds: tuple
    ground_rounds: tuple
    supplier_keys: tuple = STANDARD
    laboratory: dict | None = None

    @property
    def champion(self):
        names = self.season.register.names if self.season.register else self.names
        return names[self.season.standings()[0].index]

    @property
    def constructor(self):
        return self.season.standings(True)[0].index

    def to_dict(self):
        data = {
            "season": self.season.to_dict(),
            "names": self.names,
            "contracts": self.contracts,
            "designs": [asdict(d) for d in self.designs],
            "prize": self.prize,
            "balance": self.balance,
            "journal": self.journal,
            "fitments": [encode_grid(row) for row in self.fitments],
            "turbo_rounds": self.turbo_rounds,
        }
        if any(self.ground_rounds):
            data["ground_rounds"] = _encode_floors(self.ground_rounds)
        if self.supplier_keys != STANDARD:
            data["suppliers"] = list(self.supplier_keys)
        if self.laboratory:
            data["engine_lab"] = self.laboratory
        return data

    @classmethod
    def from_dict(cls, obj, year, version):
        s = Season.from_dict(obj["season"], career_year=year)
        _check_suspension(s, year)
        names = tuple(obj["names"])
        deals = tuple(obj["contracts"])
        _check(s.complete and len(names) == len(set(names)) == len(deals) == 6)
        _check(all(isinstance(n, str) and 0 < len(n) <= 32 for n in names))
        _check(
            all(
                isinstance(d, dict) and all(_int(d[k]) for k in ("driver", "years", "salary", "bonus"))
                for d in deals
            )
        )
        _check(obj["prize"] in PRIZES and _int(obj["balance"]))
        _check(all(isinstance(line, str) for line in obj["journal"]))
        designs = tuple(_designs(obj["designs"]))
        keys = _read_suppliers(obj, s, year, obj.get("turbo_rounds", ()))
        last = obj["turbo_rounds"][-1] if version >= 3 else None
        era = EraGrid(min(year, LAST), last if type(last) is bool else rules(min(year, LAST)).mandatory, keys)
        _check("engine_lab" not in obj or "engine_stock" in obj["season"])
        lab = engine_lab.EngineLab.read(obj.get("engine_lab"), era, designs[0], s)
        return cls(
            s,
            names,
            deals,
            designs,
            obj["prize"],
            obj["balance"],
            tuple(obj["journal"]),
            (BARE,) * len(CALENDAR)
            if version == 1
            else tuple(decode_rounds(obj["fitments"], year, len(CALENDAR))),
            (None,) * len(CALENDAR)
            if version < 3
            else tuple(_turbo_history(year, obj["turbo_rounds"], len(CALENDAR))),
            tuple(_ground_history(year, obj, len(CALENDAR))),
            keys,
            lab.to_dict() if lab.tests else None,
        )


class Career:
    def __init__(
        self, seed, name="Meridian", paint=0, origin=0, laps=3, weather="random", reliability="normal"
    ):
        name = name.strip()
        _check(_name(name), "Use 2 to 14 characters. Start the team name with a letter or number.")
        _check(_int(seed, 0, 2**32 - 1) and _int(paint, 0, 3) and _int(origin, 0, len(ORIGINS) - 1))
        self.seed = seed
        self.paint = paint
        self.origin = origin
        self.market = Market(seed)
        self.world = None
        self.aero = Programme()
        self.turbo = False
        self.lab = engine_lab.EngineLab()
        self.supplier_keys = STANDARD
        self.workshop_credit = 0
        self.turbo_rounds = []
        self.ground = FloorGrid(self.formula_year, False)
        self.ground_rounds = []
        rng = random.Random(seed ^ 8181)
        self.teams = _teams(rng, name)
        self.funds = ORIGINS[origin][1]
        self.designs = [
            Design(*ORIGINS[origin][2]),
            Design(2, 1, rng.randrange(2)),
            Design(1, 2, rng.randrange(2)),
        ]
        self.journal = [f"Founding capital   +£{self.funds}k"]
        self.factory = Factory()
        self.parts = Stores.start()
        self.materials = Materials()
        self.research = Research()
        self.tunnel = TunnelLog()
        self.history = []
        self.recovered = False
        self._legacy_copy = None
        self.season = Season(seed, laps, weather, reliability, career_year=self.year)
        self.staff.bind(self.market)

    def start_campaign(self, home=None, *, base=0, ambition=0, ironman=False, config=None):
        from .paddock.world import World

        _check(self.world is None, "This career already has a campaign.")
        self.world = World.create(self, home, base=base, ambition=ambition, ironman=ironman, config=config)
        self._bind()

    @property
    def year(self):
        return self.market.year

    @property
    def winter(self):
        return not self.market.locked

    @property
    def retired(self):
        return bool(self.world and self.world.legacy.retired)

    @property
    def formula_year(self):
        """After 1999 the last historical power unit is the base for campaign regulations."""
        return min(self.year, LAST)

    @property
    def era(self):
        override = self.world.refuelling(self) if self.world else None
        return EraGrid(self.formula_year, self.turbo, self.supplier_keys, override)

    @property
    def supplier(self):
        key = self.supplier_keys[0]
        return lookup(self.formula_year, key) if key else None

    @property
    def stock(self):
        return self.season.stock

    def test_engine(self, tune, mode=1):
        return self.lab.run(self, tune, mode)

    def commission_engine(self, test):
        self.lab.commission(self, test)

    def fit_spec(self, i, j, revision):
        self.lab.fit(self, i, j, revision)

    def _factory_open(self):
        _check(not self.season.complete, "The season is over. Open a new year first.")
        _check(self.season.checkpoint is None, "Finish the current weekend first.")

    def sign_supplier(self, key, *, arrangement=None):
        """One pre-season agreement supplies both cars for the entire calendar."""
        self._factory_open()
        _check(not self.season.records, "The supplier market reopens next winter.")
        _check(not self.supplier, "Both cars are under contract until winter.")
        _check(not engine_lab.lab_locked(self), "The new specification requires this engine until winter.")
        _check(isinstance(key, str) and key, "Choose a supplier.")
        deal = lookup(self.formula_year, key)
        fee = deal.fee
        if self.world:
            department = self.world.motors
            _check(department.mode == "Standard", "Power-unit programme already signed.")
            if arrangement is not None:
                mode, fee = arrangement
                _check(mode in ("Buy", "Lease", "Works") and _int(fee, 1, 240))
        _check(fee <= self.available, "Insufficient funds after contract reserves.")
        keys = (key, *rivals(self.formula_year, self.season.seed))
        EraGrid(self.formula_year, deal.turbo, keys)
        self.turbo, self.supplier_keys = deal.turbo, keys
        self.funds -= fee
        if self.world:
            department.mode = arrangement[0] if arrangement else "Works" if deal.works else "Buy"
            department.contribution = fee
            if not arrangement:
                department.contracts.append(f"{self.year}   {deal.name}   {department.mode}   £{fee}k")
        for i, supplier_key in enumerate(keys):
            offer = lookup(self.formula_year, supplier_key)
            terms = "works" if offer.works else "customer"
            cost = "" if i else f"   -£{fee}k"
            self.journal.append(
                f"{self.teams[i]}   {offer.name} {offer.layout}   {terms}   {self.year}{cost}"
            )
        self._bind()

    def order_engine(self, i, j, kind):
        self._factory_open()
        _check(self.supplier or self.season.records, "Choose a supplier or run round one first.")
        price, days = self.stock.quote(i, j, kind, self.supplier)
        _check(price <= self.available, "Insufficient funds after contract reserves.")
        serial = self.stock.pool.units[i][j].serial
        self.stock.order(i, j, kind, self.supplier)
        self.funds -= price
        self.journal.append(f"{serial}   {kind}   Day {self.stock.day + days}   -£{price}k")
        self._bind()

    def exchange_engines(self, i, j, other_j):
        self._factory_open()
        _check(self.supplier or self.season.records, "Choose a supplier or run round one first.")
        self.stock.exchange(i, j, other_j)
        a, b = self.stock.pool.units[i][j], self.stock.pool.units[1 - i][other_j]
        self.journal.append(f"Exchange   {a.serial} to 0{7 + i}   {b.serial} to 0{8 - i}")

    def _workshop_charge(self, gp):
        # The career ledger uses £1k blocks. Keep the unused pounds available
        # on the next weekend, so two £1,200 swaps cost precisely £2,400.
        if not self.supplier or getattr(gp, "engines", None) is None:
            return 0, self.workshop_credit
        spent = self.season.workshop_limit - gp.engines.funds[0]
        charge = (spent - self.workshop_credit + 999) // 1000
        _check(0 <= charge <= self.available, "Workshop spend exceeds the team budget.")
        return charge, self.workshop_credit + charge * 1000 - spent

    @property
    def suspension(self):
        return self.season.suspension

    def set_suspension(self, pair):
        # The constructor can also make a selection in winter, before its
        # season has a registered engine and floor combination.
        check_pair(pair, self.ground)
        self.season.set_suspension(pair)

    @property
    def brake_setup(self):
        return self.season.brake_setup

    def set_brake_setup(self, pair):
        self.season.set_brake_setup(pair)

    @property
    def gear_setup(self):
        return self.season.gear_setup

    def set_gear_setup(self, pair):
        self.season.set_gear_setup(pair)

    def set_turbo(self, turbo):
        """Register the same power unit for both cars from the next weekend."""
        _check(not self.season.complete, "Finish the year before changing engines.")
        _check(self.season.checkpoint is None, "Finish the current weekend before changing engines.")
        EraGrid(self.formula_year, turbo)
        if self.turbo != turbo:
            _check(not self.supplier, "The engine contract fixes the formula until winter.")
            _check(not engine_lab.lab_locked(self), "The new specification fixes induction until winter.")
            self.turbo = turbo
            unit = "1.5 L turbo" if turbo else "Naturally aspirated engine"
            self.journal.append(f"R{len(self.season.records) + 1:02}   {unit} selected for both cars")
            self._bind()

    def set_ground(self, tunnels, ride=(1, 1)):
        """Choose one underbody design with independent ride heights for the two cars."""
        _check(not self.season.complete, "Finish the year before changing floors.")
        _check(self.season.checkpoint is None, "Finish the current weekend before changing floors.")
        ground = FloorGrid(self.formula_year, tunnels, ride)
        if self.ground != ground:
            self.ground = ground
            choice = "Conventional floors"
            if tunnels:
                choice = f"Ground effect   07 {RIDES[ride[0]]}   08 {RIDES[ride[1]]}"
            self.journal.append(f"R{len(self.season.records) + 1:02}   {choice}")
            self._bind()

    @property
    def reserved(self):
        return self.factory.overhead + self.market.reserve + VACANCY * self.market.seats[:2].count(None)

    @property
    def available(self):
        return self.funds - self.reserved

    @property
    def due(self):
        # Salaries and bonuses actually earned so far, including discarded wins.
        wins = {r.index: r.wins for r in self.season.standings()}
        return self.factory.overhead + sum(
            d.salary + wins[i] * d.bonus for i, d in enumerate(self.market.seats[:2]) if d
        )

    @property
    def position(self):
        return next(i for i, row in enumerate(self.season.standings(True)) if row.index == 0) + 1

    @property
    def can_simulate(self):
        return not self.winter and not self.season.complete and self.season.checkpoint is None

    def roster(self):
        """Include current starts in the dossiers without banking them twice at rollover."""
        drivers = {d.id: d for d in self.market.active}
        if self.season.records and not self.market.finished:
            for rank, row in enumerate(self.season.standings()):
                reg = self.season.register
                uid = reg.drivers[row.index] if reg else self.market.seats[row.index].driver
                if uid not in drivers:
                    continue
                d = drivers[uid]
                drivers[d.id] = replace(
                    d,
                    starts=d.starts + getattr(row, "starts", len(self.season.records)),
                    wins=d.wins + row.wins,
                    podiums=d.podiums + row.podiums,
                    titles=d.titles + int(self.season.complete and rank == 0),
                    poles=d.poles + row.poles,
                    points=d.points + row.points,
                    fastest=d.fastest + row.fastest,
                    retirements=d.retirements + row.retirements,
                )
        return drivers

    def balance_after(self, seat, quote):
        free = VACANCY if self.market.seats[1 - seat] is None else 0
        cost = self.factory.overhead + quote.reserve + free
        return self.funds - quote.fee - cost

    def future_issue(self, seat, q, years):
        if self.factory.overhead and years > 1 and (self.year < LAST or self.world):
            other = self.market.seats[1 - seat]
            reserve = q.reserve - (other.reserve if other else 0)
            future = other.reserve if other and other.years > 1 else 45
            if self.factory.overhead + reserve + future > SPONSOR + min(PRIZES):
                return "Shorten the deal to cover next year's payroll."
        return ""

    def driver_quote(self, seat, driver, salary, bonus, years, *, clauses=None):
        if self.world:
            contracts = self.world.contracts
            schedule = clauses if clauses is not None else contracts.terms_for(seat, driver)
            return contracts.quote(self, seat, driver, salary, bonus, years, schedule)
        return self.market.quote(seat, driver, salary, bonus, years)

    def sign(self, seat, driver, salary, bonus, years, *, clauses=None):
        _check(self.winter, "The grid is locked until winter.")
        _check(self.world is None or self.world.founded, "Complete the historical seasons first.")
        terms = seat, driver, salary, bonus, years
        q = self.driver_quote(*terms, clauses=clauses)
        _check(q.accepted, q.message)
        _check(
            self.balance_after(seat, q) >= 0, "Insufficient funds after reserving wages and bonuses."
        )
        issue = self.future_issue(seat, q, years)
        _check(not issue, issue)
        self.market._accept(*terms, q)
        if self.world:
            registry = self.world.contracts
            registry.sign(self, seat, clauses if clauses is not None else registry.terms_for(seat, driver))
        self.staff.bind(self.market)
        self.funds -= q.fee
        name = self.market.drivers[driver].name
        self.journal.append(
            f"0{7 + seat}   {name}   £{salary}k / yr   £{bonus}k / win   {years} yr   Fees £{q.fee}k"
        )
        return q

    @property
    def mechanics(self):
        return self.season.mechanics

    def crew_issue(self, job=None):
        if self.season.complete:
            return "The crew returns in winter."
        if self.season.checkpoint is not None:
            return "Finish the race weekend first."
        if job is not None:
            if job not in mechanics.COSTS:
                return "Unknown crew session."
            if self.mechanics.trained:
                return "Session used. Race before training again."
            if mechanics.COSTS[job] > self.available:
                return "Insufficient funds after driver reserves."
        return ""

    def swap_mechanics(self, i, j):
        issue = self.crew_issue()
        _check(not issue, issue)
        self.mechanics.change(i, j)

    def train_crew(self, job):
        issue = self.crew_issue(job)
        _check(not issue, issue)
        cost = mechanics.COSTS[job]
        self.mechanics.train(job)
        self.funds -= cost
        self.journal.append(f"R{len(self.season.records)+1:02}   Pit crew {job}   £{cost}k")
        self._bind()

    @property
    def staff(self):
        return self.season.staff

    def staff_quote(self, i, uid, years):
        return self.staff.quote(self, i, uid, years)

    def hire_engineer(self, i, uid, years):
        self.staff.engage(self, i, uid, years)

    @property
    def technical(self):
        return self.season.technical[0]

    def technical_market(self, role):
        offers = technical.market(self.seed, self.year, self.technical, role)
        employed = {getattr(office, role).name for office in self.season.technical[1:]}
        return [offer for offer in offers if offer.person.name not in employed]

    def technical_issue(self, role, offer=None):
        if role not in technical.TITLES:
            return "Unknown technical role."
        if self.season.checkpoint is not None:
            return "Finish the current weekend first."
        if not self.winter or self.season.complete:
            return "Recruitment reopens in winter."
        if offer is not None:
            if offer not in self.technical_market(role):
                return "Select a current candidate for this post."
            if offer.fee > self.available:
                return "Insufficient funds after contract reserves."
        return ""

    def hire_technical(self, role, name):
        offer = next((x for x in self.technical_market(role) if x.person.name == name), None)
        _check(offer is not None, "Choose an available candidate.")
        issue = self.technical_issue(role, offer)
        _check(not issue, issue)
        self.season.technical[0] = self.technical.hire(offer.person)
        self.funds -= offer.fee
        self.journal.append(f"{technical.TITLES[role]}   {name}   -£{offer.fee}k")
        self._bind()

    @property
    def strategist_market(self):
        return strategists.market(self.seed, self.year, self.season.strategist)

    def strategist_issue(self, offer=None):
        if self.season.checkpoint is not None:
            return "Finish the current weekend before replacing the strategist."
        if not self.winter:
            return "Recruitment reopens in winter."
        if offer is not None and offer.fee > self.available:
            return "Insufficient funds after contract reserves."
        return ""

    def hire_strategist(self, name):
        offer = next((offer for offer in self.strategist_market if offer.strategist.name == name), None)
        _check(offer is not None, "Choose an available strategist.")
        issue = self.strategist_issue(offer)
        _check(not issue, issue)
        self.season.strategist = offer.strategist
        self.funds -= offer.fee
        self.journal.append(f"{name}   Race strategist   Recruitment -£{offer.fee}k")
        self._bind()

    def staff_swap_issue(self):
        if self.season.complete:
            return "Reassign engineers in winter."
        if self.season.checkpoint is not None:
            return "Finish the current weekend before reassigning engineers."
        return ""

    def swap_engineers(self):
        issue = self.staff_swap_issue()
        _check(not issue, issue)
        self.staff.seats.reverse()
        a, b = self.staff.engineers
        self.journal.append(f"Assignments   07 {a.name}   /   08 {b.name}")

    def build_pair(self):
        return tuple(self.materials.effect(i, mod) for i, mod in enumerate(self.research.pair(self)))

    def design_for(self, seat):
        return modified(self.designs[0], self.build_pair()[seat])

    def _bind(self):
        self.staff.bind(self.market)
        self.season.workshop_limit = (
            min(BUDGET, self.available * 1000 + self.workshop_credit) if self.supplier else BUDGET
        )
        self.season.team_terms = None if self.winter else (
            self.market.leader, tuple(d.salary for d in self.market.seats[:2])
        )
        self.season.grid_options = (
            {}
            if self.winter
            else {
                "field": self.market.entries, "teams": self.teams,
                "designs": (with_prototypes(self.designs[0], self.build_pair()), *self.designs[1:]),
            }
        )
        if not self.winter:
            hardware = self.parts.lineup(self)
            if hardware is not None:
                self.season.grid_options["hardware"] = hardware
        if not self.winter and self.year >= 1968:
            self.season.grid_options["wings"] = self.aero.wings
        if not self.winter:
            self.season.grid_options["era"] = self.era
            if FIRST_FLOOR <= self.year <= FLAT_BOTTOM:
                self.season.grid_options["ground"] = self.ground
        if self.world:
            self.world.bind(self)

    def register(self):
        _check(self.winter, "The season is already underway.")
        _check(all(self.market.seats[:2]), "Sign drivers for both seats before registering.")
        _check(self.available >= 0, "Insufficient funds.")
        self.market.lock()
        self.staff.register(self)
        if self.world:
            self.world.register(self)
        if self.history:
            from . import politics, relationships
            from .psychology import winter

            self.season.driver_form = winter(self.history[-1], self.market.entries)
            self.season.relationship_setup = relationships.winter(self.history, self.market.seats)
            self.season.politics_setup = politics.winter(self.history[-1], self.market.seats)
        self._bind()

    @property
    def first_order(self):
        return min(self.factory.jobs, key=self.factory.eta, default=None)

    @property
    def pending(self):
        # Older books display one order with a zero-based fit round.
        job = self.first_order
        return (job.part, len(self.season.records) + self.factory.eta(job)) if job else None

    @property
    def build_quote(self):
        job = self.first_order
        return job.quote if job else None

    def due_round(self, part):
        job = self.factory.active(GROUPS[part][0])
        if job and job.part != part and not (part in PROJECTS and job.part in PROJECTS):
            return None
        return len(self.season.records) + 1 + self.factory.eta(job) if job else None

    def project_rounds(self, part, rounds):
        return 0 if self.winter else self.factory.duration(part, UNITS * rounds)

    def project_issue(self, part, rounds):
        if any(self.factory.active(i) for i in GROUPS[part]):
            return "The workshop is occupied in this department."
        if len(self.factory.jobs) >= self.factory.slots:
            return "The workshop is occupied. Expand the design office in winter."
        if len(self.season.records) + self.project_rounds(part, rounds) >= len(CALENDAR):
            return "No time left to build and race a new part."
        return ""

    def schedule_project(self, part, rounds, proposal=None):
        self.factory.jobs.append(Job(part, UNITS * rounds, quote=proposal,
                                     office=self.technical if proposal else None))

    def factory_status(self, i):
        job = self.factory.active(i)
        if not job:
            return "Idle"
        return f"{label(job.part)}  {job.done * 100 // job.work}%  R{self.due_round(job.part):02}"

    def _factory_change(self, kind, index, grade, target):
        trial, plan = self.factory.proposal(kind, index, grade, target, self.year)
        issue = plan.issue
        if self.season.complete:
            issue = "Finish the year to reopen the factory."
        elif self.season.checkpoint is not None:
            issue = "Finish the current weekend first."
        elif not self.winter and kind != "move":
            issue = "Hiring, dismissals and upgrades reopen in winter."
        elif not issue and plan.cost + trial.overhead - self.factory.overhead > self.available:
            issue = "Insufficient funds after contract and factory reserves."
        elif not issue and trial.overhead > self.factory.overhead and (self.year < LAST or self.world):
            # Avoid committing the next winter's entire guaranteed budget.
            locked = sum(d.reserve if d and d.years > 1 else 45 for d in self.market.seats[:2])
            if trial.overhead + locked > SPONSOR + min(PRIZES):
                issue = "Annual cost exceeds next season's guaranteed budget."
        changes = []
        for job in self.factory.jobs:
            due = self.due_round(job.part)
            revised = len(self.season.records) + trial.eta(job) + 1
            if due != revised:
                changes.append(f"{label(job.part)} R{due:02} > R{revised:02}")
            if not issue and revised > len(CALENDAR):
                issue = "Transfer would push an order beyond the last race."
        if not issue and not changes and kind in ("hire", "dismiss"):
            changes.append(f"{FACTORY_TEAMS[index]} output {self.factory.rate(index)}% > {trial.rate(index)}%")
        return trial, replace(plan, issue=issue, forecast="   /   ".join(changes))

    def factory_plan(self, kind, index, grade=0, target=0):
        return self._factory_change(kind, index, grade, target)[1]

    def manage_factory(self, kind, index, grade=0, target=0):
        trial, plan = self._factory_change(kind, index, grade, target)
        _check(not plan.issue, plan.issue)
        self.factory = trial
        self.funds -= plan.cost
        event = f"{plan.title}   {plan.detail}"
        if plan.cost:
            event += f"   -£{plan.cost}k"
        self.journal.append(event)
        if plan.forecast:
            self.journal.append(f"Revised delivery   {plan.forecast}")
        self._bind()

    def quote(self, part, method="standard"):
        return technical.quote(self.technical, self.designs[0], self.year, part, method, self.winter)

    def price(self, part, method="standard"):
        return self.quote(part, method).cost

    def blockers(self, part, method="standard"):
        proposal = self.quote(part, method)
        if self.season.complete:
            return "Finish the year to reopen the works."
        if self.season.checkpoint is not None:
            return "Finish the current weekend before changing the car."
        issue = self.project_issue(part, proposal.rounds)
        if issue:
            return issue
        if method == "fast" and self.winter:
            return "Winter builds already fit before the first race."
        if method == "fast" and self.project_rounds(part, 2) == 1:
            return "Standard delivery is just as quick with this workforce."
        if getattr(self.designs[0], part) >= 8:
            return "This design is at its limit."
        if getattr(self.designs[0], part) + proposal.levels > 8:
            return "Only one level remains. Choose a single step."
        if proposal.cost > self.available:
            return "Insufficient funds after contract reserves."
        return ""

    def _improve(self, i, part):
        d = self.designs[i]
        self.designs[i] = replace(d, **{part: min(8, getattr(d, part) + 1)})

    def _fit_upgrade(self, proposal):
        for _ in range(proposal.levels):
            self._improve(0, proposal.part)
        self.season.technical[0] = self.technical.complete()

    def develop(self, part, method="standard"):
        reason = self.blockers(part, method)
        _check(not reason, reason)
        proposal = self.quote(part, method)
        self.funds -= proposal.cost
        if self.winter:
            self._fit_upgrade(proposal)
            self.factory.complete(part)
            status = "Winter fit"
        else:
            self.schedule_project(part, proposal.rounds, proposal)
            status = f"Ready R{self.due_round(part):02}"
        self.journal.append(
            f"{part.title()}   {technical.METHODS[method]}   {status}   -£{proposal.cost}k"
        )
        self._bind()

    def record(self, gp, qualifying):
        _check(not self.winter and qualifying is not None, "Qualifying is required.")
        _check(
            all(getattr(run, "wings", self.aero.wings) == self.aero.wings for run in (gp, qualifying)),
            "The wings must match the registered configuration.",
        )
        options = self.season.race_options()
        era = options.get("era")
        _check(
            all(getattr(run, "era", era) == era for run in (gp, qualifying)),
            "The engines must match the registered configuration.",
        )
        ground = options.get("ground")
        _check(
            all(getattr(run, "ground", ground) == ground for run in (gp, qualifying)),
            "The floors must match the registered configuration.",
        )
        designs = options["designs"]
        _check(
            all(getattr(run, "designs", designs) == designs for run in (gp, qualifying)),
            "The prototypes must match the registered cars.",
        )
        hardware = options.get("hardware")
        _check(
            all(getattr(run, "hardware", hardware) == hardware for run in (gp, qualifying)),
            "The parts must match the registered cars.",
        )
        distance = distance_readings(self, gp)
        bill, credit = self._workshop_charge(gp)
        result = self.season.record(gp, qualifying)
        if getattr(gp, "crews", None):
            for stop in gp.crews[0].history:
                if stop.revealed:
                    self.journal.append(f"R{len(self.season.records):02}   0{7+stop.car}   {stop.mechanic}   "
                                        f"{stop.error} +{stop.delay:.1f}s")
        self.funds -= bill
        self.workshop_credit = credit
        if bill:
            self.journal.append(
                f"R{len(self.season.records):02}   Engine work   -£{bill}k   £{credit} credit"
            )
        self.turbo_rounds.append(era.turbo if era else None)
        self.ground_rounds.append(ground)
        drawing = (getattr(gp, "world_setup", None) or {}).get("engineering_brief")
        self.aero.finish_round(self, prototype=bool(drawing and drawing["drawing"]["stage"]))
        n = len(self.season.records)
        self.parts.finish(self, gp, distance)
        self.materials.finish(self, gp, distance)
        self.research.finish(self, result)
        self.lab.deliver(self)
        for job in self.factory.between():
            if job.part in PROJECTS:
                self.aero.deliver(self, job.part)
            elif job.part == TUB:
                self.materials.deliver(self)
            elif job.part in PRODUCTION:
                self.parts.deliver(self, PRODUCTION.index(job.part))
            elif job.part in STUDIES:
                self.research.deliver(self, STUDIES.index(job.part))
            else:
                self._fit_upgrade(job.quote)
                self.journal.append(
                    f"R{n + 1:02}   {job.part.title()} +{job.quote.levels} fitted to both cars"
                )
            self.factory.complete(job.part)
        if n in (4, 8):
            rng = random.Random(self.season.seed + n)
            for i in (1, 2):
                leaders = self.season.technical[i]
                part = leaders.priority(self.designs[i], rng)
                if part:
                    self._improve(i, part)
                    self.season.technical[i] = leaders.complete()
                    self.journal.append(
                        f"R{n + 1:02}   {self.teams[i]} introduced a new {part} package"
                    )
                engine_lab.rival_update(self, i, n)
        if self.world:
            self.world.finish(self, gp, result, qualifying)
        if self.year == LAST and self.season.complete and not self.world:
            self.market.advance(self.season)
        self._bind()
        return result

    def review(self):
        _check(self.season.complete, "Run every Grand Prix before closing the year.")
        return Year(
            self.season,
            tuple(e.name for e in self.market.entries),
            tuple(asdict(d) for d in self.market.seats),
            tuple(self.designs),
            PRIZES[min(len(PRIZES), self.position) - 1],
            self.funds - self.due,
            tuple(self.journal + self.market.news),
            tuple(self.aero.rounds),
            tuple(self.turbo_rounds),
            tuple(self.ground_rounds),
            self.supplier_keys,
            self.lab.to_dict() if self.lab.tests else None,
        )

    def retire(self):
        """Close the final results and accounts without starting another season."""
        _check(self.world and not self.retired and self.season.complete and self.year >= LAST,
               "Finish the 1999 season before retiring.")
        self.world.tribunal.settle(self)
        self.world.contracts.settle(self)
        self.world.federation.close(self, retire=True)
        self.world.legacy.retired = True
        self.journal.append(f"{self.year}   Principal retired. The team records are open for inspection.")

    def advance(self):
        _check(not self.retired, "This career is archived.")
        _check(self.year < LAST or self.world, "The career ends after 1999.")
        if self.world and self.season.complete:
            self.world.tribunal.settle(self)
            self.world.contracts.settle(self)
        year = self.review()
        if self.world:
            self.world.federation.close(self)
        self.market.advance(self.season, continuation=bool(self.world), world=self.world)
        self.history.append(year)
        self.factory.winter()
        self.research = Research()
        self.lab = engine_lab.EngineLab()
        self.supplier_keys = STANDARD
        self.workshop_credit = 0
        carry = min(year.balance, CARRY_LIMIT)
        self.funds = SPONSOR + year.prize + carry
        self.journal = [f"Sponsor +£{SPONSOR}k    Prize +£{year.prize}k    Carry +£{carry}k"]
        # A three-season design cycle forces occasional retooling.
        if (self.year - FIRST) % 3 == 0:
            self.designs = [
                Design(*(max(0, getattr(d, k) - 2) for k in DEPARTMENTS)) for d in self.designs
            ]
            self.journal.append(
                "New design cycle   All teams retool and lose up to two steps per department"
            )
        rng = random.Random(self.seed ^ self.year)
        offices = year.season.technical.copy()
        for i in (1, 2):
            part = offices[i].priority(self.designs[i], rng)
            if part:
                self._improve(i, part)
                offices[i] = offices[i].complete()
        self.season = Season(
            (self.seed + 100003 * len(self.history)) % 2**32,
            self.season.laps,
            self.season.weather,
            self.season.reliability,
            career_year=self.year,
        )
        self.season.mechanics = mechanics.Crew.read(year.season.mechanics.record())
        self.mechanics.between(winter=True)
        self.season.strategist = year.season.strategist
        self.season.technical = offices
        self.season.staff = Staff.read(year.season.staff.record())
        self.staff.winter(self, year)
        self.set_brake_setup(year.season.brake_setup)
        self.set_gear_setup(year.season.gear_setup)
        self.aero.new_year(self)
        self.parts = Stores.start(self.aero.stage)
        self.materials = Materials()
        law = rules(self.formula_year)
        self.turbo = law.mandatory or (law.allowed and self.turbo)
        self.turbo_rounds = []
        if law.allowed:
            kind = "1.5 L turbo" if self.turbo else "Naturally aspirated"
            self.journal.append(f"{self.year}   {kind} engines for both cars")
        news = {
            1977: "First 1.5 L turbo engines available. Choose your engine before the weekend.",
            1984: "Refuelling banned. Start with enough fuel to cover the race.",
            1986: "Turbo engines required for every entry.",
            1987: "3.5 L atmospheric engines return. Turbo manifold pressure capped at 4 bar.",
            1988: "Last turbo season. Manifold pressure capped at 2.5 bar and fuel at 150 L.",
            1989: "Turbo engines banned. Both cars switch to the 3.5 L atmospheric formula.",
        }
        if self.world and self.year == 1984 and self.world.refuelling(self):
            news[1984] = "The federation retains fuel stops under the current rules."
        if self.year in news:
            self.journal.append(f"{self.year}   {news[self.year]}")
        self.ground = (
            replace(self.ground, year=self.year)
            if self.year < FLAT_BOTTOM
            else FloorGrid(self.formula_year, False)
        )
        self.ground_rounds = []
        floor_news = {
            FIRST_FLOOR: "Ground effect available. Choose tunnels and ride heights before racing.",
            1978: "Sliding skirts help seal the tunnels over bumps.",
            1981: "Sliding skirts banned. Ride height must be at least 60 mm at rest.",
            1982: "Fixed skirts remain. A low car can choke its tunnels over bumps.",
            FLAT_BOTTOM: "Flat bottoms compulsory. All six cars lose their sidepod tunnels.",
        }
        if self.year in floor_news:
            self.journal.append(f"{self.year}   {floor_news[self.year]}")
        if year.season.suspension is not None:
            old = year.season.suspension
            pair = tuple(_raise_axles(setup, self.ground.floors[i]) for i, setup in enumerate(old))
            self.set_suspension(pair)
            if pair != old:
                self.journal.append("Ride heights raised to the new minimum. Spring and damper settings retained.")

        if self.world:
            self.world.open_season(self)
            self._bind()

    def to_dict(self):
        data = {
            "version": 3,
            "turbo": self.turbo,
            "turbo_rounds": self.turbo_rounds.copy(),
            "aero": self.aero.to_dict(),
            "seed": self.seed,
            "paint": self.paint,
            "origin": self.origin,
            "teams": self.teams,
            "funds": self.funds,
            "designs": [asdict(d) for d in self.designs],
            "journal": self.journal,
            "factory": self.factory.record(),
            "research": self.research.record(),
            "parts": self.parts.record(),
            "materials": self.materials.record(),
            "tunnel": self.tunnel.to_dict(),
            "pending": self.pending,
            "build_quote": asdict(self.build_quote) if self.build_quote else None,
            "market": self.market.to_dict(),
            "season": self.season.to_dict(),
            "history": [row.to_dict() for row in self.history],
        }
        if self.world:
            data["campaign"] = self.world.record()
        if self.supplier:
            data["suppliers"] = list(self.supplier_keys)
            data["workshop_credit"] = self.workshop_credit
        if self.lab.tests:
            data["engine_lab"] = self.lab.to_dict()
        if FIRST_FLOOR <= self.year <= FLAT_BOTTOM:
            data["ground"] = self.ground.to_dict()
            data["ground_rounds"] = _encode_floors(self.ground_rounds)
        return data

    @classmethod
    def _decode(cls, raw):
        try:
            obj = json.loads(raw)
            version = obj["version"]
            _check(type(version) is int and version in (1, 2, 3))
            legacy = version == 1
            teams = tuple(obj["teams"])
            _check(len(teams) == len(set(teams)) == 3 and all(_name(n) for n in teams))
            c = cls(obj["seed"], teams[0], obj["paint"], obj["origin"])
            if version < 3:
                label = "v0.9" if legacy else "v2"
                c._legacy_copy = (label, raw.encode("utf8") if isinstance(raw, str) else raw)
            c.teams = teams
            c.funds = obj["funds"]
            c.designs = _designs(obj["designs"])
            c.journal = obj["journal"]
            _check(isinstance(c.journal, list) and all(isinstance(n, str) for n in c.journal))
            if "campaign" in obj:
                from .paddock.world import World
                c.world = World.read(obj["campaign"])
            c.market = Market.from_dict(obj["market"], world=c.world)
            _check(c.market.seed == c.seed)
            c.season = Season.from_dict(obj["season"], career_year=c.year)
            _check(_int(c.funds) and c.available >= 0)
            _check(all((e.years or c.winter) and (c.world or e.years + c.year <= 2000) for e in c.staff.engineers))
            _check(all(i < len(c.market.drivers) for e in c.staff.people for i in e.bonds))
            _check(FIRST <= c.year and (c.world or c.year <= LAST) and len(obj["history"]) == c.year - FIRST)
            _check(not c.winter or (not c.season.records and c.season.checkpoint is None))
            c.history = [Year.from_dict(row, FIRST + i, version) for i, row in enumerate(obj["history"])]
            n = len(c.season.records)
            cp = c.season.checkpoint
            if version < 3:
                c.turbo = rules(c.formula_year).mandatory
                c.turbo_rounds = [None] * n
                if cp is not None:
                    cp["legacy_formula"] = True
            else:
                c.turbo = EraGrid(c.formula_year, obj["turbo"]).turbo
                c.turbo_rounds = _turbo_history(c.year, obj["turbo_rounds"], n)
                if cp is not None and "legacy_formula" in cp:
                    _check(cp["legacy_formula"] is True and "era" not in cp)
                    _check(all(t is None for t in c.turbo_rounds))
            c.supplier_keys = _read_suppliers(obj, c.season, c.year, c.turbo_rounds)
            _check("engine_lab" not in obj or "engine_stock" in obj["season"])
            c.lab = engine_lab.EngineLab.read(obj.get("engine_lab"), c.era, c.designs[0], c.season)
            _check(not c.winter or c.lab.pending is None)
            _check(("workshop_credit" in obj) == bool(c.supplier))
            if c.supplier:
                _check(c.turbo is c.supplier.turbo and version == 3)
                c.workshop_credit = obj["workshop_credit"]
                _check(_int(c.workshop_credit, 0, 999))
                if cp is not None:
                    _check(cp.get("suppliers") == list(c.supplier_keys))
            elif cp is not None:
                _check("suppliers" not in cp)
            _check(("ground" in obj) == ("ground_rounds" in obj))
            c.ground_rounds = _ground_history(c.year, obj, n)
            if "ground" in obj:
                c.ground = FloorGrid.from_dict(obj["ground"])
                _check(c.ground.year == c.year)
            else:
                c.ground = FloorGrid(c.formula_year, False)
                if FIRST_FLOOR <= c.year <= FLAT_BOTTOM and cp is not None:
                    # Older suspended races must retain the original physics
                    # until sign-off or Restart, even after another save.
                    cp["legacy_ground"] = True
            if cp is not None and "legacy_ground" in cp:
                _check(not c.ground.tunnels and not any(c.ground_rounds))
            _check(legacy or isinstance(obj["aero"], dict))
            c.aero = Programme.restore(c, None if legacy else obj["aero"])
            for year in c.history:
                _check(
                    all(
                        c.market.drivers[deal["driver"]].name == name
                        for deal, name in zip(year.contracts, year.names)
                    )
                )
            previous = strategists.build(c.seed)
            offices = technical.offices(c.seed)
            saved_seasons = [row["season"] for row in obj["history"]] + [obj["season"]]
            seasons = [year.season for year in c.history] + [c.season]
            for offset, (season, saved) in enumerate(zip(seasons, saved_seasons)):
                _check(season.seed == (c.seed + offset * 100003) % 2**32)
                if "strategist" not in saved:
                    season.strategist = previous.after_rounds(len(season.records))
                previous = season.strategist
                if "technical" not in saved:
                    season.technical = offices.copy()
                offices = season.technical
            if "factory" in obj:
                c.factory = Factory.read(obj["factory"], c)
            elif obj["pending"] is not None:
                # Migrate a pre-factory build, preserving its promised fit round.
                part, due = obj["pending"]
                _check(not c.winter and _int(due, n + 1, min(11, n + 2)))
                _check(part in DEPARTMENTS or (not legacy and c.year >= 1968 and part in PROJECTS))
                proposal = None
                if part in DEPARTMENTS:
                    method = obj["build_quote"]["method"] if "build_quote" in obj else "standard"
                    proposal = c.quote(part, method)
                    _check(getattr(c.designs[0], part) + proposal.levels <= 8)
                rounds = proposal.rounds if proposal else 2
                _check(due <= n + rounds)
                c.schedule_project(part, rounds, proposal)
                c.factory.jobs[0].done = (n + rounds - due) * UNITS
            _check(obj["pending"] == (list(c.pending) if c.pending else None))
            if c.pending:
                _check(_int(obj["pending"][1], 1, 11))
            if "build_quote" in obj:
                expected = asdict(c.build_quote) if c.build_quote else None
                _check(obj["build_quote"] == expected)
                if expected:
                    _check(all(type(obj["build_quote"][k]) is type(v) for k, v in expected.items()))
            c.research = Research.read(obj.get("research", Research().record()), c)
            c.parts = Stores.read(obj.get("parts", Stores.start(c.aero.stage).record()), c)
            c.materials = Materials.read(obj.get("materials", Materials().record()), c)
            c.tunnel = TunnelLog.read(obj.get("tunnel", []), c)
            _check(c.available >= 0)
            if c.world:
                c.world.validate_career(c)
            else:
                _check(c.season.register is None and all(y.season.register is None for y in c.history))
            c._bind()
            c.stock.validate_orders(c.era.contracts)
            c.season.check_ground()
            c.season.check_brake_setup()
            c.season.check_gear_setup()
            _check_suspension(c.season, c.year)
            return c
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            IndexError,
            OverflowError,
            RecursionError,
        ) as exc:
            raise ValueError("Damaged or unsupported career save.") from exc

    @classmethod
    def load(cls, path):
        path = Path(path)
        try:
            c = cls._decode(path.read_bytes())
        except (FileNotFoundError, ValueError) as problem:
            try:
                c = cls._decode(path.with_suffix(".bak").read_bytes())
            except FileNotFoundError:
                raise problem from None
            c.recovered = True
        if c.world:
            parent = path.parent
            c.world.locate(c, parent.parent if parent.name in ("history", "slots") else parent)
        return c

    def save(self, path, *, fresh=False):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        backup = path.with_suffix(".bak")
        payload = json.dumps(self.to_dict(), allow_nan=False, separators=(",", ":")).encode("utf8")
        # Keep the pre-migration file even after the rolling backup advances.
        if self._legacy_copy is not None:
            label, original = self._legacy_copy
            folder = path.parent if path.parent.name == "history" else path.parent / "history"
            folder.mkdir(exist_ok=True)
            _replace(
                folder / datetime.now().strftime(f"career-{label}-%Y%m%d-%H%M%S-%f.json"), original
            )
            self._legacy_copy = None
        # A recovered session must never rotate a damaged primary into its good backup.
        old = payload
        if not fresh and not self.recovered and path.is_file():
            old = path.read_bytes()
        if not self.recovered or fresh:
            _replace(backup, old)
        _replace(path, payload)
        self.recovered = False
