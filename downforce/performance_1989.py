"""Adelaide chassis inputs and race trim. Sources and estimates in docs/1989-performance.md."""

from statistics import fmean
from typing import NamedTuple

from .constructors_1989 import team_for

SPREAD = 0.5
PS_TO_WATTS = 735.49875
DRIVER_AND_FUEL_KG = 75
# Road speeds at the limiter (m/s). The six-speed set also trained the grid AI.
SIX_SPEED = (0, 31, 43, 54, 65, 75, 88)
SEVEN_SPEED = (0, 31, 43, 54, 63, 71, 78, 88)


class Reference(NamedTuple):
    power_ps: int
    car_kg: int
    wheelbase_mm: int
    grid_seconds: float
    gears: int = 6
    paddles: bool = False


# Use the chassis code, never the starting position or the driver's pace.
REFERENCES = {
    "FW13": Reference(669, 500, 2920, 77.791),
    "640": Reference(659, 505, 2830, 78.313, 7, paddles=True),
    "B189": Reference(634, 500, 2851, 77.762),
    "101": Reference(618, 500, 2895, 79.392),
    "BT58": Reference(618, 500, 2794, 78.750),
    "ORE-1": Reference(603, 500, 2819, 79.309),
    "A11": Reference(603, 500, 2845, 79.599),
    "CG891": Reference(618, 500, 2794, 79.269),
    "M189": Reference(603, 500, 2927, 77.623),
    "JS33": Reference(603, 505, 2850, 80.073),
    "BMS189": Reference(603, 500, 2921, 78.828),
    "LC89": Reference(608, 500, 2850, 79.568),
    "MP4/5": Reference(685, 500, 2895, 76.665),
}

_POWER = fmean(r.power_ps for r in REFERENCES.values())
_MASS = fmean(r.car_kg for r in REFERENCES.values())
_WHEELBASE = fmean(r.wheelbase_mm for r in REFERENCES.values())
_GRID = fmean(r.grid_seconds for r in REFERENCES.values())


class Performance(NamedTuple):
    power_ps: float
    mass_kg: float
    inertia: float
    load: float
    drag: float
    shift_seconds: float
    speeds: tuple[float, ...]
    paddles: bool

    def gearbox(self):
        return {-1: 12.0, **dict(enumerate(self.speeds))}


def performance_for(number, spread=SPREAD):
    """Keep a fraction of the constructor differences, preserving gearbox types."""
    if not 0 <= spread <= 1:
        raise ValueError("DF-89 performance spread must be between 0 and 1")
    ref = REFERENCES[team_for(number).code]
    power = _POWER + spread * (ref.power_ps - _POWER)
    mass = _MASS + spread * (ref.car_kg - _MASS) + DRIVER_AND_FUEL_KG
    # Preserve the shared wheel and collision geometry. A longer car takes
    # more torque to turn, with inertia proportional to mass times length².
    length = 1 + spread * (ref.wheelbase_mm / _WHEELBASE - 1)
    inertia = 720 * (mass / 580) * length**2

    # Small aero proxy from Adelaide grid pace, discounting the part already
    # represented by engine output. No timing or driver overrides in the race.
    pace = spread * (_GRID - ref.grid_seconds - 0.010 * (ref.power_ps - _POWER))
    load = 1 + 0.030 * pace
    drag = 0.23 - 0.006 * pace

    # Approximate final drive from drag-limited speed (power ~ drag * v³).
    # The Ferrari's closer ratios and shorter shift cut model its paddle box.
    ratios = SEVEN_SPEED if ref.gears == 7 else SIX_SPEED
    scale = (power / _POWER * 0.75 / (0.52 + drag)) ** (1 / 3)
    speeds = tuple(speed * scale for speed in ratios)
    shift = 0.105 - (0.050 * spread if ref.paddles else 0)
    return Performance(power, mass, inertia, load, drag, shift, speeds, ref.paddles)
