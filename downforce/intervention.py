"""Adelaide fire and rescue dispatch. All timings are in simulation seconds."""

from copy import copy
from dataclasses import dataclass, replace
from math import atan2, ceil, hypot, remainder

import numpy as np

from .adelaide import cross_sections, wall_distances
from .incidents import CRASH_SPEED

READY = 0.8
CROSS = 1.65
RUN = 4.25
WALK = 2.45
LAG = 0.55
DISCHARGE = 3.6


def for_track(track):
    return Dispatch(track) if getattr(track, "adelaide", False) else None


@dataclass(frozen=True, slots=True)
class Call:
    driver: int
    post: int
    station: int
    x: float
    y: float
    started: float
    retired: bool
    fire: bool
    recall: float | None = None

    @property
    def route(self):
        # Stop short of the car. The second member follows a step behind.
        d = remainder(self.station - self.post, 3780)
        return (1 if d > 0 else -1) * max(0, abs(d) - 3.65)

    @property
    def arrival(self):
        return self.started + READY + CROSS + abs(self.route) / RUN

    @property
    def nozzle_on(self):
        return self.arrival + 0.48

    @property
    def out(self):
        return self.nozzle_on + DISCHARGE

    def suppression(self, now):
        """Return remaining fire and powder flow for the two rendering passes."""
        if not self.fire or now < self.started:
            return 0.0, 0.0
        t = now - self.nozzle_on
        # The powder reaches the engine after the first puff at the nozzle.
        remaining = max(0, min(1, (self.out - now) / (DISCHARGE - 0.24)))
        heat = min(1, (now - self.started) * 2.5) * remaining**1.3
        spray = max(0, min(1, t / 0.17, (DISCHARGE + 0.9 - t) / 0.65))
        return heat, spray

    @property
    def leave(self):
        if self.recall is not None:
            return self.recall
        # Keep watch over a stranded live car until it pulls away.
        if not self.retired:
            return float("inf")
        return self.out + 3.4 if self.fire else self.arrival + 5.0

    def travel(self, now, backup=False):
        """Distance along the response, measured in seconds of outbound motion.

        A recall can arrive mid-stride. Reverse from that position instead of
        starting the return at the casualty.
        """
        delay = LAG if backup else 0
        end = self.arrival - self.started - READY
        reached = min(end, max(0, min(now, self.leave) - self.started - READY - delay))
        back = max(0, now - self.leave - (LAG - delay))
        run = max(0, reached - CROSS)
        if back < run * RUN / WALK:
            return reached - back * WALK / RUN
        return max(0, min(CROSS, reached) - (back - run * RUN / WALK))

    def clear(self, now):
        return now >= max(self.leave, self.started + 2.5) and not (
            self.travel(now) or self.travel(now, True)
        )


class Dispatch:
    """One assignment per post, independent of the camera and rendering rate."""

    def __init__(self, track):
        self.road, self.normal, _ = cross_sections(track)
        self.walls = wall_distances(track)
        self.direction = -1 if track.reverse else 1
        self.calls = {}
        self.moving = {}
        self.hits = {}
        self.medical = []
        self.grid_out = set()
        self.recoveries = []
        self.clearances = []

    def _send(self, i, car, now, *, retired=False, fire=False, medical=False):
        from .rescue_posts import SITES

        dx, dy = self.road.T
        station = int(np.argmin((dx - car.x) ** 2 + (dy - car.y) ** 2))
        side = (
            1
            if ((car.x, car.y) - self.road[station]) @ self.normal[station] > 0
            else -1
        )
        # The inside of the main straight is the live pit lane.
        if -245 < remainder(station, len(self.road)) < 125:
            side = -1
        # A stopped car can be declared out while a crew is already en route.
        # Keep that crew and its progress instead of dispatching a second pair.
        previous = None
        if retired and not fire:
            previous = next(
                (
                    c
                    for c in self.calls.values()
                    if c.driver == i
                    and not c.retired
                    and c.recall is None
                    and SITES[c.post] == side
                    and hypot(c.x - car.x, c.y - car.y) <= 1.5
                ),
                None,
            )
        if previous:
            post = previous.post
        else:
            free = [
                s for s, edge in SITES.items() if edge == side and s not in self.calls
            ]
            if not free:
                return
            post = min(free, key=lambda s: abs(remainder(s - station, len(self.road))))
        x, y = car.x, car.y
        if retired:
            # Classification immediately releases the racing line. Retain a
            # stationary visual counterpart on the verge for the intervention.
            occupied = [post, *(c.station for c in self.calls.values() if c.retired)]
            occupied.extend(
                j.along(now) % len(self.road)
                for j in self.recoveries
                if now < j.lift + 5
            )
            while any(
                abs(remainder(station - s, len(self.road))) < (14 if medical else 7)
                for s in occupied
            ) or any(
                abs(remainder(station - job.station, len(self.road)))
                < (26 if medical else 14)
                for job in self.medical
            ):
                station = (station + 7 * self.direction) % len(self.road)
            inset = self.walls[int(side > 0)][station] - 1.50
            x, y = self.road[station] + side * self.normal[station] * inset
        call = Call(i, post, station, float(x), float(y), now, retired, fire)
        if previous:
            elapsed = min(now - previous.started, call.arrival - now)
            call = replace(call, started=now - elapsed)
        self.calls[post] = call
        return call

    def observe(self, i, car, now):
        """Watch actual impacts at physics frequency, including between video frames."""
        speed2 = car.vx * car.vx + car.vy * car.vy
        if car.impact and car.impact.speed >= 8:
            if now - self.hits.get(i, -10) > 2 and not any(
                c.driver == i and c.recall is None for c in self.calls.values()
            ):
                self._send(i, car, now)
            self.hits[i] = now
        if speed2 > 1:
            if speed2 > 25 or i in self.moving:
                self.moving[i] = now
            return
        hit = now - self.hits.get(i, -10) < 5
        if i not in self.moving and not hit:
            return
        stopped = now - self.moving.get(i, now)
        if not hit and stopped < 4:
            return
        if not any(c.driver == i and c.recall is None for c in self.calls.values()):
            self._send(i, car, now)

    def stand_down(self, now, field, post=None):
        """Release recovered cars and return crews by the same route."""
        for site, call in tuple(self.calls.items()):
            if call.fire and round(now * 120) == ceil(call.out * 120) and post:
                post(f"{call.driver + 7:02}  Fire extinguished", "race")
            if not call.retired and call.recall is None:
                car = field.get(call.driver)
                if car is None or hypot(car.x - call.x, car.y - call.y) > 1.5:
                    call = self.calls[site] = replace(call, recall=now)
            if call.clear(now):
                del self.calls[site]

    def follow(self, now, field):
        """Solo runs and sprints can rejoin after a stop."""
        for i, car in field:
            self.observe(i, car, now)
        if self.calls:
            self.stand_down(now, dict(field))

    def race_tick(self, gp, running, before):
        now = gp.race.elapsed
        active = gp.race.active
        for i in before:
            if i in active and not gp.pits.visits[i]:
                self.observe(i, gp.cars[i], now)
                continue
            self.moving.pop(i, None)
            self.hits.pop(i, None)
            if (
                i not in gp.race.retired
                or i not in running
                or gp.reasons[i] == "Time limit"
                or i in getattr(gp, "black_flag_returns", ())
            ):
                continue
            health = gp.health[i]
            fire = gp.reasons[i] == "Engine failure" or (
                health.leaking and now - health.last_impact < 1
            )
            impact = gp.cars[i].impact
            self._retirement(gp, i, fire, bool(impact and impact.speed >= CRASH_SPEED))
        self._advance(gp, gp.pits.visits)

    def _retirement(self, gp, i, fire, serious):
        from .medical import schedule

        now = gp.race.elapsed
        call = self._send(i, gp.cars[i], now, retired=True, fire=fire, medical=serious)
        if not call:
            return False
        self.moving.pop(i, None)
        self.hits.pop(i, None)
        if serious:
            self.medical.append(schedule(call, self.medical))
        message = (
            "Engine fire"
            if fire
            else "Heavy impact"
            if serious
            else "Stopped on circuit"
        )
        crew = "rescue and medical" if serious else "rescue"
        gp.post(f"{i + 7:02}  {message}, {crew} dispatched", "race")
        return True

    def grid_tick(self, gp):
        """Process new retirements once, including the two cars in a collision."""
        from .damage import Hazard

        race = gp.race
        now = race.elapsed
        if gp.hazards:
            gp.hazards[:] = [h for h in gp.hazards if now < h.expires]
        for i in sorted(race.retired - self.grid_out):
            if i in race.pit_disqualifications:
                self.grid_out.add(i)
                continue
            fire = race.reasons[i] == "Engine failure"
            serious = fire or race.reasons[i] == "Accident"
            if not self._retirement(gp, i, fire, serious):
                continue  # Retry next tick if all same-side posts are occupied.
            self.grid_out.add(i)
            if serious:
                car = gp.cars[i]
                gp.hazards.append(
                    Hazard("debris", car.x, car.y, 1.15, now + 90, i, now)
                )
        for i in race.active:
            if race.director.stopped or i in race.pit_returns:
                self.moving.pop(i, None)
            else:
                self.observe(i, gp.cars[i], now)
        self._advance(gp)
        race.director.report(race, self, gp.hazards)

    def _recover(self, gp, call, released, *, medical=False):
        from .recovery import schedule

        self.recoveries.append(schedule(call, self.recoveries, released=released, medical=medical))
        crew = "Heavy recovery" if medical else "Recovery"
        gp.post(f"{call.driver + 7:02}  {crew} crew dispatched", "race")

    def _advance(self, gp, visits=None):
        now = gp.race.elapsed
        if self.calls:
            for call in self.calls.values():
                # A long walk back to the fire post may outlast the whole lift.
                if (
                    call.retired
                    and 0 <= now - call.leave < 1 / 60
                    and not any(
                        job.driver == call.driver
                        for job in (*self.medical, *self.recoveries)
                    )
                ):
                    self._recover(gp, call, call.leave)
            field = {
                i: gp.cars[i] for i in gp.race.active if visits is None or not visits[i]
            }
            self.stand_down(now, field, gp.post)
        for job in tuple(self.medical):
            if now >= job.end:
                self.medical.remove(job)
                self._recover(gp, job.call, job.end, medical=True)
            elif round(now * 120) == ceil(job.assessment * 120):
                gp.post(f"{job.driver + 7:02}  Doctor assessing driver", "race")
            elif round(now * 120) == ceil(job.extract * 120):
                gp.post(f"{job.driver + 7:02}  Extraction team at the cockpit", "race")
            elif round(now * 120) == ceil(job.depart * 120):
                gp.post(f"{job.driver + 7:02}  Ambulance departing", "race")
        if self.recoveries or self.clearances or getattr(gp, "hazards", ()):
            from .recovery import advance

            advance(self, gp)

    def parked(self, gp, terrain, now):
        """The stopped car is scenery only. Never mutate a classified car."""
        from .brakes import DiscHeat
        from .recovery import location
        from .scene3d import Pose
        from .stint import WET

        def sample(i, car, started=None, airborne=False):
            if hasattr(gp, "health"):
                health, wet = gp.health[i], gp.stints[i].compound == WET
            else:
                health, wet = None, False
            p = Pose.sample(
                i, car, None if airborne else terrain, health, wet, now,
                stint=gp.stints[i] if health is not None else None,
            )
            if health is None and car.impact:
                p = replace(
                    p,
                    front=2 if car.impact.end == "front" else 0,
                    rear=2 if car.impact.end == "rear" else 0,
                )
            glow = p.brake_glow
            if (p.vintage or p.manual_lever or p.paddles) and any(glow):
                thermal = car.brakes or car.disc_heat
                # By recovery the crew has left. Only the grid retains the
                # original retirement time after the response is complete.
                start = getattr(gp.race, "retired_at", {}).get(i, started)
                glow = DiscHeat.parked_glow(thermal.temperature, now - start) if start is not None else (0.0,) * 4
            return replace(p, smoke=0.0, brakes=False, brake_glow=glow)

        waiting = [
            (c, False) for c in self.calls.values() if c.retired and now < c.leave
        ]
        waiting.extend(
            (j.call, now >= j.lift) for j in self.medical if j.call.leave <= now < j.end
        )
        for call, vacant in waiting:
            i = call.driver
            car = copy(gp.cars[i])
            car.x, car.y = call.x, call.y
            nx, ny = self.normal[call.station]
            car.heading = atan2(-nx, ny)
            car.vx = car.vy = car.yaw_rate = car.steering = 0.0
            yield replace(sample(i, car, call.started), vacant=vacant)

        for job in self.recoveries:
            if not job.started <= now < job.end:
                continue
            i = job.driver
            car = copy(gp.cars[i])
            (car.x, car.y, z), car.heading, _ = location(
                job, now, self.road, self.normal, self.walls, terrain
            )
            car.vx = car.vy = car.yaw_rate = car.steering = 0.0
            car.wheel_spin += (job.along(now) - job.station) / 0.325
            airborne = job.lift < now < job.landed
            p = sample(i, car, airborne=airborne)
            if airborne:
                # Wheels follow the chassis instead of remaining planted on the tarmac.
                p = replace(p, pitch=0.0, roll=0.0, deflection=())
            yield replace(p, z=z, vacant=True)
