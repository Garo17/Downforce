"""Grid procedure, standing starts and the opening sprint at 120 Hz."""

from dataclasses import asdict, dataclass, replace
from math import cos, sin
from random import Random

from .clutch import MAX_BITE, MIN_BITE
from .neural import DT, clip

STYLES = ("Safe", "Balanced", "Attack")
MIN_RPM, MAX_RPM, RPM_STEP = 3000, 8500, 250
SPRINT = 12 * 120


def _check(valid):
    if not valid:
        raise ValueError("Invalid start instructions or launch state.")


@dataclass(frozen=True, slots=True)
class LaunchPlan:
    style: int = 1
    rpm: int = 5000
    bite: int = 50

    def __post_init__(self):
        _check(type(self.style) is int and self.style in range(len(STYLES)))
        _check(type(self.rpm) is int and self.rpm in range(MIN_RPM, MAX_RPM + 1, RPM_STEP))
        _check(type(self.bite) is int and self.bite in range(MIN_BITE, MAX_BITE + 1, 5))

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        return cls(**raw)


def lane(track, slot_index, slots=None):
    """Pole sits on the swept side. Narrow imports can use a single file."""
    if slots is None:
        from .pack import grid

        slots = grid(track)
    a, b = slots[:2]
    heading = (a.heading + b.heading) * 0.5
    across = (b.y - a.y) * cos(heading) - (b.x - a.x) * sin(heading)
    if abs(across) < 1.2:
        return "Centre"
    return "Dirty" if slot_index % 2 else "Clean"


@dataclass(slots=True)
class LaunchRow:
    plan: LaunchPlan
    lane: str
    grip: float
    nerves: float
    reaction: float
    jump: bool = False
    stalled: bool = False
    bogged: bool = False
    spin: float = 0.0
    time100: float | None = None

    @classmethod
    def from_dict(cls, raw):
        _check(type(raw) is dict and raw.keys() == cls.__dataclass_fields__.keys())
        row = cls(**{**raw, "plan": LaunchPlan.from_dict(raw["plan"])})
        _check(row.lane in ("Clean", "Dirty", "Centre"))
        for value, low, high in (
            (row.nerves, 0, 1), (row.reaction, -0.125, 0.6),
            (row.spin, 0, 1), (row.grip, 0.9, 1.05),
        ):
            _check(type(value) in (int, float) and low <= value <= high)
        _check(all(type(x) is bool for x in (row.jump, row.bogged, row.stalled)))
        _check(not row.jump or row.reaction < 0)
        _check(row.reaction >= 0 or row.plan.style == 2)
        _check(row.time100 is None or (type(row.time100) in (int, float) and 0 < row.time100 <= 12))
        return row


def _row(gp, i, plan, side):
    """A fixed set of draws per driver, independent of all race and shift RNGs."""
    car, entry = gp.cars[i], gp.field[i]
    water = gp.weather.water_at(car.x, car.y) if gp.weather.enabled else 0.0
    grip = {"Clean": 1.015, "Dirty": 0.945, "Centre": 1.0}[side]
    # Rain washes the dust off the unused strip and reduces the advantage of
    # the swept line. Local puddles, rubber and compound grip still act per tyre.
    grip += (1 - grip) * min(1.0, water * 1.35)
    if plan is None:
        style = 1
        if i >= 2:
            style = 0 if water > 0.3 or entry.aggression < 0.45 else 2 if entry.aggression >= 0.8 else 1
        rpm = (4000, 5000, 5750)[style] if water < 0.25 else 4000
        plan = LaunchPlan(style, rpm, car.clutch.bite)
    rng = Random(f"launch/{gp.seed}/{i}")
    nerves = clip(
        rng.uniform(0.0, 0.36) + 0.62 * (1 - car.clutch.skill) + 8 * entry.scatter
        - 18 * (gp.familiarity[i] - 1), 0.0, 1.0,
    )
    wait = (0.235, 0.145, 0.075)[plan.style] + nerves * rng.uniform(0.06, 0.24)
    # A driver anticipating the signal can drop the clutch up to 1/8 s early.
    # Even at maximum grip this moves the car centimetres, well short of the
    # first timing gate four metres ahead of the pole box.
    if plan.style == 2 and rng.random() < 0.012 + 0.065 * nerves**2:
        wait = -rng.randint(8, 15) * DT
    if i == gp.human:
        wait = 0.0
    return LaunchRow(plan, side, grip, nerves, round(wait / DT) * DT)


class Launch:
    def __init__(self, gp, plans=None, *, legacy=False):
        _check(plans is None or (type(plans) in (list, tuple) and len(plans) == 2
                                 and all(type(p) is LaunchPlan for p in plans)))
        self.legacy = legacy
        self.armed = False
        self.rows = []
        slots = [gp.cars[i] for i in gp.start]
        for i, car in enumerate(gp.cars):
            side = lane(gp.track, gp.start.index(i), slots)
            plan = plans[i] if plans is not None and i < 2 else None
            row = _row(gp, i, plan, side)
            self.rows.append(row)
            if plan is not None and not legacy:
                car.clutch.bite = plan.bite

    def to_dict(self):
        return {"legacy": self.legacy, "armed": self.armed, "rows": [asdict(r) for r in self.rows]}

    @classmethod
    def from_dict(cls, raw, gp, *, countdown=None):
        _check(type(raw) is dict and raw.keys() == {"legacy", "armed", "rows"})
        _check(type(raw["legacy"]) is bool and type(raw["armed"]) is bool)
        _check(not (raw["legacy"] and raw["armed"]))
        _check(type(raw["rows"]) is list and len(raw["rows"]) == 6)
        launch = cls(gp, legacy=raw["legacy"])
        launch.armed = raw["armed"]
        if countdown is not None:
            _check(type(countdown) is int and 0 <= countdown <= 360)
        # Callers may be inspecting an already moving field. Recreate the
        # original lane assignments without reading the cars' current line.
        from .pack import grid

        slots = grid(gp.track)
        for i, data in enumerate(raw["rows"]):
            row = LaunchRow.from_dict(data)
            _check(row.lane == lane(gp.track, gp.start.index(i), slots))
            expected = _row(gp, i, row.plan, row.lane)
            _check(row.reaction == expected.reaction and row.nerves == expected.nerves)
            _check(launch.armed or not (row.jump or row.spin or row.time100 or row.stalled or row.bogged))
            if countdown is not None and launch.armed:
                _check(row.jump == (countdown < round(-row.reaction / DT)))
                if countdown:
                    _check(not row.time100 and not row.spin and not row.stalled)
            launch.rows[i] = row
        return launch

    def set_plan(self, gp, i, plan):
        _check(type(i) is int and i in (0, 1) and type(plan) is LaunchPlan)
        if self.legacy or not gp.countdown or self.rows[i].jump:
            return False
        row = _row(gp, i, plan, self.rows[i].lane)
        if gp.countdown < round(-row.reaction / DT):
            return False
        row.grip = self.rows[i].grip
        self.rows[i] = row
        gp.cars[i].clutch.bite = plan.bite
        return True

    def _hold(self, gp, i, pedal=None):
        """First gear selected, clutch pedal down and engine free to rev."""
        row, car = self.rows[i], gp.cars[i]
        clutch = car.clutch
        tremor = 1 + row.nerves * 0.023 * sin(gp.countdown * 0.11 + 1.3 * i)
        target = row.plan.rpm * tremor
        if pedal is not None:
            target = car.IDLE_RPM + (car.REDLINE_RPM - car.IDLE_RPM) * clip(pedal, 0, 1)
        car.rpm += clip(target - car.rpm, -12000 * DT, 17000 * DT)
        clutch.active = True
        clutch.engagement = clutch.slip = 0.0
        clutch.throttle = max(0.0, (car.rpm - car.IDLE_RPM) / (car.REDLINE_RPM - car.IDLE_RPM))
        car.advance_pedals(DT, clutch.throttle, 0.0, clutch=1.0)
        clutch.cool(DT)
        if car.turbo:
            car._compressor(DT, 0.55 * clutch.throttle)

    def stage(self, gp, throttle=0.0):
        if self.legacy:
            return
        self.armed = True
        for i, row in enumerate(self.rows):
            if row.plan.bite != gp.cars[i].clutch.bite and not row.jump:
                row.plan = replace(row.plan, bite=gp.cars[i].clutch.bite)
            if i == gp.human:
                self._hold(gp, i, throttle)
                gp.pack.drivers[i].gas = gp.cars[i].clutch.throttle
                continue
            tick = -gp.countdown
            if tick < round(row.reaction / DT):
                self._hold(gp, i)
            else:
                # Only the offending car moves. The race clock, lap timers
                # and the other five drivers remain on their marks.
                row.jump = True
                self.drive(gp, i, (1.0, 0.0, 0.0), tick)

    def drive(self, gp, i, command, tick):
        """Feed the driver's clutch release, then blend into the neural pedals."""
        car, row, driver = gp.cars[i], self.rows[i], gp.pack.drivers[i]
        ticks = tick - round(row.reaction / DT)
        if ticks < 0:
            driver.stalled = 0
            self._hold(gp, i)
            return
        age = ticks * DT
        gas, brake, steer = command
        grip, rpm = 1.0, 0.0
        if age < 2.5 and car.gear == 1 and not row.stalled:
            style, revs = row.plan.style, row.plan.rpm
            # Inertia of the spun-up engine sustains slip until the input
            # shaft catches up. A firm bite pulls the revs down more quickly.
            bite = (car.clutch.bite - 50) / 20
            rpm = revs * clip(1.15 - age * (1.04 + 0.31 * bite), 0.0, 1.0)
            excess = max(0.0, car._spin - (0.03, 0.10, 0.24)[style])
            grip = 1 + (row.grip - 1) * max(0.0, 1 - age / 2.5)
            grip *= 1 - 0.22 * excess
            # An abrupt bite at low revs can pull the motor off its torque
            # band. The real clutch bog timer and starter decide the result.
            deficit = max(0, bite) * clip((4250 - revs) / 1250, 0.0, 1.0)
            if deficit >= 0.50 and age < 0.15 + 0.42 * deficit:
                row.bogged = True
                gas = max(0.13, 0.53 - deficit * 0.42)
                rpm = 0.0
            else:
                pedal = (0.62, 0.76, 0.94)[style] + (revs - 5000) / 14500
                pedal -= excess * (0.55, 0.40, 0.20)[style] * car.clutch.skill
                pedal *= (1 - driver.risk) * (1 - brake)
                blend = clip((2.25 - age) / 0.85, 0, 1)
                gas += (clip(pedal, 0, 1) - gas) * blend
            driver.gas = gas
        car.step(DT, gas, brake, steer, gp.track, run=gp, start_rpm=rpm, start_grip=grip)
        row.stalled |= car.clutch.stalled
        if car.clutch.stalled:
            # Waiting for a starter is not a wall impact. Suppress the
            # neural driver's two-second reverse-and-recover manoeuvre.
            driver.stalled = 0

    def after_step(self, gp):
        ticks = gp.pack.ticks
        if not self.armed or ticks > SPRINT:
            return
        if gp.human is not None:
            self.rows[gp.human].stalled |= gp.cars[gp.human].clutch.stalled
        for car, row in zip(gp.cars, self.rows, strict=True):
            if row.time100 is None:
                row.spin = max(row.spin, car._spin)
                if car.speed >= 100 / 3.6:
                    row.time100 = ticks * DT
