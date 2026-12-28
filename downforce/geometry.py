"""Mirrored axle alignments and road-relative wheel directions for GP1.

Setup integers are hundredths of a degree per wheel. Solver and renderer
angles are radians. Wishbone camber gain and tyre response are calibrations.
"""

from dataclasses import asdict, dataclass
from math import asin, pi, sin

FIELDS = ("front_camber", "rear_camber", "caster", "front_toe", "rear_toe")
LIMITS = {
    "front_camber": (-500, 200, 10),
    "rear_camber": (-500, 200, 10),
    "caster": (0, 1200, 25),
    "front_toe": (-100, 100, 5),
    "rear_toe": (-100, 100, 5),
}
_RAD = pi / 18000
_TRAVEL = (0.0,) * 4


@dataclass(frozen=True, slots=True)
class Alignment:
    """Negative camber tilts the top inward. Positive toe points inward.

    Steer is the total heading relative to the chassis including toe, positive
    to the driver's right on either side of the car.
    """

    camber: float
    toe: float
    steer: float

    def tyre(self, left, speed, slip):
        """Return friction scale and lateral demand in this wheel's frame.

        A side force deforms the tread towards one shoulder. About two
        degrees of lean in the force direction compensates at peak slip.
        Upright contact is best for pure braking or acceleration. Camber
        thrust builds towards the tilted top and fades to zero at rest.
        """
        lean = -self.camber if left else self.camber
        flex = 0.035 * max(-1.0, min(1.0, slip))
        grip = max(0.78, 1.0 + 21.0 * (flex * flex - (lean - flex) ** 2))
        return grip, slip + 1.1 * lean * min(1.0, abs(speed) / 4.0)


@dataclass(frozen=True, slots=True)
class Geometry:
    front_camber: int = 0
    rear_camber: int = 0
    caster: int = 0
    front_toe: int = 0
    rear_toe: int = 0

    def __post_init__(self):
        for name, (low, high, step) in LIMITS.items():
            n = getattr(self, name)
            if type(n) is not int or not low <= n <= high or (n - low) % step:
                raise ValueError(f"Invalid alignment setting for {name}.")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, obj):
        if type(obj) is not dict or obj.keys() != LIMITS.keys():
            raise ValueError("Invalid alignment entry.")
        return cls(**obj)

    def sample(self, steering, roll=0.0, travel=_TRAVEL, front_angles=None, *, twist=0.0):
        """Return FL, FR, RL, RR using front steer and body roll in radians.

        Positive roll compresses the left springs. Their wishbones pull the
        upper joints inwards on bump, offsetting part of this roll. Travel is
        in mm. Positive caster leans the outside front into the bend.
        """
        left, right = front_angles if front_angles is not None else (steering, steering)
        fl, fr, rl, rr = travel
        front, rear = self.front_camber * _RAD, self.rear_camber * _RAD
        tf, tr = self.front_toe * _RAD, self.rear_toe * _RAD
        tilt = roll + twist * (1.42 / 2.45) - asin(sin(self.caster * _RAD) * sin(steering))
        roll -= twist * (1.03 / 2.45)
        return (
            Alignment(front + tilt - 0.00075 * fl, tf, left + tf),
            Alignment(front - tilt - 0.00075 * fr, tf, right - tf),
            Alignment(rear + roll - 0.00060 * rl, tr, tr),
            Alignment(rear - roll - 0.00060 * rr, tr, -tr),
        )
