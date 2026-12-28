"""Transient measurements at the instant two surfaces touch."""

from dataclasses import dataclass
from math import cos, sin


def footprints(car):
    """World positions of the four contact patches, FL, FR, RL, RR."""
    c, s = cos(car.heading), sin(car.heading)
    dx, dy = s * car.HALF_TRACK, c * car.HALF_TRACK
    fx, fy = car.x + car.FRONT * c, car.y + car.FRONT * s
    rx, ry = car.x - car.REAR * c, car.y - car.REAR * s
    return (fx + dx, fy - dy), (fx - dx, fy + dy), (rx + dx, ry - dy), (rx - dx, ry + dy)


@dataclass(frozen=True, slots=True)
class Strike:
    """A wall, another car or loose debris, located in the car's frame.

    Speed is the normal closing speed before the impulse. Slide is the
    tangential speed at the contact patch. Both are magnitudes in m/s.
    For small debris picked up by a tyre, use that tyre's road speed.
    """

    kind: str
    speed: float
    slide: float
    end: str
    side: str
