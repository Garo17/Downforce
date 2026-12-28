"""Engine water jacket and oil circuit. The race clock advances both at 10 Hz.

Temperatures in Celsius. Rates are gameplay calibrations for the GP1 cars,
with the heat capacity of each fluid folded into its heating and cooling rates.
"""

from dataclasses import asdict, dataclass

COOLANT_WARN, COOLANT_LIMIT, COOLANT_RESET = 103, 110, 94
OIL_WARN, OIL_LIMIT, OIL_RESET = 125, 140, 115
LIMITS = {"radiator": (0, 2, 1), "opening": (40, 100, 5), "oil": (0, 2, 1)}
FIELDS = tuple(LIMITS)
_FAILURES = ("Overheating", "Oil failure", "Coolant loss")


@dataclass(frozen=True, slots=True)
class CoolingSetup:
    radiator: int = 1
    opening: int = 75
    oil: int = 1

    def __post_init__(self):
        for name, (low, high, step) in LIMITS.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high or (value - low) % step:
                raise ValueError(f"Invalid cooling {name} setting.")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if type(data) is not dict or data.keys() != LIMITS.keys():
            raise ValueError("Invalid cooling setup.")
        return cls(**data)


_DEFAULT = CoolingSetup()


def check_pair(pair):
    if pair is not None and (
        type(pair) is not tuple
        or len(pair) != 2
        or any(type(setup) is not CoolingSetup for setup in pair)
    ):
        raise ValueError("Supply a cooling setup for each team car.")


def setup_at(pair, index):
    return pair[index] if pair is not None and 0 <= index < len(pair) else _DEFAULT


def setup_entry(pair):
    check_pair(pair)
    return [setup.to_dict() for setup in pair] if pair is not None else None


def read_setup(data):
    if type(data) is not list or len(data) != 2:
        raise ValueError("Invalid cooling setup entry.")
    return tuple(CoolingSetup.from_dict(row) for row in data)


def _unit(value):
    return min(1.0, max(0.0, value))


class Cooling:
    """One engine's thermal history, including the time spent critically hot."""

    __slots__ = (
        "airflow",
        "blockage",
        "coolant",
        "damage",
        "exposure",
        "failure",
        "level",
        "oil",
        "protected",
        "setup",
        "wake",
        "warning",
    )

    def __init__(self, setup=None, ambient=20):
        if setup is not None and type(setup) is not CoolingSetup:
            raise ValueError("Supply a cooling setup or None.")
        self.setup = _DEFAULT if setup is None else setup
        # The mechanics preheat both circuits before a session.
        self.coolant = max(85.0, ambient)
        self.oil = max(90.0, ambient)
        self.airflow = self.wake = self.damage = self.blockage = 0.0
        self.level = 1.0
        self.protected = self.warning = False
        self.exposure = 0.0
        self.failure = ""

    @property
    def drag(self):
        """Change in N/(m/s)^2 from the standard coolers already in Car's drag."""
        setup = self.setup
        return (
            0.012 * (setup.radiator - 1) + 0.005 * (setup.oil - 1)
            + 0.0005 * (setup.opening - 75)
        )

    @property
    def power(self):
        """Extra torque cut during protection, independent of mechanical wear."""
        if self.failure:
            return 0.0
        if not self.protected:
            return 1.0
        excess = max(0.0, self.coolant - COOLANT_LIMIT, self.oil - OIL_LIMIT)
        return max(0.45, 0.86 - 0.012 * excess)

    def service(self, ambient):
        """Clear the inlets, replace the damaged core and refill the system."""
        self.damage = self.blockage = self.exposure = 0.0
        self.level = 1.0
        self.coolant -= 0.46 * max(0.0, self.coolant - max(ambient, 68))
        self.oil -= 0.22 * max(0.0, self.oil - max(ambient, 78))
        self._warnings()

    def _warnings(self):
        if self.coolant >= COOLANT_LIMIT or self.oil >= OIL_LIMIT:
            self.protected = True
        elif self.coolant <= COOLANT_RESET and self.oil <= OIL_RESET:
            self.protected = False
        if self.coolant >= COOLANT_WARN or self.oil >= OIL_WARN:
            self.warning = True
        elif self.coolant < 96 and self.oil <= OIL_RESET:
            self.warning = False

    def _critical(self, dt):
        # Integrate severity so a brief spike is survivable. A cooler spell
        # works off the exposure. A punctured radiator can still run dry.
        hazards = (
            (self.coolant - 120) / 12,
            (self.oil - 150) / 12,
            (0.15 - self.level) / 0.15,
        )
        peak = max(hazards)
        rate = peak if peak > 0 else -0.5
        self.exposure = _unit(self.exposure + dt * rate / 12)
        if self.exposure >= 1:
            self.failure = _FAILURES[hazards.index(peak)]

    def step(
        self, car, dt, *, pace, mixture, throttle, ambient, rain, wake=0.0,
        in_pit=False, failures=True,
    ):
        if self.failure or dt <= 0:
            return
        setup = self.setup
        # At rest the water pump still circulates fluid but ram air vanishes.
        # Rain improves heat transfer through the cores at a given air speed.
        # During a virtual stop the chassis retains its pit-entry velocity.
        speed = 0.0 if in_pit else max(0.0, car.speed)
        self.wake = _unit(wake)
        ram = speed / (speed + 27.0)
        self.airflow = ram * (setup.opening / 100) * (1 - self.wake) * (1 - self.blockage)
        flow = self.airflow * (1 + 0.18 * _unit(rain))
        if self.damage > 0.35:
            self.level = max(0.0, self.level - dt * (self.damage - 0.35) * 0.012)

        rpm = min(1.2, car.rpm / car.REDLINE_RPM)
        gas = _unit(throttle)
        if in_pit:
            rpm, gas = min(rpm, 0.30), min(gas, 0.15)
        boost = car.turbo.stress if car.turbo else 0.0
        load = (0.73, 1.0, 1.42)[0 if self.protected or in_pit else pace]
        load *= (0.93, 1.0, 1.09)[mixture] * self.power
        load *= getattr(car, "tune_heat", 1.0)
        combustion = load * (0.225 + 0.85 * rpm + 0.72 * gas + 0.25 * boost)
        if not in_pit and (charge := getattr(car, "combustion", None)):
            combustion *= charge.heat
        if not in_pit and getattr(car, "delivery", None):
            combustion *= car.delivery.heat
        friction = load * (0.145 + 0.82 * rpm**2 + 0.30 * gas + 0.14 * boost)

        if car.lube:
            friction += car.lube.heat

        # Thermostats bypass the cold cores. Oil carries more effective heat
        # capacity, so it warms more slowly and keeps heating the water on lift.
        radiator = (0.84, 1.0, 1.16)[setup.radiator] * (1 - 0.72 * self.damage)
        cooler = (0.82, 1.0, 1.18)[setup.oil]
        water_flow = flow * radiator * _unit((self.coolant - 70) / 12)
        oil_flow = flow * cooler * _unit((self.oil - 75) / 14)
        rejection = (self.coolant - ambient) * (0.0018 + 0.033 * water_flow)
        rejection *= 0.15 + 0.85 * self.level
        oil_loss = (self.oil - ambient) * (0.0011 + 0.0162 * oil_flow)
        exchange = 0.0032 * (self.oil - self.coolant)
        self.coolant = min(180.0, self.coolant + dt * (combustion + exchange - rejection))
        self.oil = min(220.0, self.oil + dt * (friction - 0.5 * exchange - oil_loss))

        self._warnings()
        if failures:
            self._critical(dt)

    def to_dict(self):
        data = {name: getattr(self, name) for name in self.__slots__}
        data["setup"] = self.setup.to_dict()
        return data

    @classmethod
    def from_dict(cls, raw):
        if type(raw) is not dict or raw.keys() != set(cls.__slots__):
            raise ValueError("Invalid cooling state.")
        obj = cls(CoolingSetup.from_dict(raw["setup"]))
        for name in ("protected", "warning"):
            if type(raw[name]) is not bool:
                raise ValueError("Invalid cooling alert.")
            setattr(obj, name, raw[name])
        for name in ("coolant", "oil", "airflow", "wake", "damage", "blockage", "level", "exposure"):
            low, high = {"coolant": (-50, 180), "oil": (-50, 220)}.get(name, (0, 1))
            value = raw[name]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"Invalid cooling {name}.")
            setattr(obj, name, value)
        if raw["failure"] not in ("", *_FAILURES):
            raise ValueError("Invalid cooling failure.")
        obj.failure = raw["failure"]
        return obj
