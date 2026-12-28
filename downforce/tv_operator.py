"""Working and idle poses for the tower and crane camera crews."""

from functools import lru_cache
from math import asin, atan2, hypot, remainder, sin, tau
from random import Random

from .crew_motion import ease
from .trackside_idle import personal_time, pivot
from .tv_mesh import grip_axis

# Display centres in the operator's base coordinates. The tower CRT rides
# the swivel, while the crane's monitor sits on the console beside the jib.
_TOWER_MONITOR = (0, -0.547, 1.557)
_CRANE_MONITOR = (0, 0.500, 1.30)
_EYE_HEIGHT = 0.119  # the model's eye line, measured up from the chin pivot


@lru_cache(maxsize=64)
def _style(key):
    rng = Random(f"{key}:operation")
    return (
        rng.uniform(0.78, 1.23),  # how much the shoulders move under load
        rng.uniform(3.3, 5.4),  # interval between monitor checks
        rng.uniform(0.58, 1.02),  # how long each check lasts
    )


def _resting(base, neck, axis, motion, weight):
    # Scan along the road, check the monitor, or tilt an ear into the headset.
    gesture = motion.gesture
    look = (-0.26, 0.30, 0.0, 0.15, -0.13, 0.05)[gesture]
    lift = (0.24, 0.26, -0.23, 0.32, -0.16, 0.08)[gesture]
    roll = (0.01, -0.03, 0.01, -0.02, 0.02, 0.20)[gesture]
    rock = (0.06, 0.05, -0.10, 0.08, -0.06, 0.02)[gesture]
    gesture_weight = motion.strength * weight
    turn = pivot(
        neck,
        yaw=0.66 * motion.yaw * weight + look * gesture_weight,
        pitch=0.50 * motion.pitch * weight + lift * gesture_weight,
        bank=0.74 * motion.lean * weight + roll * gesture_weight,
    )
    body = base @ pivot(axis, pitch=0.55 * motion.lean * weight + rock * gesture_weight)
    return body, body @ turn


def _local(frame, point):
    return frame[:3, :3].T @ (point - frame[:3, 3])


def _look(at):
    """Aim the eye line through a point in the unturned head's chin frame."""
    x, y, z = at
    level = hypot(x, y)
    # The chin pivots below the actual eyes. Account for that offset when
    # looking into a display only a few decimetres from the face.
    pitch = atan2(z, level) - asin(_EYE_HEIGHT / max(_EYE_HEIGHT, hypot(level, z)))
    return atan2(-x, y), pitch


def _tower(post, base, neck, axis, t, style):
    weight = post.attention
    # Press into the handles on a steep downward shot. The lens tilts on
    # its own axis, so the eyes keep reading the horizontal CRT.
    dip = max(-0.58, min(0.42, post.pitch))
    lean = style * (-0.017 + 0.11 * dip + 0.019 * sin(1.46 * t) - 0.048 * weight)
    bend = pivot(axis, pitch=lean)
    x, y, z = _TOWER_MONITOR
    scan = x + 0.023 * sin(0.84 * t) * (1 - 0.55 * weight)
    monitor = (scan, y, z + 0.011 * sin(1.1 * t) + 0.018 * weight)
    yaw, pitch = _look(_local(bend, monitor) - neck)
    body = base @ bend
    return body, body @ pivot(neck, yaw=yaw, pitch=pitch + 0.13)


def _subject(post, target):
    # Look where the head is going while its operator lines up a new shot.
    # Once framed, the sight line reaches the subject at the real distance.
    sweep = abs(remainder(post.yaw - post.standby[0], tau))
    focus = max(post.attention, ease(sweep, 0.035, 0.29))
    if target is not None:
        distance = hypot(*(target - post.eye))
    elif post.return_pan is not None:
        distance = 35.0
        focus *= ease(post.return_pan.elapsed, 0.80, 0)
    else:
        return None, 0.0
    return post.eye + post.lens[:3, 1] * distance, focus


def _crane(post, base, neck, axis, target, t, style, interval, duration):
    target, focus = _subject(post, target)
    weight = post.attention
    cycle = t % interval
    check = ease(cycle, 0, 0.20) * ease(cycle, duration, duration - 0.26)
    scan = focus * (1 - (0.90 - 0.09 * weight) * check)
    # A quick check lowers the shoulders. An incident brings the operator
    # more upright to see over the console and follow the action on track.
    rise = 0.043 + 0.059 * max(-0.60, min(0.24, post.pitch))
    lean = style * (
        rise * scan + 0.052 * weight - 0.055 * check + 0.017 * sin(1.73 * t)
    )
    bend = pivot(axis, pitch=lean)
    body = base @ bend
    yaw, pitch = _look(_local(bend, _CRANE_MONITOR) - neck)
    if target is not None:
        turn, lift = _look(_local(body, target) - neck)
        # A close pass may be outside the operator's neck range while the
        # jib still has the shot. Come back to the CRT at the rear limit.
        follow = scan * ease(abs(turn), 2.20, 1.65)
        yaw += follow * (max(-1.29, min(1.29, turn)) - yaw)
        pitch += follow * (max(-0.85, min(0.40, lift)) - pitch)
    return body, body @ pivot(neck, yaw=yaw, pitch=pitch + 0.61)


def pose(post, base, neck, distances, now):
    """Sample head and torso at this exposure, leaving the legs and gear at base."""
    axis = grip_axis(post.remote)
    motion, weight = post.standby_motion(distances, now)
    if motion is not None and not post.attention:
        return _resting(base, neck, axis, motion, weight)
    target = post.subject if post.subject is not None else post.incident
    if target is None and post.number is None and post.return_pan is None:
        return base, base

    # Both palms sit on this pivot line, so only the torso rocks. Moving the
    # head about its own chin then keeps the face attached to the torso.
    t = personal_time(f"{post.idle_key}:operation", 0 if now is None else now)
    style, interval, duration = _style(post.idle_key)
    if post.remote:
        return _crane(post, base, neck, axis, target, t, style, interval, duration)
    return _tower(post, base, neck, axis, t, style)
