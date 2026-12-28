"""Automatic clutch pedal, dog engagement and driveline fatigue at 120 Hz."""

from dataclasses import asdict, dataclass

MODES = ("Gentle", "Normal", "Attack")
MIN_BITE, MAX_BITE = 30, 70
HOT, FADE = 260, 300  # clutch plate temperatures, Celsius
RESTART_TIME = 1.5
_PARTS = ("Clutch", "Gearbox", "Driveshaft", "Differential")
_FAILURES = tuple(f"{part} failure" for part in _PARTS)
_EVENTS = ("", "STALLED", "RESTARTED", "FALSE NEUTRAL", "GRINDING", "CLUTCH HOT")
_EVENTS += tuple(f.upper() for f in _FAILURES) + tuple(f"GEAR {n} LOST" for n in range(1, 7))


@dataclass(slots=True)
class Clutch:
    mode: int = 1
    bite: int = 50
    skill: float = 0.75
    seed: int = 0x42C0FFEE
    ambient: float = 20.0
    temperature: float = 20.0
    wear: float = 0.0
    shaft: float = 0.0
    differential: float = 0.0
    lost: int = 0
    misses: int = 0
    event: str = ""
    event_time: float = 0.0
    failure: str = ""
    active: bool = False
    stalled: bool = False
    restart: float = 0.0
    bog: float = 0.0
    slip: float = 0.0
    engagement: float = 0.0
    throttle: float = 0.0
    grind: float = 0.0
    retry: int = 0
    sync: float = 0.0

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data, car):
        if type(data) is not dict or data.keys() != cls.__dataclass_fields__.keys():
            raise ValueError("Invalid clutch state.")
        c = cls(**data)
        for value, lo, hi in (
            (c.mode, 0, 2), (c.bite, MIN_BITE, MAX_BITE),
            (c.seed, 0, 0xFFFFFFFF), (c.misses, 0, 0x7FFFFFFF),
            (c.retry, 0, max(car.REDLINE_SPEED)), (c.lost, 0, max(car.REDLINE_SPEED)),
        ):
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError("Invalid clutch setting or gear.")
        for value, lo, hi in (
            (c.temperature, -60, 1000), (c.ambient, -60, 80),
            (c.event_time, 0, 2), (c.restart, 0, 2),
            *((x, 0, 1) for x in (
                c.skill, c.bog, c.slip, c.engagement, c.throttle, c.grind,
                c.sync, c.wear, c.shaft, c.differential,
            )),
        ):
            if type(value) not in (int, float) or not lo <= value <= hi:
                raise ValueError("Invalid clutch reading.")
        if (
            type(c.active) is not bool or type(c.stalled) is not bool
            or c.stalled != (c.restart > 0)
            or c.bite % 5 or (c.retry and c.retry == c.lost)
            or c.failure not in ("", *_FAILURES)
            or c.event not in _EVENTS
            or (not c.event and c.event_time)
            or (c.stalled and (c.retry or c.slip or c.engagement))
            or (c.retry and (c.slip or c.engagement))
        ):
            raise ValueError("Invalid clutch state.")
        return c

    def service(self, parts, ambient):
        """Fit only the requested parts, retaining the driver's setup and history."""
        if "Clutch" in parts:
            self.ambient = self.temperature = float(ambient)
            self.wear = self.slip = self.engagement = self.bog = self.restart = 0.0
            self.stalled = False
        if "Gearbox" in parts:
            self.lost = self.retry = 0
            self.grind = self.sync = 0.0
        if "Driveshaft" in parts:
            self.shaft = 0.0
        if "Differential" in parts:
            self.differential = 0.0
        if any(p in parts for p in _PARTS):
            if self.failure.removesuffix(" failure") in parts:
                self.failure = ""
            self.event, self.event_time = "", 0.0

    def _report(self, event, duration=2.0):
        self.event, self.event_time = event, duration

    def _draw(self):
        # One reproducible stream per car. Race saves include the next draw's state.
        self.seed = (1664525 * self.seed + 1013904223) & 0xFFFFFFFF
        return self.seed / 4294967296

    @property
    def fade(self):
        return min(1.0, max(0.0, (self.temperature - FADE) / 250))

    def select(self, car, target):
        """A missed gate leaves a real neutral until the driver takes another run."""
        old = car.gear
        paddle = car.gear_setup and car.gear_setup.paddles
        haste = (1.24, 1.0, 0.81)[self.mode]
        duration = car.SHIFT_TIME * haste * (1 + (0.75 - self.skill) * (0.12 if paddle else 0.42))
        hydraulics = getattr(car, "hydraulics", None)
        condition = getattr(car, "physio", None)
        fatigue = condition.impairment if condition else 0.0
        duration *= 1 + fatigue * (0.08 if paddle else 0.32)
        if hydraulics and old != target:
            duration *= hydraulics.shift(paddle)
        rushed = car._shift_time > 0
        car.gear, car._shift_time = target, duration
        self.slip = self.engagement = self.sync = self.bog = 0.0
        if old <= 0 or target <= 0 or self.stalled:
            return
        ratio = car.speed / car.REDLINE_SPEED[target]
        gap = abs(car.rpm / car.REDLINE_RPM - ratio)
        accuracy = (0.97 if paddle else 0.63 + 0.34 * self.skill) * (0.90 if self.mode == 2 else 1)
        if hydraulics:
            accuracy *= hydraulics.clutch_factor
        accuracy *= 1 - fatigue * (0.035 if paddle else 0.17)
        self.sync = min(1.0, gap * (1 - accuracy))
        if not car.gear_failures:
            return
        # Near redline the dogs can be shocked even if road speed falls during the cut.
        shock = max(0.0, ratio - 0.96) if target < old else 0.0
        load = self.throttle * car.boost_factor
        abuse = shock * 2 + 0.24 * rushed + self.sync * load
        self.shaft = min(1.0, self.shaft + abuse**2 * 0.025 * car.wear_factor)
        car.gear_wear = min(1.0, car.gear_wear + 0.45 * shock)
        if self._failed(car):
            return
        wear = max(0.0, max(self.wear, car.gear_wear) - 0.35)
        risk = 0.28 * wear**2 + 0.06 * self.fade + 0.08 * rushed + shock * 0.9
        if self.mode == 2:
            risk += (0.003 + 0.013 * load) * (1.1 - self.skill) + self.sync * 0.025
        if fatigue:
            risk += 0.025 * fatigue**2 * (1.15 - 0.65 * condition.profile.experience)
        risk *= (0.45, 1.0, 1.45)[self.mode] * (1.4 - 0.8 * self.skill)
        if paddle:
            risk *= 0.17
        if car.gear_wear >= 0.72 and not self.lost and shock > 0.045:
            self._strip(car, target, old)
        elif risk and self._draw() < risk:
            self.misses += 1
            self.grind = min(1.0, 0.48 + abuse)
            car.gear_wear = min(1.0, car.gear_wear + 0.025 * self.grind * car.wear_factor)
            if self._failed(car):
                return
            if car.gear_wear >= 0.72 and not self.lost:
                self._strip(car, target, old)
            else:
                self.retry, car.gear = target, 0
                car._shift_time = 0.30 + 0.25 * (1 - self.skill)
                self._report("FALSE NEUTRAL", car._shift_time)

    def _strip(self, car, target, old):
        self.lost, self.retry, car.gear = target, old, 0
        self.grind, car._shift_time = 1.0, 0.48
        self._report(f"GEAR {target} LOST")

    def cool(self, dt, speed=0.0):
        self.temperature += (self.ambient - self.temperature) * min(1.0, dt * (0.024 + 0.0013 * abs(speed)))
        self.grind = max(0.0, self.grind - dt * 3.1)
        self.event_time = max(0.0, self.event_time - dt)

    def _failed(self, car):
        if car.gear_failures and (
            self.wear >= 1 or car.gear_wear >= 1 or self.shaft >= 1 or self.differential >= 1
        ):
            damage = self.wear, car.gear_wear, self.shaft, self.differential
            part = _FAILURES[damage.index(1)]
            if part != self.failure:
                self._report(part.upper())
            self.failure = part
            self.engagement = self.slip = 0.0
            return True
        self.failure = ""
        return False

    def advance(self, car, dt, speed, throttle):
        """Update the release bearing, selection delay and starter before engine RPM."""
        self.active, self.throttle = True, throttle
        self.cool(dt, speed)
        if self._failed(car):
            return
        if self.stalled:
            power = getattr(car, "electrical", None)
            speed_factor = power.starter_speed if power is not None else 1.0
            self.restart = max(0.0, self.restart - dt * speed_factor)
            if not self.restart:
                self.stalled = False
                car.rpm = float(car.IDLE_RPM)
                self._report("RESTARTED", 0.8)
        if self.retry and not car._shift_time:
            target, self.retry = self.retry, 0
            # A delayed downshift must still pass the same safety interlock.
            if -1.5 <= speed <= car.REDLINE_SPEED[target] * 1.10:
                car.gear = target
                car._shift_time = car.SHIFT_TIME
                self.sync = min(1.0, abs(car.rpm / car.REDLINE_RPM - speed / car.REDLINE_SPEED[target]) * 0.28)
                if self.event == "FALSE NEUTRAL":
                    self.grind = 0.58
                    self._report("GRINDING", 0.8)
        if not car.gear or car._shift_time:
            self.engagement = self.slip = self.bog = 0.0

    def engage(self, car, dt, ratio, start_rpm=0.0):
        """Return crank speed as a fraction of redline, with slip under load."""
        throttle = self.throttle
        bite = (self.bite - 50) / 20
        launch = max(start_rpm, car.IDLE_RPM + throttle * (1200 - 320 * bite)) / car.REDLINE_RPM
        rev = max(ratio, launch)
        # Hot or thin plates cannot hold full torque, even with the pedal up.
        loss = 0.55 * self.fade + max(0.0, self.wear - 0.52) * 0.9
        loss = min(0.85, throttle * loss * car.boost_factor)
        capacity = (1 - loss) * (1 - self.sync)
        if ratio < launch:
            # Ease off the pedal progressively as the input shaft catches up.
            fraction = ratio / launch
            pressure = (0.66 + 0.18 * bite) * min(1.0, throttle * 3)
            target = pressure + (1 - pressure) * fraction
            rate = (5.5 + 2.5 * bite) * (0.8, 1.0, 1.22)[self.mode]
            if car.hydraulics:
                rate *= car.hydraulics.clutch_factor
            self.engagement = min(target * capacity, self.engagement + dt * rate)
            bog = ratio < 0.07 and throttle > 0.03 and (car.gear >= 3 or (bite >= 0.75 and throttle < 0.22))
            self.bog = self.bog + dt if bog and car.gear_failures else 0.0
            if self.bog >= 0.44:
                self.bog = self.engagement = self.slip = 0.0
                self.stalled, self.restart = True, RESTART_TIME
                self._report("STALLED", self.restart)
                return 0.0
        else:
            self.engagement, self.bog = capacity, 0.0
        rev += max(0.0, 1 - rev) * loss
        self.slip = min(1.0, (rev - ratio) / rev + self.sync) if self.engagement else 0.0
        self.sync = max(0.0, self.sync - dt * 1.6)
        return rev

    def work(self, car, dt, force, rev):
        """Friction energy from transmitted torque times plate speed difference."""
        force *= self.engagement
        if self.slip:
            joules = abs(force) * car.REDLINE_SPEED[car.gear] * rev * self.slip * dt
            old = self.temperature
            self.temperature = min(1000.0, old + joules / 1250)
            if old < HOT <= self.temperature:
                self._report("CLUTCH HOT")
            if car.gear_failures:
                self.wear = min(1.0, self.wear + joules / 23e6 * car.wear_factor * (1 + 10 * self.fade**2))
        if car.gear_failures and force:
            strain = dt * car.wear_factor * (force / 10000) ** 2
            self.shaft = min(1.0, self.shaft + strain * (0.00008 + 0.0004 * car._spin))
            self.differential = min(1.0, self.differential + strain * (0.00006 + 0.003 * car.diff_scrub))
        return 0.0 if self._failed(car) else force
