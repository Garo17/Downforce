"""A race-clock flight path and the stabilised broadcast camera under the nose."""

from math import atan2, cos, exp, hypot, pi, remainder, sin, tanh, tau
from typing import NamedTuple

import numpy as np

from . import helicopter_mesh as mesh
from .helicopter_audio import MAIN_RPM, TAIL_RPM
from .scene3d import Projection, rotation

_SIGHT_LINE = np.linspace(0.025, 1, 40)


class Aircraft(NamedTuple):
    body: np.ndarray
    lens: np.ndarray
    elapsed: float

    def transforms(self):
        """The hubs turn in aircraft space. The camera ball stays level in world space."""
        main = rotation(self.elapsed * tau * MAIN_RPM / 60)
        tail = rotation(x=self.elapsed * tau * TAIL_RPM / 60)
        main[:3, 3], tail[:3, 3] = mesh.MAIN_HUB, mesh.TAIL_HUB
        return self.body, self.body @ main, self.body @ tail, self.lens

    def yoke(self):
        """The levelled fork pans with the camera but never pitches into the nose."""
        mount = self.lens.copy()
        x, y = mount[:2, 0]
        mount[:3, 1] = -y, x, 0
        mount[:3, 2] = 0, 0, 1
        return mount


class Flight:
    """Follow the field on a broad arc, independent of the car's steering and yaw."""

    def __init__(self):
        self.previous = None

    def frame(self, car, terrain, elapsed=None):
        t = car.elapsed if elapsed is None else elapsed
        point = np.array((car.x, car.y, car.z), dtype=float)
        dt = t - self.previous if self.previous is not None else -1
        if dt < 0:
            self.bearing = car.heading + 0.38
        # An orbit in world space lets the car drive across the shot. Start
        # ahead of the grid so the aircraft can be seen through the visor.
        angle = self.bearing + 0.096 * t
        radius = 99 + 29 * cos(0.16 * t)
        outward = np.array((cos(angle), sin(angle)))
        tangent = np.array((-sin(angle), cos(angle)))
        drift = (0.096 * radius) * tangent - (4.64 * sin(0.16 * t)) * outward
        lag = 0.68
        # Cut to a distant car, restart or resume after a long map/pit view.
        # Nearby changes of subject only pan the gimbal, even while paused.
        cut = dt < 0 or dt > 1 or hypot(*(point - self.last)) > 20 + 110 * dt
        if cut:
            forward = np.array((cos(car.heading), sin(car.heading)))
            self.centre = point.copy()
            self.centre[:2] -= lag * car.speed * forward
        elif dt:
            # Exact exponential follower for a linearly moving target. The
            # aircraft carries speed into a bend and rounds off the apex.
            step = (point - self.last) * (lag / dt)
            self.centre = point - step + (self.centre - self.last + step) * exp(-dt / lag)
        self.previous, self.last = t, point
        vx, vy = (point[:2] - self.centre[:2]) / lag + drift
        yaw = atan2(-vx, vy)
        if cut:
            self.yaw, self.bank, self.speed = yaw, 0, hypot(vx, vy)
        elif dt:
            turn = remainder(yaw - self.yaw, tau)
            self.yaw += max(-0.65 * dt, min(0.65 * dt, turn * (1 - exp(-2 * dt))))
            blend = 1 - exp(-3 * dt)
            self.speed += (hypot(vx, vy) - self.speed) * blend
            self.bank += (-0.38 * tanh(turn * self.speed / 8) - self.bank) * blend
        body = rotation(self.yaw, self.bank, -0.14 * tanh(self.speed / 55))
        body[:2, 3] = self.centre[:2] + radius * outward
        # Start low over the straight, then climb above the pit buildings.
        body[2, 3] = self.centre[2] + 56 - 15 * cos(0.33 * max(0, t))
        pivot = (body @ (*mesh.CAMERA_PIVOT, 1))[:3]
        target = point + (0, 0, 0.54)
        if terrain is not None and not terrain.flat:
            # On painted circuits a crest can be higher than either end of
            # the sight line. Raise the whole aircraft, including the lens.
            a = _SIGHT_LINE
            x, y = target[:2, None] + (pivot - target)[:2, None] * a
            rise = (terrain.sample(x, y) - target[2]) / a
            floor = max(38, rise[-1] + 33, rise.max() + 2)
            body[2, 3] += max(0, target[2] + floor - pivot[2])
            pivot = (body @ (*mesh.CAMERA_PIVOT, 1))[:3]
        dx, dy, dz = target - pivot
        lens = rotation(atan2(-dx, dy), x=atan2(dz, hypot(dx, dy)))
        lens[:3, 3] = pivot
        return Aircraft(body, lens, t)


class HelicopterView(Projection):
    """Long lens looking along the actual gimbal, with room to lead the driver."""

    mode = 5

    def __init__(self, cam, poses, focus, size, terrain, aircraft):
        car = next(p for p in poses if p.number == focus + 7)
        self.origin, self.altitude = (car.x, car.y), car.z
        self._heights = {(p.x, p.y): p.z for p in poses}
        self._terrain = terrain
        w, h = self.size = size
        if getattr(cam, "alongside", False):
            # Fly off the starboard bow. Follow yaw while letting the
            # fuselage pitch and bank against a level horizon.
            self.mode = 4
            body, t = aircraft.body, aircraft.elapsed
            yaw = atan2(-body[0, 1], body[1, 1])
            target = body[:3, 3] - body[:3, 1] * 0.65
            self.origin, self.altitude = tuple(target[:2]), target[2]
            lens = rotation(yaw + pi / 2 + 0.50 + 0.35 * sin(0.28 * t), x=-0.2 - 0.14 * sin(0.41 * t))
            lens[:3, 3] = target - 21 * lens[:3, 1]
            span = 16.5
        else:
            lens = aircraft.lens
            target = (car.x, car.y, car.z + 0.54)
            # Pull back slightly at speed and allow more room for the pack.
            span = 32 + min(14, abs(car.speed) * 0.18) + min(12, (len(poses) - 1) * 2)
        lens = lens.astype(float)
        self.eye = tuple(-lens[:3, 1])
        cam.angle = self.angle = atan2(*self.eye[:2])
        self.tilt = atan2(hypot(*self.eye[:2]), self.eye[2])
        # Offscreen row zero is the top of the picture. The model's local
        # +Y is the optical axis and +Z is the top of its image.
        view = np.eye(4)
        view[:3, :3] = (-lens[:3, 0], -lens[:3, 2], lens[:3, 1])
        view[:3, 3] = -view[:3, :3] @ lens[:3, 3]
        distance = view[2] @ (*target, 1)
        self.ppm = w * cam.zoom / (20 * span)
        focal = self.ppm * distance
        lead = (0, 0)
        if self.mode == 5:
            lead = view[:2, :2] @ (cos(car.heading), sin(car.heading)) * tanh(car.speed / 30)
        clip = np.array(
            (
                (2 * focal / w, 0, -0.22 * lead[0], 0),
                (0, 2 * focal / h, -0.24 * lead[1], 0),
                (0, 0, 1, -2),
                (0, 0, 1, 0),
            )
        )
        self.matrix = clip @ view
