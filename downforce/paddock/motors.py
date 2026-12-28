"""Power-unit ownership and annual supply agreements in a GP1 campaign."""

from dataclasses import dataclass, field, replace

from ..suppliers import lookup, offers
from ..turbo_era import EraGrid, rules
from .records import label, load, require

MODES = ("Standard", "Buy", "Lease", "Works", "In-house")


@dataclass(frozen=True)
class EngineSupply:
    """The power unit sold with a chassis, including its original supply terms."""

    year: int
    source: int
    turbo: bool
    supplier: str | None
    name: str
    wear: float

    def validate(self):
        require(self.source in range(3) and label(self.name, 72) and 0.1 <= self.wear <= 4)
        require(self.era.induction[self.source] == self.turbo)

    @property
    def era(self):
        keys = tuple(self.supplier if i == self.source else None for i in range(3))
        return EraGrid(self.year, self.turbo if self.source == 0 else rules(self.year).mandatory, keys)

    def compatible(self, era):
        if self.turbo:
            return era.rules.allowed
        return not era.rules.mandatory and self.era.engines[self.source].litres <= era.rules.na_litres

    def engine(self, era):
        engine = self.era.engines[self.source]
        cap = era.rules.boost_cap
        if engine.turbo and cap is not None and engine.turbo.boost > cap:
            return replace(engine, turbo=replace(engine.turbo, boost=cap))
        return engine

    def fit(self, car, era):
        car.fit_engine(self.engine(era))
        car.supplier_wear = car.base_supplier_wear = self.wear
        if car.turbo:
            car.turbo.fatigue = self.era.fatigue


def customer_engine(setup):
    row = (setup or {}).get("customer_engine")
    return load(EngineSupply, row) if row else None


@dataclass
class Motors:
    mode: str = "Standard"
    development: int = 0
    customer: int = -1
    contribution: int = 0
    sponsor_rights: bool = False
    royalties: int = 0
    contracts: list[str] = field(default_factory=list)

    def validate(self):
        require(self.mode in MODES and 0 <= self.development <= 8)
        require(self.customer in (-1, 1, 2) and 0 <= self.contribution <= 240)
        require(self.royalties >= 0 and (self.customer < 0 or self.mode == "In-house"))

    def winter(self):
        self.mode = "Standard"
        self.customer = -1
        self.contribution = 0
        self.sponsor_rights = False

    @staticmethod
    def suppliers(c):
        return [o for turbo in (False, True) for o in offers(c.formula_year, turbo) if not o.works]

    def partner(self, c, key):
        cfg = c.world.config
        name = key.removesuffix("-w")
        nation = sum(map(ord, name)) % len(cfg.countries)
        return cfg.countries[nation], cfg.neighbours(c.world.base, nation)

    def price(self, c, mode, key, rights=False):
        w = c.world
        config = w.config
        industry = config.countries[w.base].industry
        if mode == "In-house":
            return max(8, config.engines["factory_cost"] - 3*industry - 10*(c.origin == 2))
        offer = lookup(c.formula_year, key.removesuffix("-w"))
        nation, ally = self.partner(c, key)
        rebate = 2*int(ally) + nation.industry - 1
        if mode == "Lease":
            return max(1, config.engines["lease_cost"] + offer.fee//8 - rebate)
        if mode == "Works":
            return max(4, offer.factory().fee - rebate - (12 if rights else 0))
        return max(3, offer.fee - rebate)

    def install(self, c, mode, key="", rights=False):
        require(mode in MODES[1:])
        require(not c.season.records and not c.season.checkpoint and not c.supplier and self.mode == "Standard",
                "Both cars must be free before round one.")
        require(not c.lab.tests, "The dyno programme has locked this year's engine.")
        w = c.world
        price = self.price(c, mode, key, rights)
        require(c.available >= price, "Insufficient funds for this power unit.")
        if mode == "In-house":
            w.treasury.draw(c, price, "Engine division")
            self.mode = mode
            text = f"{c.teams[0]} enters its own engine, series {self.development+1}."
        else:
            target = key.removesuffix("-w") + ("-w" if mode == "Works" else "")
            if mode == "Works":
                require(w.treasury.goodwill >= (30 if rights else 47), "Works team requests branding rights or better results.")
                require(not rights or not any(x.panel == 2 for x in w.sponsors.active), "Tail already let to another sponsor.")
            c.sign_supplier(target, arrangement=(mode, price))
            self.mode = mode
            self.sponsor_rights = rights and mode == "Works"
            self.contribution = price
            text = f"{mode}   {c.supplier.name} {c.supplier.layout}   £{price}k"
        self.contracts.append(f"{c.year}   {text}")
        return text

    def tune(self, c):
        require(self.mode == "In-house" and not c.season.checkpoint and not c.season.complete)
        require(self.development < 8, "The current engine family is fully developed.")
        cost = 18 + 3*self.development
        c.world.treasury.draw(c, cost, "Combustion chamber development")
        self.development += 1
        return f"Series {self.development+1} released. The new head adds 4 hp."

    def supply(self, c, team):
        require(self.mode == "In-house" and self.customer == -1, "The engine division supplies one external team.")
        require(team in (1, 2) and not c.season.records and not c.season.checkpoint)
        require(c.era.induction[team] == c.turbo, "The customer uses another induction formula.")
        firm = c.world.treasury.companies[team-1]
        fee = c.world.config.engines["customer_fee"] + self.development
        require(firm.capital >= fee - 15, "The customer cannot fund this contract.")
        self.customer = team
        firm.capital -= fee
        c.world.treasury.credit(c, fee, f"{c.teams[team]}   Engine supply")
        self.royalties += fee
        text = f"{c.year}   {c.teams[team]} signs for {c.teams[0]} engines at £{fee}k."
        self.contracts.append(text)
        return text

    def finish(self, c, result):
        if self.mode == "Lease":
            self_cost = c.supplier.fee - 30 * c.supplier.works
            c.world.treasury.draw(c, 2 + self_cost//20, "Engine lease payment", mandatory=True)
        if self.mode == "Works" and self.sponsor_rights and result.entry.scoring(result, 0) >= 6:
            c.world.treasury.credit(c, 2, "Works publicity bonus")

    def designation(self, c):
        if self.mode == "In-house":
            return f"{c.teams[0]} S{self.development+1}"
        return c.supplier.name if c.supplier else "Standard"

    def source(self, constructor):
        return 0 if constructor == self.customer else constructor

    def engine(self, c, source):
        era = c.era
        deal = era.contracts[source]
        name = deal.name if deal else f"{c.teams[source]} standard"
        wear = era.wear_factor(source)
        if source == 0:
            if self.mode == "In-house":
                name = self.designation(c)
            wear *= self.specification(c)["motor_wear"] / 100
        return EngineSupply(era.year, source, era.induction[source], era.suppliers[source], name, wear)

    def rated_hp(self, c, source, design_hp):
        bonus = self.specification(c)["motor_hp"] if source == 0 else 0
        return design_hp * c.era.power_factor(source) + bonus

    def specification(self, c):
        cfg = c.world.config
        surplus = 0
        wear = 100
        if self.mode == "In-house":
            surplus = 2*cfg.countries[c.world.base].industry + 4*self.development
            wear = min(135, cfg.engines["wear_percent"]+6-self.development)
        if self.mode == "Works":
            surplus = cfg.engines["works_hp"]
            wear = cfg.engines["wear_percent"]
        if self.mode == "Lease":
            surplus = -3
            wear = 94
        return {"motor_hp": surplus, "motor_wear": wear, "client": self.customer,
                "manufacturer": self.designation(c)}


def fit(run, cfg):
    if "motor_hp" not in cfg:
        return
    for i, car in enumerate(run.cars):
        team = cfg["owners"][i]
        if team == 0:
            car.rated_power += cfg["motor_hp"] * 745.7
            factor = cfg["motor_wear"]/100
        elif cfg["engine_sources"][i] == 0 and not (i == 5 and cfg.get("customer_engine")):
            car.rated_power = run.cars[0].rated_power
            factor = run.cars[0].base_supplier_wear / car.base_supplier_wear
        else:
            continue
        car.supplier_wear *= factor
        car.base_supplier_wear *= factor
