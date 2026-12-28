"""Per-driver effort, heat, hydration and recovery for GP1 race weekends.

Time is in simulation seconds, water in litres, temperatures in degrees C.
The rates and thresholds are gameplay calibrations for short GP1 distances.
"""

from dataclasses import dataclass, field, fields
from math import hypot, sin
from random import Random

BOTTLES = (0.4, 0.8, 1.2)
# Bottle size, automatic drinks, arm, leg, neck and whole-body fatigue,
# core temperature and unreplaced fluid at the start of the next session.
FRESH = (1, True, 0.0, 0.0, 0.0, 0.0, 37.0, 0.0)
STINT_TEST = ((1, False, 0.66, 0.27, 0.54, 0.53, 38.7, 0.41),) + (FRESH,) * 5
FAULTS = ("", "Heat stress", "Dehydration", "Heavy arms", "Heavy legs", "Neck strain", "Fatigue")


def _unit(value):
    return min(1.0, max(0.0, value))


def _valid(ok):
    if not ok:
        raise ValueError("Invalid driver condition")


def _number(n, low=0, high=1):
    return type(n) in (float, int) and low <= n <= high


def read_setup(rows):
    _valid(type(rows) in (tuple, list) and len(rows) == 6)
    for row in rows:
        _valid(type(row) in (tuple, list) and len(row) == len(FRESH))
        _valid(type(row[0]) is int and row[0] in range(3) and type(row[1]) is bool)
        _valid(all(_number(x) for x in row[2:6]))
        _valid(_number(row[6], 37, 41) and _number(row[7], 0, 1.6))
    return tuple(tuple(row) for row in rows)


@dataclass(frozen=True, slots=True)
class Profile:
    strength: float
    endurance: float
    heat: float
    concentration: float
    recovery: float
    experience: float

    @classmethod
    def for_driver(cls, name, year):
        # The same driver keeps their characteristics on changing cars or teams.
        # Independent of weather, mechanical failures and the race RNG.
        rng = Random("GP1 fitness " + name)
        training = 0.10 * _unit((year - 1967) / 32)
        return cls(*(rng.uniform(0.40, 0.88) + training for _ in range(6)))


@dataclass(slots=True)
class DriverCondition:
    name: str
    year: int
    size: int = 1
    auto: bool = True
    arms: float = 0.0
    legs: float = 0.0
    neck: float = 0.0
    fatigue: float = 0.0
    core: float = 37.0
    deficit: float = 0.0
    heart: float = 84.0
    cockpit: float = 26.0
    lateral: float = 0.0
    braking: float = 0.0
    strain: float = 0.0
    sweat: float = 0.0
    swallowed: float = 0.0
    absorbing: float = 0.0
    cooldown: float = 0.0
    pace: int = 1
    tick: int = 0
    warning: str = ""
    quiet: float = 0.0
    profile: Profile = field(init=False)
    impairment: float = field(init=False)

    def __post_init__(self):
        self.profile = Profile.for_driver(self.name, self.year)
        self._focus()

    @property
    def capacity(self):
        return BOTTLES[self.size]

    @property
    def bottle(self):
        return max(0.0, self.capacity - self.swallowed)

    @property
    def hydration(self):
        # This is remaining hydration reserve, not the percentage of body water.
        return _unit(1 - self.deficit / 1.6)

    @property
    def can_drink(self):
        return self.bottle > 1e-6 and not self.cooldown and self.absorbing < 0.10

    def drink(self):
        """A sip takes time to absorb. A full reserve cannot be overfilled."""
        if not self.can_drink:
            return 0.0
        amount = min(self.bottle, 0.10)
        self.swallowed = min(self.capacity, self.swallowed + amount)
        self.absorbing += amount
        self.cooldown = 25.0
        return amount

    @property
    def fault(self):
        if self.core >= 38.8:
            return "Heat stress"
        if self.hydration <= 0.62:
            return "Dehydration"
        peak = max(self.arms, self.legs, self.neck)
        if peak >= 0.62:
            return FAULTS[3 + (self.arms, self.legs, self.neck).index(peak)]
        if self.fatigue >= 0.55:
            return "Fatigue"
        return ""

    def _focus(self):
        load = 0.62 * self.fatigue + 0.38 * max(self.arms, self.legs, self.neck)
        heat = max(0.0, self.core - 38) * (0.25 - 0.10 * self.profile.heat)
        thirst = 0.55 * (1 - self.hydration)
        self.impairment = _unit((load + heat + thirst - 0.29) * (1.53 - 0.47 * self.profile.concentration))

    def advance(self, car, dt, *, ambient, sun, rain, pace, in_pit=False, parade=False):
        """Sample measured loads and the driver's commands at the 10 Hz car clock."""
        self.tick += 1
        self.pace = pace
        p = self.profile
        self.lateral = min(6.0, abs(car._lat_g)) if not in_pit else 0.0
        self.braking = min(6.0, max(0.0, -car._long_g)) if not in_pit else 0.0
        effort = 0.0 if in_pit else car.rack.effort
        pedal = 0.0 if in_pit else car.hydraulics.pedal
        speed = 0.0 if in_pit else abs(car.speed)
        exertion = 0.0 if in_pit else 0.48 if parade else (0.74, 1.0, 1.24)[pace]
        leverage = 1.35 - 0.55 * p.strength
        arm = min(1.6, (effort / 9) ** 1.35 * leverage)
        leg = min(1.6, (0.66 * pedal + 0.40 * self.braking) * leverage)
        neck = min(1.6, hypot(self.lateral, self.braking * 0.65) * 0.56)
        self.strain = _unit(exertion * (0.28 + 0.27 * arm + 0.21 * leg + 0.32 * neck))
        # Slow traffic and heat soak make the cockpit hotter even once the
        # driver has released the pedals. Open-air cooling rises with speed.
        engine = max(0.0, car.thermal.coolant - 62) * 0.20
        turbo = 3.0 if car.turbo else 0.0
        target = ambient + 6 + engine + turbo + 9 * sun - 5 * rain - min(8, speed * 0.18)
        self.cockpit += (target - self.cockpit) * min(1, dt / 24)
        hot = _unit((self.cockpit - 27) / 21)
        loss = dt * (0.08 + self.strain * 1.72 + hot * 1.05) / 3600
        self.sweat += loss
        self.cooldown = max(0.0, self.cooldown - dt)
        if self.auto and self.deficit >= 0.09 and self.absorbing < 0.005:
            self.drink()
        uptake = min(self.deficit + loss, self.absorbing, dt * 0.003)
        self.absorbing -= uptake
        self.deficit = min(1.6, max(0.0, self.deficit + loss - uptake))
        goal = 37 + self.strain * 1.42 + hot * (1.34 - 0.62 * p.heat) + 0.92 * (1 - self.hydration)
        self.core += (goal - self.core) * min(1, dt / (125 if in_pit else 220))
        pulse = 78 + 84 * self.strain + 26 * exertion + 9 * (self.core - 37) + 10 * self.fatigue
        self.heart += (min(204, pulse) - self.heart) * min(1, dt / 5)
        # Fatigue accumulates under sustained work. Short rests release the
        # local muscle load faster than the whole-body load.
        stress = 1 + 0.25 * hot + 0.50 * (1 - self.hydration)
        work = dt * stress * exertion * (1.5 - 0.72 * p.endurance) / 555
        rest = dt * (0.65 + p.recovery) * (0.007 if in_pit else 0.0011 if not pace else 0.00036)
        self.arms = _unit(self.arms + arm * work * (1 - self.arms) - rest * self.arms)
        self.legs = _unit(self.legs + leg * work * (1 - self.legs) - rest * self.legs)
        self.neck = _unit(self.neck + neck * work * (1 - self.neck) - rest * self.neck)
        self.fatigue = _unit(self.fatigue + work * self.strain * (1 - self.fatigue) - 0.60 * rest * self.fatigue)
        self._focus()
        self.quiet = max(0.0, self.quiet - dt)

    def response(self, ticks, gas, brake, steer):
        """Scale the neural driver's hand and pedal targets, without extra RNG draws."""
        f = self.impairment
        phase = ticks * 0.023 + 8 * self.profile.experience
        correction = sin(phase) * f * (0.015 + 0.034 * self.arms)
        pedal = 1 - f * (0.065 + 0.10 * self.legs) * (1 + sin(phase * 0.67)) / 2
        return gas * (1 - 0.045 * f), brake * pedal, max(-1.0, min(1.0, steer + correction))

    def recovered(self):
        """Refill before each outing, keeping the residual load from the last one."""
        fraction = 0.50 - 0.34 * self.profile.recovery
        return (self.size, self.auto, self.arms * fraction, self.legs * fraction, self.neck * fraction,
                self.fatigue * fraction, 37 + (self.core - 37) * fraction, self.deficit * fraction)

    def to_dict(self):
        return {f.name: getattr(self, f.name) for f in fields(self) if f.init}

    @classmethod
    def from_dict(cls, raw, expected):
        _valid(type(raw) is dict and raw.keys() == expected.to_dict().keys())
        _valid(raw["name"] == expected.name and type(raw["year"]) is int and raw["year"] == expected.year)
        _valid(type(raw["size"]) is int and raw["size"] == expected.size and type(raw["auto"]) is bool)
        _valid(type(raw["pace"]) is int and raw["pace"] in range(3))
        _valid(type(raw["tick"]) is int and raw["tick"] >= 0 and raw["warning"] in FAULTS)
        for key in ("arms", "legs", "neck", "fatigue", "strain"):
            _valid(_number(raw[key]))
        for key, low, high in (("core", 37, 41), ("cockpit", -80, 145), ("heart", 50, 205),
                               ("lateral", 0, 6), ("braking", 0, 6), ("deficit", 0, 1.6),
                               ("swallowed", 0, expected.capacity), ("sweat", 0, 500),
                               ("cooldown", 0, 25), ("quiet", 0, 45)):
            _valid(_number(raw[key], low, high))
        _valid(_number(raw["absorbing"], 0, min(0.2, raw["swallowed"])))
        return cls(**raw)


def fit(run, setup):
    run.fitness_setup = read_setup(setup) if setup is not None else None
    year = run.era.year if run.era else 1967
    for i, car in enumerate(run.cars):
        row = run.fitness_setup[i] if setup is not None else FRESH
        car.physio = DriverCondition(run.field[i].name, year, *row)
        car.rack.fatigue = car.physio.arms


def between(run):
    return tuple(car.physio.recovered() for car in run.cars)


def restore_drivers(gp, rows):
    _valid(type(rows) is list and len(rows) == 6)
    return [DriverCondition.from_dict(row, car.physio) for row, car in zip(rows, gp.cars, strict=True)]


def sample(run, i, pace, *, in_pit=False, parade=False):
    car = run.cars[i]
    f = car.physio
    sun = float(run.climate.light_at(car.x, car.y))
    f.advance(car, 0.1, ambient=run.climate.ambient, sun=sun, rain=run.weather.rain,
              pace=pace, in_pit=in_pit, parade=parade)
    car.rack.fatigue = f.arms
    if i < 2 and hasattr(run, "race") and not parade:
        issue = f.fault
        if issue != f.warning and (not f.quiet or issue in ("Heat stress", "Dehydration")):
            f.warning = issue
            f.quiet = 45.0
            if issue:
                run.post(f"{i+7:02}  {issue}, check End", "team")
