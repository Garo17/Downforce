"""Seekable sight lines for marshals and pit staff, in each person's local axes."""

from functools import lru_cache
from math import atan2, cos, hypot, sin
from random import Random
from typing import NamedTuple


class Cue(NamedTuple):
    yaw: float = 0
    pitch: float = 0
    weight: float = 0
    alert: float = 0
    flinch: float = 0
    style: int = 0


def _ease(x, lo, hi):
    u = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return u * u * (3 - 2 * u)


@lru_cache(maxsize=512)
def _traits(key):
    rng = Random(f"watch/{key}")
    return (
        rng.uniform(0.025, 0.15),  # visual lag
        rng.uniform(49, 78),  # detection distance
        rng.uniform(0.80, 1.0),  # how fully the person follows a pass
        rng.random(),  # which cars catch their eye in a pack
        rng.uniform(0.06, 0.43),  # delay before reacting to a hazard
        rng.uniform(1.65, 3.35),
        rng.randrange(6),
    )


class Report(NamedTuple):
    x: float
    y: float
    age: float
    severity: float
    kind: str = "crash"


def incidents(now, conditions):
    """A sudden impact, a dispatched crew or a newly reported patch of oil/debris."""
    if not conditions:
        return
    for event in conditions.crowd_events:
        if event.kind == "crash" and 0 <= now - event.time < 5:
            yield Report(event.x, event.y, now - event.time, 1.0, "crash")
    for call in conditions.responses:
        if 0 <= now - call.started < 5 and now < call.leave:
            yield Report(
                call.x, call.y, now - call.started, 0.92 if call.fire else 0.70,
                "fire" if call.fire else "rescue",
            )
    for hazard in conditions.hazards:
        age = now - getattr(hazard, "dropped", now - 1)
        if 0 <= age < 5:
            yield Report(hazard.x, hazard.y, age, 0.60, getattr(hazard, "kind", "debris"))


def _bearing(side, front):
    # Spread a very close pass over a few metres to limit neck speed.
    return max(-1.22, min(1.22, atan2(-side, max(front, 6.5))))


class StaffAttention:
    """Only store numbers from this shutter time, never the live simulation."""

    def __init__(self, now, poses, conditions=None):
        self.now = now
        visits = conditions.in_pits if conditions else ()
        self.cars = tuple(
            sorted(
                (
                    p.number,
                    float(p.x),
                    float(p.y),
                    float(p.z) + 0.64,
                    float(p.speed) * cos(p.heading),
                    float(p.speed) * sin(p.heading),
                    _ease(float(p.speed), 1, 7),
                )
                for p in poses
                if p.speed > 1 and not p.vacant and p.number not in visits
            )
        )
        self.incidents = tuple(incidents(now, conditions))
        self.passes = tuple(
            (event.x, event.y, now - event.time)
            for event in (conditions.crowd_events if conditions else ())
            if event.kind == "pass" and 0 <= now - event.time < 4
        )
        self._cues = {}

    def watch(self, key, base, *, number=None):
        """Return absolute angles from +Y with positive yaw towards -X."""
        x, y, z = float(base[0, 3]), float(base[1, 3]), float(base[2, 3])
        c, s = float(base[0, 0]), float(base[1, 0])
        # The shadow, reflection and main passes share this exposure. Solve
        # each visible person once, including staff moving around a pit bay.
        stamp = key, number, x, y, z, c, s
        if stamp not in self._cues:
            self._cues[stamp] = self._sample(*stamp)
        return self._cues[stamp]

    def _sample(self, key, number, x, y, z, c, s):
        lag, reach, interest, bias, delay, duration, style = _traits(key)
        yaw = pitch = total = weight = 0.0
        for car, px, py, height, vx, vy, moving in self.cars:
            if abs(px - x) > reach + 25 or abs(py - y) > reach + 25:
                continue
            preferred = (car * bias) % 1
            follow = lag + 0.08 * (1 - preferred)
            dx, dy = px - x - follow * vx, py - y - follow * vy
            if abs(dx) > reach or abs(dy) > reach:
                continue
            d = hypot(dx, dy)
            if d < 0.1 or d >= reach:
                continue
            front, side = c * dy - s * dx, c * dx + s * dy
            seen = (
                moving * _ease(front / d, -0.25, 0.16) * _ease(d, reach, 0.41 * reach)
            )
            if not seen:
                continue
            # Blend bearings through a pack. Team members give their driver priority.
            preference = 5 if number == car else 0.14 + preferred**2
            score = preference * seen**2 / (1 + (d / 16) ** 2)
            yaw += score * _bearing(side, front)
            pitch += score * max(-0.55, min(0.24, atan2(height - z - 1.62, d)))
            total += score
            weight = max(weight, seen * interest)
        if total:
            yaw /= total
            pitch /= total

        alert = flinch = focus = 0.0
        for px, py, age, severity, _ in self.incidents:
            dx, dy = px - x, py - y
            d = hypot(dx, dy)
            if not 0.1 < d < 85:
                continue
            front, side = c * dy - s * dx, c * dx + s * dy
            local = _ease(front / d, -0.39, 0.05) * _ease(d, 85, 27)
            if not local:
                continue
            # A person's response varies across incidents as well as posts.
            offset = (bias * 137.2 + 0.173 * px + 0.421 * py) % 1
            t = age - delay - 0.003 * d - 0.30 * offset
            end = duration + 0.39 * offset
            notice = severity * local * _ease(t, 0, 0.23) * _ease(t, end, 0.58 * end)
            if severity > 0.8:
                recoil = _ease(t, 0, 0.10) * _ease(t, 0.38 + 0.34 * offset, 0.13)
                flinch = max(flinch, severity * local * recoil * (0.46 + 0.54 * bias))
            alert = max(alert, notice)
            if severity == 1:
                # A crashed car can disappear on the impact tick. The eyes
                # pick it up ahead of the slower physical response.
                glance = _ease(age, lag, lag + 0.16) * _ease(age, 1.15, 0.88)
                notice = max(notice, local * interest * glance * (1 - weight))
            if notice > focus:
                focus = notice
                look = _bearing(side, front)
                down = -min(0.48, atan2(1.9, d))
        if focus:
            # Interrupt the scan, then ease back to whichever car is passing.
            weight = max(weight, focus)
            blend = focus / weight
            yaw += (look - yaw) * blend
            pitch += (down - pitch) * blend
        return Cue(yaw, pitch, weight, alert, flinch, style)
