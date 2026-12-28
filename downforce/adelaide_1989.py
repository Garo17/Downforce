"""Naturally aspirated 1989 cars for Adelaide hot laps, duels and races."""

from dataclasses import dataclass
from pathlib import Path

from .adelaide_driver import AdelaideDriver
from .aerodynamics import Wing
from .constructors_1989 import team_for
from .engines_1989 import engine_for
from .performance_1989 import PS_TO_WATTS, SPREAD, performance_for
from .vehicle import Car

MODEL = Path(__file__).with_name("data") / "adelaide_1989.npz"
ENGINE = engine_for(7)
_DEFAULT = performance_for(7)


@dataclass(frozen=True, slots=True)
class Aero1989(Wing):
    """Combined wing and flat-bottom loads, in newtons for a speed in m/s."""

    year = 1989
    load: float = 1.0
    drag_coefficient: float = 0.23

    def front_force(self, speed):
        return 0.64 * self.load * speed**2

    def rear_force(self, speed):
        return 0.89 * self.load * speed**2

    def drag(self, speed):
        return self.drag_coefficient * speed**2

    @classmethod
    def for_spec(cls, spec):
        return cls(3, 3, 3, load=spec.load, drag_coefficient=spec.drag)


class Car1989(Car):
    MASS = dry_mass = _DEFAULT.mass_kg
    POWER = rated_power = _DEFAULT.power_ps * PS_TO_WATTS
    TYRE_GRIP = 1.18
    CG_HEIGHT = 0.28
    YAW_INERTIA = dry_inertia = _DEFAULT.inertia
    wing = Aero1989.for_spec(_DEFAULT)
    REDLINE_SPEED = _DEFAULT.gearbox()

    def __init__(self, *spawn, number=7, spread=SPREAD):
        super().__init__(*spawn)
        spec = performance_for(number, spread)
        self.chassis = team_for(number).code
        self.MASS = self.dry_mass = spec.mass_kg
        self.POWER = self.rated_power = spec.power_ps * PS_TO_WATTS
        self.YAW_INERTIA = self.dry_inertia = spec.inertia
        self.wing = Aero1989.for_spec(spec)
        self.REDLINE_SPEED = spec.gearbox()
        self.SHIFT_TIME = spec.shift_seconds
        self.factory_paddles = spec.paddles
        self.fit_engine(engine_for(number))
        self.estimated_coolant = 85.0
        self.brake_factor = 1.45


class Driver1989(AdelaideDriver):
    model = MODEL
    ceiling = 86
    throttle = (0, 0.52, 0.75, 0.96, 1, 1, 1, 1)
    lateral_cut = 0.38
    max_brake = 0.88


class AttackDriver(Driver1989):
    """Use the full brake pedal and pick up power earlier as the wheel unwinds."""

    model = MODEL.with_name("adelaide_attack.npz")
    throttle = (0, 0.624, 0.90, 1, 1, 1, 1, 1)
    lateral_cut = 0.25
    max_brake = 1.0
    upshift = 0.977
    downshift = 0.882
    preview = 6
    gas_gain = 0.17
    brake_gain = 0.16
    gas_rate = 0.20
    brake_rate = 0.25
