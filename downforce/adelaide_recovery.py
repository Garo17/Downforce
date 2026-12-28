"""The East End tow tractor and the handover to the nearest lifting crew."""

from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, tau
from types import SimpleNamespace

import numpy as np

from .car_mesh import _Mesh
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL, Side, Stance, Uniform, move, person
from .livery_1989 import lettering
from .recovery import verge
from .recovery_cranes import Cranes
from .scene3d import rotation

GOLD, RED, BLACK = 0xFFB815, 0xB52A23, 0x21212A


@lru_cache(maxsize=1)
def _tractor():
    m = _Mesh()
    # Low ballast block, steps, mudguards, bonnet and grille.
    m.box((0, 0, 0.31), (2.47, 1.05, 0.30), INK)
    m.box((0.78, 0, 0.67), (0.81, 1.03, 0.53), GOLD)
    m.box((1.19, 0, 0.68), (0.04, 0.61, 0.38), INK)
    for i in range(6):
        m.box((1.22, 0, 0.526 + i * 0.06), (0.02, 0.59, 0.012), METAL)
    m.box((-0.98, 0, 0.65), (0.46, 1.03, 0.40), GOLD)
    m.box((-0.36, 0, 0.61), (0.50, 0.50, 0.27), BLACK)
    m.box((-0.62, 0, 0.88), (0.12, 0.49, 0.56), BLACK)
    m.box((-0.11, 0, 1.88), (1.57, 1.25, 0.083), IVORY)
    m.box((-0.11, 0, 1.81), (1.46, 1.16, 0.062), INK)
    for sign in (-1, 1):
        y = sign * 0.54
        for x in (-0.77, 0.78):
            m.box((x, y, 0.688), (0.83, 0.34, 0.075), GOLD)
            m.box((x, y * 1.25, 0.808), (0.80, 0.046, 0.17), RED)
            lettering(
                m,
                "TOW",
                IVORY,
                lambda u, v, x=x, y=y, sign=sign: (
                    x + sign * u * 0.55,
                    y * 1.296,
                    0.81 + 0.126 * v,
                ),
                (0, sign, 0),
            )
        m.box((0.04, y, 0.263), (0.68, 0.29, 0.07), METAL)
        m.rod((-0.74, y, 0.64), (-0.74, y, 1.88), 0.035, INK)
        m.rod((0.52, y, 0.64), (0.42, y, 1.87), 0.029, INK)
        m.box((-1.222, y * 0.72, 0.67), (0.044, 0.20, 0.115), RED)
        m.rod(
            (1.18, 0.79 * y, 0.77),
            (1.24, 0.79 * y, 0.77),
            0.081,
            IVORY,
            n=12,
            caps=True,
        )
    m.rod((0.38, 0, 0.57), (0.116, 0, 1.07), 0.034, INK)
    for i in range(18):
        a, b = i * tau / 18, (i + 1) * tau / 18
        m.rod(
            *[
                (0.12 + 0.11 * cos(t), 0.18 * sin(t), 1.08 + 0.1 * cos(t))
                for t in (a, b)
            ],
            0.016,
            BLACK,
        )
    m.rod((0, 0, 1.92), (0, 0, 2.02), 0.106, BLACK, n=16, caps=True)
    m.rod((0, 0, 2.02), (0, 0, 2.14), 0.089, 0xFF7613, n=16, caps=True)

    def seat(s):
        return Side(
            (s * 0.17, 0.37, 0.57),
            ((s * 0.18, 0.53), -s * 0.1, 0),
            (s * 0.245, 0.19, 0.76),
            (s * 0.17, 0.49, 0.78),
        )

    pose = Stance(0.565, 0.12, 0.1, -0.07, seat(-1), seat(1))
    face = Head(0xCE8A56, 0x38291E, cap_colour=RED, sunglasses=True, headset=True)
    body, head = person(pose, face, Uniform(RED, GOLD, trousers=INK, long_sleeves=True))
    driver = move(
        np.concatenate((body, head)), (-0.37, 0, 0.30), rotation(-pi / 2)[:3, :3]
    )
    wheel = _Mesh()
    wheel.rod((0, -0.125, 0), (0, 0.125, 0), 0.31, BLACK, caps=True, n=24)
    wheel.rod((0, -0.133, 0), (0, 0.133, 0), 0.186, IVORY, caps=True, n=16)
    wheel.rod((0, -0.143, 0), (0, 0.143, 0), 0.088, INK, caps=True, n=12)
    for a in np.arange(6) * tau / 6:
        x, z = 0.125 * cos(a), 0.125 * sin(a)
        wheel.rod((x, -0.145, z), (x, 0.145, z), 0.016, METAL, caps=True)
    beacon = _Mesh()
    beacon.ball((0.061, 0, 2.088), (0.049, 0.065, 0.065), 0xFFDC53)
    flash = beacon.finish().copy()
    flash[:, 6:9] *= 3.5
    return np.concatenate((m.finish(), driver)), wheel.finish(), flash


def _drawbar():
    bar = _Mesh()
    bar.rod((0, 0, 0), (1, 0, 0), 0.033, GOLD, caps=True)
    bar.rod((0.05, 0, 0), (0.26, 0, 0), 0.043, INK)
    return bar.finish()


def tow_pose(job, now, path, terrain):
    """One surveyed position for both the incident camera and the tow hitch."""
    sign = 1 if job.route > 0 else -1
    approach = max(0, job.depart - now - 1.5)
    leave = max(0, now - (job.ready - 4) - 0.5)
    along = job.along(now)
    offset = (5.62 if job.medical else 3.95) + approach**2 + 1.7 * leave**2
    rear, angle = verge(*path, job.side, along)
    # Inside a hairpin, measure hitch clearance in world metres.
    low, high = 0.0, 2.5 * offset
    for _ in range(13):
        delta = (low + high) * 0.5
        xy, heading = verge(*path, job.side, along + sign * delta)
        if hypot(*(xy - rear)) < offset:
            low = delta
        else:
            high = delta
    m = rotation(heading + (pi if sign < 0 else 0))
    m[:3, 3] = *xy, terrain.sample(*xy)
    travel = (along - job.station) * sign + offset
    return m, rear, angle, travel, not (approach or leave)


class Removal:
    def __init__(self, gpu, track, road, normal, walls, terrain):
        self.gpu, self.terrain = gpu, terrain
        self.path = road, normal, walls
        self.cranes = Cranes(gpu, track, terrain)
        self.tug = self.riggers = self.cleaners = self.drawbar = None
        self.truck = {}
        self.reverse = track.reverse
        self.previous = None

    def _tow(self, job, now):
        if not job.route or now < job.depart - 5 or now >= job.ready:
            return
        sign = 1 if job.route > 0 else -1
        m, rear, angle, travel, hooked = tow_pose(job, now, self.path, self.terrain)
        if job.medical:
            from .heavy_recovery import parts

            for key, data, model in parts(now - job.depart, travel, -job.side * sign):
                if key not in self.truck:
                    self.truck[key] = self.gpu._mesh(data)
                yield self.truck[key], m @ model
        else:
            if self.tug is None:
                self.tug = tuple(self.gpu._mesh(v) for v in _tractor())
            tractor, wheel, beacon = self.tug
            yield tractor, m
            yield beacon, m @ rotation(now * tau * 2.3)
            for x in (-0.77, 0.78):
                for side in (-1, 1):
                    spin = rotation(y=travel / 0.31)
                    spin[:3, 3] = x, side * 0.53, 0.31
                    yield wheel, m @ spin
        if not hooked:
            return
        if self.drawbar is None:
            self.drawbar = self.gpu._mesh(_drawbar())
        origin = m[:3, 3] - m[:3, 0] * (2.69 if job.medical else 1.23) + (0, 0, 0.32)
        x = 2.09 if sign > 0 else -1.52
        target = (
            rear[0] + x * cos(angle),
            rear[1] + x * sin(angle),
            self.terrain.sample(*rear) + 0.31,
        )
        dx, dy, dz = target - origin
        rod = rotation(atan2(dy, dx), -atan2(dz, hypot(dx, dy)))
        rod[:3, 3] = origin
        rod[:3, 0] = dx, dy, dz
        yield self.drawbar, rod

    def frame(self, poses, jobs, clearances, now, *, npc_hits=()):
        cranes = self.cranes.frame(jobs, now)
        if not jobs and not clearances:
            return cranes, (), ()
        stamp = jobs, clearances, now, npc_hits
        if stamp == self.previous:
            return self.parts
        parts, warnings = [], []
        for job in jobs:
            if not job.started <= now < job.end:
                continue
            if now < job.lift + 6:
                xy, _ = verge(*self.path, job.side, job.along(now))
                warnings.append(SimpleNamespace(x=xy[0], y=xy[1]))
            parts.extend(self._tow(job, now))
            if now < job.ready - 3:
                continue
            if self.riggers is None:
                from .recovery_crew import RecoveryCrew

                self.riggers = RecoveryCrew(self.gpu, self.terrain)
            mount = self.cranes.mounts[job.crane]
            parts.extend(
                self.riggers.frame(
                    job,
                    now,
                    *mount.pose(job, now),
                    mount.pickup,
                    mount.heading,
                    mount.landing,
                )
            )
        if clearances:
            if self.cleaners is None:
                from .cleanup import Cleanup

                self.cleaners = Cleanup(
                    self.gpu, *self.path, self.terrain, self.reverse
                )
            parts.extend(self.cleaners.frame(poses, clearances, now, npc_hits=npc_hits))
        self.parts = cranes, tuple(parts), tuple(warnings)
        self.previous = stamp
        return self.parts
