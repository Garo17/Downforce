"""Adelaide medical depots and the final approach on the incident side of the track."""

from dataclasses import dataclass
from math import atan2, cos, floor, hypot, sin, tau

import numpy as np

from . import medical_mesh as mesh
from .human_mesh import move
from .medical import SITES
from .scene3d import rotation


@dataclass(frozen=True)
class Scene:
    """World transforms of the three stopped vehicles. +X forward, +Y right."""

    patient: np.ndarray
    car: np.ndarray
    ambulance: np.ndarray


def _pose(xy, heading, terrain):
    # A single rigid floor, pitched and banked on the four tyre contacts.
    c, s = cos(heading), sin(heading)
    x, y = xy
    a = terrain.sample(x + 1.4 * c, y + 1.4 * s)
    b = terrain.sample(x - 1.4 * c, y - 1.4 * s)
    left = terrain.sample(x + 0.78 * s, y - 0.78 * c)
    right = terrain.sample(x - 0.78 * s, y + 0.78 * c)
    base = rotation(heading, atan2(b - a, 2.8), atan2(right - left, 1.56))
    base[:3, 3] = x, y, (a + b + left + right) / 4
    return base


def _verge(road, normal, widths, side, station, inset):
    i = floor(station)
    f = station - i
    i %= len(road)
    j = (i + 1) % len(road)
    a = road[i] + side * normal[i] * (widths[i] - inset)
    b = road[j] + side * normal[j] * (widths[j] - inset)
    return a + f * (b - a)


def _vehicle(job, road, normal, walls, terrain, distance, travel=0):
    # A fixed distance along the survey can put the van nose-to-tail with
    # the casualty on an inside bend. Measure separation on the verge itself.
    # The rear leaves sweep 1.88 m out as they fold back. Allow additional
    # clearance where the concrete curves towards the back of the van.
    # The first responders return on foot 0.62 m inside the wall. Leave
    # space for them as the saloon approaches, then pull in to park.
    inset = 2.52 if distance > 0 else 1.72 + 0.57 * _ease(travel, 0, 3.4)

    def point(delta):
        return _verge(
            road, normal, walls[int(job.side > 0)], job.side, job.station + delta, inset
        )

    sign = 1 if distance > 0 else -1
    low, high = 0, abs(distance) * 2.5
    for _ in range(13):
        advance = (low + high) * 0.5
        x, y = point(sign * advance)
        if hypot(x - job.x, y - job.y) < abs(distance):
            low = advance
        else:
            high = advance
    d = sign * (advance + travel)
    x, y = point(d)
    dx, dy = point(d + 2.4) - point(d - 2.4)
    return _pose((x, y), atan2(dy, dx), terrain)


def scene(job, road, normal, walls, terrain):
    """Shared parking positions for the doors, stretcher bearers and doctor."""
    nx, ny = normal[job.station]
    patient = rotation(atan2(-nx, ny))
    patient[:3, 3] = job.x, job.y, terrain.sample(job.x, job.y)
    return Scene(
        patient,
        _vehicle(job, road, normal, walls, terrain, -6.15),
        _vehicle(job, road, normal, walls, terrain, 7.9),
    )


def _travel(job, now, van):
    # Metres of survey station remaining on approach, then covered on exit.
    lead = max(0, (job.ambulance if van else job.arrival) - now)
    out = max(0, now - job.depart)
    return (1.04 if van else 1.36) * lead**2 + 1.32 * out**2


def moving_vehicle(job, now, van, road, normal, walls, terrain):
    """World transform shared by the incident camera and all vehicle parts."""
    return _vehicle(
        job, road, normal, walls, terrain, 7.9 if van else -6.15, _travel(job, now, van)
    )


def _at(base, x, y, z, yaw=0, spin=0):
    model = base @ rotation(yaw, y=spin)
    model[:3, 3] = (base @ (x, y, z, 1))[:3]
    return model


def _ease(now, first, last):
    u = max(0.0, min(1.0, (now - first) / (last - first)))
    return u * u * (3 - 2 * u)


def _door(job, van, side, now):
    if van:
        # The two rear leaves clear one another before folding against the flanks.
        t = now - job.ambulance - (0.15 if side < 0 else 0.34)
        close = job.loaded + (0.1 if side > 0 else 0.29)
        return -side * 4.2 * (_ease(t, 0, 1.43) - _ease(now, close, close + 1.47))
    if side == job.side:
        return 0
    a = now - job.assessment
    b = now - job.loaded
    return (
        -side
        * 1.15
        * (_ease(a, -0.5, 0) - _ease(a, 1.3, 2.1) + _ease(b, -0.8, 0.55) - _ease(b, 1.6, 2.0))
    )


def _wheels(base, van, offset, terrain):
    r = mesh.RADIUS[van]
    for axle in mesh.AXLES[van]:
        for side in (-1, 1):
            model = _at(base, axle, side * mesh.TRACK[van], r, spin=offset / r)
            if terrain is not None:
                model[2, 3] = terrain.sample(*model[:2, 3]) + r
            yield model


def _standby(van):
    """Batch the closed, empty vehicle as one draw per parked unit."""
    parts = [mesh.ambulance() if van else mesh.response()]
    for side in (-1, 1):
        if van:
            parts.append(move(mesh.rear_door(side), (mesh.REAR, side * 0.94, 0)))
        else:
            parts.append(move(mesh.front_door(side), (mesh.FRONT, side * 0.91, 0)))
    parts.extend(move(mesh.wheel(van), m[:3, 3]) for m in _wheels(np.eye(4), van, 0, None))
    return np.vstack(parts)


class MedicalVehicles:
    def __init__(self, gpu, road, normal, walls, terrain):
        from .medical_crew import standby_meshes

        self.gpu = gpu
        self.path = road, normal, walls, terrain
        self.terrain = terrain
        self.assets = {}
        self.depots = {}
        legs, self.torso, self.head = (gpu._mesh(part) for part in standby_meshes())
        for station, side in SITES.items():
            n = normal[station]
            along = np.array((n[1], -n[0]))
            yaw = atan2(along[1], along[0])
            centre = road[station] + side * n * (walls[int(side > 0)][station] + 4.9)
            vehicles = tuple(
                (self._get(_standby, van), _pose(centre + along * x, yaw, terrain))
                for van, x in ((False, 3.1), (True, -3.1))
            )
            post = rotation(atan2(side * n[0], -side * n[1]))
            foot = centre - side * n * 1.53
            post[:3, 3] = *foot, terrain.sample(*foot)
            self.depots[station] = (*vehicles, (legs, post))
        self.previous = None

    def _get(self, builder, *args):
        key = builder, args
        if key not in self.assets:
            self.assets[key] = self.gpu._mesh(builder(*args))
        return self.assets[key]

    def _run(self, job, now, van):
        # Service roads are outside the race model. Show the final approach
        # and departure on the verge. The van backs up so its loading doors
        # face the patient. The saloon stops short on the opposite end.
        arrival = job.ambulance if van else job.arrival
        if now < arrival - 5:
            return
        travel = _travel(job, now, van)
        base = moving_vehicle(job, now, van, *self.path)
        yield self._get(mesh.ambulance if van else mesh.response), base
        yield self._get(mesh.occupant, van, 1 if van else job.side), base
        if not van and (now < job.assessment or now >= job.loaded + 1.6):
            yield self._get(mesh.occupant, False, -job.side, True), base
        for model in _wheels(base, van, travel if van else -travel, self.terrain):
            yield self._get(mesh.wheel, van), model
        for side in (-1, 1):
            angle = _door(job, van, side, now)
            if van:
                yield (
                    self._get(mesh.rear_door, side),
                    _at(base, mesh.REAR, side * 0.94, 0, angle),
                )
            else:
                yield (
                    self._get(mesh.front_door, side),
                    _at(base, mesh.FRONT, side * 0.91, 0, angle),
                )
            x, _, z = mesh.BAR[van]
            beacon = _at(
                base,
                x,
                side * 0.495,
                z + 0.146,
                tau * (2.7 if van else 2.36) * now + side * 0.85,
            )
            colour, _ = self._get(mesh.flash, side)
            yield (colour, None), beacon

    def frame(self, jobs, now):
        from .medical_crew import standby_pose

        active = {j.site: j for j in jobs if j.started <= now < j.end}
        stamp = tuple(active.values()), now
        if stamp != self.previous:
            parts = []
            for site, depot in self.depots.items():
                job = active.get(site)
                if job is None:
                    parts.extend(depot)
                    body, head = standby_pose(site, depot[2][1], now)
                    parts.extend(((self.torso, body), (self.head, head)))
                    continue
                for van in (False, True):
                    if now < job.started + (1.0 if van else 0.5):
                        parts.append(depot[van])
                    else:
                        parts.extend(self._run(job, now, van))
            self.parts = tuple(parts)
            self.previous = stamp
        return self.parts
