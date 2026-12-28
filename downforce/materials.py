"""Seasonal monocoques. Coupon properties and dates are game calibrations.

Shell mass replaces the standard 64 kg tub within the constructor's dry mass.
Torsion and transmitted impact loads use indices relative to the standard car.
"""

from dataclasses import asdict, dataclass, field
from random import Random

from .engineering import Construction, Modification
from .factory import TUB, UNITS


@dataclass(frozen=True)
class Material:
    name: str
    debut: int
    mass: int
    stiffness: int
    transfer: int
    life: int  # km to exhaust a balanced shell in the absence of impacts
    fee: int
    cost: int
    repair: int
    detail: str


MATERIALS = (
    Material("Riveted alloy", 1967, 62, 104, 99, 980, 2, 11, 3, "Aluminium sheet  /  Riveted seams"),
    Material("Honeycomb", 1967, 56, 113, 96, 900, 4, 18, 6, "Alloy skins  /  Bonded aluminium core"),
    Material("Glass fibre", 1974, 51, 109, 89, 1140, 5, 25, 9, "Glass cloth  /  Epoxy  /  Foam core"),
    Material("Carbon fibre", 1981, 44, 130, 87, 1320, 7, 38, 14, "Carbon cloth  /  Epoxy  /  Honeycomb"),
)
LAYUPS = ("Light", "Balanced", "Reinforced")
# Symmetric lay-ups. Off-axis pairs carry shear, transverse plies spread a strike.
PLIES = ((0, 45, -45), (0, 45, -45, 90), (0, 45, -45, 90, 45, -45))
LIMIT = 300  # remaining life in thousandths


def _check(ok, reason="Invalid materials records."):
    if not ok:
        raise ValueError(reason)


def _int(n, high):
    return type(n) is int and 0 <= n <= high


def _index(material, layup):
    _check(_int(material, 3) and _int(layup, 2), "Choose a material and construction.")
    return 3 * material + layup


def unlock(c, material):
    if c.year < MATERIALS[material].debut:
        return f"Available from {MATERIALS[material].debut}."
    if material == 3 and not c.factory.levels[3]:
        return "Upgrade the Materials lab to level 1 in winter."
    return ""


def quality(c):
    factory = c.factory
    study = c.research.studies[1]
    know = sum(factory.teams[i].knowledge for i in (1, 4))
    return min(100, 52 + c.technical.design_skill(1) // 4 + know // 10
               + 4 * factory.levels[2] + 6 * factory.levels[3] + (8 if study and study.proven else 0))


@dataclass(frozen=True)
class Sample:
    material: int
    layup: int
    quality: int

    @property
    def spec(self):
        return MATERIALS[self.material]

    @property
    def name(self):
        return f"{self.spec.name} / {LAYUPS[self.layup]}"

    @property
    def cost(self):
        return self.spec.cost + (0, 2, 6)[self.layup]

    @property
    def rounds(self):
        return 2 if self.material >= 2 or self.layup == 2 else 1

    @property
    def mass(self):
        return self.spec.mass + (-6, 0, 7)[self.layup]

    @property
    def stiffness(self):
        # The core separates the skins. Diagonal fibre pairs add shear stiffness.
        if self.material < 2:
            skin = (-10, 0, 7)[self.layup]
        else:
            angles = PLIES[self.layup]
            skin = 7 * (angles.count(90) - 1) + 9 * (angles.count(45) - 1)
        return self.spec.stiffness + skin + (self.quality - 75) // 4

    @property
    def transfer(self):
        return self.spec.transfer + (14, 0, -11)[self.layup] - (self.quality - 75) // 5

    @property
    def life(self):
        return round(self.spec.life * (0.68, 1, 1.32)[self.layup] * (0.6 + self.quality / 200))

    @property
    def peak_load(self):
        # Reference coupon carries 2 kN before damage. Better load spreading
        # raises the peak force the specimen can take on the bench.
        return round(2 * (100 / self.transfer) ** 1.5, 2)

    def bend_load(self, mm):
        """Three-point bend trace in kN. Metal yields, laminates lose load abruptly."""
        rate = self.stiffness / 200  # reference coupon 0.5 kN/mm
        limit = self.peak_load / rate
        if mm <= limit:
            return rate * mm
        drop = (0.08, 0.23, 0.45, 0.68)[self.material]
        return self.peak_load * max(0, 1 - drop * (mm - limit))

    def effect(self, condition=1000, prototype=None):
        mod = prototype or Modification()
        loss = (1000 - condition) // 50
        return Construction(hp=mod.hp, kg=mod.kg + self.mass - 64, wear=mod.wear,
                            grip=mod.grip + round((self.stiffness - 100) / 2) - loss,
                            transfer=self.transfer + loss, recipe=_index(self.material, self.layup),
                            condition=condition)


@dataclass
class Tub:
    recipe: int
    condition: int = 1000
    km: int = 0
    repaired: bool = False
    peak: float = 0.0  # maximum absolute twist at the last race, degrees
    zone: int = 0  # section with the highest load
    residual: float = 0.0  # sub-thousandth structural wear carried to the next race


@dataclass(frozen=True)
class Order:
    seat: int
    recipe: int


@dataclass
class Materials:
    samples: list[Sample | None] = field(default_factory=lambda: [None] * 12)
    fitted: list[Tub | None] = field(default_factory=lambda: [None, None])
    order: Order | None = None

    def effect(self, seat, prototype=None):
        tub = self.fitted[seat]
        if tub is None:
            return prototype
        return self.samples[tub.recipe].effect(tub.condition, prototype)

    def candidate(self, c, material, layup):
        return self.samples[_index(material, layup)] or Sample(material, layup, quality(c))

    def issue(self, c, action, seat, material, layup):
        index = _index(material, layup)
        _check(_int(seat, 1) and action in ("test", "build", "repair"))
        if c.season.complete:
            return "Finish the year to reopen the lab."
        if c.season.checkpoint is not None:
            return "Finish the current weekend first."
        tub = self.fitted[seat]
        sample = self.samples[index]
        if action == "repair":
            if not tub or tub.condition == 1000 or tub.repaired:
                return "Only one repair per damaged tub."
            if self.order and self.order.seat == seat:
                return "A replacement is already on order."
            cost = self.samples[tub.recipe].spec.repair
        elif unlock(c, material):
            return unlock(c, material)
        elif action == "test":
            if sample:
                return "This sample has already passed."
            cost = MATERIALS[material].fee
        else:
            if not sample:
                return "Test this construction first."
            if tub and tub.recipe == index and tub.condition == 1000:
                return "Already fitted at full strength."
            problem = c.project_issue(TUB, sample.rounds)
            if problem:
                return problem
            cost = sample.cost
        return "Insufficient funds after reserves." if cost > c.available else ""

    def test(self, c, material, layup):
        issue = self.issue(c, "test", 0, material, layup)
        _check(not issue, issue)
        # One batch per recipe and year. Reloading never rerolls the test.
        rng = Random(f"coupon/{c.seed}/{c.year}/{material}/{layup}")
        grade = max(52, min(100, quality(c) + rng.randint(-6, 6)))
        sample = Sample(material, layup, grade)
        self.samples[_index(material, layup)] = sample
        c.funds -= sample.spec.fee
        c.journal.append(f"{sample.name}   Coupon passed at {sample.quality}% quality   -£{sample.spec.fee}k")
        c._bind()

    def build(self, c, seat, material, layup):
        issue = self.issue(c, "build", seat, material, layup)
        _check(not issue, issue)
        self.order = Order(seat, _index(material, layup))
        sample = self.samples[self.order.recipe]
        c.funds -= sample.cost
        c.journal.append(f"Car 0{7 + seat}   {sample.name}   New tub   -£{sample.cost}k")
        if c.winter:
            self.deliver(c)
            c.factory.complete(TUB)
        else:
            c.schedule_project(TUB, sample.rounds)
        c._bind()

    def deliver(self, c):
        seat, recipe = self.order.seat, self.order.recipe
        self.fitted[seat] = Tub(recipe)
        self.order = None
        c.journal.append(f"R{len(c.season.records) + 1:02}   Car 0{7 + seat}   {self.samples[recipe].name} fitted")

    def repair(self, c, seat):
        issue = self.issue(c, "repair", seat, 0, 0)
        _check(not issue, issue)
        tub = self.fitted[seat]
        cost = self.samples[tub.recipe].spec.repair
        c.funds -= cost
        tub.condition = 1000
        tub.residual = 0.0
        tub.repaired = True
        c.journal.append(f"Car 0{7 + seat}   Tub repaired   -£{cost}k")
        c._bind()

    def finish(self, c, gp, distances):
        for seat, tub in enumerate(self.fitted):
            if not tub:
                continue
            km = max(0, distances[seat])
            sample = self.samples[tub.recipe]
            loss = round(1000 * km / sample.life)
            flex = getattr(gp.cars[seat], "flex", None) if hasattr(gp, "cars") else None
            if flex:
                tub.peak = round(flex.state.peak, 3)
                tub.zone = flex.stress.index(max(flex.stress))
                total = tub.residual + flex.loss
                loss += int(total)
                tub.residual = total - int(total)
            if hasattr(gp, "health") and not (flex and flex.state.shock):
                # A pit repair clears the axle, but the tub still took the hit.
                health = gp.health[seat]
                if health.last_impact >= 0:
                    axles = ("Front", "Rear")
                    residual = max(health.damage[k] for k in axles)
                    fixes = sum(any(k in work for k in axles) for _, work in health.repairs)
                    loss += round((0.4 + 4 * residual + 1.5 * fixes) * sample.transfer)
            tub.km += round(km)
            tub.condition -= loss
            if tub.condition < LIMIT:
                self.fitted[seat] = None
                note = "Tub withdrawn, standard chassis fitted"
            elif loss:
                note = f"{sample.name}   {tub.condition / 10:.1f}% life"
            else:
                continue
            c.journal.append(f"R{len(c.season.records):02}   Car 0{seat + 7}   {note}")

    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, data, c):
        _check(isinstance(data, dict) and data.keys() == cls.__dataclass_fields__.keys())
        lab = cls()
        samples, fitted, order = data["samples"], data["fitted"], data["order"]
        _check(isinstance(samples, list) and len(samples) == len(lab.samples))
        _check(isinstance(fitted, list) and len(fitted) == 2)
        for i, row in enumerate(samples):
            if row is not None:
                sample = Sample(**row)
                _check(_index(sample.material, sample.layup) == i and not unlock(c, sample.material))
                _check(_int(sample.quality, 100) and sample.quality >= 52)
                lab.samples[i] = sample
        for seat, row in enumerate(fitted):
            if row is not None:
                tub = Tub(**row)
                # v0.14.52 tubs predate twist telemetry.
                _check(row.keys() == asdict(tub).keys() or row.keys() == {"recipe", "condition", "km", "repaired"})
                _check(_int(tub.recipe, 11) and lab.samples[tub.recipe])
                _check(type(tub.peak) in (float, int) and 0 <= tub.peak <= 5 and _int(tub.zone, 2))
                _check(type(tub.residual) in (int, float) and 0 <= tub.residual < 1)
                _check(_int(tub.condition, 1000) and tub.condition >= LIMIT)
                _check(_int(tub.km, 1000000) and type(tub.repaired) is bool)
                _check(c.season.records or tub == Tub(tub.recipe))
                lab.fitted[seat] = tub
        job = next((j for j in c.factory.jobs if j.part == TUB), None)
        _check((order is None) == (job is None))
        if order is not None:
            lab.order = Order(**order)
            _check(_int(lab.order.seat, 1) and _int(lab.order.recipe, 11))
            sample = lab.samples[lab.order.recipe]
            _check(sample and job.work == sample.rounds * UNITS)
        return lab
