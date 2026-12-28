"""Incident-camera links to Adelaide's service bays and flight deck.

These are concurrent dispatches. Seeking, leaving F6 and opening it again all
select the same moment in a call without pausing work at the accident.
"""

from dataclasses import dataclass

from .scene3d import rotation

FIRE, AIR, CENTRE = "FIRE ENGINE", "AIR RESCUE", "MEDICAL CENTRE"


@dataclass(frozen=True, slots=True)
class Link:
    unit: str
    age: float
    number: int

    @property
    def title(self):
        if self.unit == FIRE and self.age >= 4:
            return "INCIDENT COMMAND"
        return self.unit


def dispatch(driver, conditions):
    now = conditions.elapsed
    for call in conditions.responses:
        if call.driver == driver and call.retired and call.fire:
            t = now - call.started - 1
            if 0 <= t < 6 and now < call.arrival:
                return Link(FIRE, t, driver + 7)
    for job in conditions.medical:
        if job.driver != driver or not hasattr(job, "call"):
            continue
        # Show the flight crew on longer responses. Never cut away from
        # the first responders when they reach the fire or start treatment.
        call = job.call
        start = call.started + (7 if call.fire else 1)
        if start + 8 <= call.arrival and start <= now < start + 8:
            return Link(AIR, now - start, driver + 7)
    for job in conditions.recoveries:
        if job.driver == driver and job.medical:
            # The ambulance has left. Show the handover while the car is
            # in transit, always cutting back in time for the crane lift.
            t = now - job.started - 6.75
            if 0 <= t < 8:
                return Link(CENTRE, t, driver + 7)


def _unit(name):
    if name == FIRE:
        from . import fire_engine as unit
    elif name == AIR:
        from . import air_rescue as unit
    else:
        from . import medical_centre as unit
    return unit


def studio(link, path):
    road, normal, _, terrain = path
    station = {FIRE: -182, AIR: -120, CENTRE: -70}[link.unit]
    x, y = road[station] + 27 * normal[station]
    vx, vy = -normal[station]
    base = rotation()
    base[:2, :2] = ((vy, vx), (-vx, vy))
    base[:3, 3] = x, y, terrain.sample(x, y) + (26 if link.unit == AIR else 9)
    return base, _unit(link.unit).shot(link.age)


def parts(gpu, view):
    link = view.emergency
    for key, data, matrix in _unit(link.unit).parts(link.age, link.number):
        cache = gpu.emergency_models
        label = link.unit, key
        if label not in cache:
            cache[label] = gpu._mesh(data)
        yield cache[label], view.base @ matrix
