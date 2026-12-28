"""Gearbox and limited-slip differential settings for the two works cars.

Ratios are stored in hundredths, so changing a tooth ratio on the desk and
reloading a save always describe the same gear. Speeds are in m/s.
"""

from dataclasses import asdict, dataclass
from math import sin, tau

from .clutch import MAX_BITE, MIN_BITE
from .clutch import MODES as SHIFT_MODES

SIX_YEAR, PADDLE_YEAR = 1977, 1989  # GP1 supplier availability
FINAL_MIN, FINAL_MAX = 270, 460
_MIN, _MAX, _GAP = 65, 550, 5
_SETS = {
    4: (379, 247, 176, 134),
    5: (379, 268, 204, 164, 134),
    6: (404, 306, 240, 194, 160, 134),
}
# Preserve the original five redline speeds exactly, including in older saves.
_CALIBRATED = dict(zip(_SETS[5], (29, 41, 54, 67, 82)))


def gear_counts(year):
    return (4, 5, 6) if year >= SIX_YEAR else (4, 5)


@dataclass(frozen=True, slots=True)
class GearSetup:
    ratios: tuple[int, ...] = _SETS[5]
    final: int = 330
    power: int = 30
    coast: int = 15
    preload: int = 40
    paddles: bool = False
    mode: int = 1
    bite: int = 50

    def __post_init__(self):
        if (
            type(self.ratios) is not tuple
            or len(self.ratios) not in _SETS
            or any(type(v) is not int or not _MIN <= v <= _MAX for v in self.ratios)
            or any(a - b < _GAP for a, b in zip(self.ratios, self.ratios[1:]))
            or type(self.paddles) is not bool
        ):
            raise ValueError("Choose four to six descending gear ratios.")
        for value, lo, hi, step in (
            (self.final, FINAL_MIN, FINAL_MAX, 1),
            (self.power, 0, 100, 5),
            (self.coast, 0, 100, 5),
            (self.preload, 0, 200, 10),
            (self.mode, 0, len(SHIFT_MODES) - 1, 1),
            (self.bite, MIN_BITE, MAX_BITE, 5),
        ):
            if type(value) is not int or not lo <= value <= hi or (value - lo) % step:
                raise ValueError("Invalid transmission setting.")

    @property
    def speeds(self):
        wheel = tau * 0.33 * 10_500 / 60
        return tuple(
            _CALIBRATED[r] * 330 / self.final
            if r in _CALIBRATED
            else wheel * 10_000 / (r * self.final)
            for r in self.ratios
        )

    def check(self, year):
        if year is not None and (
            len(self.ratios) not in gear_counts(year)
            or (self.paddles and year < PADDLE_YEAR)
        ):
            raise ValueError("This gearbox is unavailable for the selected year.")

    def to_dict(self):
        data = {**asdict(self), "ratios": list(self.ratios)}
        # Preserve the original event signature of a saved v0.14.25 GP.
        if self.mode == 1 and self.bite == 50:
            del data["mode"], data["bite"]
        return data

    @classmethod
    def from_dict(cls, data, year=None):
        if type(data) is dict and not ({"mode", "bite"} & data.keys()):
            data = dict(data, mode=1, bite=50)
        if (
            type(data) is not dict
            or data.keys() != cls.__dataclass_fields__.keys()
            or type(data["ratios"]) is not list
        ):
            raise ValueError("Invalid gearbox setup.")
        setup = cls(**{**data, "ratios": tuple(data["ratios"])})
        setup.check(year)
        return setup


def factory(count=5):
    if type(count) is not int or count not in _SETS:
        raise ValueError("Unknown gearbox.")
    return GearSetup(_SETS[count])


_DEFAULT = GearSetup()


def ratio_bounds(setup, index):
    gears = setup.ratios
    low = gears[index + 1] + _GAP if index + 1 < len(gears) else _MIN
    high = gears[index - 1] - _GAP if index else _MAX
    return low, high


def check_pair(pair, year=None):
    if pair is None:
        return
    if (
        type(pair) is not tuple
        or len(pair) != 2
        or any(type(s) is not GearSetup for s in pair)
    ):
        raise ValueError("Supply a gearbox setup for each team car.")
    for setup in pair:
        setup.check(year)


def setup_at(pair, index):
    return pair[index] if pair is not None and 0 <= index < 2 else _DEFAULT


def for_year(pair, year):
    """When browsing backwards retain independent, still-legal settings."""
    if pair is None:
        return None
    check_pair(pair)
    return tuple(
        GearSetup(
            s.ratios if len(s.ratios) in gear_counts(year) else _SETS[5],
            s.final,
            s.power,
            s.coast,
            s.preload,
            s.paddles and year >= PADDLE_YEAR,
            s.mode,
            s.bite,
        )
        for s in pair
    )


def setup_entry(pair):
    check_pair(pair)
    return [s.to_dict() for s in pair] if pair is not None else None


def read_setup(data, year=None):
    if type(data) is not list or len(data) != 2:
        raise ValueError("Invalid gearbox setup entry.")
    return tuple(GearSetup.from_dict(row, year) for row in data)


def fit_gears(run, pair, reliability):
    check_pair(pair, run.era.year if run.era else 1967)
    run.gear_setup = pair
    for i, car in enumerate(run.cars):
        car.gear_failures = reliability != "off"
        # Keep a private sequence per driver. A missed shift must not
        # change any team's weather, reliability draws or pace variation.
        clutch = car.clutch
        if clutch is not None:
            driver = run.field[i]
            clutch.seed = (run.seed ^ (0x9E3779B9 * (1 + i))) & 0xFFFFFFFF
            clutch.skill = max(0.1, min(1.0, 0.75 + 4 * (driver.skill - 0.97)
                                       - 5 * (driver.scatter - 0.015) - 0.12 * (driver.aggression - 0.6)))
            clutch.ambient = run.climate.ambient
            clutch.temperature = clutch.ambient
        if pair is not None and i < 2:
            car.fit_gears(pair[i])


def torque_curve(rev):
    return 0.45 + 0.635 * sin(min(rev, 1.0) * 2.09)


def preview(setup, index, rpm):
    """Total shaft torque and net acceleration before traction and rev limits."""
    from .vehicle import Car

    top = setup.speeds[index]
    rev = rpm / Car.REDLINE_RPM
    force = Car.POWER * 0.92 * torque_curve(rev) / top
    drag = 0.52 * (top * rev) ** 2 + 105
    return force * 0.33, (force - drag) / Car.MASS


def preset(track, count=5):
    """Shorter gearing for circuits dominated by low-speed bends."""
    from .neural import Road

    if track is None or not getattr(track, "route", None):
        return factory(count)
    limits = Road(track).limits
    mean = sum(limits) / len(limits)
    # The road planner includes the approach to every braking zone. Leave
    # headroom over its peak target, then close up the intermediate gears.
    tight = min(1.0, max(0.0, (42 - mean) / 22))
    final = round(386 + 62 * tight)
    top_speed = max(40, max(limits) * (1.09 - 0.07 * tight))
    top_ratio = round(tau * 0.33 * 10_500 / 60 * 10_000 / (top_speed * final))
    spread = min(66, top_ratio - _SETS[count][-1])
    ratios = tuple(
        round(r + spread * i / (count - 1))
        for i, r in enumerate(factory(count).ratios)
    )
    return GearSetup(ratios, final, 35 if tight > 0.5 else 45, 15, 40)
