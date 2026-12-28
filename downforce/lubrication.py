"""GP1 dry-sump oil circuit. Pressure in bar, volume in litres, time in seconds.

The pump, oil grades and supplier improvements are gameplay calibrations.
Both the pressure regulator and the pickup respond on the simulation clock.
"""

from dataclasses import asdict, dataclass
from math import exp, hypot

from .engine_pool import WEAR

GRADES = ("Light", "Medium", "Heavy")
PUMPS = ("Small", "Standard", "Large")
SCAVENGE = ("Basic", "Standard", "High flow")
LIMITS = {"grade": (0, 2, 1), "capacity": (8, 12, 1), "pump": (0, 2, 1), "scavenge": (0, 2, 1)}
FIELDS = tuple(LIMITS)
MAX_PRESSURE = 7.2
COLD = 70
SURGE_WARN, STARVATION_WARN = 0.30, 0.12
PROTECT, RESET = 0.35, 0.08
WEAR_WARN, LEVEL_WARN, LEAK_WARN = 0.65, 0.60, 0.05


@dataclass(frozen=True, slots=True)
class OilSetup:
    grade: int = 1
    capacity: int = 10
    pump: int = 1
    scavenge: int = 1

    def __post_init__(self):
        for name, (low, high, _) in LIMITS.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Invalid lubrication {name}.")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if type(data) is not dict or data.keys() != LIMITS.keys():
            raise ValueError("Invalid lubrication setup.")
        return cls(**data)


_DEFAULT = OilSetup()


def check_pair(pair):
    if pair is not None and (
        type(pair) is not tuple or len(pair) != 2 or any(type(s) is not OilSetup for s in pair)
    ):
        raise ValueError("Supply an oil setup for each team car.")


def setup_at(pair, index):
    return pair[index] if pair is not None and 0 <= index < 2 else _DEFAULT


def setup_entry(pair):
    check_pair(pair)
    return [s.to_dict() for s in pair] if pair is not None else None


def read_setup(data):
    if type(data) is not list or len(data) != 2:
        raise ValueError("Invalid oil setup entry.")
    return tuple(OilSetup.from_dict(row) for row in data)


def _unit(x):
    return min(1.0, max(0.0, x))


class Lubrication:
    """State for one engine, sampled at the same 10 Hz as the oil cooler."""

    __slots__ = (
        "bearing_wear", "cold", "failure", "leak", "litres", "pressure", "protected",
        "pump_wear", "required", "save", "setup", "starvation", "surge", "warning", "year",
    )

    def __init__(self, setup=None, year=1967):
        if setup is not None and type(setup) is not OilSetup:
            raise ValueError("Supply an oil setup or None.")
        if type(year) is not int or not 1967 <= year <= 1999:
            raise ValueError("Invalid lubrication year.")
        self.setup = _DEFAULT if setup is None else setup
        self.year = year
        self.litres = float(self.setup.capacity)
        # The crew preheats the engine and primes the oil galleries at idle.
        self.pressure = 2.1 * (0.82, 1.0, 1.15)[self.setup.pump]
        self.required = 1.05
        self.pump_wear = self.bearing_wear = self.leak = 0.0
        self.surge = self.starvation = self.cold = 0.0
        self.warning = self.protected = self.save = False
        self.failure = ""

    @property
    def level(self):
        return self.litres / self.setup.capacity

    @property
    def extra_mass(self):
        """The dry chassis already includes 10 L. Weigh the tank to the nearest half litre."""
        return 0.85 * (round(2 * self.litres) / 2 - 10)

    @property
    def parasitic(self):
        """Fractional crank power cost relative to the standard pump and warm oil."""
        s = self.setup
        return (
            0.005 * (s.pump - 1) + 0.003 * (s.scavenge - 1)
            + 0.004 * (s.grade - 1) + 0.022 * self.cold
        )

    @property
    def power(self):
        if self.failure:
            return 0.0
        load = 0.70 if self.protected else 0.90 if self.save else 1.0
        return load * (1 - self.parasitic - 0.30 * max(0, self.bearing_wear - 0.08))

    @property
    def rpm_limit(self):
        return 0.75 if self.protected else 0.85 if self.save else 1.0

    @property
    def heat(self):
        """Extra degrees per second from friction, scavenging and reduced oil volume."""
        return (
            4 * self.parasitic + 0.55 * max(0, self.bearing_wear - 0.08)
            + 0.65 * self.starvation + 0.30 * max(0, 0.95 - self.level)
        )

    def _alerts(self):
        if self.starvation >= PROTECT:
            self.protected = True
        elif self.starvation <= RESET:
            self.protected = False
        self.warning = (
            self.protected or self.starvation >= STARVATION_WARN or self.level < LEVEL_WARN
            or self.leak >= LEAK_WARN or max(self.pump_wear, self.bearing_wear) >= WEAR_WARN
        )

    def service(self, parts):
        """Replace only the selected parts. Pressure must build again when the engine runs."""
        if "Oil" in parts:
            self.litres = float(self.setup.capacity)
            self.leak = 0.0
        if "Pump" in parts:
            self.pump_wear = 0.0
        if "Engine" in parts or "Bearings" in parts:
            self.bearing_wear = 0.0
        self._alerts()

    def step(self, car, dt, *, pace, throttle, in_pit=False, failures=True):
        if dt <= 0 or self.failure:
            return
        if car.rpm < 0.5 * car.IDLE_RPM or (car.clutch and car.clutch.stalled):
            # No running load on the bearings during a stall or before cranking.
            self.pressure *= exp(-dt / 0.20)
            self.required = 0.0
            self.surge *= exp(-dt / 0.35)
            return
        rpm = min(1.2, (car.IDLE_RPM if in_pit else car.rpm) / car.REDLINE_RPM)
        gas = 0.0 if in_pit else _unit(throttle)
        oil = car.thermal.oil
        s = self.setup
        # Later grades retain more viscosity when hot. Better return stages
        # also shorten the time oil spends away from the tank under g load.
        progress = (self.year - 1967) / 32
        viscosity = (0.82, 1.0, 1.18)[s.grade] * exp((100 - oil) * (0.011 - 0.003 * progress))
        self.cold = _unit((COLD - oil) / 45)
        duty = rpm * (0.42 + 0.58 * gas) * (0.78, 1.0, 1.22)[pace]
        burn = 0.00042 * duty * (1 + max(0, oil - 110) / 25 + self.bearing_wear)
        spill = 0.08 * self.leak * (0.25 + 0.75 * rpm)
        self.litres = max(0.0, self.litres - dt * (burn + spill))

        # Lateral load and braking pool oil in the crankcase. A brief kerb
        # strike should not have the same effect as a long, loaded corner.
        g = 0.0 if in_pit else hypot(car._lat_g, 1.15 * min(0.0, car._long_g))
        recovery = (0.75, 1.0, 1.30)[s.scavenge] * (1 + 0.33 * progress)
        margin = (0.45 + 0.065 * self.litres) * recovery
        pooling = _unit((g - margin) * 0.35 / recovery)
        tau = 1.0 if pooling > self.surge else 0.35 / recovery
        self.surge += (pooling - self.surge) * (1 - exp(-dt / tau))

        # A pressure relief valve returns excess flow. A leaking gallery,
        # worn bearings or aerated inlet can prevent reaching that pressure.
        pickup = _unit(self.litres / 6.5 - self.surge * 1.60)
        pump = (0.82, 1.0, 1.15)[s.pump] * (1 - self.pump_wear**2)
        seal = (1 - 0.32 * self.leak) * (1 - 0.38 * self.bearing_wear)
        target = min(MAX_PRESSURE, (0.55 + 8.2 * rpm) * viscosity * pickup * pump * seal)
        self.pressure += (target - self.pressure) * (1 - exp(-dt / 0.12))
        self.required = 0.5 + rpm * (3.25 + 0.60 * gas)
        deficit = _unit(1 - self.pressure / self.required)
        self.starvation = _unit(self.starvation + dt * (deficit if deficit > 0 else -0.22))

        if failures:
            # Cold oil can have high indicated pressure and still flow too
            # slowly to protect a bearing at high shaft speed.
            cold_load = self.cold * _unit((rpm - 0.55) / 0.45)
            endurance = car.wear_factor * (1 - 0.28 * progress) * WEAR[getattr(car, "engine_mode", 1)]
            endurance *= car.supplier_wear
            pump_load = 0.000025 * duty + 0.003 * cold_load**2 + 0.006 * (1 - pickup)**2
            self.pump_wear = _unit(self.pump_wear + dt * endurance * pump_load)
            damage = 0.11 * deficit**2 * self.starvation * (0.15 + duty)
            wear = 0.000012 * duty + 0.018 * cold_load**2 + damage
            self.bearing_wear = _unit(self.bearing_wear + dt * endurance * wear)
            if self.pump_wear >= 1:
                self.failure = "Oil pump failure"
                self.pressure = 0.0
            elif self.bearing_wear >= 1:
                self.failure = "Engine seizure"
        self._alerts()

    def to_dict(self):
        state = {name: getattr(self, name) for name in self.__slots__}
        state["setup"] = self.setup.to_dict()
        return state

    @classmethod
    def from_dict(cls, raw):
        if type(raw) is not dict or raw.keys() != set(cls.__slots__):
            raise ValueError("Invalid oil system state.")
        obj = cls(OilSetup.from_dict(raw["setup"]), raw["year"])
        for name in ("warning", "protected", "save"):
            if type(raw[name]) is not bool:
                raise ValueError("Invalid oil system flag.")
            setattr(obj, name, raw[name])
        bounds = {"pressure": MAX_PRESSURE, "required": 5.2, "litres": obj.setup.capacity}
        for name in (
            "pressure", "required", "litres", "surge", "starvation", "pump_wear", "bearing_wear",
            "leak", "cold",
        ):
            value = raw[name]
            if type(value) not in (int, float) or not 0 <= value <= bounds.get(name, 1):
                raise ValueError(f"Invalid lubrication {name}.")
            setattr(obj, name, value)
        if raw["failure"] not in ("", "Oil pump failure", "Engine seizure"):
            raise ValueError("Invalid lubrication failure.")
        obj.failure = raw["failure"]
        return obj
