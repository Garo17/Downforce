"""Trackside broadcast crews. Lens and pan axes are in metres, Z up, local +Y forward."""

from math import cos, hypot, sin, tau

import numpy as np

from . import tv_mesh
from .car_mesh import _Mesh
from .grid_cache import model
from .media_tracking import AIM_HEIGHT, TrackingHead, incident_targets
from .tv_operator import pose as _operator_pose


def _footplate():
    """A ring around the tripod carries the operator through the pan."""
    m = _Mesh()
    for j in range(48):
        a, b = j * tau / 48, (j + 1) * tau / 48

        def edge(r, z, a=a, b=b):
            return (r * cos(a), r * sin(a), z), (r * cos(b), r * sin(b), z)

        m.face(0x414C59, (*edge(1.23, 0), *edge(0.64, 0)[::-1]), 0.12)
        m.face(0x192335, (*edge(1.23, -0.07), *edge(1.23, 0)[::-1]))
        m.face(0x192335, (*edge(0.64, 0), *edge(0.64, -0.07)[::-1]))
        if j % 6 == 0:
            m.face(0xFFBF20, (*edge(1.23, 0.002), *edge(1.19, 0.002)[::-1]))
    return m.finish()


def _yoke():
    """The fork hangs vertically from the jib, independent of the lens tilt."""
    m = _Mesh()
    m.rod((0, 0, 0.40), (0, 0, 0.49), 0.11, 0x263143, n=16, caps=True)
    m.box((0, 0, 0.414), (0.72, 0.14, 0.07), 0x1B2538)
    for side in (-1, 1):
        m.box((side * 0.324, 0, 0.172), (0.076, 0.117, 0.45), 0x202B3B)
        m.rod(
            (side * 0.28, 0, 0), (side * 0.385, 0, 0), 0.089, 0x657686, n=12, caps=True
        )
        m.rod(
            (side * 0.38, 0, 0), (side * 0.39, 0, 0), 0.052, 0x202B3B, n=12, caps=True
        )
    return m.finish()


def _foundation(site, terrain):
    """Match the highest scaffold or outrigger foot used by goldstone._Mesh.vertices."""
    start, end, x, y = site.mesh.foundations[-1]
    points = np.asarray(site.mesh.faces[start:end], dtype="f4").reshape(-1, 3)
    feet = points[points[:, 2] == 0, :2]
    return max(terrain.sample(x, y), terrain.sample(*feet.T).max())


def _stations(road, poses):
    """Locate each car on the original metre survey, even with a moved grid."""
    # A coarse pass and a local refinement keep this independent of the race
    # format without scanning 3,780 samples for every car and every lens.
    xy = np.array([(p.x, p.y) for p in poses])[:, None, :]
    delta = road[::8] - xy
    near = 8 * np.einsum("ijk,ijk->ij", delta, delta).argmin(axis=1)
    candidates = (near[:, None] + np.arange(-6, 7)) % len(road)
    delta = road[candidates] - xy
    nearest = np.einsum("ijk,ijk->ij", delta, delta).argmin(axis=1)
    return candidates[np.arange(len(poses)), nearest]


class _Post(TrackingHead):
    def __init__(self, base, remote, standby, station, road_centre):
        self.base = base
        self.remote = remote
        self.idle_key = f"tv:{station}:{'crane' if remote else 'tower'}"
        origin = base[:3, 3].copy()
        if remote:
            origin += base[:3, 1] * 6.5
            origin[2] += 6.48
        super().__init__(
            origin, 0 if remote else tv_mesh.AXIS, standby, 4.0 if remote else 3.5, road_centre
        )


class Television:
    """The static scenery registers only sites it has actually built."""

    def __init__(self, gpu, road, terrain, reverse):
        from .adelaide_press import Press

        self.gpu, self.road, self.terrain = gpu, road, terrain
        self.direction = -1 if reverse else 1
        self.press = Press(gpu, road, terrain, self.direction)
        self.posts = {}
        self.cameras = {}
        self.operators = {}
        self.mounts = []
        self.previous = None

    def install(self, site, station, index, *, deck=None, foundation=None):
        remote = deck is None
        z = _foundation(site, self.terrain) if foundation is None else foundation
        self.mounts.append((station, index, deck or 0, site.ox, site.oy, site.vx, site.vy, z))
        base = np.array(
            (
                (site.vy, site.vx, 0, site.ox),
                (-site.vx, site.vy, 0, site.oy),
                (0, 0, 1, z if remote else z + deck),
                (0, 0, 0, 1),
            ),
            dtype="f4",
        )
        # Look into the bend so the return arc stays on the track side of the tower.
        x, y = self.road[(station - _Post.lead * self.direction) % len(self.road)]
        standby = (x, y, self.terrain.sample(x, y) + AIM_HEIGHT)
        self.posts[station] = _Post(base, remote, standby, station, self.road[station])
        if remote not in self.cameras:
            self.cameras[remote] = self.gpu._mesh(tv_mesh.camera(remote))
            if remote:
                self.yoke = self.gpu._mesh(_yoke())
            else:
                self.footplate = _footplate()
        if remote:
            console = base.copy()
            console[:3, 3] = (base @ (1.03, -0.62, 0.06, 1))[:3]
            legs, body, head, neck = model(
                self.gpu, f"crane-{index}", tv_mesh.crane_parts, index, count=4
            )
        else:
            console = None
            legs, body, head, neck = model(
                self.gpu, f"tower-{index}", tv_mesh.tower_parts, index, count=4
            )
            legs = np.concatenate((legs, self.footplate))
        operator = tuple(self.gpu._mesh(data) for data in (legs, body, head))
        self.operators[station] = operator, neck, console

    def locations(self):
        """Keep the foundations measured before the scaffold faces were flattened."""
        return np.asarray(self.mounts + self.press.mounts, dtype="f8").reshape(-1, 8)

    def restore(self, locations):
        """Rebuild moving crews without rebuilding their static structures."""
        from .adelaide_press import SITES
        from .goldstone import _Site

        # Validate the full table before allocating any GPU resources. Index
        # -1 denotes a press pair, and a TV deck height of zero denotes a jib.
        if locations.ndim != 2 or locations.shape[1] != 8 or not np.isfinite(locations).all():
            raise ValueError("Invalid broadcast locations")
        for station, index, deck, _, _, vx, vy, _ in locations:
            if (
                not 0 <= station < len(self.road)
                or station != int(station)
                or index < -1
                or index != int(index)
                or (index == -1 and station not in SITES)
                or deck < 0
                or abs(hypot(vx, vy) - 1) > 1e-5
            ):
                raise ValueError("Invalid broadcast mount")
        for station, index, deck, x, y, vx, vy, z in locations:
            site = _Site(None, (x, y), (vx, vy))
            if index == -1:
                self.press.install(site, int(station), foundation=z)
            else:
                self.install(site, int(station), int(index), deck=deck or None, foundation=z)

    def frame(self, poses, *, now=None, incidents=(), in_pits=(), passes=()):
        """Sample once per simulation time, including when the mirror renders first."""
        if not self.posts and not self.press.pairs:
            return ()
        # The field may be frozen at time zero for the entire grid walk.
        elapsed = now if now is not None else poses[0].elapsed if poses else None
        # An abandoned car can still be the subject of an incident photograph.
        field = tuple(p for p in poses if p.number not in in_pits)
        poses = tuple(p for p in field if not getattr(p, "vacant", False))
        # A paused frame and its mirror can list cars in different orders.
        # A restart or a still renderer can reuse a timestamp with new positions.
        subjects = {
            p.number: (p.x, p.y, p.z, p.speed, getattr(p, "heading", None), getattr(p, "vacant", False))
            for p in field
        }
        stamp = elapsed, subjects, incidents, passes
        if self.previous == stamp:
            return self.parts
        last = self.previous[0] if self.previous else None
        dt = None if elapsed is None or last is None else elapsed - last
        if dt is not None and dt < 0:
            self.press.roll.clear()
        if dt is not None and not 0 < dt <= 2:
            dt = None  # reset, replay seek, or return from the pit box
        self.previous = stamp
        targets = tuple(incident_targets(self.terrain, elapsed or 0, incidents))
        indices = _stations(self.road, poses) if poses else np.empty(0)
        length = len(self.road)
        stations = (*self.posts, *self.press.pairs)
        offset = self.direction * (indices - np.array(stations)[:, None])
        offset = (offset + length // 2) % length - length // 2
        parts = []
        for (station, post), distances in zip(
            self.posts.items(), offset[: len(self.posts)], strict=True
        ):
            post.follow(poses, distances, dt, targets)
            operator, neck, console = self.operators[station]
            base = console if post.remote else post.pan
            body, head = _operator_pose(post, base, neck, distances, elapsed)
            parts.extend(zip(operator, (base, body, head), strict=True))
            if post.remote:
                parts.append((self.yoke, post.pan))
            parts.append((self.cameras[post.remote], post.lens))
        parts.extend(
            self.press.frame(
                poses, offset[len(self.posts) :], dt, now=elapsed, incidents=targets,
                field=field, passes=passes,
            )
        )
        self.parts = tuple(parts)
        return self.parts

    @staticmethod
    def draw(matrix, planes, parts, layer, radius=2.3):
        if not parts:
            return
        centres = np.array([model[:, 3] for _, model in parts])
        reach = radius * np.linalg.norm(planes[:, :3], axis=1)
        visible = (centres @ planes.T >= -reach).all(axis=1)
        for i in np.flatnonzero(visible):
            mesh, model = parts[i]
            if mesh[layer] is None:  # photographic flash has no shadow
                continue
            matrix.write(model.T.tobytes())
            mesh[layer].render()
