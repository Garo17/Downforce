"""GP1 sidepod tunnels, 1977–82. All forces are incremental to the wings.

Ride heights, coefficients, suspension travel and rival adoption are game
calibrations. The 1981 minimum of 60 mm is measured at rest. The 1983 flat
floor ends this family of skirted tunnels.
"""

from dataclasses import dataclass
from functools import lru_cache

DEBUT, BAN = 1977, 1983
RIDES = ("Low", "Standard", "High")

# Skirt, effective downforce and drag coefficients (including air density
# and area), then sensitivity to an open edge. Later sliding skirts follow
# the road more closely. Fixed skirts have to tolerate the whole travel.
_TUNNELS = {
    1977: ("Flexible", 0.39, 0.039, 0.85),
    1978: ("Sliding", 0.76, 0.045, 0.48),
    1979: ("Sliding", 0.99, 0.051, 0.38),
    1980: ("Sliding", 1.20, 0.057, 0.32),
    1981: ("Fixed", 1.05, 0.059, 1.00),
    1982: ("Fixed", 1.39, 0.061, 0.76),
}


@dataclass(frozen=True, slots=True)
class Reading:
    """Total additional wheel load and drag in N, seal fraction and clearance."""

    load: float = 0.0
    drag: float = 0.0
    seal: float = 0.0
    gap_mm: float = 0.0
    bottomed: bool = False


OFF = Reading()


def _check(year, active, trims):
    if type(year) is not int or not 1967 <= year <= 1999:
        raise ValueError("Year outside GP1 calendar.")
    if type(active) is not bool or (active and year not in _TUNNELS):
        raise ValueError("Sidepod tunnels can race from 1977 to 1982.")
    if any(type(i) is not int or not 0 <= i <= 2 or (not active and i != 1) for i in trims):
        raise ValueError("Invalid ride height for this floor.")


@dataclass(frozen=True, slots=True)
class Floor:
    year: int
    active: bool
    ride: int = 1

    def __post_init__(self):
        _check(self.year, self.active, (self.ride,))

    @property
    def skirt(self):
        return _TUNNELS[self.year][0] if self.active else "None"

    @property
    def height_mm(self):
        if not self.active:
            return 0
        return ((60, 68, 82) if self.year == 1981 else (18, 32, 48))[self.ride]

    def sample(self, speed, pitch=0.0, roll=0.0, bump=0.0, slip=0.0, *, clearance_mm=None):
        """Evaluate a pass in m/s at a road-relative pitch and roll in radians.

        Bump severity and sideways slip are fractions of a 50 mm strike and
        a large slide respectively. An adjustable suspension supplies the
        actual sprung clearance in place of the stock compression curve.
        """
        if not self.active:
            return OFF
        _, lift, drag, leak = _TUNNELS[self.year]
        v2 = max(0.0, speed) ** 2
        # Sprung compression under aero load. The 1981 car can settle down
        # from its higher scrutineering position as speed builds.
        if clearance_mm is None:
            drop = min(27.0, v2 * 0.0056)
            if self.year == 1981:
                drop += 34 * min(1.0, v2 / 1225)
            mean = self.height_mm - drop
        else:
            mean = clearance_mm
        # Effective lever arms at the throat, accounting for a stiff platform.
        tilt = abs(pitch) * 205 + abs(roll) * 175
        rough = min(1.0, abs(bump))
        gap = max(0.0, mean - tilt - 30 * rough)
        # High ride opens the edges. Too little clearance chokes the throat.
        opening = max(0.0, mean - 12) + tilt + 26 * rough
        seal = max(0.0, 1 - leak * opening / 64 - 0.55 * min(1.0, abs(slip)))
        seal *= min(1.0, gap / 7)
        load = lift * v2 * seal
        # A stalled tunnel still costs drag. Contact with the road adds scrub.
        resistance = v2 * (drag + 0.04 * (1 - seal) + 0.14 * max(0.0, 1 - gap / 3))
        return Reading(load, resistance, seal, gap, gap == 0)


@dataclass(frozen=True, slots=True)
class FloorGrid:
    """Player's two independent trims, followed by the two rival pairs."""

    year: int
    tunnels: bool
    ride: tuple[int, int] = (1, 1)

    def __post_init__(self):
        if type(self.ride) is not tuple or len(self.ride) != 2:
            raise ValueError("Choose a ride height for each car.")
        _check(self.year, self.tunnels, self.ride)

    @property
    def floors(self):
        return _floors(self)

    def to_dict(self):
        return {"year": self.year, "tunnels": self.tunnels, "ride": list(self.ride)}

    @classmethod
    def from_dict(cls, obj):
        if (
            type(obj) is not dict
            or obj.keys() != {"year", "tunnels", "ride"}
            or type(obj["ride"]) is not list
        ):
            raise ValueError("Invalid floor setup.")
        return cls(obj["year"], obj["tunnels"], tuple(obj["ride"]))


@lru_cache(maxsize=96)
def _floors(grid):
    year = grid.year
    player = tuple(Floor(year, grid.tunnels, ride) for ride in grid.ride)
    return player + (Floor(year, DEBUT <= year < BAN),) * 2 + (Floor(year, 1979 <= year < BAN),) * 2


def fit_floors(cars, ground=None, era=None):
    """Fit in car-number order. An absent grid keeps legacy weekends unchanged."""
    if len(cars) != 6 or (ground is not None and type(ground) is not FloorGrid):
        raise ValueError("Supply a six-car floor entry.")
    if ground is not None and era is not None and ground.year != era.year:
        raise ValueError("Floor and engine regulations must be from the same season.")
    floors = ground.floors if ground is not None else (None,) * 6
    for car, floor in zip(cars, floors):
        car.fit_floor(floor)
    return floors
