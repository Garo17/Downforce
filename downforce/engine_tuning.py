"""GP1 engine revisions and a repeatable full-load brake dynamometer test.

Hardware and combustion controls are shared between the bench and track models.
The test uses its own engine, compressor and cooling system. Its 25 one-second
holds do not put mileage or wear on an engine from the race allocation.
"""

from dataclasses import dataclass
from math import tau
from types import SimpleNamespace

from .boost import TurboState, torque_factor
from .combustion import FUEL_STEP, KNOCK_LIMIT, Reading, solve
from .cooling import COOLANT_LIMIT, OIL_LIMIT, Cooling
from .gear_setup import torque_curve
from .internals import EngineInternals


@dataclass(frozen=True, slots=True)
class Tune:
    """Hardware steps plus fuel and spark settings relative to the catalogue."""

    cam: int = 0
    compression: int = 0
    friction: int = 0
    mixture: int = 0
    ignition: int = 0

    def __post_init__(self):
        if any(type(v) is not int or not -2 <= v <= 2
               for v in (self.cam, self.compression, self.friction, self.mixture, self.ignition)):
            raise ValueError("Engine settings must be whole steps from -2 to +2.")

    def torque(self, rev):
        """Multiplier at a fraction of redline, before mixture, boost and losses."""
        # Long valve timing trades midrange cylinder filling for high-speed flow.
        timing = 0.10 * (min(1.0, max(0.5, rev)) - 0.75)
        return 1 + self.cam * timing + self.compression * 0.020 + self.friction * 0.009

    @property
    def wear(self):
        return 1 + self.cam * 0.07 + self.compression * 0.13 + self.friction * 0.11

    @property
    def fuel(self):
        return self.fuel_at(0)

    def fuel_at(self, trim):
        hardware = 1 + self.cam * 0.006 + self.compression * 0.025 - self.friction * 0.017
        return hardware * (1 + (self.mixture + trim) * FUEL_STEP)

    @property
    def heat(self):
        return 1 + self.cam * 0.02 + self.compression * 0.08 - self.friction * 0.025

    def to_dict(self):
        data = {"cam": self.cam, "compression": self.compression, "friction": self.friction}
        if self.mixture or self.ignition:
            data.update(mixture=self.mixture, ignition=self.ignition)
        return data

    @classmethod
    def from_dict(cls, data):
        hardware = {"cam", "compression", "friction"}
        if type(data) is not dict or data.keys() not in (hardware, hardware | {"mixture", "ignition"}):
            raise ValueError("Invalid engine specification.")
        return cls(**data)


@dataclass(frozen=True, slots=True)
class Point:
    """Crank hp and Nm, fuel kg/h, oil and water °C, compressor gauge bar."""

    rpm: int
    hp: float
    nm: float
    fuel: float
    oil: float
    coolant: float
    boost: float
    combustion: Reading


@dataclass(frozen=True, slots=True)
class Report:
    points: tuple[Point, ...]
    wear: float
    warning: str

    @property
    def peak(self):
        return max(self.points, key=lambda point: point.hp)

    @property
    def torque(self):
        return max(self.points, key=lambda point: point.nm)

    @property
    def safe(self):
        return not self.warning


def dyno(engine, base_hp, tune, *, mode=1, wear=1.0):
    """Supply design hp after the era and supplier factors, before boost.

    Wear combines design and supplier fatigue, excluding the revision and map.
    Keep the register and vehicle imports out of Tune's module initialisation.
    """
    from .engine_pool import POWER, WEAR
    from .engine_specs import EngineSpec
    from .stint import FUEL_PER_BAR

    if (type(engine) is not EngineSpec or type(tune) is not Tune
            or type(base_hp) not in (int, float) or not 0 < base_hp <= 2000
            or type(mode) is not int or mode not in range(len(POWER))
            or type(wear) not in (int, float) or not 0 < wear <= 10):
        raise ValueError("Invalid dynamometer inputs.")

    # Fixed fan speed gives each layout the same inlet conditions. The oil is
    # preheated and supplied by the test cell without pickup or surge losses.
    turbo = TurboState(engine.turbo) if engine.turbo else None
    cooling = Cooling()
    internals = EngineInternals()
    rig = SimpleNamespace(
        speed=32.0, thermal=cooling, turbo=turbo, clutch=None, lube=None,
        IDLE_RPM=engine.idle, REDLINE_RPM=engine.redline, tune_heat=tune.heat,
        wear_factor=wear, supplier_wear=tune.wear,
    )
    points = []
    warning = ""
    start = max(engine.idle, round(engine.redline * 0.2))
    for index in range(25):
        rig.rpm = start + round((engine.redline - start) * index / 24)
        rev = rig.rpm / engine.redline
        for _ in range(10):
            if turbo:
                turbo.step(0.1, rev, 1.0)
            boost = turbo.boost if turbo else 0.0
            charge = solve(rig.rpm, engine.redline, 1.0, boost, cooling.coolant,
                           1, tune.mixture, tune.ignition, tune.compression)
            rig.combustion = charge
            internals.step(rig, 0.1 * WEAR[mode], pace=1, mixture=1, throttle=1)
            cooling.step(rig, 0.1, pace=1, mixture=1, throttle=1, ambient=20, rain=0)

        # At the crank, before the on-track limiter, transmission and tyres.
        # Mechanical hp = torque times angular speed divided by watts per hp.
        stock = base_hp * torque_curve(rev) * rev
        gain = tune.torque(rev) * charge.power
        hp = stock * gain * POWER[mode] * torque_factor(boost) * cooling.power * internals.power
        nm = hp * 745.7 * 60 / (tau * rig.rpm)
        # Fuel is referenced to the standard dry engine's kW. Charging the
        # extra torque again would double-count boost and friction gains.
        kg_kwh = 0.30 + 0.16 * (rev - 0.75) ** 2
        fuel = stock * 0.7457 * kg_kwh * tune.fuel * (1 + FUEL_PER_BAR * boost)
        points.append(Point(rig.rpm, hp, nm, fuel, cooling.oil, cooling.coolant, boost, charge))
        if not warning:
            if cooling.coolant >= COOLANT_LIMIT or cooling.oil >= OIL_LIMIT:
                warning = "Temperature limit. Reduce compression."
            elif charge.knock >= KNOCK_LIMIT:
                warning = "Knock limit. Retard spark or add fuel."
            elif gain * max(1.0, POWER[mode]) > 1.10:
                # A 10% shaft margin must hold under at least Standard load.
                warning = "Torque limit. Ease compression or cam."
    return Report(tuple(points), internals.severity, warning)
