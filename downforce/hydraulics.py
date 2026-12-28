"""Independent pedal circuits and, on later cars, an engine-driven supply.

The 10 Hz circuit stores volumes as fractions of rated capacity. Flow is in
litres/minute, losses in ml/second and pressure in bar. These are GP1 tunings.
"""

from dataclasses import asdict, dataclass, fields

from .gear_setup import PADDLE_YEAR

POWER_YEAR = 1986
MODES = ("normal", "conserve", "isolate")
JOBS = ("Hydraulic fluid", "Hydraulic lines", "Hydraulic pump")
STOCK = (0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0)
FAULTS = ("", "Front brake leak", "Rear brake leak", "Front pressure", "Rear pressure",
          "Clutch leak", "Supply leak", "Low fluid", "Low pressure", "Pump failure",
          "Pump wear", "Accumulator wear", "Hot fluid", "Dirty fluid", "Hydraulic failure",
          "Brake circuit failure")


def _unit(value):
    return min(1.0, max(0.0, value))


def _check(ok):
    if not ok:
        raise ValueError("Invalid hydraulic system record")


def _number(value, lower=0, upper=1):
    return type(value) in (int, float) and lower <= value <= upper


def read_setup(pair, year=1999):
    _check(type(pair) in (list, tuple) and len(pair) == 2)
    for row in pair:
        _check(type(row) in (list, tuple) and len(row) == len(STOCK))
        _check(type(row[0]) is int and row[0] in range(3 if year >= POWER_YEAR else 2))
        _check(all(_number(v) for v in row[1:]))
        _check(year >= POWER_YEAR or not (row[3] or row[4]))
    return tuple(tuple(row) for row in pair)


def fit(run, pair, *, trial=False):
    year = run.era.year if run.era else 1967
    run.hydraulic_setup = read_setup(pair, year) if pair is not None else None
    for i, car in enumerate(run.cars):
        config = run.hydraulic_setup[i] if i < 2 and run.hydraulic_setup else STOCK
        car.hydraulics = system = Hydraulics.build(year, car.gear_setup, config)
        if trial and i == 1:
            system.leak = max(system.leak, 0.56)
            system.fluid = min(system.fluid, 0.64)
            system.refresh()


def equipment(run):
    return tuple(c.hydraulics.config for c in run.cars[:2])


@dataclass(slots=True)
class Hydraulics:
    year: int = 1967
    assisted: bool = False
    mode: int = 0
    fluid: float = 1.0
    leak: float = 0.0
    wear: float = 0.0
    accumulator: float = 0.0
    contamination: float = 0.0
    brake_fluid: tuple = (1.0, 1.0)
    brake_leak: tuple = (0.0, 0.0)
    temperature: float = 22.0
    reserve: float = 0.0
    pressure: float = 0.0
    flow: float = 0.0
    relief: float = 0.0
    actuation: float = 0.0
    rpm: float = 0.0
    rate: float = 0.0
    pedal: float = 0.0
    brake_pressure: tuple = (0.0, 0.0)
    brake_rate: tuple = (0.0, 0.0)
    brake_factor: tuple = (1.0, 1.0)
    clutch_factor: float = 1.0
    lost: float = 0.0
    warning: str = ""
    quiet: float = 0.0
    tick: int = 0

    @classmethod
    def build(cls, year, gears=None, config=STOCK):
        mode, fluid, leak, wear, accumulator, dirt, front, rear, f_leak, r_leak = config
        paddle = bool(year >= PADDLE_YEAR and gears and gears.paddles)
        circuit = cls(year, paddle, mode, fluid, leak, wear, accumulator, dirt, (front, rear), (f_leak, r_leak))
        # A charged accumulator can still operate the actuators after a stall.
        circuit.reserve = _unit(fluid / 0.25) if circuit.powered else 0.0
        circuit.refresh()
        return circuit

    @property
    def config(self):
        return (self.mode, self.fluid, self.leak, self.wear, self.accumulator,
                self.contamination, *self.brake_fluid, *self.brake_leak)

    @property
    def powered(self):
        return self.year >= POWER_YEAR

    @property
    def target(self):
        return 140.0 if self.powered else 38.0

    @property
    def capacity(self):
        return 1200 if self.powered else 420

    @property
    def minutes(self):
        times = [level * 300 / rate for level, rate in zip(self.brake_fluid, self.brake_rate, strict=True)
                 if rate > 0]
        if self.rate > 0:
            times.append(self.fluid * self.capacity / self.rate)
        return min(times) / 60 if times else None

    @property
    def failure(self):
        if self.lost >= 1.5:
            return "Brake circuit failure" if max(self.brake_factor) < 0.10 else "Hydraulic failure"
        return ""

    @property
    def fault(self):
        if self.failure:
            return self.failure
        for i, name in enumerate(("Front", "Rear")):
            if self.brake_factor[i] < 0.65:
                return name + " pressure"
        if self.wear >= 1:
            return "Pump failure"
        if self.fluid < 0.25:
            return "Low fluid"
        if self.clutch_factor < 0.72 or (self.powered and self.reserve < 0.48):
            return "Low pressure"
        for i, name in enumerate(("Front", "Rear")):
            if self.brake_leak[i] > 0.01:
                return name + " brake leak"
        if self.leak > 0.01:
            return "Supply leak" if self.powered else "Clutch leak"
        if self.temperature > 105:
            return "Hot fluid"
        if self.wear > 0.70:
            return "Pump wear"
        if self.accumulator > 0.65:
            return "Accumulator wear"
        if self.contamination > 0.65:
            return "Dirty fluid"
        return ""

    def message(self):
        current = self.fault
        if self.warning == current or (self.quiet > 0 and not self.urgent):
            return ""
        self.warning = current
        self.quiet = 12.0 if current else 0.0
        return f"{current}, check F11" if current else ""

    @property
    def urgent(self):
        return min(self.brake_factor) < 0.65 or self.clutch_factor < 0.60 or self.fluid < 0.18 or self.wear >= 1

    def select(self, mode):
        _check(type(mode) is int and mode in range(3 if self.powered else 2))
        self.mode = mode
        if mode == 2:
            self.flow = self.relief = 0.0

    def refresh(self):
        # The front and rear master cylinders do not draw from the pump.
        self.brake_factor = tuple(_unit(level / 0.22) * (1 - hole ** 2)
                                  for level, hole in zip(self.brake_fluid, self.brake_leak, strict=True))
        heat = _unit((self.temperature - 105) / 55)
        seals = (1 - 0.45 * heat) * (1 - 0.40 * _unit((self.contamination - 0.45) / 0.55))
        if self.powered:
            self.pressure = self.target * self.reserve
            self.clutch_factor = _unit(self.reserve / 0.68) * seals
        else:
            self.clutch_factor = _unit(self.fluid / 0.25) * (1 - 0.65 * self.leak ** 2) * seals
            self.pressure = self.target * self.actuation * self.clutch_factor

    def shift(self, paddle):
        """One displacement per completed selection request, even between samples."""
        self.actuation = 1.0
        if self.powered:
            self.reserve = _unit(self.reserve - (0.105 if paddle else 0.065)
                                 * (0.65 if self.mode == 1 else 1) / self.storage)
        self.refresh()
        return (1.12 if self.mode == 1 else 1.0) * (1 + (1 - self.clutch_factor) * (2.4 if paddle else 1.2))

    @property
    def storage(self):
        return 1 - 0.85 * self.accumulator

    def strike(self, end, severity):
        if end == "side":
            self.leak = _unit(self.leak + 0.94 * severity)
        elif end == "rear" and self.powered:
            self.wear = _unit(self.wear + 1.30 * severity)
            self.accumulator = _unit(self.accumulator + severity)
        else:
            i = 0 if end == "front" else 1
            holes = list(self.brake_leak)
            holes[i] = _unit(holes[i] + 0.83 * severity)
            self.brake_leak = tuple(holes)
        self.refresh()

    def service(self, parts):
        if not any(job in parts for job in JOBS):
            return
        if JOBS[1] in parts:
            self.leak = 0.0
            self.brake_leak = (0.0, 0.0)
        if JOBS[2] in parts and self.powered:
            self.wear = self.accumulator = 0.0
            self.reserve = 1.0
            if self.mode == 2:
                self.select(0)
        self.fluid = 1.0
        self.brake_fluid = (1.0, 1.0)
        self.brake_rate = self.brake_pressure = (0.0, 0.0)
        self.temperature = 25.0
        self.contamination = self.lost = self.quiet = self.rate = 0.0
        self.warning = ""
        self.refresh()

    def step(self, car, dt, ambient, *, failures=True, in_pit=False):
        if dt <= 0:
            return
        self.tick += 1
        self.rpm = float(car.IDLE_RPM if in_pit else 0 if car.clutch and car.clutch.stalled else max(0, car.rpm))
        self.assisted = bool(self.year >= PADDLE_YEAR and car.gear_setup and car.gear_setup.paddles)
        rev = _unit(self.rpm / car.REDLINE_RPM)
        gentle = self.mode == 1
        duty = self.actuation * (0.65 if gentle else 1)
        pedal = 0.0 if in_pit else self.pedal
        bias = car.brakes.setup.bias / 100 if car.brakes else 0.60
        peak = 100 * pedal
        self.brake_rate = tuple(hole * (0.22 + 4.2 * pedal) if level else 0.0
                                for hole, level in zip(self.brake_leak, self.brake_fluid, strict=True))
        if failures and max(self.brake_leak):
            self.brake_fluid = tuple(_unit(level - dt * rate / 300)
                                     for level, rate in zip(self.brake_fluid, self.brake_rate, strict=True))
        # A cracked line seeps at rest, then sprays under actuator pressure.
        stress = self.reserve if self.powered else duty
        self.rate = self.leak * (0.60 + 3.6 * stress) * (0.60 if gentle else 1) if self.fluid else 0.0
        if failures:
            self.fluid = _unit(self.fluid - dt * self.rate / self.capacity)
        heat = _unit((self.temperature - 92) / 52)
        vent = 0.0
        if self.powered:
            pickup = _unit(self.fluid / 0.25)
            pump = min(10.0, rev * 18) * pickup * (1 - self.wear**2) * (1 - 0.54 * heat)
            if self.mode == 2:
                pump = 0.0
            ceiling = 0.84 if gentle else 1.0
            draw = (0.54 + 0.66 * duty + 0.70 * self.accumulator) * (0.62 if gentle else 1)
            draw += self.rate * 0.06
            if car.rack and car.rack.powered:
                draw += car.rack.draw(dt)
            # Regulated pump fills a 65 ml accumulator. A worn bladder has
            # less working volume, so the same shift causes a larger drop.
            volume = 0.065 * self.storage
            headroom = max(0.0, ceiling - self.reserve) * volume * 60 / dt
            self.flow = min(pump, draw + headroom)
            self.reserve = _unit(self.reserve + (self.flow - draw) * dt / (60 * volume))
            if not failures:
                self.reserve = max(0.68, self.reserve)
            vent = _unit((pump - self.flow) / 10) * self.reserve
        self.relief = vent
        oil_heat = max(0.0, car.thermal.oil - 90) if car.thermal else 0.0
        goal = ambient + 14 + duty * 30 + 0.55 * oil_heat + 28 * vent + 4 * self.flow + 35 * self.wear
        self.temperature += (goal - self.temperature) * min(1, dt / 35)
        if failures:
            age = 1.0 if self.year < 1977 else 0.76 if self.year < 1994 else 0.58
            self.contamination = _unit(self.contamination + dt * age * (0.000012 + 0.00045 * heat + 0.00033 * self.leak))
            if self.powered:
                cavitation = _unit(1 - self.fluid / 0.25)
                wear = 0.000035 + 0.002 * heat**2 + 0.008 * cavitation + 0.00036 * self.contamination
                self.wear = _unit(self.wear + dt * age * rev * wear * (self.mode != 2))
                self.accumulator = _unit(self.accumulator + dt * age * (self.flow * 0.000009 + 0.00075 * heat))
            if self.temperature > 115:
                self.leak = _unit(self.leak + dt * (self.temperature - 115) * 0.000075)
        self.refresh()
        self.brake_pressure = (peak * bias * self.brake_factor[0], peak * (1 - bias) * self.brake_factor[1])
        dead = max(self.brake_factor) < 0.10 or self.clutch_factor < 0.035
        self.lost = min(1.5, self.lost + dt) if dead and failures and not in_pit else 0.0
        self.quiet = max(0.0, self.quiet - dt)
        self.actuation = max(0.0, self.actuation - dt * 3.5)

    def to_dict(self):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == {f.name for f in fields(cls)})
        h = cls(**raw)
        _check(type(h.year) is int and 1967 <= h.year <= 1999 and type(h.assisted) is bool)
        _check(not h.assisted or h.year >= PADDLE_YEAR)
        _check(type(h.tick) is int and h.tick >= 0 and h.warning in FAULTS)
        for name, limit in (("brake_pressure", 180), ("brake_rate", 10), ("brake_fluid", 1),
                            ("brake_factor", 1), ("brake_leak", 1)):
            item = raw[name]
            _check(type(item) in (list, tuple) and len(item) == 2 and all(_number(v, 0, limit) for v in item))
            setattr(h, name, tuple(item))
        read_setup((h.config, STOCK), h.year)
        _check(all(_number(x) for x in (h.reserve, h.relief, h.actuation, h.clutch_factor)))
        _check(_number(h.flow, 0, 10) and _number(h.rate, 0, 5) and _number(h.rpm, 0, 40000))
        _check(_number(h.temperature, -80, 250) and _number(h.pressure, 0, h.target))
        _check(_number(h.lost, 0, 1.5) and _number(h.quiet, 0, 12) and _number(h.pedal, 0, 1.5))
        _check(h.powered or not (h.flow or h.reserve or h.relief))
        _check(h.mode != 2 or not h.flow)
        return h
