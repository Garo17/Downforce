"""Physical chassis numbers survive ownership changes and new team names."""

from dataclasses import asdict, dataclass, field, replace

from ..aerodynamics import Wing
from ..ground_effect import BAN, DEBUT, Floor
from ..technology import low_rule
from .motors import EngineSupply, customer_engine
from .records import label, load, require

BUYERS = ("Palmer Sport", "Fjord Club")


@dataclass
class Frame:
    number: int
    year: int
    factory: str
    owner: str
    power: int
    mass: int
    grip: int
    wear: int
    paint: list[int]
    changes: list[str] = field(default_factory=list)
    condition: int = 100
    alias: str = ""
    invention: int = -1
    engine: EngineSupply | None = None
    wing: Wing = field(default_factory=Wing)
    floor: Floor | None = None

    @property
    def serial(self):
        return f"GP{self.year % 100:02}-{self.number:03}"

    def validate(self):
        require(self.number > 0 and 1967 <= self.year and 0 <= self.condition <= 100)
        require(label(self.factory, 20) and label(self.owner, 20))
        require(len(self.paint) == 3 and all(0 <= n < 256 for n in self.paint))
        require(180 <= self.power <= 1500 and 250 <= self.mass <= 1000 and 450 <= self.grip <= 2000)
        require(5 <= self.wear <= 500 and self.invention >= -1)


@dataclass
class Garage:
    frames: list[Frame] = field(default_factory=list)
    fleet: list[int] = field(default_factory=list)
    delivered: dict[str, int] = field(default_factory=dict)
    starts: list[list[int]] = field(default_factory=list)
    deliveries: int = 0
    supplied: list[str] = field(default_factory=list)

    def validate(self):
        require(len(self.fleet) in (0, 6) and len(self.fleet) == len(set(self.fleet)))
        require(all(f.number == i+1 for i, f in enumerate(self.frames)))
        require(all(0 <= i < len(self.frames) for i in self.fleet+list(self.delivered.values())))
        require(all(self.frames[i].engine for i in self.delivered.values()))
        require(all(len(row) == 6 and all(0 <= i < len(self.frames) for i in row) for row in self.starts))
        require(self.deliveries >= 0 and set(self.supplied) <= set(BUYERS))

    def build(self, c, team, for_owner=None):
        design = c.designs[team]
        name = c.teams[team]
        frame = Frame(len(self.frames)+1, c.year, name, for_owner or name, design.hp,
                      design.kg, round(design.grip*1000), round(design.wear*100),
                      list(c.season.register.colours[team]))
        frame.changes.append(f"{c.year}   Built by {name} for {frame.owner}")
        self.frames.append(frame)
        return len(self.frames)-1

    def winter(self, c):
        self.fleet = [self.build(c, i//2) for i in range(6)]
        self.supplied.clear()
        self.deliveries = 0
        for key in list(self.delivered):
            frame = self.frames[self.delivered[key]]
            if key.startswith("Works ") or c.year-frame.year >= 4:
                frame.changes.append(f"{c.year}   Withdrawn from competition by {frame.owner}.")
                del self.delivered[key]

    @staticmethod
    def kit_cost(c):
        return 19 - c.world.config.countries[c.world.base].industry - 5*(c.origin == 1)

    @staticmethod
    def sale_price(c, frame):
        return 10 + frame.condition//7 + min(8, c.designs[0].chassis)

    def sell(self, c, seat, buyer):
        require(not c.season.checkpoint and not c.season.complete and buyer in BUYERS)
        require(seat in (0, 1) and buyer not in self.supplied, "A customer already owns this year's car.")
        old = self.frames[self.fleet[seat]]
        require(old.owner == c.teams[0])
        cost = self.kit_cost(c)
        price = self.sale_price(c, old)
        c.world.treasury.draw(c, cost, f"Replacement tub 0{seat+7}")
        if old.engine is None:
            self.catalogue(c, old, seat, 0, 0)
            old.invention = c.world.innovation.labs[0].fitted
        old.owner = buyer
        old.alias = f"{buyer[0]}-Special {old.number}"
        old.changes.append(f"{c.year}   Sold to {buyer} as {old.alias}.")
        c.world.treasury.credit(c, price, f"{buyer}   {old.serial} and engine")
        self.delivered[buyer] = self.fleet[seat]
        self.supplied.append(buyer)
        self.fleet[seat] = self.build(c, 0)
        self.deliveries += 1
        return f"{buyer} bought {old.serial} for £{price}k. A new tub is ready."

    def overhaul(self, c, index):
        frame = self.frames[index]
        require(index in self.fleet[:2] or index in self.delivered.values(), "That chassis is in storage.")
        require(not c.season.checkpoint and frame.condition < 100 and not c.season.complete,
                "No rebuild is due or the entry is closed.")
        cost = 4 + (100-frame.condition)//10
        c.world.treasury.draw(c, cost, f"Rebuild   {frame.serial}")
        frame.condition = 100
        frame.changes.append(f"{c.year} R{len(c.season.records):02}   Rebuilt by {c.teams[0]} for {frame.owner}.")
        return c.journal[-1]

    def additional(self, c):
        entry = c.season.register.filed
        owner = entry.owners[5]
        if entry.kind == "Regular":
            return ""
        return f"Works {owner}" if owner < 3 else c.season.register.teams[owner]

    @staticmethod
    def catalogue(c, frame, seat, constructor, source):
        """Write a new, unused tub's specification before it has a build sheet."""
        design = c.design_for(seat) if constructor == 0 else c.designs[constructor]
        power_design = c.design_for(0) if source == 0 and constructor != 0 else design
        motors = c.world.motors
        frame.power = round(motors.rated_hp(c, source, power_design.hp))
        frame.mass, frame.grip, frame.wear = design.kg, round(design.grip*1000), round(design.wear*100)
        frame.engine = motors.engine(c, source)
        frame.wing = c.aero.wings[seat]
        frame.floor = c.ground.floors[seat] if DEBUT <= c.year <= BAN else None

    def specification(self, c):
        ids = self.fleet.copy()
        key = self.additional(c)
        if key:
            ids[5] = self.delivered.get(key, -1)
        entry = c.season.register.filed
        kind = entry.kind
        spec = {"condition": [self.frames[i].condition if i >= 0 else 100 for i in ids], "entrant": kind}
        if kind in ("Guest", "Factory"):
            spec["works_chassis"] = 2*entry.owners[5]
        if kind in ("Customer", "Local") and key in self.delivered:
            frame = self.frames[ids[5]]
            engine, hp = frame.engine, frame.power
            if not engine.compatible(c.era):
                constructor = c.teams.index(frame.factory) if frame.factory in c.teams else engine.source
                source = c.world.motors.source(constructor)
                engine = c.world.motors.engine(c, source)
                hp = round(c.world.motors.rated_hp(c, source, c.designs[source].hp))
            wing = frame.wing
            if wing.stage in (1, 2) and low_rule(c.year, len(c.season.records)):
                wing = replace(wing, stage=3)
            floor = None
            if DEBUT <= c.year <= BAN:
                active = bool(frame.floor and frame.floor.active and c.year < BAN)
                floor = Floor(c.year, active, frame.floor.ride if active else 1)
            spec.update(customer=[hp, frame.mass, frame.grip, frame.wear], customer_engine=asdict(engine),
                        customer_wing=asdict(wing), customer_floor=asdict(floor) if floor else None)
        return spec

    def finish(self, c, gp, r):
        ids = self.fleet.copy()
        reg = c.season.register
        if r.entry.kind != "Regular":
            key = self.additional(c)
            team = r.entry.owners[5]
            if key not in self.delivered:
                self.delivered[key] = self.build(c, min(team, 2), reg.teams[team])
                if r.entry.kind == "Guest":
                    c.world.treasury.draw(c, self.kit_cost(c), "Third works car", mandatory=True)
            ids[5] = self.delivered[key]
            if team == 0:
                c.world.treasury.draw(c, 4, "Number 12   Licence and entry fee", mandatory=True)
        setup = c.season.grid_options["world_setup"]
        purchased = customer_engine(setup)
        self.starts.append(ids)
        for seat, uid in enumerate(ids):
            frame = self.frames[uid]
            engine_source = setup["engine_sources"][seat]
            customer = purchased if seat == 5 else None
            if getattr(gp, "build_sheets", None):
                frame.power, frame.mass, frame.grip, frame.wear = gp.build_sheets[seat]
                frame.wing = gp.cars[seat].wing
                frame.floor = gp.cars[seat].floor
                frame.engine = customer or c.world.motors.engine(c, engine_source)
            elif customer:
                frame.power = setup["customer"][0]
                frame.engine = customer
            else:
                team = min(r.entry.owners[seat], 2)
                self.catalogue(c, frame, 2*team if seat == 5 and team < 2 else seat, team, engine_source)
            frame.invention = setup["invention_ids"][seat]
            status = f"P{1+r.order.index(seat)}" if r.finish[seat] else r.reasons[seat] or "Out"
            driver = reg.names[r.entry.people[seat]]
            distance = r.laps[seat]
            loss = 1 + distance//24 + 7 * (r.finish[seat] is None)
            if getattr(gp, "health", None):
                loss += round(4*sum(gp.health[seat].damage.values()))
            frame.condition = max(15, frame.condition - loss)
            tag = f"{c.year} R{len(c.season.records):02}"
            frame.changes.append(f"{tag}   {reg.teams[r.entry.owners[seat]]}   {driver}   {status}")
            if frame.condition < 55 and r.entry.owners[seat] != 0:
                frame.condition = 95
                frame.changes.append(f"{tag}   {frame.owner} rebuilds {frame.serial}.")


def fit(run, cfg):
    if "condition" not in cfg:
        return
    car = run.cars[5]
    if "works_chassis" in cfg:
        source = run.cars[cfg["works_chassis"]]
        for key in ("chassis_grip", "dry_mass", "dry_inertia", "rated_power", "wear_factor",
                    "wing", "impact_transfer", "build_drive", "build_grip", "build_braking", "build_stress"):
            setattr(car, key, getattr(source, key))
        car.fit_floor(source.floor)
        if source.suspension:
            car.fit_suspension(source.suspension.setup)
    elif cfg.get("customer"):
        hp, mass, grip, wear = cfg["customer"]
        car.rated_power = hp*745.7
        car.dry_inertia *= mass/car.dry_mass
        car.dry_mass = mass
        car.chassis_grip = grip / 1000
        car.wear_factor = wear/100
        car.wing = load(Wing, cfg["customer_wing"])
        car.fit_floor(load(Floor, cfg["customer_floor"]) if cfg["customer_floor"] else None)


def scrutineer(run, cfg):
    """Keep ex-works hardware separate from current regulations, ballast and wear."""
    if "condition" not in cfg:
        return
    run.build_sheets = [
        (round(car.rated_power/745.7), round(car.dry_mass), round(car.chassis_grip*1000),
         round(car.wear_factor*100)) for car in run.cars
    ]


def condition(run, cfg):
    if "condition" not in cfg:
        return
    for car, condition in zip(run.cars, cfg["condition"], strict=True):
        car.wear_factor *= 1 + (100-condition)*.002
        car.chassis_grip *= 1 - (100-condition)*.0002
