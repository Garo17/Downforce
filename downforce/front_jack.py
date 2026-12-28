"""Meet the DF-89 nose, load the bar, then pull and turn out of the lane."""

from math import pi, sin

from . import crew_rig, crew_tools
from .crew_mesh import PAD, jack_parts
from .crew_motion import (
    Part,
    _at,
    _body,
    _pivot,
    _point,
    _proportions,
    _shoe,
    _tools,
    ease,
)


def _sweep(u):
    """Ease in and out over the first and last fifths of a running stride."""
    if u < 0.2:
        return max(u, 0) ** 2 / 0.32
    if u > 0.8:
        return 1 - max(1 - u, 0) ** 2 / 0.32
    return (u - 0.1) / 0.8


def _stride(p, stance, steps):
    """Move one shoe at a time between successive planted positions."""
    feet = list(stance)
    for start, end, foot, target in steps:
        if p <= start:
            break
        if p < end:
            t = _sweep((p - start) / (end - start))
            pose = [a + (b - a) * t for a, b in zip(feet[foot], target, strict=True)]
            rise = sin(pi * t)
            feet[foot] = (*pose, 0.17 * rise * (1 - t), 0.068 * rise)
            break
        feet[foot] = target
    return [_shoe(*foot) for foot in feet]


# The short, upright front fork puts the operator just ahead of the nose.
# Keep the lever arm for the turn independent of the saddle's run-in.
_REACH = 1.23
_RUN_IN = 0.62
_STANCE = ((-0.20, -1.785, 0.16), (0.22, -1.865, -0.20))
_STEPS = (
    (-0.063, -0.014, 0, (-0.22, -1.15, 0.17)),
    (-0.010, 0.038, 1, (0.23, -1.40, -0.29)),
    # Lead with the rear foot to take the pull, then open the right toe
    # towards the verge on the first sidestep.
    (0.921, 0.949, 1, _STANCE[1]),
    (0.949, 0.974, 0, _STANCE[0]),
    (0.974, 1.001, 1, (0.851, -1.93, -0.54)),
    (1.001, 1.029, 0, (0.735, -1.79, -0.06)),
    (1.029, 1.059, 1, (1.81, -1.90, -0.38)),
    (1.059, 1.088, 0, (1.36, -1.78, 0.11)),
)
_CLEAR = (_STEPS[-1][3], _STEPS[-2][3])
_RETURN = (
    (0.512, 0.603, 0, (0.726, -1.73, 0.15)),
    (0.603, 0.705, 1, (0.846, -1.51, 0.06)),
    (0.705, 0.813, 0, _STEPS[0][3]),
    (0.813, 0.936, 1, _STEPS[1][3]),
)


def front_jack(kit, change):
    size = _proportions(kit)
    p = change.jack
    # Start clearing the nose before a stacked release. Retrace the
    # diagonal in four steps, pushing forward as the new nose arrives.
    t = change.handover
    returning = t is not None and t < 0.95
    slide = p + 0.042 * ease(p, 0.938, 1) if change.next_car else p
    if returning:
        p = max(p, 0)
        slide = min(1.088, 1.042 + t / 4.3, 1.088 - (t - 0.498) * (0.114 / 0.389))
    base = _at(2.28, 0, yaw=pi / 2)
    push = ease(p, -0.059, 0.042)
    pull = ease(slide, 0.929, 0.974)
    feet = _stride(slide, _STANCE, _STEPS)
    if returning:
        push, pull = ease(t, 0.582, 0.887), 0
        if t >= 0.498:
            feet = _stride(t, _CLEAR, _RETURN)
    # The trolley keeps rolling through the change of supporting foot.
    # Bring the saddle around first, then catch up with the handle.
    side = _sweep((slide - 0.974) / 0.114)
    steer = sin(pi * ease(slide, 0.958, 1.076))
    if returning and t > 0.498:
        # When reversing the move to receive a team-mate, square up fully.
        steer *= 0.33 * ease(slide, 0.974, 1.0)
    turn = -0.45 * steer - 0.05 * side
    station = _at(1.58 * side, -_REACH - _RUN_IN * (1 - push + pull), yaw=turn)
    pad = station @ _at(0, _REACH)
    down = change.lift / 0.055
    lever = pad @ _pivot(crew_tools.JACK_PIVOT, -0.60 + 0.34 * down)
    hands = [_point(lever, (s * 0.115, -1.11, 0.86)) for s in (-1, 1)]

    # The first shoulder drop leads the stroke. Settle back on the rear
    # heel before taking the load off, then follow the rising bar with the legs.
    press = ease(p, 0.027, 0.092) - ease(p, 0.907, 0.943)
    settle = ease(p, 0.098, 0.158) - ease(p, 0.843, 0.905)
    left = ease(p, 0.135, 0.209) - ease(p, 0.314, 0.394)
    right = ease(p, 0.468, 0.57) - ease(p, 0.783, 0.862)
    glance = left - right
    breath = settle * sin(2 * pi * (1.83 * p + 0.12))
    follow = ease(p, 1.034, 1.195)
    # Let the feet finish the sidestep, then check the passing front wheel
    # and turn from the waist. On a double stop we immediately turn back in.
    clear = change.handover is None
    brace_wheel = sin(pi * ease(p, 1.061, 1.169)) if clear else 0
    track = (ease(p, 1.073, 1.204) - ease(p, 1.247, 1.401)) if clear else 0
    ready = 1 - ease(p, -0.358, -0.095)
    # As the brakes bite, shift over the bar without moving the trolley.
    # Check the saddle once while the car is still well up the lane, then
    # follow the approaching nose all the way down to the lifting point.
    mark = ease(p, -0.316, -0.272) - ease(p, -0.258, -0.207)
    set_back = sin(pi * ease(p, -0.31, -0.138))
    tuck = sin(pi * ease(p, -0.073, 0.023))
    if returning:
        tuck *= ease(t, 0.40, 0.684)
    relax = ease(p, 1.278, 1.445)
    # Sink onto the trailing boot before driving in. The shoulders go
    # over the bar before the car rises, then recoil as the lever locks.
    launch = sin(pi * ease(p, -0.133, -0.020))
    stroke = sin(pi * ease(p, 0.017, 0.102))
    catch = sin(pi * ease(p, 0.083, 0.142))
    load = sin(pi * ease(p, 0.813, 0.928))
    sway = -0.054 * glance + 0.038 * sin(2 * pi * push) - 0.042 * ready
    sway += 0.04 * launch - 0.044 * load - 0.033 * sin(2 * pi * pull)
    sway += 0.038 * sin(2 * pi * side) + 0.041 * set_back - 0.026 * tuck
    sway += 0.046 * brace_wheel + 0.031 * track
    brace = sin(pi * push) + sin(pi * pull)
    # Rise out of the first step, pull the fork towards the belt, then
    # straighten over the locked fork to watch the two wheel crews.
    height = 0.81 - 0.062 * press - 0.066 * brace
    height -= (0.108 + 0.6 * (1 - size.leg)) * sin(pi * side)
    rise = ease(p, -0.014, 0.044) - ease(p, 0.841, 0.923)
    height += 0.053 * rise * (ease(t, 0.40, 0.684) if returning else 1)
    height += 0.026 * settle + 0.007 * breath + 0.028 * follow
    height += 0.021 * ready - 0.022 * mark
    height -= 0.065 * launch + 0.034 * catch + 0.045 * load + 0.057 * steer
    height -= 0.044 * set_back + 0.04 * tuck
    height -= 0.064 * brace_wheel + 0.017 * track
    if returning:
        # Keep the trailing knee bent until the leading foot takes the weight.
        transfer = sin(pi * ease(t, 0.723, 0.934))
        sway += 0.138 * transfer
        height -= 0.084 * transfer + 0.033 * sin(pi * ease(t, 0.525, 0.693))
    run = -0.15 * down + 0.032 * settle + 0.041 * stroke + 0.083 * track
    hips = _point(station, (sway, run - 0.033 * set_back - 0.029 * tuck, height))
    lean = 0.50 + 0.101 * press + 0.06 * brace - 0.301 * settle - 0.018 * breath
    lean += 0.094 * launch + 0.063 * stroke + 0.043 * load + 0.059 * steer
    # Flex at the elbows as the nose dips, ahead of pressing the lever.
    lean += 0.119 * set_back + 0.083 * tuck
    lean += 0.066 * track - 0.085 * brace_wheel
    check = ease(p, 0.839, 0.88) - ease(p, 0.90, 0.95)
    look = 0.56 * glance + 0.73 * check - 0.74 * steer
    look += -0.029 * ready + 0.106 * mark - 0.062 * set_back + 1.26 * follow - 0.58 * relax
    look += 0.56 * track + 0.083 * brace_wheel
    nod = 0.306 * (1 - ease(p, -0.213, -0.078)) + 0.24 * abs(glance) + 0.39 * check
    nod += 0.18 * follow - 0.38 * mark - 0.11 * relax - 0.085 * sin(pi * ease(p, 0.101, 0.158))
    nod -= 0.187 * tuck
    nod += 0.104 * track - 0.206 * brace_wheel
    joints = crew_rig.pose(
        "jack",
        hips,
        lean,
        look,
        -0.33 - 0.26 * press + nod,
        feet,
        hands,
        size=size,
        twist=turn + 0.15 * glance + 0.098 * check + 0.10 * follow + 0.32 * track,
        bank=0.056 * launch
        - 0.075 * glance
        - 0.067 * load
        + 0.115 * sin(2 * pi * side)
        + 0.089 * brace_wheel,
        head_bank=0.041 * glance
        - 0.05 * steer
        - 0.065 * set_back
        + 0.054 * tuck
        + 0.114 * brace_wheel,
        pelvis=0.12 * sin(pi * push) + 0.68 * turn,
    )
    yield from _body("Front jack", "jack", kit, base, joints)
    *_, trolley, handle = _tools()
    yield Part("Front jack/Trolley", ("trolley",), trolley, base @ pad)
    yield Part("Front jack/Lever", ("lever",), handle, base @ lever)
    yield Part(
        "Front jack/Saddle", ("saddle",), jack_parts()[1], base @ pad @ _at(0, -PAD[1], change.lift)
    )
