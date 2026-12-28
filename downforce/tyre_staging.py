"""Fetch named tyre sets from each driver's rack before the car is serviced."""

from dataclasses import dataclass, replace
from random import Random

LEAD_SECONDS = 8.0
RETURN_SECONDS = 3.6


@dataclass(frozen=True, slots=True)
class Transfer:
    compound: int
    set_id: str
    phase: str
    start: float
    end: float
    progress: float = 0.0
    wrong: str = ""

    def sample(self, now):
        time = min(1.0, max(0.0, (now - self.start) / (self.end - self.start)))
        return self.progress + (1 - self.progress) * time


@dataclass(frozen=True, slots=True)
class Preparation:
    lap: int
    compound: int | None
    set_id: str | None
    moves: tuple[Transfer, ...]
    wrong_car: bool = False
    reported: bool = False

    @property
    def ready_at(self):
        return self.moves[-1].end

    @property
    def delivered_set_id(self):
        return self.moves[-1].set_id if self.set_id else None

    def sample(self, now):
        for move in self.moves:
            if now < move.end:
                return move.compound, move.set_id, move.phase, move.sample(now), move.wrong
        if self.set_id is not None:
            delivered = self.moves[-1]
            return delivered.compound, delivered.set_id, "ready", 1.0, ""
        return None


@dataclass(frozen=True, slots=True)
class Reading:
    car: int
    compound: int
    set_id: str
    phase: str
    progress: float
    wrong: str
    slot: int
    requested_compound: int | None
    requested_set_id: str | None


@dataclass(frozen=True, slots=True)
class TyreMismatch:
    lap: int
    intended_compound: int
    intended_set_id: str
    actual_compound: int
    actual_set_id: str


def readings(pits, team, now):
    """Only the team can see its two racks. Hand off the selected set at wheel work."""
    result = []
    prep = getattr(pits, "preparations", ())
    for car in range(2 * team, min(2 * team + 2, len(prep))):
        job = prep[car]
        if job is None:
            continue
        visit = pits.visits[car]
        if visit and job.set_id is not None and visit.stop.set_id == job.delivered_set_id:
            from .strategy import service_time

            standard = service_time(visit.stop.compound, visit.added) + visit.repair_seconds
            if visit.fitted or (visit.phase == "service" and visit.progress > 0
                                and visit.progress * standard >= visit.repair_seconds):
                continue
        view = job.sample(now)
        if view is not None:
            # Before anyone notices, the labelled set looks like the crew's order.
            set_id = job.delivered_set_id
            compound = job.moves[-1].compound if set_id else None
            result.append(Reading(car, *view, car % 2, compound, set_id))
    return tuple(result)


def _entry_eta(pits, car):
    gp = pits.gp
    distance = pits.to_line(car) * gp.track.length
    if pits.route:
        from .adelaide_lane import DECISION

        distance += DECISION
    return distance / max(20.0, min(66.0, gp.cars[car].speed))


def _returning(previous, now):
    """Send the set back from its current position, including mid-fetch edits."""
    if not previous:
        return None
    view = previous.sample(now)
    if view is None:
        return None
    compound, code, phase, progress, wrong = view
    distance = 1 - progress if phase == "return" else progress
    if distance < 0.01:
        return None
    return Transfer(compound, code, "return", now, now + RETURN_SECONDS * distance, 1 - distance, wrong)


def cancel(pits, car, now):
    job = pits.preparations[car]
    move = _returning(job, now)
    pits.preparations[car] = Preparation(job.lap, None, None, (move,)) if move else None


def _can_call_teammate(pits, car, lap):
    gp = pits.gp
    other = car ^ 1
    if (other == gp.human or other not in gp.race.active or other in gp.black_flags
            or pits.visits[other] or pits.next_lap(other) != lap
            or pits.plans[other] and pits.target(other) == lap):
        return False
    return 0 < _entry_eta(pits, other) <= _entry_eta(pits, car)


def prepare(pits, car, stop, now, *, advance=False, check_set=False):
    """Keep an exact matching job, or return the old set and fetch the new one."""
    gp = pits.gp
    if not gp.crews or stop.set_id is None:
        return None
    previous = pits.preparations[car]
    if (previous and (previous.lap, previous.set_id) == (stop.lap, stop.set_id)
            and (not check_set or previous.delivered_set_id == stop.set_id)):
        return previous
    teammate = pits.preparations[car ^ 1]
    rushed = bool(teammate and teammate.lap == stop.lap and teammate.set_id
                  or pits.visits[car ^ 1] and not pits.visits[car ^ 1].fitted)
    crew = gp.crews[car // 2]
    fetch, risk, _ = crew.estimate(crew.mode, 3.8, [1, 2], gp.weather.wet, rushed)
    fetch = max(3.2, fetch) + (0.75 if rushed else 0)
    moves = []
    start = now
    wrong_car = False
    returning = _returning(previous, now)
    if returning:
        if check_set and returning.set_id != stop.set_id:
            returning = replace(returning, wrong="Wrong tyres")
        moves.append(returning)
        start = returning.end
    if previous is None:
        rng = Random((gp.seed << 20) + (car << 15) + (stop.lap << 8) + 0xB417)
        wrong_car = advance and rng.random() < risk * 0.26 and _can_call_teammate(pits, car, stop.lap)
        if not wrong_car and rng.random() < risk * 0.92:
            wrong_sets = [
                item for item in gp.allocation.sets[car].values()
                if item.compound != stop.compound
                and gp.allocation.choose(car, item.compound, "race", code=item.code)
            ]
            if wrong_sets:
                picked = rng.choice(wrong_sets)
                wrong_fetch = Transfer(picked.compound, picked.code, "fetch", start, start + fetch)
                moves.append(wrong_fetch)
                reserved_later = {row.set_id for row in pits.plans[car] if row.lap > stop.lap}
                if picked.code not in reserved_later and rng.random() < min(0.36, risk * 1.7):
                    job = Preparation(stop.lap, stop.compound, stop.set_id, (wrong_fetch,))
                    pits.preparations[car] = job
                    return job
                moves.append(Transfer(picked.compound, picked.code, "return",
                                      start + fetch, start + fetch + RETURN_SECONDS, wrong="Wrong tyres"))
                start = moves[-1].end
    moves.append(Transfer(stop.compound, stop.set_id, "fetch", start, start + fetch))
    job = Preparation(stop.lap, stop.compound, stop.set_id, tuple(moves), wrong_car)
    pits.preparations[car] = job
    if wrong_car:
        gp.post(f"{7 + (car ^ 1):02}  Box on lap {stop.lap}", "team")
    return job


def update(pits):
    gp, now = pits.gp, pits.gp.race.elapsed
    if not gp.crews:
        return
    for car, job in enumerate(pits.preparations):
        visit = pits.visits[car]
        locked = visit and visit.stop.set_id and getattr(getattr(visit, "jam", None), "decision", "") != "release"
        if locked:
            # The physical set and service clock have been fixed on entry.
            if visit.fitted:
                pits.preparations[car] = None
                continue
            stop = None
        elif (not visit and car in gp.race.active and car not in gp.black_flags
              and not gp.countdown and gp.race.winner is None and pits.plans[car]
              and pits.target(car) == pits.next_lap(car)):
            stop = pits.plans[car][0]
            if stop.compound is not None and (job and job.set_id or _entry_eta(pits, car) <= LEAD_SECONDS):
                if (job and job.lap == stop.lap and job.compound == stop.compound
                        and stop.set_id in (None, job.set_id)):
                    stop = replace(stop, set_id=job.set_id)
                else:
                    tyre = pits.tyre_choice(car, stop, pits.plans[car][1:])
                    stop = replace(stop, set_id=tyre.code, compound=tyre.compound) if tyre else None
            else:
                stop = None
        else:
            stop = None
        if stop and stop.set_id:
            job = prepare(pits, car, stop, now, advance=True)
        if locked or stop and stop.set_id:
            if job and not job.reported:
                wrong = next((m for m in job.moves if m.wrong and m.start <= now), None)
                if wrong:
                    gp.post(f"{7 + car:02}  Wrong tyres brought out, fetching {job.set_id}", "pit")
                    pits.preparations[car] = replace(job, reported=True)
        elif job and job.set_id:
            cancel(pits, car, now)
        elif job and now >= job.ready_at:
            pits.preparations[car] = None


def wrong_call(pits, car, lap):
    """A crossed radio call sends the teammate into the lane without a tyre order."""
    other = car ^ 1
    job = pits.preparations[other]
    if (not job or not job.wrong_car or job.lap != lap or pits.visits[other]
            or car == pits.gp.human or pits.plans[car] and pits.target(car) == lap):
        return False
    pits.preparations[other] = replace(job, wrong_car=False)
    return True
