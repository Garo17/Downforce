"""Adelaide flags, track restrictions and the optional DF-89 safety car."""

from bisect import bisect_right
from dataclasses import dataclass
from math import hypot, sqrt

from . import marshal_medical, wheel_loss
from .neural import DT
from .officiating import Officiating, wrong_way_motion

# Raised flag points just behind the catch fence, in survey order.
POSTS = {
    133: -1,
    313: 1,
    566: 1,
    758: -1,
    916: 1,
    1103: -1,
    1301: 1,
    1492: 1,
    1712: 1,
    1906: -1,
    2164: 1,
    2391: 1,
    2613: 1,
    2831: -1,
    3029: -1,
    3221: 1,
    3393: 1,
    3565: -1,
    3742: -1,
}
STATIONS = tuple(POSTS)
LAP = 3780
HOLD = ("red", "restart")
ESCORT = ("safety", "in")
NAMES = {
    "yellow": "YELLOW   /   NO PASSING",
    "double": "DOUBLE YELLOW   /   SLOW",
    "red": "RED FLAG   /   STOP",
    "restart": "RESTART",
    "safety": "SAFETY CAR   /   HOLD POSITION",
    "in": "SAFETY CAR IN THIS LAP",
    "green": "GREEN   /   RACING",
}


@dataclass(frozen=True, slots=True)
class Neutral:
    phase: str
    flags: tuple
    car: float | None
    lights: bool
    returning: bool = False


def sectors(incidents):
    """The marshal before the obstruction starts the restriction. Overlaps
    inherit the more restrictive signal until the first clear post.
    """
    warnings = {}
    for station, serious in incidents:
        k = bisect_right(STATIONS, station % LAP) - 1
        for offset in range(2 if serious else 1):
            post = STATIONS[k - offset]
            warnings[post] = "double" if serious else warnings.get(post, "yellow")
    return warnings


def _station(dispatch, point):
    dx, dy = dispatch.road.T
    return int(((dx - point.x) ** 2 + (dy - point.y) ** 2).argmin())


class Director:
    """Own the simulation clock for signals. Cameras only read snapshots."""

    def __init__(self, size):
        self.enabled = False
        self.phase = "racing"
        self.since = 0.0
        self.car = None
        self.speed = 0.0
        self.release = None
        self.return_at = None
        self.returning = False
        self.braking = None
        self.launch = None
        self.warnings = {}
        self.cleared = {}
        self.restricted = set()
        self.queue = ()
        self.blocked = set()
        self.resolved = set()
        self.incidents = set()
        self.next_report = 0
        self.black_flags = {}
        self.officiating = Officiating(size)
        self.last_offence = None

    @property
    def stopped(self):
        return self.phase in HOLD

    def black_flag(self, race, driver):
        """Order one running car to report to the pits."""
        if (type(driver) is not int or not race.ticks or race.finished or driver not in race.active
                or race.finish[driver] is not None or driver in self.black_flags):
            return False
        self.black_flags[driver] = 3
        return True

    def review(self, race, driver, old, position, tangent, *, contact, missed_checkpoint):
        if driver in self.black_flags:
            return
        reverse, forward = (0.0, False) if contact else wrong_way_motion(old, position, tangent, DT)
        offence = self.officiating.review(driver, reverse, forward=forward, missed_checkpoint=missed_checkpoint)
        if offence is None:
            return
        if offence.black_flag:
            self.black_flag(race, driver)
        self.last_offence = race.elapsed, driver, offence

    def sample(self):
        flags = dict.fromkeys(self.cleared, "green")
        for post in self.warnings:
            after = STATIONS[(STATIONS.index(post) + 1) % len(STATIONS)]
            flags[after] = "green"
        flags.update(self.warnings)
        if self.phase in HOLD:
            flags = dict.fromkeys((0, *STATIONS), "red")
        elif self.phase in ESCORT:
            flags = dict.fromkeys((0, *STATIONS), "safety")
        elif self.phase == "green":
            flags = dict.fromkeys((0, *STATIONS), "green")
            flags.update(self.warnings)
        return Neutral(
            self.phase,
            tuple(flags.items()),
            self.car,
            self.phase == "safety",
            self.returning,
        )

    def _change(self, phase, race):
        if self.phase == phase:
            return
        if self.phase in HOLD and phase not in HOLD:
            # The standstill was ordered. Start the progress test from the
            # release time and position, including after a fast-forward.
            for i in race.active:
                race._marker[i] = race.progress[i]
                race._moved[i] = race.ticks
        if phase == "green" and self.phase in HOLD:
            self.launch = race.elapsed
        self.phase, self.since = phase, race.elapsed
        if phase == "in":
            self.returning = True
        if phase in HOLD + ESCORT:
            if not self.queue:
                self.queue = tuple(i for i in race.order if i in race.active)
        else:
            self.queue = ()

    def report(self, race, dispatch, hazards):
        """Read the same dispatch records as the incident camera, including
        the moving crane load. No separate visual timers or scripted yellows.
        """
        if race.ticks < self.next_report and self.incidents == race.retired:
            return
        self.next_report = race.ticks + 12
        self.incidents = race.retired.copy()
        now = race.elapsed
        sites = [
            (c.station, False)
            for c in dispatch.calls.values()
            if c.recall is None and now < c.leave
        ]
        sites.extend((m.station, True) for m in dispatch.medical)
        sites.extend(
            (j.along(now), True) for j in dispatch.recoveries if now < j.lift + 6
        )
        sites.extend((_station(dispatch, h), False) for h in hazards)
        sites.extend(
            (_station(dispatch, wheel), False)
            for wheel in wheel_loss.obstructions(race.track, race.cars, now)
        )
        for job in getattr(race, "wheel_pickups", ()):
            if now < job.end:
                sites.extend((_station(dispatch, point), True) for point in (job, job.pose(now)))
        sites.extend(
            (_station(dispatch, pose), True)
            for pose in marshal_medical.caution_positions(getattr(race, "npc_hits", ()), now)
        )
        sites.extend((_station(dispatch, job), True) for job in dispatch.clearances)
        warnings = sectors(sites)
        if warnings and self.braking is None:
            self.braking = (
                now,
                max((race.cars[i].speed for i in race.active), default=0),
            )
        elif not warnings and not self.queue:
            self.braking = None
        for post in self.warnings.keys() - warnings.keys():
            self.cleared[post] = now + 4
        self.cleared = {
            p: t for p, t in self.cleared.items() if now < t and p not in warnings
        }
        self.warnings = warnings
        # Use original wreck positions, before the visual cars are separated
        # along the verge. Two casualties at the same impact can block the road.
        doctors = [m.driver for m in dispatch.medical]
        for k, i in enumerate(doctors):
            a = race.cars[i]
            for j in doctors[:k]:
                b = race.cars[j]
                if hypot(a.x - b.x, a.y - b.y) < 16:
                    self.blocked.update((i, j))
        if self.blocked:
            self.blocked.intersection_update(
                {*doctors, *(j.driver for j in dispatch.recoveries if now < j.lift + 6)}
            )
        if self.blocked and not self.stopped:
            self._change("red", race)
        if self.stopped:
            if self.blocked or any(abs(race.cars[i].speed) > 0.25 for i in race.active):
                self._change("red", race)
            elif self.phase == "red" and now - self.since >= 6:
                self._change("restart", race)
            elif self.phase == "restart" and now - self.since >= 4:
                self._change(
                    "in"
                    if self.returning
                    else "safety"
                    if self.car is not None
                    else "green",
                    race,
                )
                self.resolved.update(self.incidents)
            return
        if self.phase in ESCORT:
            return
        if self.phase == "green" and not warnings and now - self.since < 5:
            return
        if (
            self.enabled
            and any(
                m.driver not in self.resolved and now - m.call.started >= 3
                for m in dispatch.medical
            )
            and race.winner is None
        ):
            self._change("safety", race)
        elif warnings:
            self._change("double" if "double" in warnings.values() else "yellow", race)
        elif self.phase in ("yellow", "double"):
            self._change("green", race)
        else:
            self._change("racing", race)

    def advance(self, race):
        """Release from the pit lane ahead of the leader. The light bar goes
        dark on the in-lap and green is withheld until the car is off the road.
        """
        if (
            self.stopped
            or not race.active
            or (self.phase not in ESCORT and not self.returning)
        ):
            return
        leader = next((i for i in self.queue if i in race.active), race.order[0])
        lead = race.progress[leader]
        if self.car is None:
            gap = (40 - lead) % LAP
            if not 120 <= gap <= 310:
                return
            self.car, self.release = 40.0, lead + gap
            self.speed = 0.0
            self.return_at = LAP
        if self.phase == "safety" and self.car >= self.return_at - 620:
            if "double" in self.warnings.values():
                self.return_at += LAP
            else:
                self._change("in", race)
        # Car and field share a conservative corner speed profile. Ease off
        # early on approach to the sharpest turns and brake inside the lane.
        v = min(22.0, race.road.limits[round(self.car + 6) % LAP])
        if self.returning and self.car > self.return_at - 210:
            v = min(22.0, sqrt(8 * max(0, self.return_at + 40 - self.car)))
        self.speed += max(-6 * DT, min(4 * DT, v - self.speed))
        self.car += self.speed * DT
        if self.phase == "in" and lead >= self.release - 40 + self.return_at:
            self.resolved.update(self.incidents)
            self._change("green", race)
        if self.returning and self.car >= self.return_at + 40:
            if self.phase == "in":
                # A slow leader can still be approaching the restart line
                # when the safety car has already reached its parking bay.
                self.car = self.return_at + 40
                self.speed = 0
                return
            self.car = self.release = None
            self.returning = False
            self.speed = 0

    def plan(self, race):
        """Set speed ceilings for the next four physics steps. The drivers
        retain their wheel, gearbox, braking and tyre physics throughout.
        """
        if not (
            self.warnings or self.queue or self.restricted or self.launch is not None
        ):
            return
        self.restricted.clear()
        limits = {}
        # A yellow may be called with the rear of a pack still braking from
        # top speed. Lower one common ceiling to avoid a concertina collision.
        ramp = (
            max(0, self.braking[1] - 6 * (race.elapsed - self.braking[0]))
            if self.braking
            else 0
        )
        if self.launch is not None and race.elapsed - self.launch > 7:
            self.launch = None
        for i in race.active:
            pilot = race.pilots[i]
            pilot.limit = None
            p = race.progress[i] % LAP
            if self.stopped:
                limits[i] = 0.0
            elif self.phase in ESCORT:
                limits[i] = min(30.0, race.road.limits[(race.indices[i] + 3) % LAP])
            elif self.launch is not None:
                limits[i] = min(
                    8 + 6 * (race.elapsed - self.launch),
                    race.road.limits[(race.indices[i] + 3) % LAP],
                )
            for start, state in self.warnings.items():
                speed = 16.0 if state == "double" else 26.0
                end = STATIONS[(STATIONS.index(start) + 1) % len(STATIONS)]
                distance = (
                    0 if (p - start) % LAP < (end - start) % LAP else (start - p) % LAP
                )
                if distance < 230:
                    limits[i] = min(limits.get(i, 100), sqrt(speed**2 + 16 * distance))
        # Follow the car physically in front, even if an overlapping pair is
        # still separating. Timing retains the order at the flag.
        order = sorted(race.active, key=lambda i: race.progress[i] % LAP, reverse=True)
        leader = next((i for i in self.queue if i in race.active), None)
        for k, i in enumerate(order):
            if i not in limits:
                continue
            self.restricted.add(i)
            p = race.progress[i]
            target = limits[i]
            if i != leader:
                j = order[k - 1]
                gap = (race.progress[j] - p) % LAP
                front = race.cars[j].speed
                if front < 34:
                    target = min(target, self._follow(gap, front, 6.25))
            elif self.car is not None:
                gap = self.release + self.car - 40 - p
                if self.returning and self.car >= self.return_at - 220:
                    target = min(target, 22.0)
                else:
                    target = min(target, self._follow(gap, self.speed, 17))
            ceiling = max(ramp, target)
            if race.pilots[i].lane:
                j = order[k - 1]
                gap = (race.progress[j] - p) % LAP
                if gap < 10:
                    ceiling = min(
                        ceiling, max(7, race.cars[j].speed + 0.9 * (gap - 10))
                    )
            race.pilots[i].limit = ceiling

    @staticmethod
    def _follow(gap, speed, space=8):
        return max(0.0, speed + (gap - space - speed * 0.22) * 0.86)
