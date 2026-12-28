"""Constructor designs and seat-specific builds for a race weekend."""

from dataclasses import dataclass
from math import sqrt

from .structure import Flex
from .vehicle import Car


@dataclass(frozen=True)
class Design:
    engine: int = 0
    chassis: int = 0
    reliability: int = 0

    def __post_init__(self):
        for rank in (self.engine, self.chassis, self.reliability):
            if type(rank) is not int or not 0 <= rank <= 8:
                raise ValueError("Development levels must be integers from 0 to 8.")

    @property
    def hp(self):
        return 440 + 8 * self.engine

    @property
    def kg(self):
        return 600 - 4 * self.chassis

    @property
    def grip(self):
        return 1 + 0.006 * self.chassis

    @property
    def wear(self):
        return 1 - 0.07 * self.reliability

    def fit(self, car):
        # Keep the build independent of consumables, repairable damage and
        # transient car state. Rebuilding a saved grid restores these values.
        car.dry_mass = self.kg
        car.dry_inertia = Car.YAW_INERTIA * (self.kg / Car.MASS)
        car.rated_power = self.hp * 745.7
        car.chassis_grip = self.grip
        car.corner_factor = sqrt(self.grip)
        car.wear_factor = self.wear
        car.impact_transfer = 1.0
        car.flex = None


@dataclass(frozen=True)
class Modification:
    """Add horsepower, kilograms, grip thousandths and wear percentage points."""

    hp: int = 0
    kg: int = 0
    grip: int = 0
    wear: int = 0


@dataclass(frozen=True, kw_only=True)
class Construction(Modification):
    """Fitted shell including any prototype. Included in the race checkpoint key."""

    transfer: int
    recipe: int
    condition: int


_PrototypePair = tuple[Modification | None, Modification | None]


@dataclass(frozen=True, kw_only=True)
class _PrototypeDesign(Design):
    base: Design
    mod: Modification = Modification()
    pair: _PrototypePair = (None, None)

    def fit(self, car):
        super().fit(car)
        if isinstance(self.mod, Construction):
            car.impact_transfer = self.mod.transfer / 100
            car.flex = Flex(self.mod)
            if car.floor:
                car.fit_floor(car.floor)

    @property
    def hp(self):
        return self.base.hp + self.mod.hp

    @property
    def kg(self):
        return self.base.kg + self.mod.kg

    @property
    def grip(self):
        return self.base.grip + self.mod.grip / 1000

    @property
    def wear(self):
        return self.base.wear + self.mod.wear / 100


def modified(base: Design, mod: Modification | None) -> Design:
    """Build a design with one car's prototype fitted."""
    if mod is None:
        return base
    return _PrototypeDesign(base.engine, base.chassis, base.reliability, base=base, mod=mod)


def with_prototypes(base: Design, pair: _PrototypePair) -> Design:
    """Carry the weekend's prototypes alongside the constructor design."""
    if pair == (None, None):
        return base
    return _PrototypeDesign(base.engine, base.chassis, base.reliability, base=base, pair=pair)


def prepare_grid(cars, field, teams, designs):
    """Associate the two permanent car numbers with their constructor before adding fuel."""
    field, teams = tuple(field), tuple(teams)
    designs = (Design(),) * 3 if designs is None else tuple(designs)
    if len(field) != 6 or len(teams) != 3:
        raise ValueError("Enter three constructors with two drivers each.")
    if len(designs) != len(teams) or not all(isinstance(d, Design) for d in designs):
        raise ValueError("Provide one car design per constructor.")
    for i, car in enumerate(cars):
        design = designs[i // 2]
        if isinstance(design, _PrototypeDesign):
            design = modified(design, design.pair[i % 2])
        design.fit(car)
    return field, teams, designs
