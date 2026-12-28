"""Season parts register and factory production. Prices are in thousands of pounds."""
from dataclasses import asdict, dataclass, field, replace
from random import Random

from .damage import WING_JOBS, fitted_wings
from .factory import GROUPS, PRODUCTION, UNITS, Job

FAMILIES = ("Gearbox", "Suspension", "Brakes", "Wing assembly")
CODES = ("GB", "SU", "BR", "WG")
METHODS = ("Standard", "Precision", "Rush", "Rework")
WORK = (140, 240, 70, 100)
COST = (12, 9, 7, 10)
CARS = ("07", "08")
BOXES = ("Box 07", "Box 08")
RACK, SHOP, SCRAP = "Stores", "Workshop", "Scrap"
CAPACITY = 6
LIMIT = 40  # Maximum measured deviation, micrometres.
CHECK_COST = 2
SERVICE = (("Gearbox",), ("Front", "Rear"), ("Brakes",), WING_JOBS)
LIFE = (190, 220, 150, 245)  # km of ordinary use before retirement at the datum quality


def _check(ok, reason="Invalid parts register."):
    if not ok:
        raise ValueError(reason)


def _int(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def _open(c):
    if c.season.complete:
        return "The season is complete."
    if c.season.checkpoint is not None:
        return "Finish the weekend before changing parts."
    return ""


def specification(c, family):
    design = c.designs[0]
    rank = (design.engine, design.chassis, design.reliability, c.aero.stage)[family]
    study = c.research.studies[(2, 3, 4, 0)[family]]
    return 1 + rank + int(bool(study and study.proven))


@dataclass
class Part:
    family: int
    number: int
    location: str = RACK
    spec: int = 1
    method: int = 0
    deviation: int = 20
    inspected: bool = True
    km: float = 0.0
    condition: int = 100
    rebuilds: int = 0

    @property
    def serial(self):
        return f"{CODES[self.family]}-{self.number:02}"

    @property
    def failed(self):
        return self.inspected and self.deviation > LIMIT

    @property
    def usable(self):
        return self.condition >= 25 and not self.failed and self.location not in (SHOP, SCRAP)

    @property
    def grade(self):
        if not self.inspected:
            return "Untested"
        return "Reject" if self.failed else "Pass"

    @property
    def index(self):
        # The reference build scores 80. Better tooling and newer drawings extend life.
        return max(5, min(100, 100 - self.deviation + 2 * (self.spec - 1)) - (100 - self.condition) // 2)

    def wear(self, km, damage, repairs=0):
        self.km = round(self.km + km, 4)
        fatigue = km * 75 / LIFE[self.family] * (1 + (80 - self.index) / 100)
        loss = round(fatigue + 55 * min(damage, 1.0) + 10 * repairs)
        self.condition = max(0, self.condition - max(int(km > 0), loss))
        if km and self.deviation > LIMIT:
            self.inspected = True
        if not self.condition:
            self.location = SCRAP
        elif not self.usable:
            self.location = RACK


@dataclass(frozen=True)
class Order:
    family: int
    method: int
    number: int
    spec: int
    skill: int

    @property
    def work(self):
        return WORK[self.method]

    @property
    def cost(self):
        base = COST[self.family]
        return (base, base + 7, base + 4, (base + 1) // 2)[self.method]

    @property
    def tolerance(self):
        """Uniform machining error range signed when work starts."""
        low = (6, 0, 15, 8)[self.method]
        high = (52, 25, 78, 38)[self.method]
        return low, max(low + 1, high - self.skill // 5)

    @property
    def reject_rate(self):
        low, high = self.tolerance
        return round(100 * max(0, high - LIMIT) / (high - low + 1))

    def error(self, c):
        random = Random(f"works/{c.seed}/{c.year}/{self.family}/{self.method}/{self.number}")
        return random.randint(*self.tolerance)


def quote(c, family, method, part=None):
    _check(_int(family, 0, 3) and _int(method, 0, 3), "Choose a production method.")
    group = GROUPS[PRODUCTION[family]][0]
    team = c.factory.teams[group]
    # Specialist staff, equipment and later manufacturing techniques tighten tolerances.
    era = 0 if c.year < 1975 else 5 if c.year < 1985 else 12 if c.year < 1995 else 20
    skill = min(100, c.factory.rate(group) // 6 + team.knowledge // 3
                + c.technical.planning // 4 + 3 * c.factory.levels[1] + era)
    if method == 3:
        _check(part is not None and part.family == family, "Select the part to rework.")
        return Order(family, method, part.number, part.spec, skill)
    return Order(family, method, len(c.parts.rows[family]) + 1, specification(c, family), skill)


@dataclass
class Stores:
    rows: list = field(default_factory=lambda: [[] for _ in FAMILIES])
    orders: list = field(default_factory=list)

    @classmethod
    def start(cls, wings=False):
        stores = cls()
        for family in range(4 if wings else 3):
            stores.issue_set(family)
        return stores

    def issue_set(self, family):
        if not self.rows[family]:
            self.rows[family] = [Part(family, j, where) for j, where in enumerate((*CARS, RACK), 1)]

    def units(self, family):
        return [p for p in self.rows[family] if p.location != SCRAP]

    def find(self, family, where):
        return next((p for p in self.rows[family] if p.location == where), None)

    def box(self, seat):
        return next((p for row in self.rows for p in row if p.location == BOXES[seat]), None)

    def pending(self, family):
        return next((order for order in self.orders if order.family == family), None)

    def eta(self, c, order):
        if c.winter:
            return 1
        part = PRODUCTION[order.family]
        return len(c.season.records) + 1 + c.factory.duration(part, order.work)

    def issue(self, c, order):
        if not isinstance(order, Order) or not _int(order.family, 0, 3) or not _int(order.method, 0, 3):
            return "Unknown manufacturing order."
        family = order.family
        if _open(c):
            return _open(c)
        if not self.rows[family]:
            return "Develop wings before ordering assemblies."
        if order.method == 3:
            if not _int(order.number, 1, len(self.rows[family])):
                return "Unknown part."
            p = self.rows[family][order.number - 1]
            if p.location != RACK:
                return "Return the part to stores first."
            if p.rebuilds >= 2:
                return "Rework limit reached."
            if p.condition >= 90 and not p.failed:
                return "Rework requires damage or a failed inspection."
        elif len(self.units(family)) >= CAPACITY:
            return "Stores full. Scrap an unused part."
        if order.cost > c.available:
            return "Insufficient funds after reserves."
        return c.project_issue(PRODUCTION[family], order.work / UNITS)

    def place(self, c, order):
        issue = self.issue(c, order)
        _check(not issue, issue)
        family = order.family
        part = self.rows[family][order.number - 1] if order.method == 3 else None
        _check(order == quote(c, family, order.method, part), "Review the revised factory order.")
        c.funds -= order.cost
        if part:
            part.location = SHOP
        self.orders.append(order)
        key = PRODUCTION[family]
        c.journal.append(f"{FAMILIES[family]}   {METHODS[order.method]}   -£{order.cost}k")
        if c.winter:
            self.deliver(c, family)
            c.factory.complete(key)
        else:
            c.factory.jobs.append(Job(key, order.work))
        c._bind()

    def deliver(self, c, family):
        order = self.pending(family)
        self.orders.remove(order)
        if order.method == 3:
            p = self.rows[family][order.number - 1]
            p.location = RACK
            p.rebuilds += 1
            p.condition = max(p.condition, 98 - 5 * p.rebuilds)
            p.inspected = True
            p.deviation = min(p.deviation, order.error(c))
            result = "Reworked and certified"
        else:
            p = Part(family, order.number, spec=order.spec, method=order.method,
                     deviation=order.error(c), inspected=False)
            self.rows[family].append(p)
            result = "Delivered for inspection"
        c.journal.append(f"R{len(c.season.records) + 1:02}   {p.serial}   {result}   Parts F7")


    def action_issue(self, c, p, target):
        if _open(c):
            return _open(c)
        if not isinstance(p, Part) or not _int(p.family, 0, 3):
            return "Select a part."
        if not any(unit is p for unit in self.units(p.family)) or p.location == SHOP:
            return "Select a part in stock."
        if target == "Inspect":
            if p.inspected:
                return "Already inspected."
            if c.available < CHECK_COST:
                return "Insufficient funds for inspection."
        elif target == SCRAP:
            if p.location != RACK:
                return "Return the part to stores before scrapping."
        elif target == RACK:
            if p.location not in BOXES:
                return "Fit another part to remove this one."
        elif target in (*CARS, *BOXES):
            if p.location in CARS:
                return "Fit a replacement first."
            if not p.usable:
                return "Rework this part before use."
            if target in BOXES and self.box(BOXES.index(target)):
                return "Unpack the existing spare first."
        else:
            return "Unknown stores operation."
        return ""

    def act(self, c, p, target):
        issue = self.action_issue(c, p, target)
        _check(not issue, issue)
        if target == "Inspect":
            p.inspected = True
            c.funds -= CHECK_COST
            notice = f"{p.grade}   {p.deviation} µm   -£{CHECK_COST}k"
            if p.failed:
                p.location = RACK
        else:
            if target in CARS:
                old = self.find(p.family, target)
                if old:
                    old.location = RACK
            p.location = target
            notice = f"Car {target}" if target in CARS else target
        c.journal.append(f"{p.serial}   {notice}")
        self.cover(c)
        c._bind()
        return notice

    def cover(self, c):
        """Use a certified spare or run a less efficient loan assembly until replaced."""
        for family, row in enumerate(self.rows):
            if not row:
                continue
            for seat, car in enumerate(CARS):
                if self.find(family, car):
                    continue
                options = [p for p in row if p.location in (RACK, BOXES[seat]) and p.inspected and p.usable]
                if options:
                    best = max(options, key=lambda p: (p.location == BOXES[seat], p.index))
                    best.location = car
                    c.journal.append(f"{FAMILIES[family]}   {best.serial} covers car {car}")
                elif not any(f"Loan {FAMILIES[family]}   Car {car}" in entry for entry in c.journal):
                    c.journal.append(f"Loan {FAMILIES[family]}   Car {car}   Reduced performance")

    def lineup(self, c):
        """Freeze serials and performance for each seat. A stock grid keeps its old event key."""
        sets = []
        for seat in range(2):
            units = []
            for family, row in enumerate(self.rows):
                if not row or (family == 3 and not c.aero.wings[seat].fitted):
                    continue
                p = self.find(family, CARS[seat])
                units.append((family, p.number, p.index) if p else (family, 0, 33))
            spare = self.box(seat)
            if spare and (spare.family != 3 or c.aero.wings[seat].fitted):
                reserve = (spare.family, spare.number, spare.index)
            else:
                reserve = None
            sets.append((tuple(units), reserve))
        if all(not spare and all(n == seat + 1 and score == 80 for _, n, score in units)
               for seat, (units, spare) in enumerate(sets)):
            return None
        return tuple(sets)

    def finish(self, c, gp, distances):
        """Settle only completed work. A cancelled or restarted race never spends a spare."""
        if not hasattr(gp, "health"):
            return
        for seat, km in enumerate(distances):
            h = gp.health[seat]
            spare = self.box(seat)
            for family, row in enumerate(self.rows):
                if not row or (family == 3 and not gp.wings[seat].fitted):
                    continue
                old = self.find(family, CARS[seat])
                repairs = service_laps(h, family, gp.wings[seat])
                residual = max(h.damage[key] for key in SERVICE[family])
                if family == 3:
                    residual = max(0.0, residual - 0.12) * 0.8
                if repairs and spare and spare.family == family:
                    # The garage odometer includes timed sessions. Only distance
                    # after the stop belongs to the spare, estimated at lap boundaries.
                    stint = max(0, gp.race.distance[seat] - repairs[0] * gp.track.length) / 1000
                    stint = min(km, stint)
                    if old:
                        old.location = RACK
                        old.wear(km - stint, 0.28)
                    spare.location = CARS[seat]
                    c.journal.append(f"Car {CARS[seat]}   L{repairs[0]}   Fitted spare {spare.serial}")
                    spare.wear(stint, residual, len(repairs) - 1)
                elif old:
                    old.wear(km, residual, len(repairs))
                for p in (old, spare if spare and spare.family == family and repairs else None):
                    if p and not p.usable:
                        status = "Scrapped" if p.location == SCRAP else "Withdrawn"
                        c.journal.append(f"{p.serial}   {status}   {p.condition}%   Parts F7")
        self.cover(c)

    def record(self):
        return asdict(self)

    @classmethod
    def read(cls, raw, c):
        _check(isinstance(raw, dict) and raw.keys() == cls.__dataclass_fields__.keys())
        rows, orders = raw["rows"], raw["orders"]
        _check(isinstance(rows, list) and len(rows) == 4)
        _check(isinstance(orders, list) and len(orders) <= c.factory.slots)
        stores = cls()
        for family, entries in enumerate(rows):
            _check(isinstance(entries, list) and len(entries) <= 1000)
            _check(len(entries) >= 3 if family != 3 or c.aero.stage else not entries)
            for n, entry in enumerate(entries, 1):
                p = Part(**entry)
                _check(entry == asdict(p) and _int(p.family, family, family) and _int(p.number, n, n))
                _check(p.location in (*CARS, *BOXES, RACK, SHOP, SCRAP))
                _check(_int(p.method, 0, 2) and _int(p.spec, 1, specification(c, family)))
                _check(_int(p.deviation, 0, 78) and type(p.inspected) is bool)
                _check(_int(p.condition, 0, 100) and _int(p.rebuilds, 0, 2))
                _check(type(p.km) in (float, int) and 0 <= p.km <= 1e7)
                _check(p.location == SCRAP or p.condition > 0)
                if p.location in CARS + BOXES:
                    _check(p.usable)
                stores.rows[family].append(p)
            _check(len(stores.units(family)) <= CAPACITY)
            for tag in (*CARS, SHOP):
                _check(sum(p.location == tag for p in stores.rows[family]) <= 1)
        for tag in BOXES:
            _check(sum(p.location == tag for row in stores.rows for p in row) <= 1)
        jobs = {job.part: job for job in c.factory.jobs if job.part in PRODUCTION}
        for entry in orders:
            order = Order(**entry)
            i = order.family
            _check(entry == asdict(order) and _int(i, 0, 3) and stores.rows[i])
            _check(_int(order.method, 0, 3) and _int(order.number, 1, 1000))
            _check(_int(order.spec, 1, specification(c, i)) and _int(order.skill, 0, 100))
            job = jobs.pop(PRODUCTION[i], None)
            _check(job and job.work == order.work)
            if order.method == 3:
                p = stores.find(i, SHOP)
                _check(p and p.number == order.number and p.spec == order.spec and p.rebuilds < 2)
            else:
                _check(order.number == len(stores.rows[i]) + 1 and len(stores.units(i)) < CAPACITY)
            stores.orders.append(order)
        _check(not jobs)
        for i in range(4):
            order = stores.pending(i)
            _check(bool(stores.find(i, SHOP)) == bool(order and order.method == 3))
        return stores


def distance_readings(c, gp):
    """Sum deltas across all three engines per car, before season stock is advanced."""
    if getattr(gp, "engines", None) is None:
        if not hasattr(gp.race, "distance"):
            return (0, 0)
        return tuple(max(0, metres) / 1000 for metres in gp.race.distance[:2])
    return tuple(sum(new.km - old.km for new, old in zip(gp.engines.units[i], c.stock.pool.units[i]))
                 for i in range(2))


def service_laps(health, family, wing):
    if family == 3:
        # The factory serial covers a complete set. Single-end jobs fit a
        # like-for-like wing, leaving the packed assembly available.
        required = set(fitted_wings(wing))
        if not required:
            return []
        return [*health.legacy_wing_laps, *(lap for lap, work in health.repairs if required.issubset(work))]
    return [lap for lap, work in health.repairs if any(job in work for job in SERVICE[family])]


def install(run, hardware):
    run.hardware = hardware
    if hardware is not None:
        for i in (0, 1):
            equip(run, i)


def equip(run, seat, *, announce=False):
    """Derive the running parts from the entry and logged services, including after restore."""
    if seat >= 2 or not run.hardware:
        return
    units, spare = run.hardware[seat]
    scores = [80] * 4
    for family, _, score in units:
        scores[family] = score
    if spare and hasattr(run, "health"):
        family, number, score = spare
        health = run.health[seat]
        laps = service_laps(health, family, run.wings[seat])
        if laps:
            scores[family] = score
            if announce and laps == [health.repairs[-1][0]]:
                run.post(f"0{seat + 7}  Fitted spare {CODES[family]}-{number:02}", "pit")
    car = run.cars[seat]
    car.build_drive = 1.0 + (scores[0] - 80) * 0.00065
    car.build_grip = 1.0 + (scores[1] - 80) * 0.00038
    car.build_braking = 1.0 + (scores[2] - 80) * 0.001
    car.build_stress = tuple(max(0, 65 - s) / 50 for s in scores[:3])
    wing = run.wings[seat]
    if wing.fitted:
        car.wing = replace(wing, quality=max(75, min(125, wing.quality + round((scores[3] - 80) / 4))))
