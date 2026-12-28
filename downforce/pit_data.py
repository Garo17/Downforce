"""Immutable readings of the shared pit crew's clock for sound and 3D."""

from dataclasses import dataclass

from . import wheel_jam
from .boost import TurboReading
from .damage import REPAIR_TIME, WING_JOBS
from .engine_specs import EngineSpec
from .strategy import Visit, service_time, tyre_seconds


def completed_wings(visit: Visit, service_age: float):
    """Read finished swaps from the same clock that drives the crew."""
    completed = []
    for part in visit.stop.repairs:
        service_age -= REPAIR_TIME[part]
        if service_age < 0:
            break
        if part in WING_JOBS:
            completed.append(part)
    return tuple(completed)


@dataclass(frozen=True, slots=True)
class PitPass:
    """One car on the racing straight, in metres and m/s along the gate normal."""

    number: int
    offset: float  # Negative on approach, positive after crossing the line.
    speed: float
    rpm: float
    gear: int
    turbo_reading: TurboReading | None = None


@dataclass(frozen=True, slots=True)
class PitState:
    """Phase and task progress are fractions. Ages and wait are in seconds.

    An omitted wheel or fuel job is None. A requested job advances from zero
    to one, even when it shares the stop with repairs and other work.
    """

    phase: str = "garage"
    progress: float = 0.0
    number: int = 7
    tyre: float | None = None
    fuel: float | None = None
    repair: str | None = None
    repair_age: float = 0.0
    service_age: float = -1.0
    added: float = 0.0
    wait: float = 0.0
    key: float = 0.0  # Race time at the crossing identifies this visit per car.
    passing: PitPass | None = None
    # The player's choice also applies when their car passes a rival's box.
    team_engine: EngineSpec | None = None
    # In a historical entry each team has its own registered specification.
    grid_engines: tuple[EngineSpec, ...] = ()
    jam: wheel_jam.Reading | None = None

    @classmethod
    def sample(
        cls, visit: Visit, number: int, passing: PitPass | None = None, team_engine=None, grid_engines=(), *, jam=None
    ):
        """Read the current work directly, including after a checkpoint restore."""
        # Visit.progress is the fraction of work completed. A correction
        # pauses tools and wheels, while the physical race clock keeps running.
        standard = service_time(visit.stop.compound, visit.added) + visit.repair_seconds
        age = standard if visit.fitted else -1.0
        if visit.phase == "service" and (not visit.tyre_wait or visit.progress > 0):
            age = visit.progress * standard
        service_age = age
        # The crew tackles repairs in plan order before tyres, then fuel.
        repair, repair_age = None, 0.0
        for part in visit.stop.repairs:
            if 0 <= age < REPAIR_TIME[part]:
                repair, repair_age = part, age
            age -= REPAIR_TIME[part]
        split = tyre_seconds(visit.stop.compound, visit.added > 0)
        retained = getattr(getattr(visit, "jam", None), "decision", "") == "release"
        tyre = max(0.0, min(1.0, age / split)) if split and not retained else None
        fuel = None
        if visit.added > 0:
            duration = standard - visit.repair_seconds - split
            fuel = max(0.0, min(1.0, (age - split) / duration))
        return cls(
            phase=visit.phase,
            progress=visit.progress,
            number=number,
            tyre=tyre,
            fuel=fuel,
            repair=repair,
            repair_age=repair_age,
            service_age=service_age,
            added=visit.added,
            wait=visit.wait,
            key=visit.arrived,
            passing=passing,
            team_engine=team_engine,
            grid_engines=grid_engines,
            jam=jam,
        )


def _passing(gp, i):
    """Nearest running car on the start straight, excluding parallel roads and decks."""
    gates = getattr(getattr(gp, "track", None), "gates", ())
    active = getattr(getattr(gp, "race", None), "active", ())
    if not gates or not active or not getattr(gp, "cars", None):
        return None
    gate = gates[0]
    cx, cy = gate.center
    dx, dy = gate.forward
    # The gate spans exactly this road, even where the same apron carries
    # a return straight. Project its endpoints onto the lateral axis.
    lo = (gate.a[1] - cy) * dx - (gate.a[0] - cx) * dy
    hi = (gate.b[1] - cy) * dx - (gate.b[0] - cx) * dy
    height = gp.cars[i].road_height
    nearest = None
    for j in active:
        if j == i or gp.pits.visits[j] is not None:
            continue
        car = gp.cars[j]
        x, y = car.x - cx, car.y - cy
        offset = x * dx + y * dy
        if abs(offset) > 75 or not lo <= y * dx - x * dy <= hi:
            continue
        if abs(car.road_height - height) > 1.2:
            continue
        speed = car.vx * dx + car.vy * dy
        if speed <= 1.5 or abs(car.vy * dx - car.vx * dy) > 0.5 * speed:
            continue
        if nearest is None or abs(offset) < abs(nearest.offset):
            nearest = PitPass(j + 7, offset, speed, car.rpm, car.gear, car.turbo_reading)
    return nearest


def pit_states(gp, i, team_engine=None):
    """Follow the selected car, including its team-mate only at the same box."""
    visits = gp.pits.visits
    if visits[i] is None:
        return ()
    era = getattr(gp, "era", None)
    grid = era.engines if era is not None else ()
    if grid and getattr(gp, "world_setup", None):
        grid = tuple(car.engine_spec for car in gp.cars)
    if grid:
        team_engine = grid[0]
    elif not isinstance(team_engine, EngineSpec):
        team_engine = None
    focus = PitState.sample(visits[i], i + 7, _passing(gp, i), team_engine, grid, jam=wheel_jam.reading(gp, i))
    mate = i ^ 1
    if visits[mate] is None:
        return (focus,)
    return focus, PitState.sample(
        visits[mate], mate + 7, team_engine=team_engine, grid_engines=grid, jam=wheel_jam.reading(gp, mate),
    )
