"""A failed first loosening attempt while every original wheel is still seated."""

from dataclasses import dataclass
from random import Random

RETRY = 1.25
FETCH = 2.5
BACKUP = 1.15
SECURE = 0.75
LOOSEN_FRACTION = 0.21
PHASES = ("retry", "decision", "fetch", "backup", "release")


@dataclass(slots=True)
class Jam:
    corner: str
    needs_backup: bool
    pending: bool = False
    decision: str = ""
    skipped: float = 0.0


@dataclass(frozen=True, slots=True)
class Reading:
    corner: str
    phase: str
    progress: float
    safe: bool


def book(gp, car, stop, report, added, repairs):
    from .strategy import tyre_seconds

    axle = {"Front wheel nut": "F", "Rear wheel nut": "R"}.get(report.error)
    if axle is None:
        return None
    rng = Random((gp.seed << 20) + (car << 16) + (stop.lap << 8) + 0xA670)
    mechanic = gp.crews[car // 2].members[1 if axle == "F" else 2]
    needs_backup = rng.random() < min(0.88, 0.76 - 0.004 * mechanic.precision + 0.004 * mechanic.fatigue)
    clean = report.service - report.delay
    report.delay = RETRY + (FETCH + BACKUP if needs_backup else 0)
    report.service = round(clean + report.delay, 3)
    wheels = tyre_seconds(stop.compound, added > 0)
    report.trigger = clean * (repairs + wheels * LOOSEN_FRACTION) / report.base
    return Jam(axle + rng.choice(("L", "R")), needs_backup)


def safe_to_release(gp, i):
    """Check the fitted set and attached wheels, independently of the tyre order."""
    car, stint = gp.cars[i], gp.stints[i]
    return (i in gp.race.active and i not in gp.black_flags and not gp.health[i].puncture
            and not car.wheel_loss and not car.loose_wheel and not any(stint.pressure.leak)
            and min(stint.pressure.psi) > 0 and stint.tread.peak < 1 and max(stint.rubber.risk) < 1)


def reading(gp, i):
    visit = gp.pits.visits[i]
    jam = getattr(visit, "jam", None)
    if jam is None or visit.phase != "service":
        return None
    report = gp.crews[i // 2].latest(i)
    if not report or not report.revealed:
        return None
    age = max(0.0, gp.race.elapsed - report.start - report.trigger)
    safe = safe_to_release(gp, i)
    if jam.decision == "release":
        return Reading(jam.corner, "release", max(0.0, (age - RETRY) / SECURE), safe) if age < RETRY + SECURE else None
    if age < RETRY:
        return Reading(jam.corner, "retry", age / RETRY, safe)
    if jam.pending:
        return Reading(jam.corner, "decision", 1.0, safe)
    if jam.needs_backup and age < RETRY + FETCH:
        return Reading(jam.corner, "fetch", (age - RETRY) / FETCH, safe)
    if jam.needs_backup and age < RETRY + FETCH + BACKUP:
        return Reading(jam.corner, "backup", (age - RETRY - FETCH) / BACKUP, safe)
    return None


def offer_decision(gp, i, visit, report, age):
    jam = visit.jam
    if not jam.needs_backup or jam.decision or age < report.trigger + RETRY:
        return
    player = i < 2 and not (gp.intel and gp.intel.delegate)
    if jam.pending or not player or not safe_to_release(gp, i) or age >= report.trigger + report.delay:
        # Running the clock again without choosing accepts the normal backup procedure.
        jam.pending = False
        jam.decision = "keep"
        return
    jam.pending = True
    gp.post(f"{7 + i:02}  {jam.corner} wheel still jammed. Pit crew desk [8]", "alert")
    gp.alert = True
