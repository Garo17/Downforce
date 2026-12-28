"""Subject selection and pan/tilt for the Adelaide press and broadcast cameras."""

from functools import lru_cache
from math import atan2, hypot, remainder, tau
from random import Random
from typing import NamedTuple

from .scene3d import rotation
from .staff_attention import Report
from .trackside_idle import idle

AIM_HEIGHT = 0.54  # centre of the car, as in the trackside spectator view


class Incident(NamedTuple):
    point: tuple[float, float, float]
    age: float
    severity: float
    started: float
    kind: str

    @property
    def key(self):
        return self.started, self.point, self.kind


class _Pan(NamedTuple):
    yaw: float
    pitch: float
    dy: float
    dp: float
    duration: float
    hold: float
    elapsed: float = 0


def incident_targets(terrain, now, incidents):
    """Fix the sight line to the scene, including after the wreck is removed."""
    for report in incidents:
        x, y, age, severity, kind = Report(*report)
        height = 0.12 if kind in ("oil", "debris") else AIM_HEIGHT
        point = x, y, terrain.sample(x, y) + height
        yield Incident(point, age, severity, round(now - age, 3), kind)


@lru_cache(maxsize=512)
def _response(key, point, started):
    # Repeatable across mirror draws and replay seeks. A different incident
    # gives the same operator another chance to be first to notice it.
    rng = Random(f"{key}/{point[0]:.1f}/{point[1]:.1f}/{started}")
    return rng.random(), rng.random(), rng.random()


class TrackingHead:
    """Pan a camera on a pedestal or at the eye of a standing photographer."""

    window = (-110, 45)
    lead = 35  # metres up the road at standby
    handheld = False

    def __init__(self, origin, height, standby, rate, road_centre, reach=0):
        self.origin = origin
        self.pivot = origin.copy()
        self.pivot[2] += height
        self.reach = reach
        front = road_centre - origin[:2]
        self.front = front / max(1e-6, hypot(*front))
        self.standby = self._angles(standby)
        self.number = self.report = self.subject = None
        self.attention = 0.0
        self._pan = None
        self._rest = 1.0
        self.lined_up = False
        self._aim(*self.standby)

        rng = Random(f"tracking/{self.idle_key}")
        self.preference = rng.random()
        self.pan_rate = rate * rng.uniform(1, 1.16)
        self.pickup_rate = rng.uniform(1.65, 2.65)
        self.reaction_rate = (
            rng.uniform(3.1, 5.3) if self.handheld else rng.uniform(2.1, 3.5)
        )
        self.radius = rng.uniform(48, 70) if self.handheld else rng.uniform(76, 105)
        self.hold_time = (
            rng.uniform(0.16, 0.55) if self.handheld else rng.uniform(0.39, 0.58)
        )
        self.return_rate = (
            rng.uniform(1.45, 2.45) if self.handheld else rng.uniform(1.32, 1.5)
        )
        low, high = self.window
        self.window = (
            round(low * rng.uniform(0.81, 1.08)),
            high + rng.randrange(8 if self.handheld else 3),
        )

    def _angles(self, target):
        dx, dy, dz = target - self.pivot
        return atan2(-dx, dy), atan2(dz, hypot(dx, dy) - self.reach)

    def _aim(self, yaw, pitch):
        self.yaw, self.pitch = yaw, pitch
        self.pan = rotation(yaw)
        self.pan[:3, 3] = self.origin
        self.eye = self.pivot + self.reach * self.pan[:3, 1]
        self.lens = rotation(yaw, x=pitch)
        self.lens[:3, 3] = self.eye

    def standby_motion(self, offsets, now):
        if now is None or self.subject is not None or self.return_pan is not None:
            return None, 0
        # Ease into the working stance before a car enters the tracking window.
        low, high = self.window
        clear = min((max(low - d, d - high) for d in offsets), default=35)
        t = max(0, min(self._rest, clear / 35))
        return (idle(self.idle_key, now), t * t * (3 - 2 * t)) if t else (None, 0)

    @property
    def incident(self):
        return self.report.point if self.report else None

    @property
    def return_pan(self):
        return self._pan if self.incident is None else None

    def _start_pan(self, angles, rate, hold=0):
        """Ease into a fixed point from wherever the previous shot left off."""
        yaw, pitch = angles
        dy, dp = remainder(self.yaw - yaw, tau), self.pitch - pitch
        # Smoothstep peaks at 1.5 times the average angular speed.
        duration = max(0.6 if hold else 0.18, 1.5 * hypot(dy, dp) / rate)
        self._pan = _Pan(yaw, pitch, dy, dp, duration, hold)

    def _advance_pan(self, dt):
        pan = self._pan
        elapsed = pan.elapsed + dt
        t = (elapsed - pan.hold) / pan.duration
        if t >= 1:
            self._pan = None
            self._aim(pan.yaw, pan.pitch)
            return elapsed - pan.hold - pan.duration
        self._pan = pan._replace(elapsed=elapsed)
        if t > 0:
            remaining = 1 - t * t * (3 - 2 * t)
            self._aim(pan.yaw + pan.dy * remaining, pan.pitch + pan.dp * remaining)
        return 0

    def _pick(self, poses, offsets, reset):
        """Prefer a moving car that leaves time to line up the shot."""
        target = None
        best = None
        for car, distance in zip(poses, offsets, strict=True):
            if not self.window[0] <= distance <= self.window[1]:
                continue
            moving = abs(car.speed) > 0.5
            # On a cut we can frame any car immediately. In a live shot
            # leave at least 0.2 seconds after the swing before it passes.
            margin = -distance
            if moving and not reset:
                # At racing speed, let the car come to the waiting lens.
                # Once past that point it can outrun the slower pickup pan.
                if margin < self.lead and margin < 0.7 * abs(car.speed):
                    continue
                yaw = atan2(self.eye[0] - car.x, car.y - self.eye[1])
                swing = abs(remainder(yaw - self.yaw, tau)) / self.pickup_rate
                margin -= abs(car.speed) * (swing + 0.2)
                if margin < 0:
                    continue
            # Split coverage within a close pack without changing subject mid-pan.
            penalty = 9 * ((self.preference * car.number) % 1)
            key = (not moving, distance > 0, abs(margin) + penalty, car.number)
            if best is None or key < best:
                best, target = key, car
        return target

    def _pick_incident(self, incidents):
        """Give a local crash priority, then keep the chosen angle through the shot."""
        best = None
        focus = None
        for report in incidents:
            point, age, severity, started, _ = report
            x, y, _ = point
            dx, dy = x - self.pivot[0], y - self.pivot[1]
            distance = hypot(dx, dy)
            if not 2 < distance < self.radius:
                continue
            # Work from the road normal, since a scaffold can be built at
            # an angle. The lens can't see through the back of its own stand.
            if dx * self.front[0] + dy * self.front[1] < -0.12 * distance:
                continue
            lag, dwell, interest = _response(self.idle_key, point, started)
            if interest > severity + 0.22 - 0.32 * distance / self.radius:
                continue
            delay = 0.10 + 0.58 * lag + 0.0025 * distance
            duration = 1.0 + severity * (1.2 + 1.7 * dwell)
            if age < delay:
                # Come out of the idle gesture before swinging the camera.
                self._rest = min(self._rest, 6 * (delay - age))
                continue
            if age >= delay + duration:
                continue
            score = (severity, point == self.incident, -distance, point)
            if best is None or score > best:
                best, focus = score, report
        return focus

    def _slew(self, point, dt, rate):
        self.subject = point
        yaw, pitch = self._angles(point)
        if dt is not None:
            # Take the shorter arc across north. Scale both axes together
            # so the head can settle directly on the target without overshoot.
            dy, dp = remainder(yaw - self.yaw, tau), pitch - self.pitch
            travel = hypot(dy, dp)
            # A fast car can cross the optical axis between two frames.
            # Start tracking once the pickup gets within about one degree.
            if travel <= rate * dt + 0.02:
                self.lined_up = True
            if travel < 1e-8:
                return
            scale = min(1.0, rate * dt / travel)
            yaw, pitch = self.yaw + scale * dy, self.pitch + scale * dp
        self._aim(yaw, pitch)

    def follow(self, poses, offsets, dt, incidents=(), contests=None):
        """Track one pass unless a nearby incident interrupts the shot or return."""
        previous = self.incident
        self._rest = 1.0 if dt is None else min(1.0, self._rest + 3 * dt)
        self.report = self._pick_incident(incidents) if incidents else None
        step = 1 if dt is None else 4 * dt
        if self.incident is not None:
            self.attention = min(1.0, self.attention + step)
            self.number = None
            self.subject = self.incident
            if dt is None:
                self._pan = None
                self._aim(*self._angles(self.incident))
            elif self.incident != previous:
                self._start_pan(self._angles(self.incident), self.reaction_rate)
            if self._pan is not None:
                self._advance_pan(dt)
            return None

        self.attention = max(0.0, self.attention - step)
        self.subject = None
        target = None
        if dt is None:
            self.number = self._pan = None
        elif self.number is not None or previous is not None:
            if self.number is not None:
                for car, distance in zip(poses, offsets, strict=True):
                    if (
                        car.number == self.number
                        and self.window[0] <= distance <= self.window[1]
                    ):
                        target = car
                        break
            if target is None:
                self.number = None
                self._start_pan(self.standby, self.return_rate, self.hold_time)
        if self.return_pan is not None:
            self._rest = 0.0
            dt = self._advance_pan(dt)
            if dt <= 0:
                return None
        if target is None or abs(target.speed) <= 0.5:
            target = self._pick(poses, offsets, dt is None)
        if target is None:
            self.number = None
            if dt is None:
                self._aim(*self.standby)
            return None
        if self.number != target.number:
            self.lined_up = dt is None
        self.number = target.number
        rate = self.pan_rate if self.lined_up else self.pickup_rate
        duel = contests.get(target.number) if contests else None
        point = duel.point if duel else (target.x, target.y, target.z + AIM_HEIGHT)
        self._slew(point, dt, rate)
        return target
