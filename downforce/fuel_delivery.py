"""Low-pressure pickup, surge volume and regulated engine feed.

The stint owns all fuel. Collector fill represents the fraction of its small
usable hold-up still wet, never extra distance or an allowance to refuel.
Mass, pressure, wear and response times are GP1 gameplay calibration.
"""

from dataclasses import asdict, dataclass, fields

from .ignition import cylinders

JOB = "Fuel pump"
TANKS = ("plain", "baffled", "collector")
MODES = ("main", "auto", "reserve")
STOCK = (0, 0, 0.0, 0.0)
STEP = 0.05  # 20 Hz, six vehicle ticks


def _unit(x):
    return min(1.0, max(0.0, x))


def _check(valid):
    if not valid:
        raise ValueError("Invalid fuel delivery record")


def _number(x, low=0, high=1):
    return type(x) in (float, int) and low <= x <= high


def read_setup(pair):
    _check(type(pair) in (tuple, list) and len(pair) == 2)
    for row in pair:
        _check(type(row) in (tuple, list) and len(row) == 4)
        _check(all(type(x) is int and 0 <= x <= 2 for x in row[:2]))
        _check(all(_number(x) for x in row[2:]))
    return tuple(tuple(row) for row in pair)


def fit(run, pair, *, trial=False):
    run.fuel_setup = read_setup(pair) if pair is not None else None
    for i, car in enumerate(run.cars):
        config = run.fuel_setup[i] if i < 2 and run.fuel_setup else STOCK
        car.delivery = d = Delivery(*config)
        if i >= 2:
            d.mode = 1  # Rival teams let the pressure switch control the spare.
        if trial and i == 1:
            d.wear = max(0.88, d.wear)
        d.backup = d.mode == 2


def equipment(run):
    return tuple(c.delivery.config for c in run.cars[:2])


def _motion(pos, speed, force, tank):
    # A damped free surface. Braking shifts fuel forward, a right turn
    # pushes it left. Baffles oppose cross-flow and damp the rebound.
    damping = (5.6, 12.0, 10.5)[tank]
    speed += STEP * (47.0 * (force - pos) - damping * speed)
    pos += STEP * speed
    if abs(pos) > 1:
        return (1.0 if pos > 0 else -1.0), 0.0
    return pos, speed


@dataclass(slots=True)
class Delivery:
    tank: int = 0
    mode: int = 0
    wear: float = 0.0
    reserve_wear: float = 0.0
    backup: bool = False
    running: bool = True
    pressure: float = 2.5
    target: float = 2.5
    temperature: float = 22.0
    pickup: float = 1.0
    collector: float = 1.0
    side: float = 0.0
    fore: float = 0.0
    lateral_speed: float = 0.0
    fore_speed: float = 0.0
    cavitation: float = 0.0
    starvation: float = 0.0
    peak: float = 0.0
    cut_mask: int = 0
    tick: int = 0
    delay: float = 0.0
    warning: int = 0
    quiet: float = 0.0

    @property
    def config(self):
        return self.tank, self.mode, self.wear, self.reserve_wear

    @property
    def power(self):
        return max(0.0, 1 - self.starvation * 1.12)

    @property
    def heat(self):
        # Slightly lean charges run hotter. During a complete cut only
        # friction remains, handled separately by the cooling model.
        return (1 - self.starvation) * (1 + 1.48 * self.starvation)

    def knock(self, base, throttle):
        lean = self.starvation
        return _unit((base + throttle * 1.6 * lean) * (1 - lean))

    @property
    def failure(self):
        return "Fuel pump failure" if self.wear >= 1 and self.reserve_wear >= 1 else ""

    def select(self, mode):
        self.mode = mode
        self.delay = 0.0
        if mode != 1:
            self.backup = mode == 2
        self.running = (self.reserve_wear if self.backup else self.wear) < 1

    def service(self):
        # Replacing the pump assembly doesn't refill the tank or eliminate
        # starvation caused by an exposed pickup.
        self.wear = self.reserve_wear = self.delay = 0.0
        self.backup = self.mode == 2
        self.running = True

    @staticmethod
    def _capacity(wear):
        return 1.23 * (1 - _unit((wear - 0.52) / 0.48) ** 2)

    def advance(self, car, fraction, gas, mixture, ambient, failures, *, lane=False):
        """Read the vehicle's signed accelerations without consuming its RNG."""
        self.tick += 1
        if (self.tick - 1) % 6:
            return
        throttle = 0.0 if lane else _unit(gas)
        rev = 0.17 if lane else _unit(car.rpm / car.REDLINE_RPM)
        boost = car.turbo.boost * throttle if car.turbo else 0.0
        demand = min(1.15, (0.22 + 0.36 * rev + 0.42 * throttle) * mixture * (1 + 0.09 * boost))
        previous = self.pressure / self.target
        self.target = min(6.0, 2.5 + 1.25 * demand + 0.62 * boost)

        self.temperature += STEP * (ambient + 6 + 11 * demand + 0.12 * max(0, (car.thermal.coolant if car.thermal else 80) - 80)
                                    + 13 * self.cavitation - self.temperature) / (28 + 75 * fraction)
        scale = (0.60, 0.31, 0.38)[self.tank] * (1 - fraction)
        ax, ay = (0, 0) if lane else (car._long_g, car._lat_g)
        self.side, self.lateral_speed = _motion(self.side, self.lateral_speed, -ay * scale, self.tank)
        self.fore, self.fore_speed = _motion(self.fore, self.fore_speed, -ax * scale, self.tank)
        # A rear-centre pickup drains sooner while braking than accelerating.
        exposure = 0.060 * abs(self.side) + 0.048 * self.fore
        self.pickup = _unit((fraction - exposure) / min(0.013, fraction)) if fraction > 0 else 0.0
        capacity = (0.22, 0.55, 2.85)[self.tank]
        balance = self.pickup * 1.55 - demand
        self.collector = _unit(self.collector + STEP * balance / capacity) if fraction else 0.0
        wet = max(self.pickup, _unit(self.collector * 5))
        self.cavitation = _unit(1 - wet + max(0, self.temperature - 53) * 0.028 * demand)

        # A reserve pump shares the same pickup. An automatic switch latches
        # after 0.25 s of weak main flow, never just from a momentary uncovering.
        if self.mode == 1:
            source = self.reserve_wear if self.backup else self.wear
            spare = self.wear if self.backup else self.reserve_wear
            if self._capacity(source) < demand and spare < source:
                self.delay = min(0.25, self.delay + STEP)
                if self.delay >= 0.25:
                    self.backup = not self.backup
                    self.delay = 0.0
            else:
                self.delay = 0.0
        if failures and not lane:
            wear = STEP * (0.000044 * (0.5 + demand) + self.cavitation ** 2 * 0.0026)
            if self.backup:
                self.reserve_wear = _unit(self.reserve_wear + wear)
            else:
                self.wear = _unit(self.wear + wear)
        available = self._capacity(self.reserve_wear if self.backup else self.wear)
        if car.electrical:
            available *= car.electrical.pump_factor
        self.running = available > 0
        # A full rail damps brief interruptions. The regulator prevents an
        # excess of pump capacity from enriching a healthy engine.
        supply = _unit(available * (1 - self.cavitation) / demand)
        ratio = previous + (supply - previous) * (0.46 if supply < previous else 0.32)
        if abs(ratio - supply) < 0.001:
            ratio = supply
        self.pressure = self.target * ratio
        self.starvation = _unit((0.985 - ratio) / 0.985)
        self.peak = max(self.peak, self.starvation)
        self.cut_mask = 0
        if self.starvation:
            count = car.ignition.count if car.ignition else cylinders(car, 0)
            cuts = round(self.starvation * count)
            # Rotate the missed combustion events with the simulation clock.
            for j in range(cuts):
                self.cut_mask |= 1 << ((self.tick // 6 + j * count // cuts) % count)

    def message(self):
        """Debounce pickup flicker at the 10 Hz pit-wall sampling rate."""
        self.quiet = max(0.0, self.quiet - 0.1)
        if not self.running:
            code = 3
        elif self.starvation > 0.10:
            code = 1 if self.cavitation > 0.15 else 2
        elif self.starvation < 0.02:
            code = 4 if self.backup and self.mode == 1 else 0
        else:
            return ""
        if code == self.warning or (self.quiet and code < 3):
            return ""
        self.warning = code
        if code:
            self.quiet = 6.0
        return ("", "Fuel surge, check pickup F1", "Low fuel pressure, pumps F1",
                "Pump stopped, switch pumps F1", "Reserve pump active")[code]

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == {f.name for f in fields(cls)})
        d = cls(**raw)
        read_setup((d.config, STOCK))
        _check(type(d.backup) is bool and type(d.running) is bool)
        _check(d.mode == 1 or d.backup == (d.mode == 2))
        _check(type(d.tick) is int and d.tick >= 0)
        _check(type(d.warning) is int and 0 <= d.warning <= 4)
        _check(type(d.cut_mask) is int and 0 <= d.cut_mask < 65536)
        _check(_number(d.target, 2.5, 6) and _number(d.pressure, 0, d.target))
        _check(_number(d.temperature, -80, 180) and _number(d.quiet, 0, 6))
        _check(_number(d.delay, 0, 0.25) and _number(d.peak) and _number(d.starvation, 0, d.peak))
        _check(all(_number(v) for v in (d.pickup, d.collector, d.cavitation)))
        _check(all(_number(v, -1, 1) for v in (d.side, d.fore)))
        _check(all(_number(v, -40, 40) for v in (d.lateral_speed, d.fore_speed)))
        return d
