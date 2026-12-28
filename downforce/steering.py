"""Steering column, rack and pinion, linkage and optional hydraulic boost.

The controller proposes a normalised steering target. The driver's hands have
a finite slew rate. The rack follows the column through backlash, then the
steering arms turn the two tyres on different radii. GP1 calibration units
are degrees at the rim, millimetres at the rack and bar at the assist valve.
"""

from dataclasses import asdict, dataclass, fields
from math import atan2, degrees, radians, tan

POWER_YEAR = 1991
RATIOS = (10, 14, 18)
SETTINGS = ("quick", "standard", "slow")
MODES = ("manual", "light", "full")
JOBS = ("Steering rack", "Steering servo")
LIMIT = 60.0  # mm either side of centre, equivalent to 0.5 rad nominal road lock
FAULTS = ("", "Rack wear", "Bent linkage", "Servo wear", "Lost assistance",
          "Low pressure", "Heavy steering", "Rack failure")


def _check(ok):
    if not ok:
        raise ValueError("Invalid steering record")


def _number(n, low=0, high=1):
    return type(n) in (int, float) and low <= n <= high


def stock(year):
    return (1, int(year >= POWER_YEAR), 0.0, 0.0, 0.0)


def read_setup(pair, year):
    _check(type(pair) in (list, tuple) and len(pair) == 2)
    for row in pair:
        _check(type(row) in (list, tuple) and len(row) == 5)
        _check(all(type(k) is int and k in range(3) for k in row[:2]))
        _check(_number(row[2]) and _number(row[3]) and _number(row[4], -1, 1))
        _check(year >= POWER_YEAR or not (row[1] or row[3]))
    return tuple(tuple(row) for row in pair)


def fit(run, pair, *, trial=False):
    year = run.era.year if run.era else 1967
    run.steering_setup = read_setup(pair, year) if pair is not None else None
    for i, car in enumerate(run.cars):
        row = run.steering_setup[i] if i < 2 and run.steering_setup else stock(year)
        car.rack = rack = Steering(year, *row)
        if trial and i == 0:
            rack.wear = max(rack.wear, 0.78)
            if abs(rack.bent) < 0.24:
                rack.bent = 0.24


def equipment(run):
    return tuple(c.rack.config for c in run.cars[:2])


@dataclass(slots=True)
class Steering:
    year: int = 1967
    index: int = 1
    mode: int = 0
    wear: float = 0.0
    servo: float = 0.0
    bent: float = 0.0
    wheel: float = 0.0
    angle: float = 0.0
    left: float = 0.0
    right: float = 0.0
    travel: float = 0.0
    velocity: float = 0.0
    effort: float = 0.0
    assist: float = 0.0
    pressure: float = 0.0
    flow: float = 0.0
    volume: float = 0.0
    fatigue: float = 0.0
    kick: float = 0.0
    tick: int = 0
    warning: str = ""
    quiet: float = 0.0

    @property
    def front_angles(self):
        return radians(self.left), radians(self.right)

    @property
    def config(self):
        return self.index, self.mode, self.wear, self.servo, self.bent

    @property
    def powered(self):
        return self.year >= POWER_YEAR

    @property
    def ratio(self):
        return RATIOS[self.index]

    @property
    def play(self):
        return 16 * (max(0.0, self.wear - 0.30) / 0.70) ** 2

    @property
    def failure(self):
        return "Rack failure" if self.wear >= 1 or abs(self.bent) >= 1 else ""

    @property
    def fault(self):
        if self.failure:
            return self.failure
        if self.mode and self.tick and (self.servo >= 1 or self.pressure < 12):
            return "Lost assistance"
        if self.mode and self.tick and self.pressure < 68:
            return "Low pressure"
        if self.wear >= 0.65:
            return "Rack wear"
        if abs(self.bent) > 0.10:
            return "Bent linkage"
        if self.servo >= 0.65:
            return "Servo wear"
        if self.fatigue > 0.68:
            return "Heavy steering"
        return ""

    def message(self):
        issue = self.fault
        if self.warning == issue or (self.quiet and issue not in ("Rack failure", "Lost assistance")):
            return ""
        self.warning, self.quiet = issue, 12.0 if issue else 0.0
        return f"{issue}, check Home" if issue else ""

    def select(self, mode):
        _check(type(mode) is int and mode in range(3 if self.powered else 1))
        self.mode = mode
        if not mode:
            self.flow = self.assist = self.pressure = 0.0

    def strike(self, side, severity):
        self.kick = min(1.0, self.kick + severity)
        sign = -1 if side == "left" else 1
        self.bent = max(-1.0, min(1.0, self.bent + sign * 0.78 * severity))
        self.wear = min(1.0, self.wear + 0.68 * severity)
        if self.powered:
            self.servo = min(1.0, self.servo + 0.39 * severity)

    def service(self, parts):
        if JOBS[0] in parts:
            self.wear = self.bent = self.kick = 0.0
        if JOBS[1] in parts and self.powered:
            self.servo = 0.0
        if any(job in parts for job in JOBS):
            self.warning, self.quiet = "", 0.0

    def draw(self, dt):
        """Convert integrated litres into mean L/min over the supply sample."""
        flow = self.volume * 60 / dt
        self.volume = 0.0
        return flow

    def advance(self, car, dt, u, command, lock, rate, caster):
        """Update the physical steering drive once per vehicle step."""
        self.tick += 1
        self.quiet = max(0.0, self.quiet - dt)
        speed = abs(u)
        ratio = self.ratio
        boost = self.mode and self.powered and car.hydraulics
        self.pressure = car.hydraulics.pressure if boost else 0.0
        support = min(1.0, max(0.0, (self.pressure - 12) / 92))
        # The spool valve meters assistance by load. At speed the driver
        # retains more of the aligning torque. A dead valve leaves a solid link.
        self.assist = (0.0, 0.40, 0.72)[self.mode] * support * (1 - self.servo**2) / (1 + 0.008 * speed)
        moving = min(1.0, abs(command - car._steer_input) * 6)
        scrub = 8 * moving / (1 + 0.25 * speed)
        front = car.MASS / 600 + max(0.0, -car._long_g) * 0.18
        if car.wing and u > 0:
            front += car.wing.front_force(u) * car.front_wing_factor / 3000
        trail = (0.70 + caster * 0.05) * min(2.5, abs(car._lat_g))
        torque = 0.65 + 1.2 * moving + scrub + front * (6.4 * trail + 2 * abs(car._steer_input))
        torque += 6 * self.kick + 3 * abs(self.bent) + 2 * self.wear
        if car.puncture in ("FL", "FR"):
            torque += 3
        required = min(60.0, torque * 14 / ratio * (1 - self.assist))
        self.effort += (required - self.effort) * min(1.0, dt * 15)
        if car.physio:
            self.fatigue = car.physio.arms
            tired = max(0.0, self.fatigue - 0.30) / 0.70
        else:
            exertion = max(0.0, self.effort - 5) / 12
            self.fatigue = min(1.0, max(0.0, self.fatigue + dt * (0.004 * exertion**2 - 0.0015 * (1 - moving))))
            tired = self.fatigue
        resistance = 1 + max(0.0, self.effort - 12) * 0.040 + 0.36 * tired
        # Normalised steering targets retain the driver's speed-sensitive lock.
        # For a given hand speed a quicker pinion moves the rack further.
        step = rate * dt * (14 / ratio) * (1 + 0.16 * self.assist) / resistance
        prior = car._steer_input
        car._steer_input = max(prior - step, min(prior + step, command))
        demanded = car._steer_input * lock
        self.wheel = degrees(demanded) * ratio
        target = demanded * 120
        old = self.travel
        gap = radians(self.play / ratio) * 60
        # Backlash is taken up against the other tooth face on reversal.
        self.travel = max(target - gap, min(target + gap, old))
        self.velocity = (self.travel - old) / dt
        turn = self.travel / 120
        slope = tan(turn)
        split = slope * car.HALF_TRACK / (car.FRONT + car.REAR)
        # Positive turns load the right-hand (inside) steering stop first.
        left = atan2(slope, 1 + split)
        right = atan2(slope, 1 - split)
        # A bent tie rod moves just its own knuckle, even with the rim centred.
        if self.bent < 0:
            left += self.bent * 0.018
        elif self.bent > 0:
            right += self.bent * 0.018
        self.left, self.right = degrees(left), degrees(right)
        self.angle = (self.left + self.right) * 0.5
        car.steering = (left + right) * 0.5
        self.flow = self.assist * min(4.0, abs(self.velocity) * 0.026 + min(1.0, torque * 0.045))
        self.volume += self.flow * dt / 60
        if car.gear_failures:
            travel = abs(self.travel - old)
            self.wear = min(1.0, self.wear + travel * (0.0000007 + self.kick * 0.00005 + abs(self.bent) * 0.000004))
            if self.flow:
                heat = max(0.0, car.hydraulics.temperature - 90)
                self.servo = min(1.0, self.servo + dt * self.flow * (0.000028 + heat * 0.000025))
        self.kick = max(0.0, self.kick - 3.5 * dt)
        return left, right

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == {f.name for f in fields(cls)})
        s = cls(**raw)
        _check(type(s.year) is int and 1967 <= s.year <= 1999)
        read_setup((s.config, stock(s.year)), s.year)
        _check(type(s.tick) is int and s.tick >= 0 and s.warning in FAULTS)
        _check(all(_number(x) for x in (s.fatigue, s.assist, s.kick)))
        _check(_number(s.travel, -LIMIT, LIMIT) and _number(s.velocity, -15000, 15000))
        _check(_number(s.wheel, -520, 520) and all(_number(x, -40, 40) for x in (s.left, s.right, s.angle)))
        _check(_number(s.effort, 0, 60) and _number(s.pressure, 0, 140) and _number(s.flow, 0, 4))
        _check(_number(s.volume, 0, 1) and _number(s.quiet, 0, 12))
        _check(s.mode or not (s.assist or s.flow or s.pressure))
        return s

    def to_dict(self):
        return asdict(self)
