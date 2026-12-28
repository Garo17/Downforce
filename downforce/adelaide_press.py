"""Adelaide press positions and the negatives exposed by their 35 mm cameras."""

from collections import deque
from contextlib import contextmanager
from math import atan2, hypot, sin
from random import Random
from typing import NamedTuple

import numpy as np

from . import photographer_mesh as mesh
from . import press_contests
from .adelaide_tv import _foundation
from .grid_cache import model
from .media_tracking import AIM_HEIGHT, TrackingHead
from .scene3d import rotation
from .trackside_idle import pivot

# Each deck sits between two fence uprights, behind the concrete barrier.
SITES = {
    206: 1,
    230: -1,
    346: 1,
    650: -1,
    806: 1,
    950: -1,
    1214: -1,
    1446: -1,
    1778: -1,
    1854: 1,
    2690: -1,
    2710: -1,
    2950: 1,
    3130: -1,
    3462: -1,
    3758: -1,
}
DECK = 0.70
SIZE = (1152, 768)


class Photo(NamedTuple):
    station: int
    number: int | None
    elapsed: float
    long_lens: bool
    incident: str | None = None
    contest: str | None = None
    rival: int | None = None


class Exposure:
    """Freeze the shutter-time view and scene. Develop pixels only on request."""

    mode = 4
    size = SIZE

    def __init__(self, photographer, info, point, span):
        self.elapsed, self.info = info.elapsed, info
        self.origin = point[:2]
        self.altitude = point[2] if info.incident else point[2] - AIM_HEIGHT
        lens = photographer.lens
        self.eye = tuple(-lens[:3, 1])
        self.angle = atan2(self.eye[0], self.eye[1])
        self.tilt = atan2(hypot(*self.eye[:2]), self.eye[2])
        # Match the driver's view convention (+Y down in the framebuffer).
        view = np.eye(4)
        view[:3, :3] = (-lens[:3, 0], -lens[:3, 2], lens[:3, 1])
        view[:3, 3] = -view[:3, :3] @ lens[:3, 3]
        distance = view[2] @ (*point, 1)
        width, height = self.size
        # Frame this much road on a 36 x 24 mm negative, within the real zoom range.
        focal = np.clip(36 * distance / span, *photographer.zoom)
        pixels = width * focal / 36
        self.ppm = pixels / distance
        near = mesh.hood(info.long_lens) + 0.02
        clip = np.array(
            (
                (2 * pixels / width, 0, 0, 0),
                (0, 2 * pixels / height, 0, 0),
                (0, 0, 1, -2 * near),
                (0, 0, 1, 0),
            )
        )
        self.matrix = clip @ view

    def frames_casualty(self, field, age):
        """The marker may outlive the wreck, or the car may slide out of frame."""
        for car in field:
            if hypot(car.x - self.origin[0], car.y - self.origin[1]) > 6:
                continue
            # Don't count ordinary through traffic after the initial impact.
            if age >= 0.7 and abs(car.speed) >= 18 and abs(getattr(car, "yaw_rate", 0)) < 1:
                continue
            x, y, _, w = self.matrix @ (car.x, car.y, car.z + AIM_HEIGHT, 1)
            if abs(x) < w and abs(y) < w:
                return True
        return False


def _lead(long_lens):
    """Metres of approach needed to line up a fast car before the shutter fires."""
    return 24 if long_lens else 18


class Photographer(TrackingHead):
    handheld = True

    def __init__(self, station, long_lens, base, standby, road_centre):
        self.station, self.long_lens, self.base = station, long_lens, base
        self.idle_key = f"press:{station}:{'telephoto' if long_lens else 'zoom'}"
        self.lead = _lead(long_lens)
        self.zoom = (75, 210) if long_lens else (28, 105)
        self.window = (-68, 9) if long_lens else (-45, 20)
        # The nearer line at these bends keeps the lens clear of the edge
        # of the fence opening even when a car is on the inside kerb.
        telephoto = -13 if station in (1214, 1778, 1854, 3130, 3758) else -22
        self.trigger = telephoto if long_lens else 2
        self.last_shot = -float("inf")
        self.fired = False
        self.assignment = None
        self.plan = None
        self.release = float("inf")
        self.spacing = 0.0
        super().__init__(base[:3, 3], mesh.EYE[2], standby, 8.0, road_centre, mesh.EYE[1])

    def shoot(self, poses, offsets, dt, incidents=(), *, subjects=None, now=None, shutters=None):
        previous = self.number
        car = self.follow(poses, offsets, dt, incidents, subjects)
        if dt is None:
            self.last_shot = -float("inf")
        if previous != self.number or dt is None:
            self.fired = False
            self.plan = None
        duel = subjects.get(self.number) if subjects else None
        if duel:
            if self.plan is None or self.plan.key != duel.key:
                self.plan = press_contests.Release(self, duel, now)
            if dt is not None:
                return self._contest(duel, poses, offsets, now, shutters)
            return None
        self.plan = None
        if car is None or self.fired or dt is None or abs(car.speed) < 2:
            return None
        if car.elapsed - self.last_shot < 0.55:
            return None
        distance = next(d for p, d in zip(poses, offsets, strict=True) if p is car)
        if not self.trigger <= distance <= self.trigger + 13:
            return None
        # After swinging back through a pack the next car can already fill
        # the frame. Allow at least six metres across the car at the widest
        # setting, and wait for the optical axis to settle on the subject.
        delta = (car.x, car.y, car.z + AIM_HEIGHT) - self.eye
        depth = delta @ self.lens[:3, 1]
        if depth * 36 < 6 * self.zoom[0] or depth < 0.9998 * np.linalg.norm(delta):
            return None
        self.last_shot, self.fired = car.elapsed, True
        info = Photo(self.station, car.number, car.elapsed, self.long_lens)
        return Exposure(self, info, self.subject, 7.4 if self.long_lens else 8.7)

    def _contest(self, duel, poses, offsets, now, shutters):
        # A confirmed pass can earn a follow-up after a battle or a solo shot.
        plan = self.plan
        if self.fired and duel.kind != "overtake":
            return None
        if now < plan.ready or now - self.last_shot < plan.recycle:
            return None
        distance = sum(
            d for p, d in zip(poses, offsets, strict=True) if p.number in duel.numbers
        ) / 2
        if distance < plan.trigger:
            return None
        for when, shooter, key in reversed(shutters):
            # Cars can briefly separate on a bend and return to the same shot.
            if shooter is self and key == duel.key:
                return None
            if (key[0] == duel.numbers or shooter.station == self.station) and now - when < plan.spacing:
                return None
        span = press_contests.framing(self, duel, plan.margin)
        if span is None:
            return None
        rival = next(n for n in duel.numbers if n != self.number)
        info = Photo(self.station, self.number, now, self.long_lens, contest=duel.kind, rival=rival)
        self.last_shot, self.fired = now, True
        plan.ready = float("inf")
        shutters.append((now, self, duel.key))
        return Exposure(self, info, duel.point, span)

    def cover(self, now, dt, field, recent):
        """Wait for the lens to settle, then time one exposure of this scene."""
        report = self.report
        if dt is None:
            # A cut into the middle of a shot must not fire the shutter.
            self.assignment = report.key if report else None
            self.release = float("inf")
            return None
        if report is None or self._pan is not None:
            return None
        if report.key != self.assignment:
            self.assignment = report.key
            x, y, _ = report.point
            rng = Random(f"shutter/{self.idle_key}/{report.started}/{x:.2f}/{y:.2f}")
            self.release = now + rng.uniform(0.06, 0.58)
            self.spacing = rng.uniform(0.12, 0.28)
        if now < self.release or now - self.last_shot < 0.55:
            return None

        x, y, _ = report.point
        for when, shooter, other in reversed(recent):
            nearby = hypot(x - other.point[0], y - other.point[1]) < 7
            # An impact, debris and a dispatch can describe the same scene.
            # Avoid duplicate frames and let a neighbour's flash die away.
            if nearby and shooter is self and abs(report.started - other.started) < 1.25:
                self.release = float("inf")
                return None
            if (nearby or shooter.station == self.station) and now - when < self.spacing:
                return None

        self.release = float("inf")
        offset = report.point - self.eye
        depth = offset @ self.lens[:3, 1]
        if depth < 3 or offset[:2] @ self.front < 1.5:
            return None
        # Include the surroundings of a crash, zoom closer on small road hazards.
        span = 8.5 if self.long_lens else 12.5
        if report.kind in ("oil", "debris"):
            span = 4.5 if self.long_lens else 6.5
        info = Photo(self.station, None, now, self.long_lens, report.kind)
        shot = Exposure(self, info, report.point, span)
        if report.kind in ("crash", "rescue") and not shot.frames_casualty(field, report.age):
            return None
        self.last_shot = now
        recent.append((now, self, report))
        return shot

    def waiting_pose(self, distances, now):
        motion, weight = self.standby_motion(distances, now)
        if motion is None:
            # Follow the tilt with the shoulders, bracing a little harder
            # at an incident. Keep the eyecup fixed and the feet on the deck.
            tilt = self.pitch - self.standby[1]
            dip = max(-0.055, min(0.04, 0.38 * tilt - 0.023 * self.attention))
            bank = (0.016 + 0.022 * self.preference) * sin(self.yaw - self.standby[0])
            torso = self.pan @ pivot(mesh.EYE, pitch=dip, bank=bank)
            head = self.pan @ pivot(mesh.EYE, pitch=0.72 * tilt, bank=bank)
            return torso, head, self.lens
        # A look up the road or across to the other photographer, a check down
        # at the camera, or a small rest with the lens tipped forward.
        gesture = motion.gesture
        look = (-0.32, 0.38, 0.05, 0.19, -0.23, -0.04)[gesture]
        lift = (0.22, 0.18, -0.36, 0.33, 0.09, -0.13)[gesture]
        dip = (-0.075, -0.10, -0.16, -0.11, -0.08, -0.15)[gesture]
        gesture_weight = motion.strength * weight
        waist = pivot(
            (0, 0, mesh.HIPS),
            yaw=0.36 * motion.yaw * weight,
            pitch=0.38 * motion.lean * weight + dip * gesture_weight,
            bank=0.55 * motion.lean * weight,
        )
        waist[0, 3] += 0.50 * motion.shift * weight
        torso = self.pan @ waist
        head = torso @ pivot(
            self.neck,
            yaw=0.69 * motion.yaw * weight + look * gesture_weight,
            pitch=0.42 * motion.pitch * weight + lift * gesture_weight,
            bank=0.66 * motion.lean * weight,
        )
        # The lens and both hands ride with the upper body. Keep the aiming
        # transform separate from this visual posture between subjects.
        camera = rotation(x=self.pitch)
        camera[:3, 3] = mesh.EYE
        return torso, head, torso @ camera


class Press:
    def __init__(self, gpu, road, terrain, direction):
        self.gpu, self.road, self.terrain = gpu, road, terrain
        self.direction = direction
        self.pairs = {}
        self.mounts = []
        self.gear = {}
        self.pending = []
        self.recent = deque()
        self.contest_shutters = deque()
        self.roll = deque(maxlen=36)
        self.rows = {}

    def install(self, site, station, *, foundation=None):
        if foundation is None:
            foundation = _foundation(site, self.terrain)
        self.mounts.append((station, -1, 0, site.ox, site.oy, site.vx, site.vy, foundation))
        z = foundation + DECK
        pair = []
        for long_lens in (True, False):
            # Put the telephoto downstream so it can shoot through the opening
            # towards the approach. The short zoom catches the passing car.
            side = SITES[station] * self.direction
            base = rotation(atan2(-site.vx, site.vy) - side * 0.27)
            base[:3, 3] = site.p((-0.82 if long_lens else 0.82) * side, 0, z)
            x, y = self.road[
                (station - self.direction * _lead(long_lens)) % len(self.road)
            ]
            standby = (x, y, self.terrain.sample(x, y) + AIM_HEIGHT)
            person = Photographer(station, long_lens, base, standby, self.road[station])
            index = len(self.pairs) * 2 + len(pair)
            lower, upper, head, camera, person.neck = model(
                self.gpu, f"press-{index}", mesh.photographer_parts, index, long_lens, count=5
            )
            person.legs, person.torso = self.gpu._mesh(lower), self.gpu._mesh(upper)
            person.head = self.gpu._mesh(head)
            if long_lens not in self.gear:
                flash = self.gpu._mesh(mesh.flash(long_lens))[0], None
                self.gear[long_lens] = self.gpu._mesh(camera), flash
            pair.append(person)
        self.pairs[station] = tuple(pair)

    def frame(self, poses, offsets, dt, *, now=None, incidents=(), field=(), passes=()):
        self.pending.clear()
        if dt is None:
            self.recent.clear()
            self.contest_shutters.clear()
        while self.recent and now - self.recent[0][0] >= 5:
            self.recent.popleft()
        while self.contest_shutters and now - self.contest_shutters[0][0] >= 1:
            self.contest_shutters.popleft()
        subjects = press_contests.contests(poses, passes, now)
        parts = []
        for pair, distances in zip(self.pairs.values(), offsets, strict=True):
            for person in pair:
                shot = person.shoot(
                    poses, distances, dt, incidents, subjects=subjects,
                    now=now, shutters=self.contest_shutters,
                )
                if person.report is not None or dt is None:
                    shot = person.cover(now, dt, field, self.recent)
                if shot:
                    self.pending.append(shot)
                camera, flash = self.gear[person.long_lens]
                torso, head, lens = person.waiting_pose(distances, now)
                parts.extend(
                    (
                        (person.legs, person.base),
                        (person.torso, torso),
                        (person.head, head),
                        (camera, lens),
                    )
                )
                if now is not None and 0 <= now - person.last_shot < 0.055:
                    parts.append((flash, lens))
        return parts

    def capture(self, poses, paint, conditions, scene, view):
        # Keep immutable rows of tyre marks. Most frames share every row,
        # without a GPU readback or a copy of the whole circuit per photo.
        for (x, y, w, h), data in getattr(view, "patches", ()):
            blank = bytes(self.gpu.rubber.size[0])
            for i in range(h):
                row = self.rows.get(y + i, blank)
                strip = data[i * w : (i + 1) * w]
                self.rows[y + i] = row[:x] + strip + row[x + w :]
        for shot in self.pending:
            shot.poses = tuple(poses)
            shot.paint = paint
            shot.conditions = conditions
            shot.exposed_scene = scene
            shot.emissions = dict(getattr(view, "emissions", {}) or {})
            shot.rows = self.rows.copy()
            self.roll.append(shot)
        self.pending.clear()

    @contextmanager
    def road_at(self, shot):
        """Show the rubber at exposure time and leave the live track intact."""
        rubber = self.gpu.rubber
        width = rubber.size[0]
        blank = bytes(width)
        restore = []
        try:
            for y, live in self.rows.items():
                old = shot.rows.get(y, blank)
                if old is not live:
                    rect = (0, y, width, 1)
                    restore.append((rect, live))
                    rubber.write(old, viewport=rect, alignment=1)
            yield
        finally:
            for rect, live in restore:
                rubber.write(live, viewport=rect, alignment=1)
