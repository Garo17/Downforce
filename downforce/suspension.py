"""Adjustable mechanical platform for the GP1 chassis.

Rates are effective at the wheel. The two axle centres move vertically and
share body roll. A flexible tub adds relative front-to-rear twist. Positive travel compresses the springs.
Forces are in N and integration uses SI units, with mm at setup/telemetry
boundaries. These are game calibrations for the 600 kg single-seater.
"""

from dataclasses import asdict, dataclass
from functools import lru_cache
from math import ceil

from .geometry import Geometry
from .ground_effect import OFF

FIELDS = ("spring", "bump", "rebound", "bar", "height")
LIMITS = {
    "spring": (20, 160, 5),  # N/mm
    "bump": (500, 5000, 100),  # N s/m
    "rebound": (500, 7000, 100),  # N s/m
    "bar": (0, 100, 5),  # N/mm of left-right displacement
    "height": (12, 100, 2),  # mm at rest
}
_BASE = 2.45
_HALF = 0.72
_SHARE = 1.03 / _BASE
_ZERO = (0.0,) * 4


def minimum_height(floor=None):
    return 60 if floor and floor.year == 1981 else LIMITS["height"][0]


@dataclass(frozen=True, slots=True)
class Axle:
    spring: int
    bump: int
    rebound: int
    bar: int
    height: int

    def __post_init__(self):
        for field, (low, high, increment) in LIMITS.items():
            n = getattr(self, field)
            if type(n) is not int or not low <= n <= high or (n - low) % increment:
                raise ValueError(f"Invalid {field} setting.")

    @classmethod
    def from_dict(cls, obj):
        if type(obj) is not dict or obj.keys() != LIMITS.keys():
            raise ValueError("Invalid axle setup.")
        return cls(**obj)


@dataclass(frozen=True, slots=True)
class Suspension:
    front: Axle
    rear: Axle
    geometry: Geometry | None = None

    def __post_init__(self):
        if type(self.front) is not Axle or type(self.rear) is not Axle:
            raise ValueError("Supply settings for both axles.")
        if self.geometry is not None and type(self.geometry) is not Geometry:
            raise ValueError("Supply wheel alignment angles or leave the geometry stock.")

    def check(self, floor=None):
        if min(self.front.height, self.rear.height) < minimum_height(floor):
            raise ValueError("In 1981 both axles must clear 60 mm at rest.")

    def to_dict(self):
        # Keep the exact pre-geometry format for existing weekend checkpoints.
        raw = {"front": asdict(self.front), "rear": asdict(self.rear)}
        if self.geometry is not None:
            raw["geometry"] = self.geometry.to_dict()
        return raw

    @classmethod
    def from_dict(cls, obj):
        if type(obj) is not dict or obj.keys() not in (
            {"front", "rear"}, {"front", "rear", "geometry"}
        ):
            raise ValueError("Invalid suspension setup.")
        angles = Geometry.from_dict(obj["geometry"]) if "geometry" in obj else None
        return cls(Axle.from_dict(obj["front"]), Axle.from_dict(obj["rear"]), angles)

    def floor_reading(self, floor, speed, wing=None):
        """Bench test the same platform in a straight line on level asphalt."""
        self.check(floor)
        return _bench(self, floor, speed, wing)


@lru_cache(maxsize=128)
def _bench(setup, floor, speed, wing):
    if not floor or not floor.active:
        return OFF
    state = SuspensionState(setup)
    for _ in range(180):
        reading = state.floor_at(floor, speed)
        state.step(1 / 120, 600.0, 0.0, 0.0, speed, _ZERO, wing, reading.load, floor)
    return state.floor_at(floor, speed)


def factory(floor=None):
    """Start from the car's selected tunnel trim, or the standard rake."""
    level = floor.height_mm if floor and floor.active else 0
    minimum = minimum_height(floor)
    return Suspension(
        Axle(65, 2200, 3200, 20, level or max(minimum, 50)),
        Axle(80, 2400, 3600, 15, level or max(minimum, 56)),
    )


def check_pair(suspension, ground=None):
    if suspension is None:
        return
    if type(suspension) is not tuple or len(suspension) != 2 or suspension == (None, None):
        raise ValueError("Supply one suspension entry for each team car.")
    for i, setup in enumerate(suspension):
        if setup is not None:
            if type(setup) is not Suspension:
                raise ValueError("Invalid suspension entry.")
            setup.check(ground.floors[i] if ground else None)


def fit_suspensions(cars, suspension=None):
    """Fit only the two managed cars, validating the entire entry first."""
    check_pair(suspension)
    if len(cars) < 2:
        raise ValueError("Two team cars required.")
    pair = suspension or (None, None)
    for car, setup in zip(cars, pair):
        if setup:
            setup.check(car.floor)
    for car, setup in zip(cars, pair):
        car.fit_suspension(setup)
    return suspension


def complete_grid(cars):
    """Give every GP1 entrant a working suspension, retaining any bespoke setup."""
    for car in cars:
        if car.suspension is None:
            car.fit_suspension(factory(car.floor))


def _force(axle, travel, velocity):
    # Limit shaft speed to represent damper blow-off on a sharp kerb.
    damping = axle.bump if velocity >= 0 else axle.rebound
    return 1000 * axle.spring * travel + damping * min(0.85, max(-0.85, velocity))


def _stop(clearance):
    """Progressive rubber stop over the last 4 mm before contact."""
    return 120000 * max(0.0, 0.004 - clearance) + 180000 * max(0.0, -clearance)


class SuspensionState:
    """Sprung platform and transient wheel forces at the physics clock."""

    def __init__(self, setup):
        self.setup = setup
        self._motion = (0.0,) * 6  # front, rear, roll, then their velocities
        self._bumps = _ZERO
        self._settle = 0.0
        self.twist = 0.0  # derived from the separate shell state

    @property
    def front_mm(self):
        return self.setup.front.height - 1000 * (self._motion[0] + self._settle)

    @property
    def rear_mm(self):
        return self.setup.rear.height - 1000 * (self._motion[1] + self._settle)

    @property
    def roll(self):
        return self._motion[2] / _HALF

    @property
    def pitch(self):
        return (self.front_mm - self.rear_mm) / (1000 * _BASE)

    @property
    def bumps_mm(self):
        return tuple(1000 * b for b in self._bumps)

    @property
    def travel_mm(self):
        f, r, roll = self._motion[:3]
        front = roll + (1 - _SHARE) * self.twist * _HALF
        rear = roll - _SHARE * self.twist * _HALF
        travel = (f + front, f - front, r + rear, r - rear)
        return tuple(1000 * (z + b) for z, b in zip(travel, self._bumps))

    @property
    def heights_mm(self):
        f, r = self.setup.front.height, self.setup.rear.height
        return tuple(
            max(0.0, h - 1000 * self._settle - z) for h, z in zip((f, f, r, r), self.travel_mm)
        )

    @property
    def bottomed(self):
        return min(self.heights_mm) == 0

    def floor_at(self, floor, speed, bump=0.0, slip=0.0, flex=None):
        """The throat lies near the CG, between the two moving axles."""
        mean = self.front_mm * _SHARE + self.rear_mm * (1 - _SHARE)
        if flex:
            # The throat loses sealing area when the two ends twist in
            # opposite directions even with no net roll at the centre.
            mean += 0.35 * abs(flex.state.fore)
            bump += abs(self.twist) * _HALF / 0.10 + abs(flex.state.side) / 180
        return floor.sample(speed, self.pitch, self.roll, bump, slip, clearance_mm=mean)

    def to_dict(self):
        return {"motion": list(self._motion), "bumps": list(self._bumps), "settle": self._settle}

    def restore(self, obj):
        def valid(row, bounds):
            return (
                type(row) is list
                and len(row) == len(bounds)
                and all(type(x) in (int, float) and -b <= x <= b for x, b in zip(row, bounds))
            )

        if (
            type(obj) is not dict
            or obj.keys() != {"motion", "bumps", "settle"}
            or not valid(obj["motion"], (0.12, 0.12, 0.08, 4.0, 4.0, 4.0))
            or not valid(obj["bumps"], (0.1,) * 4)
            or type(obj["settle"]) not in (int, float)
            or not 0 <= obj["settle"] <= 0.034
        ):
            raise ValueError("Invalid suspension motion.")
        self._motion = tuple(obj["motion"])
        self._bumps = tuple(obj["bumps"])
        self._settle = obj["settle"]

    def step(self, dt, mass, long_g, lat_g, speed, bumps, wing=None, load=0.0, floor=None, flex=None):
        """Return the four contact loads in N, in FL, FR, RL, RR order.

        Gravity is already balanced by preload. Longitudinal acceleration
        shifts load between axles. Lateral acceleration excites a shared roll
        mode, so the stiffer end takes more of the lateral load transfer.
        """
        f, r = self.setup.front, self.setup.rear
        self._settle = (
            0.034 * min(1.0, speed * speed / 1225)
            if floor and floor.active and floor.year == 1981
            else 0.0
        )
        hf, hr = f.height * 0.001 - self._settle, r.height * 0.001 - self._settle
        cg = 0.32 + (hf + hr) / 2 - 0.053
        transfer = mass * 9.81 * long_g * cg / _BASE
        fore = load * _SHARE - transfer
        aft = load * (1 - _SHARE) + transfer
        if wing and speed > 0:
            fore += wing.front_force(speed)
            aft += wing.rear_force(speed)
        turn = mass * 9.81 * lat_g * cg / _HALF
        mf, mr = mass * _SHARE, mass * (1 - _SHARE)
        bumps = tuple(max(-0.1, min(0.1, b)) for b in bumps)
        bfl, bfr, brl, brr = bumps
        dfl, dfr, drl, drr = ((b - old) / dt for b, old in zip(bumps, self._bumps))
        self._bumps = bumps
        front, rear, roll, vf, vr, w = self._motion
        # A semi-implicit update at 240 Hz or faster keeps the stiffest bars
        # and the bump stops stable. The effective roll mass is Ixx / half².
        n = max(1, ceil(dt * 240))
        h = dt / n
        previous = flex.state.torque if flex else 0.0
        for _ in range(n):
            froll = rroll = roll
            fw = rw = w
            if flex:
                # Weight the end displacements so their mean is unchanged.
                delta = flex.state.angle * _HALF
                velocity = flex.state.velocity * _HALF
                froll += (1 - _SHARE) * delta
                rroll -= _SHARE * delta
                fw += (1 - _SHARE) * velocity
                rw -= _SHARE * velocity
            fl, fr = front + froll + bfl, front - froll + bfr
            rl, rr = rear + rroll + brl, rear - rroll + brr
            fbar, rbar = f.bar * 1000 * (fl - fr), r.bar * 1000 * (rl - rr)
            a = _force(f, fl, vf + fw + dfl) + fbar + _stop(hf - fl)
            b = _force(f, fr, vf - fw + dfr) - fbar + _stop(hf - fr)
            c = _force(r, rl, vr + rw + drl) + rbar + _stop(hr - rl)
            d = _force(r, rr, vr - rw + drr) - rbar + _stop(hr - rr)
            if flex:
                # Each axle's spring and bar pair supplies a roll moment.
                # Their imbalance is the torque carried across the cockpit.
                torque = _HALF * (_SHARE * (c - d) - (1 - _SHARE) * (a - b))
                flex.integrate(h, torque)
            vf = min(4.0, max(-4.0, vf + h * (fore - a - b) / mf))
            vr = min(4.0, max(-4.0, vr + h * (aft - c - d) / mr))
            w = min(4.0, max(-4.0, w + h * (turn - a + b - c + d) / (0.5 * mass)))
            front = min(0.12, max(-0.12, front + h * vf))
            rear = min(0.12, max(-0.12, rear + h * vr))
            roll = min(0.08, max(-0.08, roll + h * w))
        self._motion = front, rear, roll, vf, vr, w
        if flex:
            self.twist = flex.state.angle
            flex.observe(dt, long_g, lat_g, fore + aft, previous)
        # When a low chassis strikes the road, part of the reaction bypasses
        # the tyre. Limit the impact force on a sharp bump and allow lift-off.
        return tuple(
            max(0.0, min(4 * static, static + force - 220000 * max(0.0, -gap)))
            for force, static, gap in (
                (a, mf * 4.905, hf - fl),
                (b, mf * 4.905, hf - fr),
                (c, mr * 4.905, hr - rl),
                (d, mr * 4.905, hr - rr),
            )
        )
