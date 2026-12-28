"""Adelaide DF-89 grid broadcast. Each shot tracks an actual starting slot."""

from math import atan2, cos, hypot, sin
from pathlib import Path

import numpy as np

from .acoustics import Listener
from .scene3d import Projection

# The walk, crew and ignition audio share these cues. The card sequence is
# compressed for the TV edit. The three start lights keep their own 120 Hz clock.
PARADE_END = 9.75
BOARD = 12.0
CHECK = 12.4
CRANK = 19.2
CLEAR = 27.75
WIDE = 24.65
DURATION = CLEAR + 1.5
RECRANK = 5.0
DELAY = 11.0
STALL_NUMBER = 7
POLE_NUMBER = 9
DATA = Path(__file__).with_name("data")
# Metres forward and right of the car, starting yaw, exit yaw and departure delay.
# The models face Blender -Y. Red turns toward the lens from a three-quarter stance.
CAST = {
    "07": (1.50, 1.86, -0.08, 1.40, 0.12),
    "blue": (-0.16, -2.23, -0.29, -1.02, 0.0),
    "red": (-0.92, 1.56, 0.78, 1.164, 0.34),
    "pearl": (1.52, -1.36, -0.16, -1.41, 0.21),
    "amber": (-2.26, -1.65, -0.38, -1.50, 0.06),
}


def asset(name):
    return DATA / f"grid_{name}.npz"


def available():
    return all(asset(name).is_file() for name in CAST)


def _opening(t):
    """Tripod and subject in car space, then the width at the focal plane."""
    if t < 1.35:
        u = t / 2.8
        return (
            (4.4 + u, -3.3 + 1.83 * u, 1.48 - 0.47 * u),
            (0.05, -0.92 + u * 0.35, 1.10),
            4.82 + 0.48 * u,
        )
    if t < 2.8:
        # Catch Amber's wave from beside the left rear wheel. Blue's
        # parasol obscures her from the opening camera at the nose.
        u = (t - 1.35) / 1.45
        x, y, *_ = CAST["amber"]
        a = -0.90 + 0.22 * u
        return (
            (x + 2.86 * cos(a), y + 2.86 * sin(a), 1.54 - 0.09 * u),
            (x - 0.081, y + 0.079, 1.406 + 0.036 * u),
            2.06 - 0.20 * u,
        )
    if t < 4.45:
        u = (t - 2.8) / 1.65
        return (2.27, 3.04 - u * 0.43, 1.38), (-0.55, 1.48, 1.26), 2.37 - 0.31 * u
    if t < 6.6:
        u = (t - 4.45) / 2.15
        return (
            (4.6 + 0.4 * u, 0.51 - 0.45 * u, 1.53 - 0.22 * u),
            (1.42, 1.70, 1.43 - 0.14 * u),
            2.00 + 0.85 * u * u,
        )
    if t < 9.75:
        u = (t - 6.60) / 3.15
        return (
            (7.35 + u, -0.18 - 0.97 * u, 1.45 + 2.02 * u),
            (0.14, 0.21 - 0.25 * u, 0.86),
            7.58 + 0.44 * u,
        )
    u = (t - CLEAR) / (DURATION - CLEAR)
    return (2.21, -1.06 + 0.7 * u, 1.16), (-0.08, 0, 0.79), 1.97 - 0.59 * u


def _board(t):
    return (0.74, 0.78 - 0.32 * t, 1.44), (3.81, 0, 1.16), 2.09


def _starter(t):
    return (
        (-3.48 + 0.45 * t, 2.18, 0.86 + 0.34 * t),
        (-2.20, 0.06, 0.66),
        2.39 + 0.47 * t,
    )


def _shot(t, delayed):
    """Car number and local lens position, aim and horizontal frame width."""
    if delayed:
        if t < 1.15:
            return STALL_NUMBER, _board(t / 1.15)
        if t < 2.85:
            return STALL_NUMBER, ((1.9, -2.65, 1.85), (0.07, -0.06, 0.675), 1.82)
        if t < 4.65:
            return STALL_NUMBER, ((-5.7, 4.4, 2.5), (-1.3, 1.3, 0.64), 6.1)
        if t < 8.35:
            return STALL_NUMBER, _starter((t - 4.65) / 3.7)
        u = (t - 8.35) / (DELAY - 8.35)
        return STALL_NUMBER, ((-7.1, -4.5, 3.3 + 2.4 * u), (-0.4, 1.35, 0.65), 10.4)
    if t < PARADE_END or t >= CLEAR:
        return 7, _opening(t)
    if t < BOARD:
        u = (t - PARADE_END) / (BOARD - PARADE_END)
        return POLE_NUMBER, ((13 - u * 2, 5.9, 5.3 + u * 2), (-6, 1.75, 0.66), 16.7)
    if t < 13.95:
        return POLE_NUMBER, _board((t - BOARD) / 1.95)
    if t < 15.87:
        u = (t - 13.95) / 1.92
        return 7, ((2.17 - 0.29 * u, 1.09, 1.59), (0.14, -0.44, 0.94), 2.23)
    if t < 18.03:
        u = (t - 15.87) / 2.16
        return 9, ((3.08, 2.36 - 0.35 * u, 1.07 + 0.29 * u), (1.42, 1.09, 0.65), 2.25)
    if t < 19.53:
        return POLE_NUMBER, _board((t - 18.03) / 1.50)
    if t < 22.57:
        return 16, _starter((t - 19.53) / 3.04)
    if t < WIDE:
        return 9, ((-4.2, -2.9, 2.6), (1.6, 2.0, 0.87), 9.43)
    u = (t - WIDE) / (CLEAR - WIDE)
    return 7, ((-11.6, 2.5, 6.9 + 1.8 * u), (11.2, -1.91, 0.54), 19.6)


class GridWalk(Projection):
    mode = 4

    def __init__(self, poses, size, terrain, seconds, delayed=False):
        number, (point, aim, width) = _shot(seconds, delayed)
        car = next(p for p in poses if p.number == number)
        self.delayed = delayed
        self.origin = car.x, car.y
        self.altitude = car.z
        self._heights = {self.origin: car.z}
        self._terrain = terrain
        self.grid_time = seconds
        w, h = self.size = size
        c, s = cos(car.heading), sin(car.heading)
        basis = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
        target = basis @ aim + (car.x, car.y, car.z)
        delta = basis @ point + (car.x, car.y, car.z) - target
        distance = np.linalg.norm(delta)
        self.eye = tuple(delta / distance)
        self.angle = atan2(delta[0], delta[1])
        x, y, z = target + delta
        self.mic = Listener("trackside", (x, y, z - car.z), self.angle, z)
        self.tilt = atan2(hypot(*delta[:2]), delta[2])
        right = np.array((cos(self.angle), -sin(self.angle), 0))
        view = np.eye(4)
        view[:3, :3] = (right, np.cross(self.eye, right), self.eye)
        view[:3, 3] = -view[:3, :3] @ target
        self.ppm = w / width
        clip = np.diag((2 / width, 2 * self.ppm / h, 1.0, 1.0))
        clip[3, 2] = -1.0 / distance
        clip[2] = clip[3]
        clip[2, 3] -= 2 * 0.15 / distance
        self.matrix = clip @ view
        self.actors = {}
        if not delayed and seconds < PARADE_END:
            for name, (forward, side, start, end, delay) in CAST.items():
                time = max(0.0, seconds - delay)
                turn = max(0.0, min(1.0, (time - 6.0) / 0.84))
                yaw = car.heading + start + (end - start) * turn**2 * (3 - 2 * turn)
                # The world is east, south, up. Reverse handedness exactly
                # once so the lettering reads correctly from the front.
                ca, sa = cos(yaw), sin(yaw)
                x = car.x + c * forward - s * side
                y = car.y + s * forward + c * side
                z = terrain.sample(x, y)
                # Fit a road plane for this short walk. The renderer never
                # receives the terrain field, only the local transformation.
                dx = (terrain.sample(x + 1, y) - terrain.sample(x - 1, y)) * 0.5
                dy = (terrain.sample(x, y + 1) - terrain.sample(x, y - 1)) * 0.5
                model = np.array(
                    [
                        [sa, -ca, -dx, x],
                        [-ca, -sa, -dy, y],
                        [sa * dx - ca * dy, -ca * dx - sa * dy, 1, z],
                        [0, 0, 0, 1],
                    ],
                    dtype="f4",
                )
                self.actors[name] = time, model
