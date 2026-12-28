"""Air loads and a damped, pinned sheet for the Adelaide signal flags."""

from math import ceil, cos, exp, hypot, sin

import numpy as np


def traffic(poses, conditions):
    """World-space wake sources shared by the flag simulator and scenery shader."""
    visits = conditions.in_pits if conditions else ()
    return tuple(
        (
            p.x,
            p.y,
            p.z,
            abs(p.speed),
            p.speed * cos(p.heading),
            p.speed * sin(p.heading),
        )
        for p in poses
        if abs(p.speed) > 1 and not p.vacant and p.number not in visits
    )[:26]


def _smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def air_load(point, now, wind, rain, cars):
    """Match flagWake in spectator_shader. Air reaches the post after the car."""
    x, y, z = map(float, point)
    gust = 0.83 + 0.17 * sin((x * wind[0] + y * wind[1]) * 0.26 - 1.8 * now)
    strength = gust * (1 + 0.55 * rain)
    fx, fy, fz = wind[0] * strength, wind[1] * strength, 0.0
    for px, py, pz, speed, vx, vy in cars:
        dx, dy = x - px, y - py
        hx, hy = vx / speed, vy / speed
        along = dx * hx + dy * hy
        if not -1.45 * speed < along < 0.16 * speed:
            continue
        sx, sy = dx - along * hx, dy - along * hy
        distance = hypot(sx, sy, 1.35 * (z - pz))
        if distance >= 18:
            continue
        age = -along / speed - (0.035 + 0.028 * distance)
        power = (min(speed / 62, 1.5) * (1 - _smooth(1, 18, distance))) ** 2
        pulse = 2.6 * power * _smooth(-0.16, 0, age) * exp(-5.5 * max(age, 0))
        pulse *= 1 - _smooth(0.95, 1.3, age)
        side = 0.46 / max(hypot(sx, sy), 1)
        fx += pulse * (0.72 * hx + side * sx)
        fy += pulse * (0.72 * hy + side * sy)
        fz += pulse * 0.19
    return fx, fy, fz


# The 8 x 6 checks are subdivided once along their width.
_U = np.linspace(0, 1, 17, dtype="f4")[None, :, None, None]
_V = np.linspace(0, 1, 7, dtype="f4")[None, None, :, None]
_CORNERS = np.array((0, 7, 8, 0, 8, 1)) + (
    np.arange(16)[:, None] * 7 + np.arange(6)
).reshape(-1, 1)


def _grid(faces):
    panels = faces[:, :, :3].reshape(-1, 16, 6, 6, 3)
    sheet = np.empty((len(faces), 17, 7, 3), "f4")
    sheet[:, :-1, :-1] = panels[:, :, :, 0]
    sheet[:, :-1, -1] = panels[:, :, -1, 5]
    sheet[:, -1, :-1] = panels[:, -1, :, 1]
    sheet[:, -1, -1] = panels[:, -1, -1, 2]
    return sheet


def _stitch(faces, sheet):
    """Keep shared edges watertight and light the folds on both sides."""
    data = faces.copy()
    tris = data.reshape(-1, 3, 10)
    tris[:, :, :3] = sheet.reshape(len(sheet), -1, 3)[:, _CORNERS].reshape(-1, 3, 3)
    a, b, c = tris[:, :, :3].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tris[:, :, 3:6] = normal[:, None]
    return data


class Cloth:
    """Spring displacements from the hand-driven stroke, in metres.

    The hoist is fixed. Neighbour tension carries an impulse down and across
    the sheet. The loose hem can overshoot and keeps moving as the air clears.
    """

    def __init__(self):
        self.time = None
        self.keys = ()

    def sample(self, now, keys, faces, models, conditions, cars):
        # Each model maps from the unmirrored arm to world coordinates.
        sheet = _grid(faces)
        axes = models[:, :3, :3]
        anchors = models[:, :3, 3] + (axes @ sheet[:, 0, 3, :, None])[:, :, 0]
        wind = (1.0, 0.0)
        rain = 0.0
        if conditions:
            wind = conditions.cloud_wind or (cos(conditions.wind), sin(conditions.wind))
            rain = conditions.rain
        loads = np.asarray([air_load(p, now, wind, rain, cars) for p in anchors], "f4")
        flow = (loads[:, None, :] @ axes)[:, None]
        # A broadside gust loads the whole sail. Air flowing along it
        # exerts much less drag. Use a mean normal to avoid sharp kinks.
        span = sheet[:, -1].mean(axis=1) - sheet[:, 0].mean(axis=1)
        normal = np.cross(span, sheet[:, 0, 0] - sheet[:, 0, -1])
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        normal = normal[:, None, None]
        flow = 0.16 * flow + 0.84 * normal * (flow * normal).sum(axis=-1, keepdims=True)
        phase = (anchors[:, :2] @ wind).astype("f4")[:, None, None, None]
        ripple = np.sin(9 * _U + 1.6 * _V + 0.41 * phase - 10 * now)
        pressure = flow * (1 + 0.31 * ripple)
        gravity = axes[:, None, None, 2, :] * (0.052 + 0.035 * rain)
        target = _U * (0.34 * pressure - gravity)
        target[..., 2] *= 0.45
        dt = now - self.time if self.time is not None else -1
        if dt < 0 or dt > 0.2:
            self.keys = ()
        if keys != self.keys:
            # Preserve other flags' momentum when one warning starts or ends.
            offset, velocity = target.copy(), np.zeros_like(sheet)
            previous = {key: j for j, key in enumerate(self.keys)}
            for i, key in enumerate(keys):
                if key in previous:
                    j = previous[key]
                    offset[i], velocity[i] = self.offset[j], self.velocity[j]
            self.offset, self.velocity = offset, velocity
            self.keys = keys
        self.time = now
        if 0 < dt <= 0.2:
            steps = ceil(dt * 120)
            h = dt / steps
            d, v = self.offset, self.velocity
            for _ in range(steps):
                force = 340 * (target - d) - (17 + 6 * rain) * v
                # Spring pairs along the warp and weft. The three unpinned
                # edges see no neighbours beyond the cloth.
                along = 1500 * np.diff(d, axis=1)
                down = 400 * np.diff(d, axis=2)
                force[:, :-1] += along
                force[:, 1:] -= along
                force[:, :, :-1] += down
                force[:, :, 1:] -= down
                v[:, 1:] += h * force[:, 1:]
                d[:, 1:] += h * v[:, 1:]

        # Project links to their rest lengths from the pinned seam outwards.
        # Limit local bending under overlapping wakes to keep signals readable.
        links = np.diff(sheet, axis=1)
        bend = np.diff(self.offset, axis=1)
        links += 0.040 * np.tanh(bend / 0.040)
        links *= (1.26 / 16) / np.linalg.norm(links, axis=-1, keepdims=True)
        sheet[:, 1:] = sheet[:, :1] + np.cumsum(links, axis=1)
        return _stitch(faces, sheet)
