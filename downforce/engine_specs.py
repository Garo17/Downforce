"""Fictional four-stroke sound setups. Lengths in metres, angles in crank degrees."""

from dataclasses import dataclass, replace

from .boost import TurboSpec
from .vehicle import Car


@dataclass(frozen=True, slots=True)
class EngineSpec:
    code: str
    name: str
    litres: float
    crank: str
    idle: int
    redline: int
    # order and angles are chronological. All physical tables use cylinder
    # number minus one, so changing the firing order changes the pipe routing.
    order: tuple[int, ...]
    angles: tuple[float, ...]
    banks: tuple[int, ...]
    headers: tuple[float, ...]
    collectors: tuple[float, ...]
    intake: float
    # Crank orders 1, 2, 3 and the number of teeth on the timing drive.
    harmonics: tuple[float, float, float]
    teeth: int
    turbo: TurboSpec | None = None
    # The same 3.5 L layouts also race in other seasons and in the Sound Lab.
    voice_1989: bool = False

    @property
    def cylinders(self):
        return len(self.order)

    def firing_hz(self, rpm):
        return rpm * self.cylinders / 120

    def __post_init__(self):
        n = self.cylinders
        if (
            not 1 <= n <= 16
            or sorted(self.order) != list(range(1, n + 1))
            or len(self.collectors) not in (1, 2, 4)
            or len(self.angles) != n
            or not self.angles
            or self.angles[0] != 0
            or self.angles[-1] >= 720
            or any(a >= b for a, b in zip(self.angles, self.angles[1:]))
            or len(self.banks) != n
            or set(self.banks) != set(range(len(self.collectors)))
            or len(self.headers) != n
            or min(*self.headers, *self.collectors, self.intake, self.litres) <= 0
            or not 0 < self.idle < self.redline
        ):
            raise ValueError(f"Invalid engine geometry for {self.code}")


def _even(n):
    return tuple(i * 720.0 / n for i in range(n))


SPECS = (
    EngineSpec(
        "I4", "Inline-4", 2.0, "180°", 1200, 9400,
        (1, 3, 4, 2), _even(4), (0,) * 4,
        (0.91, 0.82, 0.79, 0.94), (0.92,), 0.276,
        (0.24, 0.88, 0.13), 19,
    ),
    EngineSpec(
        "I6", "Inline-6", 3.0, "120°", 1300, 8500,
        (1, 5, 3, 6, 2, 4), _even(6), (0,) * 6,
        (1.01, 0.94, 0.89, 0.88, 0.93, 1.02), (1.06,), 0.314,
        (0.16, 0.19, 0.67), 21,
    ),
    EngineSpec(
        "V6", "V6", 2.4, "90° odd-fire", 1500, 11200,
        (1, 4, 3, 6, 2, 5), (0., 90., 240., 330., 480., 570.), (0,) * 3 + (1,) * 3,
        (0.74, 0.62, 0.71, 0.67, 0.58, 0.65), (0.81, 0.76), 0.218,
        (0.68, 0.29, 0.53), 16,
    ),
    EngineSpec(
        "V8", "V8", 3.0, "Cross-plane", 1450, 9800,
        (1, 8, 4, 3, 6, 5, 7, 2), _even(8), (0, 1) * 4,
        (0.92, 0.81, 0.78, 0.71, 0.74, 0.76, 0.84, 0.91), (0.95, 0.89), 0.246,
        (0.52, 0.61, 0.29), 18,
    ),
    EngineSpec(
        "V10", "V10", 3.0, "72°", 2500, 15500,
        (1, 6, 5, 10, 2, 7, 3, 8, 4, 9), _even(10), (0,) * 5 + (1,) * 5,
        (0.55, 0.49, 0.47, 0.50, 0.54, 0.54, 0.48, 0.48, 0.51, 0.56),
        (0.49, 0.53), 0.148, (0.23, 0.38, 0.54), 23,
    ),
    EngineSpec(
        "V12", "V12", 3.0, "60°", Car.IDLE_RPM, Car.REDLINE_RPM,
        (1, 7, 5, 11, 3, 9, 6, 12, 2, 8, 4, 10), _even(12), (0,) * 6 + (1,) * 6,
        (0.70, 0.67, 0.64, 0.74, 0.65, 0.76, 0.79, 0.82, 0.67, 0.78, 0.73, 0.70),
        (0.705, 0.752), 0.194, (0.41, 0.28, 0.53), 17,
    ),
    EngineSpec(
        "F12", "Flat-12", 3.0, "180° shared", 1900, 12200,
        (1, 9, 5, 7, 3, 11, 6, 10, 2, 12, 4, 8), _even(12), (0,) * 6 + (1,) * 6,
        (0.96, 0.90, 0.83, 0.77, 0.72, 0.66, 0.93, 0.86, 0.84, 0.78, 0.69, 0.65),
        (0.60, 0.58), 0.166, (0.19, 0.32, 0.73), 20,
    ),
    EngineSpec(
        "H16", "H16", 3.0, "Twin geared", 2050, 10800,
        # Two interleaved flat eights with the second crank offset 45°.
        (1, 9, 6, 14, 4, 12, 7, 15, 2, 10, 5, 13, 3, 11, 8, 16),
        _even(16), (0,) * 4 + (1,) * 4 + (2,) * 4 + (3,) * 4,
        (0.88, 0.74, 0.80, 0.90, 0.85, 0.76, 0.72, 0.87,
         0.61, 0.56, 0.49, 0.65, 0.66, 0.54, 0.53, 0.63),
        (0.87, 0.79, 0.57, 0.61), 0.182, (0.62, 0.41, 0.35), 22,
    ),
)

ENGINES = {spec.code: spec for spec in SPECS}
V12 = ENGINES["V12"]


def tune(spec, litres, redline, length):
    """Apply the Sound Lab controls to the original, unmodified preset."""
    if not (1.5 <= litres <= 4.5 and 7000 <= redline <= 17000 and 0.7 <= length <= 1.3):
        raise ValueError("Engine tuning outside workshop limits")
    return replace(
        spec, litres=litres, redline=redline,
        headers=tuple(h * length for h in spec.headers),
    )


# Shared by the Adelaide car and the mixer, including deserialised audio voices.
DF89 = replace(tune(ENGINES["V10"], 3.5, 13000, 1.13), voice_1989=True)
SHIFT_FRACTION_1989 = 0.94


def is_1989(spec: EngineSpec | None) -> bool:
    """Recognise both the Adelaide car and the historical Grand Prix grid."""
    return spec is not None and spec.voice_1989


def rpm_for(spec, rpm):
    """Translate the common simulation tachometer to this engine's running range."""
    if spec.idle == Car.IDLE_RPM and spec.redline == Car.REDLINE_RPM:
        return rpm
    fraction = (rpm - Car.IDLE_RPM) / (Car.REDLINE_RPM - Car.IDLE_RPM)
    return spec.idle + max(0.0, min(1.0, fraction)) * (spec.redline - spec.idle)


def dashboard_revs(car, cue=None):
    """Keep the 1989 displays on the same RPM scale as the engine sound."""
    spec = car.engine_spec
    if not is_1989(spec):
        return car.rpm, car.REDLINE_RPM
    if cue is not None:
        from .ignition_audio import revs

        return float(revs(spec, cue.age, cue.off)), spec.redline
    return rpm_for(spec, car.rpm), spec.redline


def fit_engines(cars, team_engine, era, world_setup=None):
    """Install the entry list after constructor development and before fuel."""
    if era is not None:
        from .paddock.motors import customer_engine

        sources = (world_setup or {}).get("engine_sources")
        delivered = customer_engine(world_setup)
        for i, car in enumerate(cars):
            if i == 5 and delivered:
                delivered.fit(car, era)
            else:
                era.apply(car, 2*sources[i] if sources else i)
        return era.engines[0]
    for car in cars[:2]:
        car.fit_engine(team_engine)
    return team_engine


def for_number(number, override=None, grid_engines=()):
    if grid_engines and 7 <= number <= 12:
        return grid_engines[number - 7 if len(grid_engines) == 6 else (number - 7) // 2]
    if number in (9, 10):
        return ENGINES["V8"]
    if number in (11, 12):
        return ENGINES["I6"]
    if number in (7, 8) and isinstance(override, EngineSpec):
        return override
    return V12


def race_engines(cars, running, override=None, *, era=None):
    """Entrant indices stay fixed as drivers move, retire or swap positions."""
    grid = era.engines if era is not None else ()
    return {cars[i]: getattr(cars[i], "engine_spec", None) or for_number(i + 7, override, grid)
            for i in running}
