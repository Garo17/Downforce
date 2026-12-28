"""Wheel-gun choreography in each worker's local frame, +Y towards the hub."""

from math import atan2, pi, sin, sqrt, tau

import numpy as np

from . import crew_rig, pit_jam, pit_lines
from .crew_mesh import SOCKET
from .crew_motion import (
    _LOOSEN,
    _TIGHTEN,
    Part,
    _at,
    _body,
    _point,
    _proportions,
    _shoe,
    _tools,
    ease,
)
from .pit_approach import distance, lane_y
from .scene3d import WHEEL_NAMES, rotation, tyre_half_width
from .vehicle import Car

# The right toe and knee stay put as the mechanic leans into the socket.
_ANKLE = _point(_shoe(0.155, -0.23, -0.08, 1.16), (0, 0, 0.086))
_KNEE_X = _ANKLE[0]
_KNEE_Y = _ANKLE[1] + sqrt(crew_rig.SHIN**2 - (_ANKLE[2] - 0.103) ** 2)


def _impact(p, start, tightening):
    """Take the breakaway load early and the seating load late in a burst."""
    u = (p - start) / 0.047
    if not 0 < u < 1:
        return 0, 0
    # The heavy gun rolls in the hands under load. Only a small part
    # of the hammer vibration gets through to the operator's shoulders.
    t = u if tightening else 1 - u
    load = ease(t, 0.27, 0.73) * (1 - ease(t, 0.79, 1))
    chatter = sin(tau * (4.5 * t - 0.8 * t * t))
    return load * (0.097 + 0.023 * chatter), load * (0.009 + 0.006 * chatter)


def _stance(corner, p, glance, loose, tight, cleared, sign, depth, drive, done, size):
    """Transfer weight over one planted boot, then bring the other through."""
    ready = (-0.171, -0.175, -0.196, -0.204)[corner]
    # Follow different routes on the way in and out. Each interval runs
    # from its first weight transfer to the second foot touching down.
    # Start drawing the front boot back just before the final hammer
    # blow on the two corners where the remover crosses that foot.
    lead = (0, 0.019, 0.012, 0)[corner]
    # At the left rear, take the weight off the back foot as the fitter
    # corrects. The gun itself stays back until the wheel is on line.
    approach = (0.682, 0.681, 0.705, 0.686)[corner]
    plant = tight - (0.004, 0.012, 0.004, 0.006)[corner]
    intervals = (
        (ready, ready + (0.136, 0.127, 0.129, 0.138)[corner], -1, 0.56, 0),
        (loose + 0.047, (0.316, 0.304, 0.312, 0.304)[corner], 1, 0.605, lead),
        (approach, plant, -1, 0.60, 0),
        (cleared, cleared + (0.142, 0.136, 0.131, 0.129)[corner], 1, 0.54, 0),
    )
    stand = left = right = 1
    for start, stop, direction, split, lead in intervals:
        if p < start - lead:
            break
        if p >= stop:
            stand = left = right = int(direction > 0)
            continue
        stride = (p - start) / (stop - start)
        if direction < 0:
            stride = 1 - stride
        stand = ease(stride, 0, 1)
        left = ease(stride, -lead / (stop - start), split)
        right = ease(stride, split, 1)
        break

    crossing = sin(pi * stand)
    load = sin(pi * left)
    push = sin(pi * right)
    # Dodge the remover on the way back and the fitter on the way in.
    clear = ease(p, loose, loose + 0.047) - 2 * ease(p, 0.46, 0.57) + ease(p, tight, cleared)
    sidestep = sign * 0.158 * crossing * clear
    # Leave the forward boot a short lunge from the hub. Pull it clear of
    # the departing tyre first, settling the heel underneath a bent knee.
    # Fan the lead foot out beside the wheel. The widest stances leave
    # room for a tyre handler to cross in front of the boot.
    spread = (0.032, 0.081, 0.069, 0.052)[corner] * (1 - left)
    feet = (
        _shoe(
            -0.238 + sidestep * load - spread,
            -depth + 0.33 - 1.23 * left + 0.106 * left**3 - 0.7 * spread,
            0.23 - 0.105 * left + 2.6 * spread,
            heel=0.27 * load,
            rise=0.081 * load,
        ),
        _shoe(
            0.155 + sidestep * push,
            -depth - 0.23 - 0.817 * right,
            -0.08 - 0.15 * right,
            1.16 * (1 - right),
            0.079 * push,
        ),
    )
    # Pivot at the kneepad, keeping the thigh length as the hips move.
    brace = 0.017 * drive - 0.02 * done
    # Work around the handler bracing the tyre. The open side changes
    # between removal and installation, but the right knee stays put.
    free_side = sign * (1 - 2 * ease(p, 0.32, 0.64))
    lateral = (-0.017 + 0.043 * free_side) * drive + 0.023 * done
    # Measure the offsets in leg lengths about the planted boot. The foot
    # stays on its mark even when the shin and kneepad are smaller.
    dx = (lateral + size.hip - 0.155) / size.leg + 0.155 - _KNEE_X
    dy = (brace + 0.23) / size.leg - 0.23 - _KNEE_Y
    seat = 0.103 + sqrt(crew_rig.THIGH**2 - dx**2 - dy**2)
    # Absorb the first retreat, then watch the new wheel come off the apron
    # over the opposite shoulder. Drop onto the lead leg before pushing in.
    exchange = ease(glance, 0.224, 0.304) - ease(p, approach, plant)
    weight = ease(glance, 0.355, 0.505) - ease(p, approach - 0.068, plant)
    catch = sin(pi * ease(glance, 0.278, 0.386))
    load_up = ease(p, approach - 0.129, approach - 0.016) - ease(p, approach, plant)
    crouch = (0.59, 0.73, 0.61, 0.47)[corner]
    guard = exchange * (crouch + 0.26 * catch + 0.37 * load_up)
    # Sink onto the left leg under braking, just ahead of the right boot
    # coming through. The two rears see the nose pass their marks first.
    lead_in = p - ready
    brace_in = ease(lead_in, -0.126, -0.012) - ease(lead_in, 0, 0.081)
    guard += (0.49, 0.38, 0.44, 0.54)[corner] * brace_in
    hx = lateral * (1 - stand) + sidestep + 0.044 * load * ease(stand, 0, 0.08) - 0.051 * push
    hx += sign * stand * (0.045 - 0.101 * weight) - 0.043 * brace_in
    hy = -depth + brace * (1 - stand) - stand * (0.949 - 0.037 * load_up)
    hy += 0.041 * brace_in
    hz = seat + (0.846 - 0.173 * guard - seat) * stand - 0.036 * crossing
    return feet, (hx, hy, hz), stand, sidestep, guard * stand


def _gun(corner, kit, base, change, vintage, flat):
    size = _proportions(kit)
    p = change.phase
    front = corner < 2
    name = WHEEL_NAMES[corner] + " gun"
    loose, tight = _LOOSEN[corner], _TIGHTEN[corner]
    jam = pit_jam.at_corner(change.jam, corner)
    if jam:
        # Keep the lead knee planted until this socket is free.
        p = loose
    side = 1 if corner % 2 == 0 else -1
    sign = -side if front else side
    width = tyre_half_width(front, vintage)
    radius = 0.306 if front else 0.344
    nut = Car.HALF_TRACK + width * (0.91 if vintage else 0.96)
    depth = nut + SOCKET[1]
    dz = 0.33 * radius * (1 - ease(p, 0.36, 0.64)) if flat else 0

    # Seat on the first mark, pull the socket straight off and sight the
    # fresh rim before reaching forward for the second mark.
    # Present the gun as the car stops, hold short while the jack rises,
    # then close the last span to the nut just before the first impact.
    glance = p + (0.006, -0.019, 0.021, -0.011)[corner]
    # Settle all four sockets as the lift finishes, even at the corners
    # where the gunner waits a beat before squeezing the trigger.
    seat = min(0.128, loose - 0.008)
    drive = 0.31 * ease(glance, -0.068, 0.037) + 0.69 * ease(p, 0.024, seat)
    drive -= ease(p, loose + 0.047, 0.277)
    aim = (0.73, 0.705, 0.747, 0.722)[corner]
    # Pull the tool towards the belt straight after the last hammer blow.
    # The front pair have already tucked it in when the rears signal.
    stow = ease(p, tight + 0.047, tight + (0.124, 0.119, 0.140, 0.143)[corner])
    drive += ease(p, aim, tight - 0.004) - stow
    cleared = (1.158, 1.174, 1.116, 1.132)[corner]
    signal = change.corner_signal(corner)
    done = ease(p, signal, signal + (0.071, 0.065, 0.063, 0.070)[corner])
    lower = 0 if change.next_car else ease(p, cleared - 0.117, cleared)
    done -= lower
    # On a double stop the kneepad stays down. Keep the previous all-clear
    # until the departing car passes, then bring the hand back to the barrel.
    passing = 0
    signal_phase = p
    if change.handover is not None and change.handover < 0.72:
        t = change.handover
        signal_phase = 1 + t / 7
        delay = (0.129, 0.118, 0.018, 0.035)[corner]
        lower = ease(t, delay, delay + 0.487)
        done = 1 - lower
        drive *= ease(t, 0.42, 0.72)
        passing = 1 - ease(t, 0.05 + delay, 0.54 + delay)
    feet, hips, stand, sidestep, guard = _stance(
        corner, p, glance, loose, tight, cleared, sign, depth, drive, done, size
    )

    # Look ahead of the hands, across the passing wheels, then towards
    # the chief. The rear pair pick up the departing car first.
    follow = (
        ease(glance, 0.224, 0.343) - 2 * ease(glance, 0.389, 0.467) + ease(glance, 0.535, 0.659)
    )
    track = 1 - ease(glance, -0.235, -0.01) - ease(glance, 1.04, 1.228)
    look = ease(p, signal - 0.017, signal + 0.049) - ease(p, 1.005, 1.111)
    look += passing
    track *= 1 - passing
    # The left rear sees the failed seating. Pull the muzzle clear, dip
    # to sight the pegs past the fitter's shoulder, then drive in.
    retry = 0
    if corner == 2:
        retry = ease(p, 0.674, 0.712) - ease(p, 0.727, 0.779)
    # From the opposite front, check the delayed corner across the car
    # before returning attention to the release board.
    check = sin(pi * ease(p, 0.845, 0.942)) if corner == 1 else 0
    settle = sin(pi * ease(glance, 0.288, 0.385))
    # Turn the socket back towards the fresh wheel before the feet follow.
    sight = stand * ease(glance, 0.453, 0.581)
    # Carry the air inlet above the thighs. Where the right knee crosses
    # below the barrel, bring the gun further in towards the centreline.
    sweep = 0.243 if sign > 0 else 0.147
    cradle = (0.068, -0.029, 0.014, -0.051)[corner] * guard
    off = ease(p, loose, loose + 0.047)
    on = ease(p, tight, tight + 0.047)
    lean = 0.40 + 0.43 * drive - 0.23 * stand + 1.30 * dz * drive
    lean += 0.051 * settle - 0.084 * done + 0.355 * guard + 0.042 * retry
    lean += 0.014 * sin(pi * off) + 0.021 * sin(pi * on)
    if front and change.handover is not None:
        # Bring the support shoulder over the lower socket while the
        # queued car is still rising, especially on a collapsed tyre.
        dip = ease(p, 0.039, 0.104) - ease(p, 0.132, 0.182)
        lean += ((0.085 * corner) + (0.045 + 0.010 * corner) * flat) * dip
    # The chief is far to the right of the near pair, ahead of the others.
    chief = (-1.24, 0.59, -1.36, 0.97)[corner]
    yaw = sign * (0.59 * follow - 0.097 * stand) + side * 1.12 * track
    yaw += chief * look - 0.36 * retry - 0.64 * check
    head = -0.35 - 0.26 * drive + 0.104 * stand + 0.331 * look + 0.123 * abs(track)
    head -= 0.128 * guard + 0.139 * retry - 0.218 * check
    twist = sign * (-0.31 * stand + 0.18 * follow + 0.18 * sight) + 0.36 * chief * done
    twist -= 0.155 * retry
    # Take the torque through the shoulder, reversing it on the second
    # stroke. Follow the gun back with the elbow before showing the fist.
    undo, breakaway = _impact(p, loose, False)
    seat_load, clamp = _impact(p, tight, True)
    torque = sin(pi * (1 - (1 - off) ** 2)) - sin(pi * on**2)
    twist += 0.09 * torque
    if p < 0:
        # Follow the incoming axle until the socket takes over. The rear
        # pair turn their shoulders too, keeping the neck in range.
        x = distance(7 * p)
        sightline = atan2(-x, side * lane_y(x) - Car.HALF_TRACK - hips[1])
        focus = 1 - ease(p, -0.038, 0)
        yaw += focus * (side * (0.83, 0.79, 0.85, 0.81)[corner] * sightline - yaw)
        twist += side * (0.073 if front else 0.271) * sightline * stand
        head += focus * (0.07 * stand - 0.091 * (1 - stand))

    # The rear pair are nearest the exhaust. The fronts tuck back as the
    # rear tyre passes, without moving the knee or dropping the all-clear.
    duck = catch = 0
    if p > 1:
        t = (p - 1) * 7
        u = t - (0.38, 0.47, 0.09, 0.15)[corner]
        duck = (0.82, 0.78, 1.0, 0.95)[corner] * (ease(u, 0, 0.21) - ease(u, 0.23, 0.61))
        catch = ease(u, 0.038, 0.32) - ease(u, 0.34, 0.72)
        # Sight along the departing wheel until the driver clears the
        # lane, then glance at the tool as the shoulders come round.
        x = distance(t)
        target = atan2(x, side * lane_y(x) - Car.HALF_TRACK - hips[1])
        watch = ease(t, 0.05, 0.57)
        reset = ease(t, 1.96 + 0.12 * corner, 2.99 + 0.14 * corner)
        yaw += watch * (-side * min(target, 1.27) - yaw)
        yaw += reset * (sign * 0.12 - yaw)
        twist -= side * 0.14 * watch * (1 - reset)
        lean -= 0.124 * duck - 0.064 * reset
        head -= 0.226 * duck + 0.39 * reset

    # Recoil is about the socket axis. The tip stays seated on the nut.
    recoil = undo - seat_load
    kick = breakaway + clamp
    free = 1 - drive
    # Carry the wrench in front of the rib cage. Let the nose lower as
    # the worker rises, leaving the elbows bent under the weight.
    carry = stand * free
    # The near-side front fitter rolls across the line of the socket.
    # Draw it back over the lead boot, then push out as the bay clears.
    clear = sin(pi * ease(p, 0.489, 0.686)) if corner == 1 else 0
    cradle_y = 0.20 * carry + 0.087 * guard - 0.143 * clear
    tool = _at(
        sign * (0.304 * stand - 0.042 * follow - sweep * sight) * free
        + sidestep * (1 - drive**2)
        - 0.083 * done
        - 0.008 * retry,
        -nut - 0.34 * free - 1.10 * stand - 0.041 * settle + cradle_y - 0.092 * retry,
        radius
        + 0.055
        - dz * drive
        + 0.19 * free**2
        + 0.515 * stand
        - 0.105 * carry
        - 0.037 * settle
        - 0.144 * guard
        + cradle
        - 0.12 * retry,
        -sign * (0.67 * stand - 0.14 * follow - 0.41 * sight) * free + 0.20 * done,
        -0.32 * free**2 - 0.064 * settle + 0.138 * sight - 0.21 * retry,
    ) @ rotation(y=recoil + 0.18 * sign * stand + 2.1 * cradle, x=kick, z=kick * 0.4)
    # Take the gun back towards the belt before taking the second grip.
    tool[1, 3] += 0.073 * done - 0.051 * catch
    tool[2, 3] += 0.096 * catch
    if change.handover is not None and change.handover < 1.05:
        # On a back-to-back stop the first nut can break loose as the
        # saddle reaches full height. Follow the hub through the stroke.
        tool[2, 3] += (change.lift - 0.055) * drive
    hands = [_point(tool, a) for a in ((-0.028, -0.277, -0.084), (0.02, -0.14, -0.055))]
    # Release the support grip, lead with the elbow and settle into a
    # visible all-clear. Leave the trigger hand on the gun.
    arc = sin(pi * done)
    # Vary the reach and wrist at the top of the signal. Keep the hand
    # visible above the car while the chief checks the other corners.
    x, reach, high = (
        (0.528, 0.179, 1.432),
        (0.287, 0.368, 1.501),
        (0.439, 0.237, 1.456),
        (0.315, 0.316, 1.471),
    )[corner]
    raised = (x * size.arm, -depth + reach - 0.097 * duck, (high - 0.044 * duck) * size.leg)
    hands[1] += done * (np.array(raised) - hands[1])
    hands[1][0] += (0.124 - 0.11 * lower) * arc
    # Arc around the chin on the way back to the forward grip.
    hands[1][1] += (0.219 - 0.008 * lower) * arc
    hands[1][2] += 0.047 * sin(pi * ease(signal_phase, signal + 0.034, signal + 0.092))
    bank = 0.053 * drive + 0.40 * sidestep + 0.04 * sign * follow - 0.131 * retry
    bank += 0.072 * torque - 0.139 * done
    if jam:
        tool, hands, lean, yaw, head, twist = pit_jam.attempt(
            jam, tool, size, lean, yaw, head, twist
        )
    joints = crew_rig.pose(
        "gun",
        hips,
        lean,
        yaw,
        head,
        feet,
        hands,
        size=size,
        twist=twist,
        bank=bank,
        head_bank=0.029 * drive + 0.052 * sign * follow - 0.057 * side * look,
        pelvis=1.26 * sidestep,
        tuck=0.53 * sin(pi * stand),
        kneel=1 - ease(stand, 0, 0.17),
        wrists=(
            (tool @ rotation(z=-0.34, y=-0.29, x=0.22))[:3, :3],
            (tool @ rotation(y=0.73 - 0.46 * done, x=0.27 + done * 1.42))[:3, :3],
        ),
    )
    yield from _body(name, "gun", kit, base, joints, "alternate" if corner in (1, 2) else None)
    guns, sleeve, hose, _, _ = _tools()
    gun = base @ tool
    mount = gun @ _at(0, -SOCKET[1], -radius - 0.055)
    yield Part(name + "/Wrench", ("equipment", "gun", front), guns[int(front)], mount)
    if jam and pit_jam.swapped(jam):
        yield pit_jam.sleeve(name, gun)
    spin = tau * 2 * (on - off)
    yield Part(name + "/Socket", ("socket",), sleeve, gun @ rotation(y=spin))
    outlet = _point(tool, (0, -0.285, -0.165))
    links = pit_lines.hose_links(outlet, corner, p, stand, joints, retry)
    for i, link in enumerate(links):
        yield Part(f"{name}/Hose {i:02}", ("hose link",), hose, base @ link)
