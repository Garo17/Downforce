"""Adelaide safety car. All motion is a function of the recorded race frame."""

from math import atan2, floor, hypot, remainder, tau

from . import safety_mesh as mesh
from .adelaide import cross_sections
from .medical_vehicles import _at, _pose

PARK = 40.0
LANE = 11.0


def _ease(s, first, last):
    u = max(0, min(1, (s - first) / (last - first)))
    return u * u * (3 - 2 * u)


def _path(neutral, road, normal):
    """Follow the actual survey, including both ends of the pit divider."""
    standby = neutral is None or neutral.car is None
    station = PARK if standby else neutral.car
    returning = not standby and (neutral.phase == "in" or neutral.returning)
    n = len(road)

    def point(s):
        if returning:
            # Signed metres from the timing line on the way into the pits.
            lane = _ease(remainder(s, n), -294, -222)
        else:
            # Unwrapped distance. On subsequent laps we stay on the circuit.
            lane = 1 - _ease(s, 56, 142)
        i = floor(s)
        f = s - i
        i, j = i % n, (i + 1) % n
        centre = road[i] + f * (road[j] - road[i])
        return centre + LANE * lane * (normal[i] + f * (normal[j] - normal[i]))

    return station, point(station - 2), point(station), point(station + 2)


def _motion(neutral, road, normal, terrain):
    station, rear, xy, front = _path(neutral, road, normal)
    dx, dy = front - rear
    base = _pose(xy, atan2(dy, dx), terrain)
    # Signed curvature of the circle through the two look-ahead samples and
    # the axle midpoint. Steering is evaluated separately for each front tyre.
    ax, ay = xy - rear
    bx, by = front - xy
    curvature = 2 * (ax * by - ay * bx) / (hypot(ax, ay) * hypot(bx, by) * hypot(dx, dy))
    return base, station - PARK, curvature


def car_transform(neutral, road, normal, terrain):
    """Shared world transform for the television camera and car body."""
    return _motion(neutral, road, normal, terrain)[0]


class SafetyCar:
    def __init__(self, gpu, track, terrain):
        self.road, self.normal, _ = cross_sections(track)
        self.terrain = terrain
        self.body = gpu._mesh(mesh.body())
        self.wheel = gpu._mesh(mesh.wheel())
        self.flash = (gpu._mesh(mesh.flash())[0], None)
        # Round the rolling circumference to whole turns over a survey lap.
        # This keeps the rims in exactly the same place at the standby handoff.
        lap = len(self.road)
        self.spin_per_metre = tau * round(lap / (tau * mesh.RADIUS)) / lap
        self.previous = None

    def frame(self, neutral, now):
        lights = neutral is not None and neutral.lights
        stamp = (neutral, now if lights else None)
        if stamp != self.previous:
            base, travel, curve = _motion(neutral, self.road, self.normal, self.terrain)
            parts = [(self.body, base)]
            for x in (-mesh.AXLE, mesh.AXLE):
                for y in (-mesh.TRACK, mesh.TRACK):
                    steer = atan2(2 * mesh.AXLE * curve, 1 - y * curve) if x > 0 else 0
                    wheel = _at(base, x, y, mesh.RADIUS, steer, travel * self.spin_per_metre)
                    wheel[2, 3] = self.terrain.sample(*wheel[:2, 3]) + mesh.RADIUS
                    parts.append((self.wheel, wheel))
            if lights:
                for i, y in enumerate(mesh.BEACONS):
                    angle = tau * (2.1 * now + i / 4)
                    parts.append((self.flash, _at(base, mesh.BAR_X, y, mesh.BAR_Z, angle)))
            self.parts = tuple(parts)
            self.previous = stamp
        return self.parts
