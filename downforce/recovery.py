"""Adelaide vehicle removal and surface clearance on the Grand Prix clock."""

from dataclasses import dataclass, replace
from math import atan2, ceil, floor, hypot, remainder, sqrt

LAP = 3780


@dataclass(frozen=True, slots=True)
class Recovery:
    driver: int
    station: int
    x: float
    y: float
    side: int
    crane: int
    started: float
    depart: float
    medical: bool = False

    @property
    def route(self):
        # A tug on the garage side must never cut through the live pit lane.
        delta = self.crane - self.station
        return delta if self.side > 0 else remainder(delta, LAP)

    @property
    def duration(self):
        # Symmetrical acceleration and braking at 2 m/s², capped at 36 km/h.
        d = abs(self.route)
        return sqrt(2 * d) if d <= 50 else 5 + d / 10

    def along(self, now):
        t = max(0, min(self.duration, now - self.depart))
        ramp = min(5, self.duration / 2)
        if t < ramp:
            d = t * t
        elif t <= self.duration - ramp:
            d = ramp * (2 * t - ramp)
        else:
            d = abs(self.route) - (self.duration - t) ** 2
        return self.station + (d if self.route > 0 else -d)

    @property
    def ready(self):
        return self.depart + self.duration + 4

    @property
    def lift(self):
        return self.ready + 6

    @property
    def landed(self):
        return self.lift + 14

    @property
    def end(self):
        return self.landed + 7


def schedule(call, jobs, *, released=None, medical=False):
    from .intervention import CROSS, LAG, WALK
    from .recovery_cranes import SITES
    from .rescue_posts import SITES as posts

    side = posts[call.post]
    candidates = (s for s in SITES if SITES[s] == side)
    crane = min(
        candidates,
        key=lambda s: abs(
            s - call.station if side > 0 else remainder(s - call.station, LAP)
        ),
    )
    # Keep the second car at its original location until the first rig clears.
    free = max((j.end for j in jobs if j.crane == crane), default=0)
    route = crane - call.station
    if side < 0:
        route = remainder(route, LAP)
    # Don't overtake returning firefighters on the narrow verge. Give them
    # time to pass the pickup area or climb back through their access gate.
    wait = 0.0
    if call.route * route < 0:
        wait = LAG + CROSS + min(abs(call.route), abs(route) + 12) / WALK
    # A medical hold can outlast part or all of the fire crew's walk back.
    start = call.leave if released is None else released
    depart = max(start, call.leave + wait, free) + 5
    return Recovery(
        call.driver, call.station, call.x, call.y, side, crane, start, depart, medical
    )


def verge(road, normal, walls, side, along):
    """Continuous tow path through the surveyed metre stations, including lap zero."""
    i = floor(along)
    f = along - i
    i %= len(road)
    j = (i + 1) % len(road)
    widths = walls[int(side > 0)]
    n = normal[i] * (1 - f) + normal[j] * f
    inset = (1 - f) * widths[i] + f * widths[j] - 1.50
    xy = road[i] * (1 - f) + road[j] * f + side * n * inset
    return xy, atan2(-n[0], n[1])


def location(job, now, road, normal, walls, terrain):
    """A single trajectory shared by the car, tow bar, straps and crane."""
    if now >= job.ready - 4:
        from .recovery_cranes import crane_pose

        return crane_pose(job, now, road, normal, walls, terrain)
    xy, heading = verge(road, normal, walls, job.side, job.along(now))
    return (*xy, terrain.sample(*xy)), heading, None


@dataclass(frozen=True, slots=True)
class Clearance:
    kind: str
    source: int
    dropped: float
    x: float
    y: float
    started: float
    recall: float | None = None

    @property
    def finished(self):
        from .cleanup import APPROACH, WORK

        return self.started + APPROACH + WORK[self.kind]

    @property
    def end(self):
        from .cleanup import WITHDRAW

        return (self.finished if self.recall is None else self.recall) + WITHDRAW


def _key(h):
    return h.kind, h.source, h.dropped, h.x, h.y


def cleanup_bodies(track, dispatch, now, dt=1 / 120):
    """Sample both workers on the same route and ground as the cleanup rig."""
    if dispatch is None or not dispatch.clearances:
        return ()
    from .cleanup import cleanup_escape, cleanup_key, cleanup_motion, cleanup_route
    from .npc_contact import NpcBody
    from .terrain import Terrain

    jobs = [job for job in dispatch.clearances if job.started <= now < job.end]
    if not jobs:
        return ()
    terrain = getattr(dispatch, "_cleanup_terrain", None)
    if terrain is None:
        terrain = dispatch._cleanup_terrain = Terrain(track)
    bodies = []
    for job in jobs:
        route = cleanup_route(
            job, dispatch.road, dispatch.normal, dispatch.walls, dispatch.direction
        )
        for helper in (0, 1):
            before = cleanup_motion(job, route, max(job.started, now - dt), helper)
            current = cleanup_motion(job, route, now, helper)
            position = current.ground(terrain)
            bodies.append(NpcBody(
                key=cleanup_key(job, helper),
                outfit=helper,
                previous=before.ground(terrain),
                position=position,
                heading=current.heading,
                path=cleanup_escape(route, terrain, helper, position),
                exposed=True,
            ))
    return tuple(bodies)


def recall_cleanup(dispatch, hits, now):
    """Withdraw the partner as well when either worker is struck on the job."""
    if dispatch is None or not dispatch.clearances or not hits:
        return
    from .cleanup import active_cleanup_hits, cleanup_key

    struck = active_cleanup_hits(hits, now)
    if not struck:
        return
    for i, job in enumerate(dispatch.clearances):
        if job.recall is not None:
            continue
        when = min((
            struck[key].elapsed for helper in (0, 1)
            if (key := cleanup_key(job, helper)) in struck
        ), default=None)
        if when is not None and job.started <= when <= job.finished:
            dispatch.clearances[i] = replace(job, recall=when)


def clear_surface(gp, now, dispatch):
    """Recheck traffic ten times a second. A tyre can still pick up debris."""
    from .cleanup import active_cleanup_hits, cleanup_hazard_key, safe_window

    hits = getattr(gp, "npc_hits", getattr(gp.race, "npc_hits", ()))
    recall_cleanup(dispatch, hits, now)
    blocked = {
        key.rsplit(":", 2)[0] for key, hit in active_cleanup_hits(hits, now).items()
        if hit.exposed
    }
    hazards = {_key(h): h for h in gp.hazards}
    pits = getattr(gp, "pits", None)
    field = [gp.cars[i] for i in gp.race.active if pits is None or not pits.visits[i]]
    busy = [(c.x, c.y, 6) for c in dispatch.calls.values() if now < c.leave]
    busy.extend((j.x, j.y, 14) for j in dispatch.medical)
    for job in dispatch.recoveries:
        if now < job.lift + 5:
            xy, _ = verge(
                dispatch.road, dispatch.normal, dispatch.walls, job.side, job.along(now)
            )
            # Include the tractor and the ground it can cover during withdrawal.
            moving = job.depart - 5 < now < job.ready
            busy.append((*xy, 42 if moving else 9))

    def clear(h):
        return safe_window(h, field) and all(
            hypot(h.x - x, h.y - y) >= distance for x, y, distance in busy
        )

    jobs = []
    for job in dispatch.clearances:
        if now >= job.end:
            continue
        if job.recall is None:
            hazard = hazards.get(_key(job))
            if now >= job.finished:
                if hazard:
                    gp.hazards.remove(hazard)
            elif hazard is None or not clear(job):
                job = replace(job, recall=now)
        jobs.append(job)
    for hazard in gp.hazards:
        if cleanup_hazard_key(hazard) in blocked or now - hazard.dropped < 10 or any(
            hypot(hazard.x - other.x, hazard.y - other.y) < 6 for other in jobs
        ):
            continue
        job = Clearance(*_key(hazard), now)
        if job.finished < hazard.expires and clear(hazard):
            jobs.append(job)
    dispatch.clearances = jobs


def advance(dispatch, gp):
    now = gp.race.elapsed
    tick = round(now * 120)
    for job in dispatch.recoveries:
        if tick == ceil(job.landed * 120):
            gp.post(f"{job.driver + 7:02}  Car recovered behind barrier", "race")
    dispatch.recoveries = [j for j in dispatch.recoveries if now < j.end]
    if (dispatch.clearances or getattr(gp, "hazards", ())) and tick % 12 == 0:
        clear_surface(gp, now, dispatch)
