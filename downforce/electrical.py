"""The car's charging circuit, sampled on the 10 Hz engine clock.

Battery capacity is measured in Ah. The regulator, load curves, ageing rates
and service times are game calibration, independent of the engine serial.
"""

from dataclasses import asdict, dataclass, fields

SIZES = ("light", "standard", "endurance")
MODES = ("normal", "save", "isolate")
JOBS = ("Battery", "Alternator")
STOCK = (1, 0, 1.0, 0.0, 0.0, 0.0, 0.0)


def _unit(x):
    return min(1.0, max(0.0, x))


def _check(valid):
    if not valid:
        raise ValueError("Invalid charging system record")


def _number(x, low=0, high=1):
    return type(x) in (float, int) and low <= x <= high


def read_setup(pair):
    _check(type(pair) in (list, tuple) and len(pair) == 2)
    for row in pair:
        _check(type(row) in (list, tuple) and len(row) == len(STOCK))
        _check(all(type(n) is int and n in range(3) for n in row[:2]))
        _check(all(_number(n) for n in row[2:]))
    return tuple(tuple(row) for row in pair)


def fit(run, pair, *, trial=False):
    run.electrical_setup = read_setup(pair) if pair is not None else None
    for i, car in enumerate(run.cars):
        config = run.electrical_setup[i] if i < 2 and run.electrical_setup else STOCK
        car.electrical = system = Electrical(*config)
        if trial and i == 0:
            system.belt = system.slip = 1.0
            system.charge = 0.20
            system.voltage = system.open_voltage


def equipment(run):
    # Workshop chargers top up the same packs between outings. Battery
    # health and all hardware wear stay on the chassis.
    return tuple(c.electrical.config for c in run.cars[:2])


@dataclass(slots=True)
class Electrical:
    size: int = 1
    mode: int = 0
    health: float = 1.0
    wear: float = 0.0
    belt: float = 0.0
    regulator: float = 0.0
    wiring: float = 0.0
    charge: float = 1.0
    temperature: float = 22.0
    alternator_temp: float = 22.0
    voltage: float = 12.8
    output: float = 0.0
    load: float = 0.0
    rpm: float = 0.0
    slip: float = 0.0
    cranking: bool = False
    blackout: float = 0.0
    warning: str = ""
    quiet: float = 0.0
    tick: int = 0

    @property
    def config(self):
        return self.size, self.mode, self.health, self.wear, self.belt, self.regulator, self.wiring

    @property
    def capacity(self):
        return (8, 14, 20)[self.size]

    @property
    def usable(self):
        cold = _unit((15 - self.temperature) / 55)
        return self.capacity * max(0.1, self.health) * (1 - 0.52 * cold)

    @property
    def extra_mass(self):
        return (-2, 0, 3)[self.size]

    @property
    def isolated(self):
        return self.mode == 2

    @property
    def charging_wear(self):
        return max(self.wear, self.belt, self.regulator, self.wiring)

    @property
    def minutes(self):
        deficit = self.load - self.output
        if deficit <= 0.05 or self.cranking:
            return None
        return self.charge * self.usable * 60 / deficit

    @property
    def open_voltage(self):
        knee = _unit((0.08 - self.charge) / 0.08)
        return 11.95 + 0.85 * self.charge - 4.8 * knee - 0.8 * (1 - self.health)

    @property
    def fault(self):
        if self.failure or (self.charge <= 0.001 and self.voltage < 8.5):
            return "Flat battery"
        if self.voltage > 14.9:
            return "Overvoltage"
        if self.voltage < 11.5 and not self.cranking:
            return "Low voltage"
        if self.belt >= 1:
            return "Broken belt"
        if self.wear >= 1:
            return "Alternator failure"
        if self.wiring > 0.65:
            return "Wiring fault"
        if self.slip > 0.12:
            return "Belt slip"
        if self.rpm > 2500 and self.output < 0.1 and not self.isolated:
            return "No charge"
        return ""

    @property
    def failure(self):
        if self.blackout >= 1.5:
            return "Starter failure" if self.cranking else "Electrical failure"
        return ""

    @property
    def starter_speed(self):
        if self.charge < 0.006 or self.health <= 0.05:
            return 0.0
        return _unit((self.voltage - 8.0) / 2.0)

    @property
    def pump_factor(self):
        return _unit((self.voltage - 7.6) / 3.9)

    @property
    def spark_loss(self):
        return _unit((11.2 - self.voltage) / 3.4) ** 1.5

    @property
    def shaft_watts(self):
        return self.output * self.voltage / 0.62

    def drive_factor(self, power):
        if self.failure:
            return 0.0
        extra = max(0, self.shaft_watts - 440)
        return (0.975 if self.mode == 1 else 1.0) * (1 - min(0.08, extra / max(1, power)))

    def select(self, mode):
        if type(mode) is not int or mode not in range(3):
            raise ValueError("Invalid electrical mode")
        self.mode = mode
        if self.isolated:
            self.output = 0.0
            self.voltage = min(self.voltage, self.open_voltage)

    def service(self, parts):
        if "Battery" in parts:
            self.charge = self.health = 1.0
            self.temperature = 22.0
            self.blackout = 0.0
            self.voltage = self.open_voltage
        if "Alternator" in parts:
            self.wear = self.belt = self.regulator = self.wiring = self.slip = 0.0
            self.alternator_temp = 30.0
            # Return a repaired unit to circuit. Keep a requested Save order.
            if self.isolated:
                self.select(0)
            self.voltage = self.open_voltage
        if any(p in parts for p in JOBS):
            self.warning, self.quiet = "", 0.0

    def step(self, car, dt, throttle, ambient, *, failures=True, in_pit=False):
        if dt <= 0:
            return
        self.tick += 1
        self.cranking = bool(car.clutch and car.clutch.stalled and not in_pit)
        self.rpm = 0.0 if self.cranking else float(car.IDLE_RPM if in_pit else max(0, car.rpm))
        rev = _unit(self.rpm / car.REDLINE_RPM)
        gas = 0.0 if in_pit or self.cranking else _unit(throttle)
        # Later cars operate more control equipment and a larger generator.
        era = _unit(((car.lube.year if car.lube else 1967) - 1967) / 32)
        pump = (5.0 + 2.0 * gas) if car.delivery and car.delivery.running else 0.0
        ignition = 2.8 + 3.2 * rev + 1.5 * era
        auxiliary = (1.2 if self.mode == 1 else 6.6 + 4.2 * era)
        self.load = pump + ignition + auxiliary + (128.0 if self.cranking else 0)
        self.slip = _unit((self.belt - 0.56) / 0.44) * (0.52 + 0.48 * rev)
        if self.belt >= 1:
            self.slip = 1.0
        # At idle the alternator may not keep pace with the consumers.
        drive = _unit((self.rpm * (1 - self.slip) - 650) / 3250)
        efficiency = 1 - _unit((self.wear - 0.5) * 2) ** 2
        available = (33 + 15 * era) * drive * efficiency
        if self.isolated:
            available = 0.0
        heat = _unit((self.alternator_temp - 105) / 55)
        available *= 1 - 0.65 * heat
        # Worn insulation drops voltage and can intermittently open the circuit.
        bad = _unit((self.wiring - 0.5) * 2)
        if bad and self.tick % 37 < int(bad * 11):
            available = 0.0
        over = _unit((self.regulator - 0.66) / 0.34)
        regulated = 14.15 + 3.45 * over
        acceptance = min(1.0, 8 * (1 - self.charge))
        self.output = min(available, self.load + self.capacity * (acceptance + 0.5 * over))
        current = self.output - self.load
        self.charge = _unit(self.charge + dt * current * (0.88 if current > 0 else 1) / (3600 * self.usable))
        # A disabled damage model must not strand a driver who isolates the unit.
        if not failures:
            self.charge = max(self.charge, 0.12)
        resistance = 0.014 * (14 / self.capacity) ** 0.5 * (2 - self.health)
        battery_v = self.open_voltage + min(0, current) * resistance
        support = _unit(1 + current / max(1, self.load)) if current < 0 else 1.0
        # The battery carries the rail below the regulator's cut-in speed.
        self.voltage = max(0.0, battery_v + (regulated - battery_v) * support**5 - 1.6 * bad)
        self.temperature += dt * (ambient + 4 + abs(current) * 0.44 + 30 * over * support
                                  - self.temperature) / 82
        soak = max(0.0, car.thermal.coolant - 100) if car.thermal else 0.0
        self.alternator_temp += dt * (ambient + 12 + 1.65 * self.output + 22 * rev + 1.4 * soak
                                      + 41 * self.slip * (1 - self.slip) - self.alternator_temp) / 36
        if failures:
            excess = max(0.0, self.voltage - 14.9)
            self.health = _unit(self.health - dt * (0.000003 + 0.00004 * max(0, self.temperature - 54)
                                                    + 0.0015 * excess**2))
            self.wear = _unit(self.wear + dt * self.output * (0.0000018 + 0.000045 * heat**2))
            if self.slip < 1:
                self.belt = _unit(self.belt + dt * rev * (0.000053 + 0.00092 * self.slip**2))
            # Sustained under-bonnet heat can damage the regulator before
            # the generator itself fails. Isolating the unit unloads both.
            self.regulator = _unit(self.regulator + dt * self.output * (0.0000011 + 0.00024 * heat**2))
            self.wiring = _unit(self.wiring + dt * (0.000009 + 0.00054 * excess**2))
        lost = self.starter_speed == 0 if self.cranking else self.voltage < 8.0
        self.blackout = min(1.5, self.blackout + dt) if lost and failures and not in_pit else 0.0
        self.quiet = max(0, self.quiet - dt)

    def message(self):
        issue = self.fault
        if issue == self.warning or self.cranking:
            return ""
        urgent = issue in ("Low voltage", "Overvoltage", "Flat battery")
        if self.quiet and not urgent:
            return ""
        self.warning = issue
        self.quiet = 12.0 if issue else 0.0
        return f"{issue}, check F10" if issue else ""

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == {f.name for f in fields(cls)})
        s = cls(**raw)
        read_setup((s.config, STOCK))
        _check(type(s.tick) is int and s.tick >= 0 and type(s.cranking) is bool)
        _check(all(_number(v) for v in (s.charge, s.slip)))
        _check(_number(s.rpm, 0, 40000) and _number(s.voltage, 0, 18))
        _check(_number(s.load, 0, 200) and _number(s.output, 0, 50))
        _check(_number(s.temperature, -80, 180) and _number(s.alternator_temp, -80, 250))
        _check(_number(s.blackout, 0, 1.5) and _number(s.quiet, 0, 12))
        _check(s.warning in ("", "Low voltage", "Overvoltage", "Broken belt", "Belt slip",
                             "No charge", "Alternator failure", "Flat battery", "Wiring fault"))
        _check(not s.isolated or s.output == 0)
        return s
