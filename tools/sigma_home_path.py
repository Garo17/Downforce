"""Brake and turn into Wren's Adelaide garage. The rear axle follows the spline."""

from functools import lru_cache
from math import atan, atan2, cos, exp, pi, sin, tau

import numpy as np

from downforce.driver_1989_mesh import STEERING_RATIO, wheel_turn
from downforce.scene3d import WHEEL_NAMES, rotation
from downforce.vehicle import Car
from tools.sigma_entry import ease
from tools.sigma_roll import _BASE, _KINGPIN, _assets, _pivot

STOP = 10.0
OFF = 10.65
BOX = np.array([-2.46, -9.36])
LANE = 5.12


def integrate(v, ds):
    return np.r_[0.0, np.cumsum((v[1:] + v[:-1]) * 0.5 * ds)]


@lru_cache(1)
def route():
    # Ease on and off the brakes without changing the sign of the velocity.
    times = np.linspace(0, STOP, 10001)

    def smooth(a, b):
        q = np.clip((times - a) / (b - a), 0, 1)
        return q * q * (3 - 2 * q)

    speed = (
        15.7
        - 11.88 * smooth(-0.13, 3.86)
        - 1.19 * smooth(5.7, 8.3)
        - 2.63 * smooth(8.29, STOP)
    )
    speed = np.maximum(0, speed)
    travel = integrate(speed, times[1])
    # Rear-axle arclength is the integration variable for both heading and tyre roll.
    # Linear sections flank a quarter turn with softened steering transitions.
    ds = 0.001
    s = np.arange(0, 13.124 + ds * 0.5, ds)
    ramp = 1.862
    frac = np.minimum(1, np.minimum(s, s[-1] - s) / ramp)
    k = frac * frac * (3 - 2 * frac)
    k *= -pi / 2 / integrate(k, ds)[-1]
    yaw = integrate(k, ds)
    dx = integrate(np.cos(yaw), ds)
    dy = integrate(np.sin(yaw), ds)
    runout = (LANE + dy[-1]) - (BOX[1] + Car.REAR)
    runin = travel[-1] - s[-1] - runout
    arc = np.r_[0, s + runin, travel[-1]]
    x = np.r_[-runin, dx, dx[-1]] + BOX[0] - dx[-1]
    y = np.r_[0, dy, dy[-1] - runout] + LANE
    yaw = np.r_[0, yaw, -pi / 2]
    k = np.r_[0, k, 0]
    tracks = []
    for arm in (-_KINGPIN, _KINGPIN):
        ux = x + _BASE * np.cos(yaw) - arm * np.sin(yaw)
        uy = y + _BASE * np.sin(yaw) + arm * np.cos(yaw)
        tracks.append(np.r_[0, np.cumsum(np.hypot(np.diff(ux), np.diff(uy)))])
    return times, travel, speed, np.gradient(speed, times), arc, x, y, yaw, k, *tracks


@lru_cache(32)
def state(t):
    times, path, speed, accel, arc, x, y, yaw, k, *_ = route()
    s = np.interp(t, times, path)
    v = np.interp(t, times, speed)
    a = np.interp(t, times, accel) if t < STOP else 0.0
    X, Y, theta, bend = (float(np.interp(s, arc, d)) for d in (x, y, yaw, k))
    base = rotation(z=theta).astype(float)
    base[:2, 3] = X + Car.REAR * cos(theta), Y + Car.REAR * sin(theta)
    return base, theta, bend, a, v, s


def shake(t):
    contact = max(0, t - OFF)
    run = 1 - ease(t, OFF, OFF + 0.39)
    return run * (0.00057 * sin(113 * t) + 0.00043 * sin(79 * t)) + 0.00182 * sin(
        tau * 6.5 * contact
    ) * exp(-7 * contact)


def body(t):
    base, _, k, a, v, _ = state(t)
    # Longitudinal load transfer, gentle yaw-induced roll, then a tiny
    # rebound at the wheel targets. Front and rear cross the drain separately.
    y = base[1, 3]
    lift = 0.0
    angle = 0.00137 * a
    for axle, scale in ((Car.FRONT, 1), (-Car.REAR, -1)):
        h = y - axle + 5.19
        profile = -0.0047 * exp(-66 * h * h) + 0.0028 * exp(-40 * (h + 0.19) ** 2)
        lift += profile * 0.50
        angle += profile * scale / _BASE
    elapsed = max(0, t - 9.84)
    angle += 0.0013 * sin(tau * 2.3 * elapsed) * exp(-5.6 * elapsed)
    roll = 0.0017 * v * v * k + shake(t)
    lean = rotation(y=-angle, x=roll).astype(float)
    lean[:3, 3] = Car.CG_HEIGHT * ((0, 0, 1) - lean[:3, 2])
    lean[2, 3] += lift + shake(t) * 0.48
    return base @ lean


def lock(t):
    return STEERING_RATIO * atan(_BASE * state(t)[2])


def steering(t):
    return wheel_turn(lock(t))


def matrices(t):
    base, theta, k, _, _, s = state(t)
    *_, arc, _x, _y, _yaw, _bend, left, right = route()
    result = {"body": body(t)}
    for i, (name, center) in enumerate(zip(WHEEL_NAMES, _assets()[1], strict=True)):
        cx, cy, r = center
        if i < 2:
            arm = _KINGPIN if cy > 0 else -_KINGPIN
            angle = atan2(_BASE * k, 1 - arm * k)
            joint = base @ _pivot(rotation(z=angle), (cx, arm, r))
            dist = np.interp(s, arc, right if cy > 0 else left) - (cy - arm) * (
                theta + angle
            )
        else:
            joint = base
            dist = s - cy * theta
        result[name + " upright"] = joint
        result[name + " wheel"] = joint @ _pivot(rotation(y=dist / r), center)
    return result
