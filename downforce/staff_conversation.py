"""Paired, seekable gestures for staff who are free to look away from their work."""

from functools import lru_cache
from math import atan2, floor, hypot, pi, sin
from random import Random
from typing import NamedTuple

from .staff_attention import StaffAttention, _ease


class Gesture(NamedTuple):
    """Absolute sight line in the person's frame, with separate arm envelopes."""

    yaw: float = 0
    pitch: float = 0
    weight: float = 0
    speech: float = 0
    point: float = 0
    hand: int = 1


_REST = Gesture(), Gesture()


class _Plan(NamedTuple):
    start: float
    speaker: int
    delay: float
    line: float
    reply: float
    nods: int
    emphasis: float
    span: float
    before: bool
    pointer: int
    hand: int
    pace: float


@lru_cache(maxsize=256)
def _rhythm(key):
    rng = Random(f"conversation/{key}")
    return rng.uniform(10, 17), rng.uniform(0, 80)


@lru_cache(maxsize=1024)
def _plan(key, step):
    rng = Random(f"conversation/{key}/{step}")
    if rng.random() < 0.21:
        return None
    speaker = rng.randrange(2)
    return _Plan(
        rng.uniform(0, 3.3),
        speaker,
        rng.uniform(0.22, 0.66),
        rng.uniform(1.24, 2.06),
        rng.uniform(0.74, 1.49) if rng.random() < 0.58 else 0,
        rng.choice((0, 1, 1, 1, 2)),
        rng.uniform(0.09, 0.23),
        rng.uniform(1.25, 1.97) if rng.random() < 0.76 else 0,
        rng.random() < 0.48,
        speaker if rng.random() < 0.7 else 1 - speaker,
        rng.choice((-1, 1)),
        rng.uniform(5, 9),
    )


def _window(t, duration, ramp):
    return _ease(t, 0, ramp) * _ease(t, duration, duration - ramp)


def _aim(base, x, y, z):
    dx, dy = x - base[0, 3], y - base[1, 3]
    c, s = base[0, 0], base[1, 0]
    yaw = atan2(-c * dx - s * dy, c * dy - s * dx)
    pitch = atan2(z - base[2, 3], hypot(dx, dy))
    return max(-1.58, min(1.58, yaw)), max(-0.51, min(0.34, pitch))


def _track(attention, base, numbers):
    """Pick one shared direction through a passing pack, or a recent pass site."""
    x, y, z = map(float, base[:3, 3])
    c, s = float(base[0, 0]), float(base[1, 0])
    total = strength = tx = ty = tz = 0.0
    for number, px, py, height, vx, vy, moving in attention.cars:
        dx, dy = px - x, py - y
        d = hypot(dx, dy)
        if not 0.1 < d < 57:
            continue
        front = (c * dy - s * dx) / d
        seen = moving * _ease(front, 0.06, 0.43) * _ease(d, 57, 29)
        seen *= _ease(hypot(vx, vy), 4, 12)
        if not seen:
            continue
        score = seen**2 * (6 if number in numbers else 1) / (1 + (d / 17) ** 2)
        tx += score * px
        ty += score * py
        tz += score * (height - 1.57)
        total += score
        strength = max(strength, seen)
    if total:
        tx, ty, tz = tx / total, ty / total, tz / total
    for px, py, age in attention.passes:
        dx, dy = px - x, py - y
        d = hypot(dx, dy)
        if not 0.1 < d < 53:
            continue
        front = (c * dy - s * dx) / d
        seen = _window(age, 4, 0.77) * _ease(front, 0.08, 0.38) * _ease(d, 53, 28)
        if seen > strength:
            blend = 1 - strength / seen
            tx += (px - tx) * blend
            ty += (py - ty) * blend
            tz += (z - 1.4 - tz) * blend
            strength = seen
    return tx, ty, tz, strength


def exchange(
    key,
    now,
    attention,
    first_base,
    second_base,
    *,
    numbers=(None, None),
    point_hands=(True, True),
):
    """Sample both partners together. Callers reserve staff with active duties."""
    period, offset = _rhythm(key)
    step = floor((now + offset) / period)
    plan = _plan(key, step)
    if plan is None or not isinstance(attention, StaffAttention):
        return _REST
    age = now + offset - step * period - plan.start
    end = plan.line + plan.reply + 0.43
    if not 0 < age < end + plan.span:
        return _REST

    bases = first_base, second_base
    # Break off together for a local incident. Each person's existing
    # attention cue still controls their individual glance and recoil.
    available = 1.0
    for report in attention.incidents:
        dx = report.x - first_base[0, 3]
        dy = report.y - first_base[1, 3]
        front = first_base[0, 1] * dx + first_base[1, 1] * dy
        d = hypot(dx, dy)
        if d < 85 and front > -0.39 * d:
            available = min(
                available, 1 - _ease(d, 85, 45) * _window(report.age, 5, 0.24)
            )
    if not available:
        return _REST

    # Some start by drawing attention to the track. Others finish a remark
    # first. The listener turns a little later and can answer or just nod.
    local = age - (plan.span if plan.before else 0)
    since = age if plan.before else local - end
    pointer = plan.pointer if point_hands[plan.pointer] else 1 - plan.pointer
    target = None
    if plan.span and 0 < since < plan.span:
        target = _track(attention, bases[pointer], numbers)
    result = []
    for i, base in enumerate(bases):
        lead = i == plan.speaker
        lag = 0 if lead else plan.delay
        turn = available * _window(local - lag, end - lag, 0.47)
        if turn:
            yaw, pitch = _aim(base, *bases[1 - i][:3, 3])
            phrase = _window(local - 0.25, plan.line - 0.25, 0.22) if lead else 0
            if not lead:
                if plan.reply:
                    phrase = _window(local - plan.line - 0.12, plan.reply, 0.19)
                beat = (local - lag - 0.26) / (plan.line - 0.36)
                if 0 < beat < 1:
                    pitch -= plan.emphasis * sin(pi * plan.nods * beat) ** 2
            wave = sin(plan.pace * local + i)
            pitch += 0.071 * phrase * wave
            speech = turn * phrase * (0.73 + 0.27 * wave)
            result.append(Gesture(yaw, pitch, turn, speech, hand=plan.hand))
        elif target and target[3]:
            delay = 0 if i == pointer else 0.6 * plan.delay
            look = (
                available * target[3] * _window(since - delay, plan.span - delay, 0.41)
            )
            yaw, pitch = _aim(base, *target[:3])
            point = look if i == pointer and point_hands[i] else 0
            result.append(Gesture(yaw, pitch, look, point=point, hand=plan.hand))
        else:
            result.append(_REST[i])
    return tuple(result)
