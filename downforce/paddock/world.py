"""GP1 career state. Numerical race models never read a global campaign."""

from dataclasses import asdict, dataclass, field

from ..driver_learning import DriverLearning
from ..identity import PAINTS
from ..suspension import complete_grid
from . import briefs as projects
from . import coachworks, handover
from . import federation as ubv
from . import innovation as inventions
from . import motors as power
from . import press as news
from . import profiles as scouting
from . import rubber as tyres
from .archive import Archive
from .contracts import Contracts
from .entries import Invitation, Register
from .legacy import DEFAULTS, Legacy
from .records import label, load, require
from .ruleset import AMBITIONS, Config, configure
from .safety import ADAPTED_KG, Safety
from .series import JUNIOR_ROUNDS, Cup, SupportRace
from .sponsors import Sponsors
from .treasury import Treasury
from .tribunal import Tribunal
from .venues import Venues


@dataclass
class World:
    # Kept outside the dataclass schema. The race serializer validates the nested records.
    interruption = None

    config: Config
    base: int
    ambition: int
    ironman: bool
    past: Cup
    academy: Cup
    invitation: Invitation
    founded: bool = False
    legacy: Legacy = field(default_factory=Legacy)
    rubber: tyres.Rubber = field(default_factory=tyres.Rubber)
    treasury: Treasury = field(default_factory=Treasury)
    motors: power.Motors = field(default_factory=power.Motors)
    chassis: coachworks.Garage = field(default_factory=coachworks.Garage)
    sponsors: Sponsors = field(default_factory=Sponsors)
    press: news.Press = field(default_factory=news.Press)
    venues: Venues = field(default_factory=Venues)
    safety: Safety = field(default_factory=Safety)
    federation: ubv.Federation = field(default_factory=ubv.Federation)
    tribunal: Tribunal = field(default_factory=Tribunal)
    briefs: projects.Briefs = field(default_factory=projects.Briefs)
    contracts: Contracts = field(default_factory=Contracts)
    archive: Archive = field(default_factory=Archive)
    innovation: inventions.Innovation = field(default_factory=inventions.Innovation)
    profiles: scouting.Profiles = field(default_factory=scouting.Profiles)

    @classmethod
    def create(cls, c, home=None, *, base=0, ambition=0, ironman=False, config=None):
        require(c.year == 1967 and c.winter and all(d is None for d in c.market.seats[:2]))
        cfg = configure(home) if config is None else config
        cfg.validate()
        require(c.teams[0] not in cfg.rivals, "Another team has that name.")
        require(base in range(len(cfg.countries)) and ambition in range(len(AMBITIONS)))
        for d, name in zip(c.market.drivers, cfg.roster):
            d.name = name
        past = Cup.found(c, cfg)
        juniors = Cup.found(c, cfg, True, exclude={p.name for p in past.people})
        world = cls(cfg, base, ambition, ironman, past, juniors, Invitation())
        world.legacy.target = DEFAULTS[ambition]
        world.memories = {}
        world.home = home
        return world

    def locate(self, c, home):
        self.home = home
        for year in c.history:
            year.season.circuit_home = home
        c.season.circuit_home = home

    def record(self):
        data = asdict(self)
        data["memories"] = self.memories.copy()
        if self.interruption is not None:
            data["interruption"] = handover.wrap(self.interruption)
        return data

    @classmethod
    def read(cls, raw):
        require(isinstance(raw, dict))
        raw = raw.copy()
        memories = raw.pop("memories")
        saved = handover.unpack(raw.pop("interruption")) if "interruption" in raw else None
        world = load(cls, raw)
        world.interruption = saved
        require(world.base in range(len(world.config.countries)) and world.ambition in range(len(AMBITIONS)))
        require(world.founded == world.past.done and not world.past.junior and world.academy.junior)
        require(isinstance(memories, dict) and all(label(n) and isinstance(row, dict) for n, row in memories.items()))
        world.memories = {n: DriverLearning.from_dict(d).to_dict() for n, d in memories.items()}
        world.home = None
        return world

    def nation(self, c, uid):
        """A graduate retains the licence issued in the junior championship."""
        for driver in self.academy.people:
            if driver.market_id == uid:
                return driver.country
        return self.config.nation(c.seed, uid)

    def refuelling(self, c):
        if self.federation.override is not None:
            return self.federation.override
        if self.config.rules.refuelling == "period":
            return None
        return self.config.rules.refuelling == "allowed"

    def validate_career(self, c):
        handover.validate(c, self.interruption)
        self.legacy.validate_career(c)
        require(self.past.seed == c.seed ^ 418383 and self.academy.seed == c.seed ^ 93281)
        require(self.founded or (not c.history and c.winter and c.season.register is None))
        require(self.academy.year in (c.year, c.year + 1))
        for cup in (self.past, self.academy):
            for person in cup.people:
                require(person.country < len(self.config.countries))
                if person.market_id >= 0:
                    require(person.market_id < len(c.market.drivers))
                    require(c.market.drivers[person.market_id].name == person.name)
            for grid in [*cup.grids, cup.clubs]:
                require(all(t.country < len(self.config.countries) for t in grid))
        require({d.name for d in self.past.people}.isdisjoint(d.name for d in self.academy.people))
        graduates = {p.name for p in self.academy.people if p.market_id >= 0}
        require(graduates == {r.titles[0] for r in self.academy.races if r.titles and r.year < c.year})
        self.safety.validate_career(c)
        self.federation.validate_career(c)
        self.tribunal.validate_career(c)
        self.briefs.validate_career(c)
        self.contracts.validate_career(c)
        self.archive.validate_career(c)
        self.innovation.validate_career(c)
        self.profiles.validate_career(c)
        news.validate_career(c)
        self.venues.validate_career(c)
        require(bool(self.venues.operators) == self.founded)
        require(len(self.treasury.companies) == (2 if self.founded else 0))
        require(all(company.base < len(self.config.countries) for company in self.treasury.companies))
        require(len(self.chassis.starts) == len(c.history)*12 + len(c.season.records))
        require(len(self.chassis.fleet) == (6 if self.founded else 0))
        require(all(d.sponsor < len(self.config.sponsors) for d in self.sponsors.contracts))
        require(all(d.year == c.year for d in self.sponsors.active))
        require((self.motors.mode in ("Buy", "Lease", "Works")) == bool(c.supplier))
        for s in [y.season for y in c.history] + [c.season]:
            reg = s.register
            if reg is None:
                require(not self.founded)
                continue
            require(all(0 <= i < len(c.market.drivers) for i in reg.drivers))
            require([c.market.drivers[i].name for i in reg.drivers] == reg.names)
            require(reg.scale == self.config.rules.points and reg.drop == self.config.rules.drop)
            require(set(reg.calendar) <= self.config.venues.keys())
            require(s.complete or c.winter or reg.filed)

    def due(self, c):
        if not self.founded:
            return self.past
        if (self.academy.year == c.year and not c.winter and
                len(c.season.records) + 1 >= JUNIOR_ROUNDS[self.academy.slot]):
            return self.academy
        return None

    def support_race(self, c, assets):
        cup = self.due(c)
        require(cup is not None)
        layouts = c.season.register.layouts if cup.junior else {}
        return SupportRace(cup, assets, c.season.calendar, self.memories, self.home,
                           layouts=layouts, saved=self.interruption)

    def classify(self, c, job):
        cup = self.due(c)
        require(job.done.is_set() and not job.cancel.is_set() and job.entry, job.error or "Incomplete race.")
        require(cup is not None and cup.junior == job.junior)
        cup.bank(job.entry, c, self.config)
        self.memories.update(job.updates)
        self.interruption = None
        if cup is self.past and cup.done:
            cup.legacy(c, self.config)
            self.founded = True
            self.open_season(c)
        c._bind()

    def open_season(self, c):
        cfg = self.config
        if c.year == 1967:
            self.treasury.found(c)
        else:
            self.treasury.winter(c)
            self.motors.winter()
            self.sponsors.winter()
            if self.academy.patron >= 0:
                self.treasury.draw(c, 9, "Junior programme", mandatory=True)
        colours = cfg.liveries or [list(PAINTS[c.paint][1]), [175, 54, 29], [33, 79, 148]]
        c.season.register = Register(cfg.calendar.copy(), cfg.rules.points.copy(), cfg.rules.drop,
                                     list(c.teams), [row.copy() for row in colours])
        if c.year > 1967 and self.academy.promote(c):
            c.journal.append(self.academy.news[-1])
        self.safety.winter(c)
        self.venues.open_season(c)
        self.federation.open_season(c)
        self.innovation.open_season(c)
        news.open_season(c)
        self.chassis.winter(c)
        if c.year == 1967:
            c.journal.append(f"Base   {cfg.countries[self.base].capital}    /    {AMBITIONS[self.ambition]}")
        self.briefs.open_season(c)
        self.profiles.open_season(c)
        self.contracts.open_season(c)
        self.archive.open_season(c)
        self.invitation = Invitation()

    def bind(self, c):
        s = c.season
        s.circuit_home = self.home
        s.ironman = self.ironman
        if c.winter or s.complete or not self.founded:
            return
        reg = s.register
        sheet = self.invitation.file(c, self.config, self.safety.reserves(c))
        if s.checkpoint or (self.interruption and self.interruption["kind"] != "heat"):
            require(reg.filed == sheet, "The saved weekend has different nominations.")
        reg.filed = sheet
        entries = reg.field(c.market)
        s.grid_options["field"] = entries
        s.grid_options["training"] = [self.memories.get(d.name) for d in entries]
        s.grid_options["world_setup"] = self.specification(c)

    def specification(self, c):
        s = c.season
        reg = s.register
        sheet = reg.filed
        cfg = self.config
        host = cfg.venues[reg.calendar[len(s.records)]]
        people = [reg.drivers[i] for i in sheet.people]
        batch = cfg.components["batch_risk"]
        chassis = self.chassis.specification(c)
        engines = [self.motors.source(min(team, 2)) for team in sheet.owners]
        if "customer_engine" in chassis:
            engines[5] = chassis["customer_engine"]["source"]
        return {
            **self.innovation.specification(c),
            **self.profiles.specification(c),
            **self.briefs.specification(c),
            **news.specification(c),
            **self.federation.specification(c),
            **tyres.specification(c),
            **chassis, "engine_sources": engines,
            **self.motors.specification(c),
            "sponsors": self.sponsors.panels(c),
            "season": c.year, "refuelling": c.era.rules.refuelling,
            "scale": sheet.scale.copy(), "owners": sheet.owners.copy(),
            "nominated": sheet.nominated.copy(), "people": people,
            "batch_risk": batch, "batch_id": c.seed * 1000 + c.year * 12 + len(s.records) // 3,
            **self.safety.specification(c, people, s.calendar[len(s.records)]),
            "mass": cfg.components["mass_kg"], "grip": cfg.components["grip_per_mille"],
            "support": [self.nation(c, uid) == host for uid in people],
            "team_names": [reg.teams[t] for t in sheet.owners],
            "paint": [reg.colours[t].copy() for t in sheet.owners],
        }

    def register(self, c):
        self.contracts.register(c)
        self.invitation.default(c, self.config, self.config.venues[c.season.calendar[0]])

    def finish(self, c, gp, result, qualifying=None):
        s = c.season
        self.interruption = None
        self.chassis.finish(c, gp, result)
        self.archive.finish(c, gp, result)
        self.profiles.finish(c, gp, result)
        self.contracts.finish(c, gp, result, qualifying)
        self.briefs.finish(c, gp, result)
        self.motors.finish(c, result)
        self.sponsors.finish(c, result)
        self.venues.finish(c, gp, result)
        self.safety.finish(c, gp, result)
        self.federation.finish(c, gp, result)
        self.innovation.finish(c, gp, result)
        self.treasury.finish(c, gp, result)
        if s.complete:
            self.legacy.finale(c)
        news.finish(c, gp, result)
        self.tribunal.finish(c)
        if getattr(gp, "training", None):
            for p, uid in zip(gp.training, result.entry.people, strict=True):
                self.memories[s.register.names[uid]] = p.to_dict()
        if not s.complete:
            host = self.config.venues[s.calendar[len(s.records)]]
            self.invitation.default(c, self.config, host)


def fit(run):
    """Apply campaign deltas after all physical installations and before the first tick."""
    cfg = run.world_setup
    if cfg is None:
        return
    from math import sqrt

    news.fit(run)
    tyres.fit(run)
    coachworks.fit(run, cfg)
    power.fit(run, cfg)
    projects.fit(run)
    coachworks.scrutineer(run, cfg)
    inventions.fit(run)
    coachworks.condition(run, cfg)
    ubv.fit(run)
    scouting.fit(run)
    complete_grid(run.cars)
    for i, car in enumerate(run.cars):
        if cfg.get("sponsors") and cfg["owners"][i] == 0:
            car.sponsors = tuple(cfg["sponsors"])
        if cfg.get("adapted") and cfg["adapted"][i]:
            car.dry_mass += ADAPTED_KG
            car.dry_inertia += ADAPTED_KG*car.dry_inertia/car.dry_mass
        if cfg.get("paint"):
            car.pigment = tuple(cfg["paint"][i])
        ratio = 1.0 + cfg["mass"] / car.dry_mass
        car.dry_mass *= ratio
        car.dry_inertia *= ratio
        car.chassis_grip += cfg["grip"] / 1000
        car.corner_factor = sqrt(car.chassis_grip)
        if cfg["support"][i]:
            car.mind.morale = min(1.0, car.mind.morale + .04)
