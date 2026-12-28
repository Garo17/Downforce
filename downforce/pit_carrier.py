"""Tyre handlers for the 1989 pit box. Coordinates are local to one axle."""

from math import atan2, cos, pi, sin, tau

import numpy as np

from . import crew_rig
from .car_1989_mesh import team_for
from .crew_mesh import REACH
from .crew_motion import WheelChange, _body, _proportions, _shoe, ease
from .pit_approach import distance, lane_y
from .scene3d import WHEEL_NAMES, rotation
from .vehicle import Car

# Front fitters prop the sidepods. The rears can step back as soon as
# their nuts are tight, with the left rear allowing for the second push.
_BACKSTEP = (0.918, 0.898, 0.903, 0.881)


def _pulse(t, a, b):
    return sin(pi * ease(t, a, b))


def _cap(value, limit, margin=0.05):
    """Feather the transition into a bent knee before the leg locks out."""
    overlap = max(0.0, margin - abs(value - limit))
    return min(value, limit) - overlap * overlap / (4 * margin)


def _plant(p, sign, x, y, steps, stance):
    """One planted foot at all times. Roll off the toe and skim the apron."""
    yaw = -sign * 0.157
    heel = rise = 0
    for start, stop, dx, dy, lead in steps:
        if p <= start:
            break
        mid = start + (stop - start) * 0.495
        first = sign == lead
        a, b = (start, mid) if first else (mid, stop)
        # Land with the toe turned towards the next direction of travel.
        heading = -sign * 0.157 - dx * 0.135 - sign * dy * 0.094
        if p >= b:
            x += dx
            y += dy
            yaw = heading
            continue
        if p > a:
            t = (p - a) / (b - a)
            progress = ease(t, 0, 1)
            clearance = sin(pi * progress)
            heel = 0.24 * _pulse(t, 0, 0.77)
            rise = (0.062 if dy else 0.050) * clearance
            yaw += (heading - yaw) * ease(t, 0, 0.84)
            x += progress * dx + sign * 0.034 * clearance * abs(dy)
            y += progress * dy - 0.043 * clearance * abs(dx)
        break
    return _shoe(x + stance * sign, y - 0.047 * sign, yaw, heel, rise)


def _route(p, out, corner, fresh, handover):
    """The feet lead both sideways carries and the torso follows the load."""
    distance = out * WheelChange.bay
    back = WheelChange.depth - Car.HALF_TRACK
    offset = (0.003, 0.009, -0.004, -0.011)[corner]
    if fresh:
        # On the left front and right rear the gunner's forward boot
        # occupies the same lane as our trailing boot. Clear it first.
        quick = 0.014 if corner in (0, 3) else 0.0
        start = -distance, -WheelChange.depth - REACH
        retreat = _BACKSTEP[corner]
        # Move smoothly through the second push. Only the hands and elbows
        # should follow a wheel bouncing back from the drive pegs.
        close = ease(p, 0.633, 0.718)
        leave = ease(p, 0.713 - 0.50 * quick, 0.789)
        recover = ease(p, retreat - 0.016, retreat + 0.082)
        x = distance * (ease(p, 0.549, 0.649) - 1 - leave)
        y = -WheelChange.depth + back * close - 0.58 * recover
        x += 0.058 * out * (1 - ease(p, 0.545, 0.61))
        y += 0.042 * _pulse(p, 0.678, 0.789)
    else:
        start = distance, -Car.HALF_TRACK - REACH - 0.58
        # Get the lead foot up beside the wheel while the gun is running.
        # Clear the spent wheel with a short shuffle after it has landed.
        if handover is not None:
            # Begin this step as the next car rolls up. Its service clock
            # catches up too quickly to use for the initial footfalls.
            step = (0.600, 0.625, 0.579, 0.587)[corner]
            p = max(p, min(0.174, 0.052 + offset + 0.27 * (handover - step)))
        run = out * WheelChange.runoff[corner]
        advance = ease(p, 0.05 + offset, 0.154 + offset)
        x = distance * (1 - ease(p, 0.206, 0.287) + ease(p, 0.343, 0.445))
        y = -Car.HALF_TRACK - 0.58 * (1 - advance) - back * ease(p, 0.272, 0.374)
        y += 0.04 * _pulse(p, 0.23, 0.295)
        clear = ease(p, 0.551 + offset, 0.674 + offset)
        x += run * clear
        y -= 0.021 * clear
    stance = (0.18, 0.188, 0.199, 0.183)[corner]

    def footfalls(outside):
        # Take the last part of the sideways travel on the diagonal stride.
        # In the other direction, bring the trailing foot under the hips
        # before stepping wide. This keeps the lead boot clear of the hose.
        if fresh:
            lead_in = out * 0.155 if outside else 0
            plant = out * 0.068 if outside else 0
            remaining = out * (0.068 if outside else 0.166)
            return (
                (0.546, 0.646 - quick, distance - lead_in, 0, out),
                (0.646 - quick, 0.708 - quick, lead_in - plant, back, -out),
                (0.708 - quick, 0.785 - quick, -distance + plant + remaining, 0, -out),
                (retreat, retreat + 0.095, -remaining, -0.58, out),
            )
        step_in = out * 0.16 if outside else 0
        step_back = 0 if outside else out * 0.168
        return (
            (0.052 + offset, 0.141 + offset, -step_in, 0.58, out),
            (0.217 if corner == 1 else 0.206, 0.283, -distance + step_in, 0, -out),
            (0.283, 0.355, step_back, -back, out),
            (0.355, 0.445, distance - step_back, 0, out),
            (0.547 + offset, 0.666 + offset, run, -0.064, out),
        )

    steps = footfalls(False), footfalls(True)
    feet = [_plant(p, sign, *start, steps[sign == out], stance) for sign in (-1, 1)]
    # Lean onto the supporting foot before the other one comes up.
    sway = dip = 0
    for a, b, _, _, lead in steps[0]:
        if a - 0.025 < p < b + 0.016:
            sway += lead * (_pulse(p, a + 0.016, b + 0.01) - _pulse(p, a - 0.025, a + 0.023))
            dip += _pulse(p, a - 0.01, b) ** 2
    return x + 0.024 * sway, y - REACH, feet, sway, dip


def _look(p, corner, out, fresh, idle, rest, twist):
    side = 1 if corner % 2 == 0 else -1
    glance = p + (0.006, -0.024, 0.017, -0.011)[corner] - 0.016 * fresh
    # See the driver in and out. In between, pick up the next task before
    # moving the shoulders. Front and rear men cannot see the same sights.
    scan = (1 - ease(glance, -0.117, -0.012)) - ease(glance, 1.004, 1.111)
    if fresh:
        check = ease(glance, 0.147, 0.202) - ease(glance, 0.271, 0.318)
        look = -out * (0.53 * idle + 0.72 * rest + 0.51 * _pulse(p, 0.461, 0.581))
        look += out * 0.64 * check
        nod = _pulse(glance, 0.356, 0.46) + _pulse(glance, 0.694, 0.752)
    else:
        check = ease(glance, 0.488, 0.544) - ease(glance, 0.627, 0.677)
        look = out * (0.76 * idle + 0.87 * rest - 0.56 * _pulse(p, 0.307, 0.423))
        look -= out * 0.84 * check
        nod = _pulse(glance, 0.398, 0.49) + _pulse(glance, 0.16, 0.251) + 1.62 * check
    yaw = (1 - abs(scan)) * look + side * 1.05 * scan + 0.4 * twist
    pitch = -0.79 + 0.60 * idle + 0.46 * rest - 0.13 * nod + 0.12 * abs(scan)
    return yaw, pitch


def _arrival(p, corner, fresh):
    """The rear pair see the car first. Let the eyes lead the shoulders."""
    if p >= 0:
        return 0, 0, 0
    # The fitters are between the axles and have one hand on the tread.
    # They react later than the men at the ends of the box.
    cue = p + (0.004, -0.017, 0.024, 0.012)[corner] - 0.016 * fresh
    watch = ease(cue, -0.37, -0.276) - ease(cue, -0.21, -0.125)
    coil = ease(cue, -0.288, -0.177) - ease(cue, -0.124, -0.042)
    recoil = _pulse(cue, -0.19, -0.035)
    return watch, coil, recoil


def _departure(p, corner, fresh):
    """The rear removers feel the first blast. The fitters see the tail go by."""
    if p <= 1:
        return 0, 0, 0
    t = 7 * (p - 1)
    # Out by the nose the front removers recoil from the passing wheels.
    # Between the axles the men with empty hands duck a beat later.
    cue = (0.42, 0.51, 0.31, 0.23) if fresh else (0.18, 0.28, 0.06, 0.12)
    u = t - cue[corner]
    peak = (0.79, 0.91, 1.00, 0.86)[corner]
    shield = peak * (ease(u, 0, 0.277) - ease(u, 0.29, 0.742))
    rock = peak * (ease(u, 0.045, 0.31) - ease(u, 0.32, 0.91))
    turn = ease(t, 0.18, 0.98) - ease(u, 1.3, 2.27)
    return shield, rock, turn


def _targets(corner, size, local, flat, fresh, pods):
    """Keep the wheel balanced with one palm while the other hand is free."""
    p = local.phase
    front = corner < 2
    side = 1 if corner % 2 == 0 else -1
    out = side if front else -side
    radius = 0.306 if front else 0.344
    active = max(0.56, p) if fresh else min(0.44, p)
    change = local if p == active else WheelChange(active, jack=local.jack)
    (wx, wy), _, _ = change.positions(front)
    x = side * (wx - (Car.FRONT if front else -Car.REAR))
    run = 0 if fresh else WheelChange.roll_clear(p, corner)
    x += out * run
    y = -wy
    # The crushed tread is closer to the hub on the way off as well as
    # on the apron. Both gloves close on the rubber before the pull.
    grip_radius = radius * (0.67 if flat and not fresh else 1)
    z = grip_radius + change.height

    hx, hy, feet, sway, dip = _route(p, out, corner, fresh, local.handover)
    watch, coil, recoil = _arrival(p, corner, fresh)
    shield, rock, turn_out = _departure(p, corner, fresh)
    tempo = (0.008, -0.018, 0.015, -0.007)[corner]
    breath = sin(tau * p * (1.57 + corner * 0.099) + corner * 1.7 + 2.71 * fresh)
    support = press = weight = prepare = 0
    if fresh:
        # Slide one hand up over the crown as the other leaves the rim.
        # Keep the new tyre steady under the gun before pushing away.
        across = ease(p, 0.72, 0.779)
        backstep = _BACKSTEP[corner]
        release = ease(p, backstep - 0.011, backstep + 0.05)
        # Start unloading the shoulder before the palm lifts. Staggering
        # this with the push off the foot avoids snapping upright.
        if front:
            unload = ease(p, backstep - 0.074, backstep + 0.025)
        else:
            unload = ease(p, backstep - 0.016, backstep + 0.063)
        steady = across * (1 - unload)
        rest = 1 - ease(p + tempo, 0.363, 0.496)
        idle = ease(p, 0.724, 0.852) * (1 - steady)
        brace = _pulse(p, 0.574, 0.658) + 0.78 * _pulse(p, 0.678, 0.747)
        turn = _pulse(p, 0.484, 0.597) - 1.45 * _pulse(p, 0.715, 0.839)
        shift = ease(p + tempo, 0.032, 0.176) - ease(p + tempo, 0.319, 0.469)
        settle = _pulse(p, 0.739, 0.813)
        # Cock the free arm and put the shoulders over the near edge.
        ready = ease(p + tempo, 0.204, 0.293) - ease(p, 0.415, 0.505)
        spring = _pulse(p, 0.735, 0.911)
        if front:
            # Move the inside glove from the rim to the level top of the
            # sidepod. Load that shoulder, then push off into the backstep.
            leave = (0.914, 0.893)[corner]
            support = ease(p, 0.732, 0.807) - ease(p, leave - 0.012, leave + 0.069)
            press = ease(p, 0.749, 0.805) - ease(p, leave, leave + 0.046)
            weight = _pulse(p + tempo * 0.5, 0.793, leave)
            idle *= 1 - support
            spring *= 1 - support
            turn *= 1 - support
            hx -= out * (0.084 * support + 0.034 * weight)
            hy += 0.069 * support + 0.027 * weight
    else:
        # Catch the near shoulder of the stationary tyre, then sweep the
        # hand across the top as the gunner withdraws and the feet follow.
        reach = ease(p, 0.043, (0.124, 0.132, 0.122, 0.114)[corner])
        if local.handover is not None:
            prepare = ease(local.handover, 0.60, 0.79) * (1 - ease(p, 0.092, 0.132))
        across = 1 - ease(p, 0.201, 0.271)
        steady = reach * across
        rest = ease(p + tempo, 0.463, 0.593)
        idle = 1 - ease(p, 0.066, 0.222)
        brace = _pulse(p, 0.219, 0.298) + 0.73 * _pulse(p, 0.389, 0.479)
        turn = _pulse(p, 0.144, 0.254) - _pulse(p, 0.329, 0.439)
        shift = ease(p + tempo, 0.50, 0.653) - ease(p + tempo, 0.905, 1.087)
        settle = _pulse(p, 0.306, 0.381)
        ready = ease(p + tempo, -0.112, -0.016) - ease(p, 0.121, 0.209)
        spring = _pulse(p, 0.517, 0.704)
    # Shift onto a leg, then let the outside shoulder take the weight.
    bias = (0.93, 0.85, 1.06, 0.99)[corner]
    hx += out * (0.022 * shift + 0.014 * rest * breath - 0.025 * brace)
    hx += out * (0.012 if fresh else -0.049) * ready
    hy += 0.021 * settle + 0.019 * rest * breath + 0.044 * ready
    bank = 0.068 * sway + out * (-0.058 * shift + 0.051 * brace - 0.076 * turn)
    bank += out * (0.078 if fresh else -0.1) * ready
    twist = out * (0.174 * turn - 0.094 * settle + (0.109 if fresh else -0.115) * rest)
    twist += 0.048 * sway + 0.035 * breath * idle
    twist += out * (0.145 * ready + (-0.166 if fresh else 0.16) * spring)
    twist += out * (0.091 * support + 0.069 * weight)
    bank -= out * 0.061 * support
    # Load the leg beside the tyre. The two handlers work from opposite
    # sides of the axle, leaving the centre open for the socket.
    toward = out if fresh else -out
    hx += toward * 0.122 * steady
    hy += 0.04 * steady
    # Transfer more weight over the lead boot for the long reach to the
    # crown of the tyre, then across the car when bracing the sidepod.
    hx += out * 0.68 * (1 - size.arm) * press
    hy += 0.52 * (1 - size.arm) * steady
    bank += toward * 0.084 * steady
    twist -= toward * 0.154 * steady
    # Lean over the parked wheel for a look, or draw back from the lane
    # and sink onto the outside boot to make room for the arriving nose.
    hx += out * ((0.025 if fresh else 0.052) * coil - 0.024 * recoil)
    hy += 0.06 * coil if fresh else -0.079 * recoil
    twist += side * (0.091 if fresh else 0.245) * coil
    bank += out * (0.037 if fresh else 0.079) * coil
    # Check the weight on the trailing leg, keeping the planted hand
    # low enough to balance a spent slick or a collapsed carcass.
    hx += side * (0.033 * turn_out - 0.047 * rock)
    hy -= (0.094 if fresh else 0.028) * rock
    twist -= side * ((0.32 if fresh else 0.086) * turn_out - 0.10 * shield)
    bank -= side * (0.065 if fresh else 0.044) * rock
    pelvis = 0.115 * sway - 0.54 * twist
    lean = 0.912 - 0.665 * idle - 0.202 * rest + 0.047 * brace + 0.025 * breath * (idle + rest)
    lean += (0.106 if fresh else 0.268) * ready + 0.112 * spring
    height = 0.669 + 0.192 * idle + 0.086 * rest * bias + 0.032 * settle
    height += -0.038 * brace - 0.027 * dip + 0.008 * breath * (idle + rest)
    height -= (0.049 if fresh else 0.113) * ready + 0.051 * spring
    lean += 0.163 * support + 0.046 * weight
    height -= 0.015 * support + 0.028 * weight
    # The rear fitter keeps the elbow outside the deep rear sidewall.
    lean += (-0.074 if fresh and not front else 0.14) * steady * (1 - support)
    height -= 0.032 * steady
    if fresh:
        lean += 0.063 * coil - 0.035 * recoil
        height += 0.041 * coil
        # The two fitters share a narrow gap. Shift over the leading
        # boot and pull the tyre under the shoulder before lifting it.
        roll = ease(p, 0.207, 0.341) - ease(p, 0.61, 0.664)
        lead = ease(p, 0.388, 0.536) - ease(p, 0.56, 0.638)
        hx += out * 0.101 * lead
        height += 0.049 * roll
        lean -= 0.074 * roll
    else:
        lean += 0.142 * coil - 0.098 * recoil
        lean += 1.3 * (1 - size.arm) * prepare
        height -= 0.089 * coil + 0.025 * recoil
    height -= (0.061 if fresh else 0.083) * rock
    lean += (0.112 * turn_out - 0.135 * shield) if fresh else 0.085 * rock
    if flat and not fresh:
        # The collapsed sidewall puts the tread much closer to the floor.
        low = ease(p, 0.052, 0.132)
        over = _pulse(p, 0.041, 0.151)
        height -= 0.114 * low + 0.032 * _pulse(p, 0.461, 0.655)
        lean += 0.173 * low
        hy += 0.029 * low + 0.036 * over
        hx -= out * 0.029 * over
    for sign, foot in zip((-1, 1), feet, strict=True):
        ankle = foot[:3, 3] + foot[:3, 2] * (0.086 * size.leg)
        d2 = (hx + sign * size.hip * cos(pelvis) - ankle[0]) ** 2 + (
            hy + sign * size.hip * sin(pelvis) - ankle[1]
        ) ** 2
        ankle_height = foot[2, 3] + foot[2, 2] * 0.086
        height = _cap(height, ankle_height + max(0, 0.849**2 - d2 / size.leg**2) ** 0.5)
    hips = (hx, hy, height)
    yaw, pitch = _look(p, corner, out, fresh, idle, rest, twist)
    yaw += side * (0.234 * watch - 0.115 * recoil)
    pitch += (0.136 if fresh else 0.047) * watch - 0.185 * recoil
    yaw -= toward * 0.60 * steady

    if p > 1:
        # Follow the cockpit, then look down at the tyre or across
        # at the other crew members once the car has pulled away.
        t = 7 * (p - 1)
        runout = distance(t)
        along = runout - (Car.FRONT if front else -Car.REAR) - side * hx
        gaze = atan2(along, side * lane_y(runout) - hy)
        track = ease(t, 0.02, 0.52)
        back = ease(t + tempo * 5, 1.55, 2.37) if not fresh else ease(t, 1.92, 3.22)
        aim = -side * min(1.33, gaze) + side * 0.18 * shield
        yaw += track * (aim - yaw)
        yaw += back * ((0.63 * out if fresh else 0.16 * out) - yaw)
        pitch -= 0.24 * shield + (0.17 if fresh else 0.42) * back

    if support:
        # Check the last rear corner before pushing away from the bodywork.
        check = ease(p + tempo, 0.799, 0.857)
        yaw += side * support * (0.28 + 0.89 * check)
        pitch += support * (0.49 * check - 0.087)

    carry = change.tilt(corner)[:3, :3]
    tread = (1 - change.hoist) if fresh else ease(p, 0.44, 0.522)
    hands, wrists = [], []
    for sign in (-1, 1):
        # The outside hand leads around the tyre. On release the fingers
        # clear the sidewall before the arm drops beside the knee.
        outer = sign == out
        if fresh:
            grab = ease(p + tempo, 0.321, 0.406) if outer else 1
            grip = grab * (1 - release) if outer else 1 - ease(p, 0.72, 0.766)
        else:
            grab = ease(p, 0.209, 0.277) if outer else reach
            release = ease(p + tempo, 0.513, 0.609) if outer else 0
            grip = grab * (1 - release)
        angle = 0.47 + 0.55 * tread
        if not fresh and not outer:
            # Roll the spent wheel with the inside palm. Keep hold of
            # the same patch of rubber through the entire push.
            arc_length = WheelChange.runoff[corner]
            angle += (1.46 - 1.02 - arc_length / grip_radius) * tread + run / grip_radius
        elif not outer:
            angle += 0.34 * rest
        # With a tyre upright on the apron the heel of the glove rests
        # on top. Close the grip around the shoulder for a loaded carry.
        parked = 1 - ease(p, 0.516, 0.56) if fresh else tread
        distance_to_palm = grip_radius * 1.026 + 0.028 * size.glove * parked
        edge = 0
        if sign == toward:
            # Reach over the outer shoulder of the tyre, where the elbow
            # clears the sidewall. Only take a full grip when carrying it.
            angle += (2.06 - angle) * across
            crown = ease(p, 0.72, 0.749) if fresh else 1 - ease(p, 0.245, 0.271)
            distance_to_palm += (grip_radius + 0.055 - distance_to_palm) * crown
            edge = (0.108 if front else 0.185) * crown
        rim = carry @ (
            side * sign * distance_to_palm * cos(angle),
            -side * edge,
            distance_to_palm * sin(angle),
        )
        rim = np.array((x + side * rim[0], y + side * rim[1], z + rim[2]))
        free = np.array(
            (
                hx + sign * (0.206 + 0.055 * rest + 0.04 * (not fresh)),
                hy + 0.347 - 0.119 * rest + sign * 0.085 * twist + 0.064 * settle,
                height - 0.039 + 0.105 * settle + 0.045 * sign * sway,
            )
        )
        # Throw the unloaded arm out to arrest the sideways step. The
        # other hand stays on the tyre until the fingers have cleared it.
        free[0] += sign * (0.066 * ready + (0.108 if outer else 0.016) * spring)
        free[1] += 0.135 * ready
        # As the shoulders come over the rim keep the unloaded palm in
        # front of the elbow, ready for the driver to pull away.
        free[1] += 0.135 * spring + 0.125 * steady * outer
        free[2] += 0.116 * ready + (0.187 if outer else 0.124) * spring
        # The fitters bring up the free hand over the tyre. The removers
        # fold their elbows back to clear the nose as it passes.
        if fresh and outer:
            free[0] -= sign * 0.051 * coil
            free[1] += 0.139 * coil + 0.034 * recoil
            free[2] += 0.112 * coil + 0.063 * recoil
        elif not fresh:
            leading = sign == -side
            free[0] -= sign * (0.061 if leading else 0.029) * coil
            free[1] -= 0.119 * recoil
            free[2] += (0.166 if leading else 0.105) * coil + 0.069 * recoil
            if not outer:
                # Bring the open palm forward on the roll-up. Close it on
                # the tread at the same time as on an unqueued stop.
                free[0] += toward * 0.043 * prepare
                free[1] += 0.16 * prepare
                free[2] -= (0.028 + 0.078 * flat) * prepare
            if flat and outer:
                # In a deep crouch, carry the free hand ahead of the knee.
                swing = _pulse(p, 0.142, 0.30) + spring
                free[1] += 0.139 * swing
                free[2] -= 0.065 * swing
        if fresh and outer:
            free[0] -= sign * 0.148 * ready
            if support:
                # Balance through the free elbow while the other hand takes load.
                free[0] += sign * (0.060 * support + 0.037 * weight)
                free[1] -= (0.119 if corner == 0 else 0.077) * support
                free[2] += (0.121 if corner == 1 else -0.067) * support + 0.059 * weight
        if shield and (outer or fresh):
            # One free glove comes up in front of the chest. The other
            # stays on the tread or swings behind the withdrawing hip.
            shield_arm = outer if not fresh else sign == side
            free[0] -= sign * (0.064 if not fresh else 0.112 if shield_arm else 0.051) * shield
            extension = 0.081 if fresh else 0.374
            free[1] += (extension if shield_arm else -0.142) * shield
            lift = 0.329 if fresh else 0.257 - 0.065 * flat
            free[2] += (lift if shield_arm else 0.126) * shield
        if corner == 2 and fresh and outer:
            # Make room for the gunner to fold his signalling arm down.
            free[0] += 0.087 * _pulse(p, 1, 1.10)
        # Only the unloaded arm follows the smaller frame. Keep a firm
        # hold on the full-size wheel throughout the handover.
        if size != crew_rig.STANDARD:
            free[0] = hx + (free[0] - hx) * size.torso[0]
            free[2] *= size.leg
        palm = free + grip * (rim - free)
        arc = sin(pi * grip)
        palm[0] += sign * 0.081 * arc
        palm[2] += 0.078 * arc
        plant = 0 if outer else press
        if plant:
            w, h, nose, radius_edge, inset, *_ = pods or team_for(7).pods
            end = max(0.143, nose - max(0.095, 3 * inset))
            deck = min(end - 0.052, 0.193)
            target = (
                side * (deck - Car.FRONT),
                -w + radius_edge + 0.047,
                h + local.lift + local.settling + 0.057 * size.glove,
            )
            palm += (target - palm) * plant
            palm[2] += 0.077 * sin(pi * plant)
        if fresh and not outer:
            # Reach around the tyre towards the deck in one sweep instead
            # of drawing the hand all the way back to the hip in between.
            palm[1] += 0.15 * _pulse(p, 0.720, 0.787)
        hands.append(palm)
        wrist = (
            sign * (0.13 + 0.21 * tread) * grip,
            -sign * (angle * grip + 0.5 * pi * plant),
            (-0.78 + 0.96 * shield) * (1 - grip - plant) - 0.084 * grip + 0.17 * arc,
        )
        wrists.append(wrist)
    # Tuck the elbows while sharing the hub with the kneeling gunner.
    if fresh:
        # As the fitter rolls the replacement out of its bay, open the
        # elbows above the shoulders of the tyre, especially at the rear.
        open_up = ease(p, 0.53, 0.605)
        tuck = max(ease(p, 0.724, 0.767), tread * (1 - 0.46 * roll - 0.40 * open_up))
    else:
        tuck = 0.88 * (tread + ease(p, 0.018, 0.081) - ease(p, 0.186, 0.254))
    return {
        "hips": hips,
        "lean": lean,
        "yaw": yaw,
        "pitch": pitch,
        "feet": feet,
        "hands": hands,
        "twist": twist,
        "wrists": wrists,
        "tuck": tuck,
        "bank": bank,
        "head_bank": 0.39 * bank - 0.058 * yaw,
        "pelvis": pelvis,
    }


def _reset(corner, fresh, seconds, old, new):
    """Release one set and take a short recovery step as the next car rolls up."""
    # Lead with the hand. Step each boot independently, keeping the other
    # planted. Interpolate the targets before solving for knees and elbows.
    near = corner in (0, 3)
    t = seconds - (0.045, 0.063, 0.0, 0.024)[corner]
    weight = ease(t, 0.058, 0.537)
    reach = ease(t, 0.116 if fresh else 0.0, 0.562 if fresh else 0.423)
    for key in ("lean", "pitch", "yaw", "bank", "head_bank", "twist", "pelvis", "tuck"):
        new[key] = old[key] + weight * (new[key] - old[key])
    for key, amount in (("hips", weight), ("hands", reach), ("wrists", reach)):
        new[key] = np.asarray(old[key]) * (1 - amount) + np.asarray(new[key]) * amount
    new["hips"][2] -= 0.034 * sin(pi * weight)
    new["hands"][int(not near), 2] += 0.11 * sin(pi * reach)
    for i, (a, b) in enumerate(zip(old["feet"], new["feet"], strict=True)):
        start = 0.035 if i == near else 0.285
        if fresh:
            start += 0.064
        if t <= start:
            new["feet"][i] = a
            continue
        if t >= start + 0.25:
            continue
        u = ease(t, start, start + 0.25)
        swing = sin(pi * u)
        xy = a[:2, 3] + (b[:2, 3] - a[:2, 3]) * u
        yaw = (1 - u) * atan2(a[1, 0], a[0, 0]) + u * atan2(b[1, 0], b[0, 0])
        a_heel = atan2(-a[2, 1], a[2, 2])
        b_heel = atan2(-b[2, 1], b[2, 2])
        heel = (1 - u) * a_heel + u * b_heel + 0.112 * swing
        a_rise = a[2, 3] - 0.212 * sin(a_heel)
        b_rise = b[2, 3] - 0.212 * sin(b_heel)
        rise = (1 - u) * a_rise + u * b_rise + 0.034 * swing
        new["feet"][i] = _shoe(*xy, yaw, heel, rise)


def carrier(corner, kit, base, local, flat, fresh, pods=None):
    size = _proportions(kit)
    label = WHEEL_NAMES[corner]
    name = label + (" fitter" if fresh else " remover")
    targets = _targets(corner, size, local, flat, fresh, pods)
    if local.handover is not None and local.handover < 0.67:
        # Complete the trailing step of the previous backpedal.
        finish = WheelChange(1 + min(local.handover / 7, 0.015))
        old = _targets(corner, size, finish, label == local.previous_flat, fresh, pods)
        _reset(corner, fresh, local.handover, old, targets)
    targets["wrists"] = [rotation(*angles)[:3, :3] for angles in targets["wrists"]]
    joints = crew_rig.pose("carrier", size=size, **targets)
    if fresh:
        variant = "fresh_alt" if corner in (1, 3) else "fresh"
    else:
        variant = "alternate" if corner in (0, 3) else None
    yield from _body(name, "carrier", kit, base, joints, variant)
