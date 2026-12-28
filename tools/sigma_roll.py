"""DF-89 launch from the Wren box onto the Adelaide pit lane.

Positions are in the same left-handed, metre-scale frame as sigma_car.
All meshes start in their parked world positions, including suspension and
loaded tyres. The separate quick-release steering wheel goes through
body(t) @ steering(t) once installed.
"""

from functools import lru_cache
from math import atan, atan2, cos, exp, sin, tau

import numpy as np

from downforce.car_mesh import _running_gear
from downforce.driver_1989_mesh import SIGMA_NUMBER, STEERING_RATIO, wheel_turn
from downforce.scene3d import _WHEELS, WHEEL_NAMES, rotation, tyre_half_width
from downforce.vehicle import Car
from downforce.wheel_1989_mesh import pull_rods
from tools.sigma_car import _chassis, _wheels

LAUNCH = 19.8
_RISE, _FALL, _AT_LIMIT = 0.18, 0.35, 3.9
_ACCEL = 16.0 / (_AT_LIMIT - (_RISE + _FALL) / 2)
_BASE = Car.FRONT + Car.REAR
_KINGPIN = Car.HALF_TRACK - tyre_half_width(True, True) - 0.029 - 0.028
_LANE = 4.9
_MERGE = 20.0


def _ramp(t, h):
    """Smoothstep acceleration and its first two integrals."""
    if t <= 0:
        return 0.0, 0.0, 0.0
    if t >= h:
        return 1.0, t - 0.5 * h, 0.5 * t * (t - h) + 0.15 * h**2
    u = t / h
    return (
        u * u * (3 - 2 * u),
        t * u * u * (1 - 0.5 * u),
        t * t * u * u * (0.25 - 0.1 * u),
    )


def _travel(t):
    a, v, s = _ramp(t - LAUNCH, _RISE)
    b, w, d = _ramp(t - LAUNCH - _AT_LIMIT + _FALL, _FALL)
    return _ACCEL * (a - b), _ACCEL * (v - w), _ACCEL * (s - d)


def speed(t):
    """Speed at the rear axle, in m/s."""
    return _travel(t)[1]


def _road(x):
    """Quintic lane change with the rear axle tangent to the path."""
    q = min(1.0, x / _MERGE)
    y = _LANE * q**3 * (10 - 15 * q + 6 * q * q)
    slope = _LANE * 30 * (q * (1 - q)) ** 2 / _MERGE
    bend = _LANE * 60 * q * (1 - q) * (1 - 2 * q) / _MERGE**2
    return y, atan(slope), bend / (1 + slope * slope) ** 1.5


@lru_cache(maxsize=1)
def _odometer():
    # Integrate once in road coordinates. Every rendered frame can then
    # be sampled independently, including subframes for the shutter.
    x = np.linspace(0.0, _MERGE, 4097)
    y, yaw, _ = np.array([_road(v) for v in x]).T
    tracks = [np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]]
    for side in (-1, 1):
        # The front kingpins follow different arcs on the same turn.
        px = x + _BASE * np.cos(yaw) - side * _KINGPIN * np.sin(yaw)
        py = y + _BASE * np.sin(yaw) + side * _KINGPIN * np.cos(yaw)
        tracks.append(np.r_[0.0, np.cumsum(np.hypot(np.diff(px), np.diff(py)))])
    return x, *tracks


def _at(t):
    a, v, distance = _travel(t)
    xs, path, _, _ = _odometer()
    x = np.interp(distance, path, xs) + max(0.0, distance - path[-1])
    y, yaw, curvature = _road(x)
    base = rotation(z=yaw)
    base[:2, 3] = x + Car.REAR * (cos(yaw) - 1), y + Car.REAR * sin(yaw)
    return base, yaw, curvature, a, v, distance


def wheel_angle(t):
    """Steering wheel displacement in radians, positive to driver's right."""
    k = _at(t)[2]
    return STEERING_RATIO * atan(_BASE * k)


def steering(t):
    angle = wheel_angle(t)
    return wheel_turn(angle) if angle else np.eye(4, dtype="f4")


def _rumble(t):
    # Tiny movements through the mounts when the starter engages, the
    # engine catches, the throttle is blipped, and the clutch takes up.
    phase = max(0.0, t - 17.38)
    catch = max(0.0, t - 18.04)
    blip = max(0.0, t - 18.77)
    clutch = max(0.0, t - 19.48)
    pulse = 0.00062 * sin(tau * 9.1 * phase) * exp(-2.6 * phase)
    pulse += 0.00037 * sin(tau * 17.2 * catch) * (1 - exp(-18 * catch))
    pulse += 0.0028 * sin(tau * 6 * catch) * exp(-11 * catch)
    pulse += 0.0011 * sin(tau * 3.1 * blip) * exp(-5 * blip)
    pulse += 0.0012 * sin(tau * 7.0 * clutch) * exp(-12 * clutch)
    return pulse


def _sprung(t, base, k, a, v):
    # Pitch back under acceleration and roll towards the outside of the
    # bend. The tyres remain independent of this sprung chassis movement.
    rise = max(0.0, t - LAUNCH)
    pitch = 0.00122 * a + 0.0015 * sin(tau * 4.4 * rise) * exp(-7 * rise)
    roll = 0.00075 * v * v * k + _rumble(t)
    lean = rotation(y=-pitch, x=roll)
    lean[:3, 3] = Car.CG_HEIGHT * ((0, 0, 1) - lean[:3, 2])
    return base @ lean


def body(t):
    """World matrix for the sprung body, seat, driver and cockpit fittings."""
    base, _, k, a, v, _ = _at(t)
    return _sprung(t, base, k, a, v)


@lru_cache(maxsize=1)
def _assets():
    suspension, *tyres = _wheels()
    hub_end = _running_gear(pull_rods(SIGMA_NUMBER), False)[3]
    fixed = [_chassis()]
    moving, centres = {}, []
    for name, arm, tyre, (x, y, r) in zip(
        WHEEL_NAMES, suspension.reshape(4, -1, 10), tyres, _WHEELS, strict=True
    ):
        fixed.append(arm[hub_end:])
        centre = (x, y, float(tyre[:, 2].max()) - r)
        centres.append(centre)
        # The smooth, uncut shell is axisymmetric except for its fixed
        # contact patch. Only roll the rim, spokes, nut and sidewall ink.
        # Rotating a baked flat spot would cause a hop on every revolution.
        tris = tyre.reshape(-1, 3, 10)
        radius = np.hypot(tris[:, :, 0] - x, tris[:, :, 2] - centre[2])
        rim = radius.max(axis=1) < 0.175
        ink = tris[:, 0, 6] > 0.925
        turn = ink | rim
        shell = tris[~turn].reshape(-1, 10)
        moving[name + " upright"] = np.concatenate((arm[:hub_end], shell))
        moving[name + " wheel"] = tris[turn].reshape(-1, 10)
    result = {"body": np.concatenate(fixed), **moving}
    for mesh in result.values():
        mesh.setflags(write=False)
    return result, centres


def parts():
    """Nine non-indexed xyz/normal/sRGB/gloss meshes in parked coordinates."""
    return _assets()[0].copy()


def _pivot(axes, point):
    axes[:3, 3] = point - axes[:3, :3] @ point
    return axes


def matrices(t):
    """Absolute, rigid world transforms keyed in the same order as parts()."""
    base, yaw, k, a, v, distance = _at(t)
    out = {"body": _sprung(t, base, k, a, v)}
    centres = _assets()[1]
    _, path, left, right = _odometer()
    for i, (name, centre) in enumerate(zip(WHEEL_NAMES, centres, strict=True)):
        x, y, r = centre
        if i < 2:
            # Steer around the wishbone joint. The hub moves through
            # a short additional arc from kingpin offset (scrub radius).
            arm = _KINGPIN if y > 0 else -_KINGPIN
            steer = atan2(_BASE * k, 1 - arm * k)
            upright = base @ _pivot(rotation(z=steer), (x, arm, r))
            travelled = np.interp(distance, path, right if y > 0 else left)
            travelled += max(0.0, distance - path[-1]) - (y - arm) * (yaw + steer)
        else:
            upright = base
            travelled = distance - y * yaw
        out[name + " upright"] = upright
        out[name + " wheel"] = upright @ _pivot(rotation(y=travelled / r), centre)
    return out
