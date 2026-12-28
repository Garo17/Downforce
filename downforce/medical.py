"""Adelaide medical dispatch, in race seconds and survey chainage."""

from dataclasses import dataclass
from math import remainder
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .intervention import Call


SITES = {159: 1, 498: -1, 783: 1, 1564: -1, 1696: 1, 2564: -1, 2760: 1, 3549: -1}

DRILL_DRIVER = 1  # car 08


def stage_drill(race):
    """Optional spectator demonstration, armed before the lights go out."""
    from .vehicle import Impact

    if DRILL_DRIVER not in race.active or race.progress[DRILL_DRIVER] < 767:
        return False
    race.cars[DRILL_DRIVER].impact = Impact(24, "rear", "right")
    race.retire(DRILL_DRIVER, "Engine failure")
    return True


@dataclass(frozen=True, slots=True)
class Medical:
    call: "Call"
    site: int
    started: float

    @property
    def driver(self):
        return self.call.driver

    @property
    def station(self):
        return self.call.station

    @property
    def side(self):
        return SITES[self.site]

    @property
    def x(self):
        return self.call.x

    @property
    def y(self):
        return self.call.y

    @property
    def arrival(self):
        distance = abs(remainder(self.station - self.site, 3780))
        return max(self.call.leave + 6, self.started + 6 + distance / 26)

    @property
    def assessment(self):
        return self.arrival + 0.5

    @property
    def ambulance(self):
        return self.assessment + 3

    @property
    def extract(self):
        return self.assessment + 9

    @property
    def lift(self):
        return self.extract + 4

    @property
    def loaded(self):
        return self.lift + 7

    @property
    def depart(self):
        return self.loaded + 2

    @property
    def end(self):
        return self.depart + 6


def schedule(call, jobs):
    """Reserve the first available same-side team, accounting for its journey."""
    from .rescue_posts import SITES as posts

    available = {
        site: call.started for site, side in SITES.items() if side == posts[call.post]
    }
    for job in jobs:
        if job.site in available:
            available[job.site] = max(available[job.site], job.end)
    choices = (Medical(call, site, start) for site, start in available.items())
    return min(
        choices,
        key=lambda j: (j.arrival, j.started, abs(remainder(j.station - j.site, 3780))),
    )
