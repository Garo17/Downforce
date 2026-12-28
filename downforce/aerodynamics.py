"""Early GP1 wings. Forces are additional to the open-wheel body's drag.

The tuned coefficients include half the air density and effective wing area.
Each front value covers both winglets. The trims are off, low, medium, high.
"""

from dataclasses import dataclass
from math import sqrt

_FRONT = (0.0, 0.109, 0.178, 0.255)
_REAR = (0.0, 0.166, 0.292, 0.413)
_FRONT_DRAG = (0.0, 0.026, 0.061, 0.127)
_REAR_DRAG = (0.0, 0.040, 0.100, 0.213)


@dataclass(frozen=True, slots=True)
class Wing:
    stage: int = 0
    front: int = 0
    rear: int = 0
    quality: int = 100

    def __post_init__(self):
        if not all(type(v) is int and 0 <= v <= 3 for v in (self.stage, self.front, self.rear)):
            raise ValueError("Unknown wing stage or angle.")
        if type(self.quality) is not int or not 75 <= self.quality <= 125:
            raise ValueError("Invalid wing quality.")
        if (self.stage < 2 and self.front) or (self.stage == 0 and self.rear):
            raise ValueError("That wing is not available at this stage.")

    @property
    def fitted(self):
        return bool(self.front or self.rear)

    def front_force(self, speed):
        """Additional front axle load in newtons, at speed in m/s."""
        return (
            _FRONT[self.front] * (1.10 if self.stage == 3 else 1) * self.quality * 0.01 * speed * speed
        )

    def rear_force(self, speed):
        """Additional rear axle load in newtons."""
        return _REAR[self.rear] * (0, 0.94, 1.0, 1.10)[self.stage] * self.quality * 0.01 * speed * speed

    def drag(self, speed):
        """Extra drag magnitude in newtons. Steep or inefficient wings are costly."""
        k = (_FRONT_DRAG[self.front] + _REAR_DRAG[self.rear]) * (0, 1.2, 1.0, 0.82)[self.stage]
        return k * (100 / self.quality) ** 2 * speed * speed

    def corner_target(self, target, mass, front_share, ceiling, *, front_factor=1.0, rear_factor=1.0):
        """Estimate speed at the next bend from usable grip on both axles.

        A driver can spend all the balanced load on speed. A surplus on the
        driven axle only helps on exit. Excess front load can unsettle the
        rear. Keep the driver's original speed limit on clear straights.
        """
        front = self.front_force(target) * front_factor
        rear = self.rear_force(target) * rear_factor
        balanced = min(front / front_share, rear / (1 - front_share))
        usable = balanced + 0.65 * (rear - balanced * (1 - front_share))
        # When the pressure centre moves forward of the mass centre the
        # front can turn the car faster than the rear can follow it. Leave
        # yaw margin at speed, especially with the rear wing removed.
        excess = max(0.0, front / front_share - balanced)
        load = mass * 9.81
        return min(ceiling, target * sqrt((load + usable) / (load + excess)))


def fit_wings(cars, wings):
    """Fit each numbered car independently, regardless of grid position."""
    parts = (Wing(),) * len(cars) if wings is None else tuple(wings)
    if len(parts) != len(cars) or not all(isinstance(w, Wing) for w in parts):
        raise ValueError("Supply one wing setup per car.")
    for car, wing in zip(cars, parts):
        car.wing = wing
    return parts
