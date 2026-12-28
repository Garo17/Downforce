"""Single-stroke rear jack for the gap between the DF-89's diffuser strakes."""

from functools import lru_cache
from math import atan, cos, pi, sin

from . import crew_rig
from .car_mesh import _Mesh
from .crew_motion import Part, _at, _body, _pivot, _point, _proportions, ease
from .crew_tools import _ALLOY, _DARK, _RED, _RUBBER, _STEEL
from .front_jack import _stride, _sweep
from .human_mesh import move

# The floor slopes up from 102 mm at x = -1.32 to 161 mm at the trailing edge.
CONTACT = -1.55
SLOPE = 0.059 / 0.29
HEIGHT = 0.102 - (CONTACT + 1.32) * SLOPE
PIVOT = (0, -0.46, 0.115)
GRIP = (0, -0.785, 0.955)
READY = -0.126
_REACH = -_point(_pivot(PIVOT, READY), GRIP)[1]
_STANCE = ((-2.68, -1.19, -0.88), (-2.29, -1.56, -1.15))
_STEPS = (
    (-0.126, -0.094, 1, (-2.02, -1.55, -1.08)),
    (-0.094, -0.065, 0, (-1.965, -1.25, -0.79)),
    (-0.065, -0.036, 1, (-1.055, -1.59, -0.54)),
    (-0.036, -0.006, 0, (-0.591, -1.31, -0.08)),
    (-0.006, 0.023, 1, (0.24, -1.66, -0.32)),
    (0.023, 0.046, 0, (-0.345, -1.38, 0.28)),
    # The leading boot opens with the handle as soon as the saddle is free.
    (0.947, 0.980, 0, (-0.69, -1.53, 0.44)),
    (0.980, 1.009, 1, (-0.82, -1.63, -0.38)),
    (1.009, 1.040, 0, (-1.89, -1.31, -0.51)),
    (1.040, 1.068, 1, (-1.86, -1.59, -0.82)),
    (1.068, 1.094, 0, (-2.61, -1.19, -0.91)),
    (1.094, 1.138, 1, (-2.24, -1.56, -1.15)),
)
# With a second car behind us, shuffle across the short gap and return
# over the same four footprints.
_WORKING = (_STEPS[5][3], _STEPS[4][3])
_SHUFFLE = (
    (0.0, 0.216, 0, (-0.784, -1.47, 0.36)),
    (0.216, 0.479, 1, (-0.634, -1.63, -0.08)),
    (0.479, 0.722, 0, (-1.59, -1.45, 0.37)),
    (0.722, 1.00, 1, (-1.22, -1.62, -0.21)),
)


@lru_cache(maxsize=1)
def _jack():
    def shaft(t):
        return tuple(a + (b - a) * t for a, b in zip(PIVOT, GRIP, strict=True))

    trolley, lever, saddle = _Mesh(), _Mesh(), _Mesh()
    trolley.box((0, -0.218, 0.047), (0.16, 0.548, 0.046), _DARK)
    trolley.box((0, -0.445, 0.094), (0.152, 0.124, 0.092), _RED)
    trolley.rod((0, 0, 0.04), (0, 0, 0.11), 0.055, _RED, n=12, caps=True)
    trolley.rod((0, -0.41, 0.101), (0, 0, 0.067), 0.027, _STEEL, n=8)
    for side in (-1, 1):
        x = side * 0.082
        trolley.box((x, -0.224, 0.071), (0.019, 0.548, 0.054), _RED)
        for y, radius in ((-0.048, 0.043), (-0.438, 0.052)):
            for start, end, r, colour in (
                (0.091, 0.121, radius, _RUBBER),
                (0.120, 0.124, radius * 0.68, _ALLOY),
                (0.124, 0.128, 0.012, _DARK),
            ):
                trolley.rod(
                    (side * start, y, radius), (side * end, y, radius), r, colour, n=12, caps=True
                )
        # The rear bar has a long bare shaft and triangulated stays at
        # the fulcrum. Keep the narrow ends inside the diffuser strakes.
        lever.rod((side * 0.099, *PIVOT[1:]), shaft(0.42), 0.012, _ALLOY, n=8)
        lever.rod(
            (side * 0.06, *GRIP[1:]), (side * 0.182, *GRIP[1:]), 0.025, _RUBBER, n=10, caps=True
        )
    lever.rod((-0.106, *PIVOT[1:]), (0.106, *PIVOT[1:]), 0.022, _ALLOY, n=10, caps=True)
    lever.rod(PIVOT, GRIP, 0.018, _ALLOY, n=10)
    lever.rod(shaft(0.39), shaft(0.45), 0.024, _STEEL, n=10, caps=True)
    lever.rod((-0.14, *GRIP[1:]), (0.14, *GRIP[1:]), 0.018, _STEEL, n=10)
    saddle.rod((0, 0, 0.043), (0, 0, HEIGHT - 0.012), 0.038, _ALLOY, n=12, caps=True)
    # Pitch the rubber shoe to sit flush against the diffuser ramp.
    rubber = _Mesh()
    rubber.box((0, 0, -0.013), (0.164, 0.08, 0.026), _RUBBER)
    saddle.vertices.extend(
        move(rubber.finish(), (0, 0, HEIGHT), _at(0, 0, pitch=-atan(SLOPE))[:3, :3])
    )
    return trolley.finish(), lever.finish(), saddle.finish()


def rear_jack(kit, change):
    """Cross behind the rear wing, turn the trolley, then roll the saddle under."""
    size = _proportions(kit)
    # Locally +Y points along the car, -X towards the right-hand verge.
    base = _at(CONTACT, 0, yaw=-pi / 2)
    p = change.jack
    # Keep the trolley out of the path of the second nose. Start the
    # sidestep on the previous release so both visits agree at time zero.
    double = change.handover is not None and change.handover < 0.94
    t = change.handover if double else (p - 1) * 7
    reset = double or (change.next_car and p > 0.929)
    if double:
        p = max(0.0, p)
    cross = _sweep((p + 0.085) / 0.119)
    push = ease(p, 0, 0.051) - ease(p, 0.929, 0.978)
    leave = ease(p, 0.951, 1.129)
    yaw = -pi / 2 * (1 - ease(p, -0.035, 0.026)) - 1.46 * ease(p, 0.954, 1.056)
    down = change.lift / 0.055
    # Swing around the handle, keeping the saddle behind the moving car.
    offset = -2.22 * (1 - cross) - 2.17 * leave
    sidestep = shunt = 0
    if reset:
        stride = min(1, max(0, (t + 0.40) / 0.485), max(0, (0.887 - t) / 0.35))
        sidestep = _sweep(stride)
        cross, leave = 1.0, 0.0
        # Pivot clear of the spent rear slick, then give the second
        # car's rear wing some room before feeding the saddle back in.
        yaw = -1.16 * sidestep * (1 - ease(t, -0.018, 0.199))
        offset = -1.43 * sidestep
        push = 1 - ease(t, -0.497, -0.225) + ease(t, 0.749, 0.887)
        shunt = 0.36 * (ease(t, 0.30, 0.56) - ease(t, 0.662, 0.887))
        feet = _stride(stride, _WORKING, _SHUFFLE)
    else:
        feet = _stride(p, _STANCE, _STEPS)
    pad = _at(offset - _REACH * sin(yaw),
              -_REACH * (1 - cos(yaw)) - 0.445 * (1 - push) - shunt, yaw=yaw)
    lever = pad @ _pivot(PIVOT, READY + 0.64 * down)
    hands = [_point(lever, (s * 0.115, *GRIP[1:])) for s in (-1, 1)]
    # Shift over the bar before pressing. The locked trolley carries the
    # load while the operator checks both hubs and looks up for the signal.
    press = ease(p, 0.036, 0.095) - ease(p, 0.91, 0.945)
    settle = ease(p, 0.104, 0.193) - ease(p, 0.825, 0.891)
    near = ease(p, 0.163, 0.253) - ease(p, 0.38, 0.452)
    far = ease(p, 0.513, 0.598) - ease(p, 0.733, 0.815)
    check = ease(p, 0.785, 0.868) - ease(p, 0.899, 0.955)
    glance = near - far + 0.7 * check
    breath = settle * sin(2 * pi * (2.12 * p - 0.23))
    approach = 1 - ease(p, -0.267, -0.098)
    ready = ease(p, -0.495, -0.354) - ease(p, -0.25, -0.124)
    # Compress into the first stride, then check the trolley's momentum
    # with a bent knee as the saddle reaches the diffuser.
    launch = sin(pi * ease(p, -0.19, -0.045))
    catch = sin(pi * ease(p, -0.016, 0.079))
    stroke = sin(pi * ease(p, 0.046, 0.136))
    preload = sin(pi * ease(p, 0.842, 0.944))
    withdraw = sin(pi * ease(p, 0.923, 1.046))
    if reset:
        withdraw = sin(pi * ease(t, -0.539, -0.015))
        catch *= ease(t, 0.44, 0.78)
    # Turn the chin into the raised shoulder as the clutch bites. Keep
    # both hands on the lever and absorb the flinch through the knees.
    blast = sin(pi * ease(p, 1.001, 1.066))
    duck = sin(pi * ease(p, 1.008, 1.082))
    shift = 0.049 * glance + 0.027 * sin(pi * push)
    shift += 0.038 * ready + 0.039 * duck
    # The rear operator sits low and wide behind the wing, with the
    # handle between the knees. Follow the bar back up on release.
    height = 0.82 - 0.111 * press - 0.094 * down + 0.026 * settle + 0.007 * breath
    height += 0.031 * approach - 0.016 * ready
    height -= 0.148 * sin(pi * cross) + 0.102 * sin(pi * leave)
    height -= 0.072 * launch + 0.066 * catch + 0.032 * stroke
    height -= 0.42 * (1 - size.leg) * (launch + sin(pi * cross))
    height -= 0.046 * preload + 0.053 * withdraw + 0.075 * duck
    # Turn with the transverse handle when the trolley runs along the
    # verge. Keep the inside wrist ahead of its elbow through the turn.
    across = 1 - ease(p, -0.067, 0.03) + ease(p, 0.943, 1.094)
    if reset:
        across = -0.36 * yaw
        height -= 0.19 * sin(pi * sidestep) + 0.045 * sidestep
    # The shorter operator works nearer the bar, clear of a queued nose.
    tuck = 0.40 * (1 - size.leg) * (ease(p, 0.10, 0.16) - ease(p, 0.915, 0.961))
    hips = (
        offset - shift - 0.305 * across,
        -1.55 - 0.09 * down + 0.024 * settle - 0.115 * duck + 0.19 * across - 0.80 * shunt + tuck,
        height - 0.032 * across,
    )
    # Pick up the rear wing, then look down the fast lane as it pulls away.
    watch = ease(p, 1.022, 1.104)
    track = ease(p, 1.114, 1.395)
    look = -1.31 * (1 - cross) + 0.50 * glance - 0.50 * watch + 0.56 * track
    look += -0.70 * approach - 0.18 * ready + 0.37 * blast
    nod = 0.19 * abs(glance) + 0.20 * check + 0.22 * watch
    nod += 0.21 * approach - 0.18 * sin(pi * ease(p, -0.092, 0.05)) * (
        ease(t, 0.44, 0.78) if reset else 1
    )
    look -= 1.09 * sidestep
    nod += -0.27 * blast + 0.065 * track
    lean = 0.37 + 0.19 * push + 0.259 * press - 0.212 * down - 0.053 * settle - 0.018 * breath
    lean += 0.084 * launch + 0.095 * catch + 0.042 * stroke + 0.064 * withdraw
    lean -= 0.143 * duck + 0.045 * track
    joints = crew_rig.pose(
        "jack",
        hips,
        lean,
        look,
        -0.33 - 0.34 * press + nod,
        feet,
        hands,
        size=size,
        twist=0.74 * yaw
        + 0.152 * glance
        - 0.24 * watch
        - 0.13 * approach
        - 0.27 * sidestep
        + 0.11 * blast
        + 0.15 * track,
        bank=0.12 * launch
        - 0.091 * catch
        - 0.072 * glance
        - 0.11 * sin(2 * pi * leave)
        - 0.089 * duck,
        head_bank=-0.053 * launch + 0.037 * glance + 0.054 * withdraw - 0.155 * blast,
        pelvis=-0.16 * sin(pi * cross) + 0.157 * sin(pi * leave) - 0.86 * across,
    )
    yield from _body("Rear jack", "jack", kit, base, joints, variant="alternate")
    trolley, handle, saddle = _jack()
    yield Part("Rear jack/Trolley", ("rear trolley",), trolley, base @ pad)
    yield Part("Rear jack/Lever", ("rear lever",), handle, base @ lever)
    yield Part("Rear jack/Saddle", ("rear saddle",), saddle, base @ pad @ _at(0, 0, change.lift))
