"""Fixed camera stations that pan and zoom as a car drives past."""

from math import atan2, cos, hypot, sin

import numpy as np

from .acoustics import Listener
from .scene3d import Projection, transforms


class DriverCloseup(Projection):
    """A camera on the right of the DF-89, looking back at the driver."""

    mode = 4

    def __init__(self, car, size):
        self.origin = car.x, car.y
        self.altitude = car.z
        self._heights = {self.origin: car.z}
        self._terrain = None
        w, h = self.size = size
        body = next(transforms(car)).astype(float)
        # Stay inside the car's width as it passes near the concrete walls.
        eye = body[:3, :3] @ (0.84, 0.47, 0.27)
        eye /= np.linalg.norm(eye)
        self.eye = tuple(eye)
        self.angle = atan2(eye[0], eye[1])
        self.tilt = atan2(hypot(*eye[:2]), eye[2])
        right = np.cross(eye, body[:3, 2])
        right /= np.linalg.norm(right)
        view = np.eye(4)
        view[:3, :3] = (right, np.cross(eye, right), eye)
        view[:3, 3] = -view[:3, :3] @ (body @ (0.12, 0, 0.61, 1))[:3]
        self.ppm = w / 1.43
        clip = np.diag((2 * self.ppm / w, 2 * self.ppm / h, 1.0, 1.0))
        clip[3, 2] = -1 / 1.65
        clip[2] = clip[3]
        clip[2, 3] -= 2 * 0.25 / 1.65
        self.matrix = clip @ view


class Trackside(Projection):
    mode = 4

    def __init__(self, cam, poses, focus, size, terrain):
        car = next(p for p in poses if p.number == focus + 7)
        x, y = self.origin = car.x, car.y
        self.altitude = car.z
        w, h = self.size = size
        self._heights = {(p.x, p.y): p.z for p in poses}
        self._terrain = terrain
        track = cam.track
        # Each camera covers about 75 m of the route. A small overlap avoids
        # cutting back and forth when a car slides across a sector boundary.
        if not hasattr(cam, "tv_route"):
            cam.tv_route = np.asarray(track.route)
            cam.tv_station = None
        route = cam.tv_route
        delta = route - [x, y]
        distance_squared = np.einsum("ij,ij->i", delta, delta)
        if track.decks:
            distance_squared += (4 * (track.route_elevations - car.z)) ** 2
        i = distance_squared.argmin()
        count = max(3, round(track.length / 75))
        t = i * count / len(route)
        j = cam.tv_station
        if j is None or min(abs(t - j), count - abs(t - j)) > 0.55:
            j = cam.tv_station = round(t) % count
        k = round((j + 0.14) * len(route) / count) % len(route)
        dx, dy = track._direction(k)
        side = 1 if j % 3 else -1
        bearing = atan2(-dy * side, dx * side)
        px, py = route[k] + np.array([-dy, dx]) * side * (15 + j % 4)
        pz = terrain.sample(px, py) + (4.7, 6.5, 3.8, 8.5)[j % 4]
        # Clear crests, including a user-painted hill between the rail and car.
        if not terrain.flat:
            a = np.linspace(0.08, 1, 18)
            z = terrain.sample(x + a * (px - x), y + a * (py - y))
            pz = max(pz, car.z + 0.45 + np.max((z - car.z) / a))
        base_z = car.z + 0.54
        pz = max(pz, base_z + 2.6)
        cam.tv_mic = Listener("trackside", (float(px), float(py), float(pz - base_z)), bearing)
        dx, dy, dz = px - x, py - y, pz - base_z
        distance = hypot(dx, dy, dz)
        self.eye = dx / distance, dy / distance, dz / distance
        cam.angle = self.angle = atan2(dx, dy)
        ca, sa = cos(self.angle), sin(self.angle)
        ct, st = self.eye[2], hypot(dx, dy) / distance
        self.tilt = atan2(st, ct)
        basis = np.array([[ca, -sa, 0], [sa * ct, ca * ct, -st], self.eye])
        view = np.eye(4)
        view[:3, :3] = basis
        view[:3, 3] = -basis @ [x, y, base_z]
        # Allow the car to grow on approach, easing out at the near rail.
        focal = w * (0.9 + 0.019 * distance) * cam.zoom / 19
        self.ppm = min(w / 8, focal / distance)
        lead = (ca * cos(car.heading) - sa * sin(car.heading)) * min(0.28, abs(car.speed) * 0.009)
        clip = np.eye(4)
        clip[0, 0], clip[1, 1] = self.ppm * 2 / w, self.ppm * 2 / h
        clip[3, 2] = -1 / distance
        clip[2] = clip[3]
        clip[2, 3] -= 2 * 0.28 / distance
        clip[0] -= lead * clip[3]
        clip[1] += 0.045 * clip[3]
        self.matrix = clip @ view
        self.sky_heading = (
            -self.angle,
            0.5225 - self.ppm * distance / h * ct / max(0.001, st),
            self.ppm * distance / w,
        )
