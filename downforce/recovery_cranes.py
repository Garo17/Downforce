"""Sample the crane and suspended car from the same race clock."""

from dataclasses import dataclass
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin, tau

import numpy as np

from .adelaide import cross_sections, wall_distances
from .adelaide_cranes import (
    _INK,
    _RED,
    _WHITE,
    _YELLOW,
    JACKS,
    MOUNTS,
    PAD,
    PIVOT,
    SPAN,
    travelling_block,
    turntable,
)
from .car_mesh import _Mesh as Hardware
from .goldstone import STEEL, _Mesh, _Site
from .human_heads import Head
from .human_mesh import Side, Stance, Uniform, move, person
from .scene3d import rotation
from .trackside_idle import idle

SITES = {station: mount[0] for station, mount in MOUNTS.items()}
HOOK_HEIGHT = 2.60  # Saddle above the car's road reference.
_PADS = np.array(
    [
        (x + dx, side * SPAN + dy)
        for x in JACKS
        for side in (-1, 1)
        for dx in (-PAD / 2, PAD / 2)
        for dy in (-PAD / 2, PAD / 2)
    ]
)


def _ease(t, a, b):
    k = min(1, max(0, (t - a) / (b - a)))
    return k * k * (3 - 2 * k)


@dataclass(frozen=True)
class _Mount:
    pivot: np.ndarray
    rest: np.ndarray
    pickup: np.ndarray
    landing: np.ndarray
    heading: float
    height: float

    def pose(self, job, now):
        # Take the strain vertically. Wait for all four tyres to clear the
        # catch fence before bringing the car in over the recovery apron.
        raise_car = _ease(now, job.lift, job.lift + 4)
        carry = _ease(now, job.lift + 4, job.landed - 4)
        lower = _ease(now, job.landed - 4, job.landed)
        car = self.pickup + (self.landing - self.pickup) * carry
        clear = max(self.pickup[2], self.landing[2]) + 5.65
        car[2] = (
            self.pickup[2]
            + (clear - self.pickup[2]) * raise_car
            - (clear - self.landing[2]) * lower
        )
        # A small yaw under the swivel settles before the tyres touch down.
        heading = self.heading + 0.074 * sin(pi * carry) * sin(tau * carry)
        hook = car + (0, 0, HOOK_HEIGHT)
        if now < job.ready + 3 or now > job.landed + 2:
            # Move out above the fence first, then pay out line. Reverse
            # that order after release so the block clears the riggers.
            out = _ease(now, job.ready - 5, job.ready) - _ease(now, job.landed + 4, job.end)
            down = _ease(now, job.ready, job.ready + 3) - _ease(
                now, job.landed + 2, job.landed + 4
            )
            hook[:2] = self.rest[:2] + out * (hook[:2] - self.rest[:2])
            hook[2] = self.rest[2] + down * (hook[2] - self.rest[2])
        return car, heading, hook


def _mount(station, road, normal, walls, terrain):
    side, setback, slew, reach, height = MOUNTS[station]
    n = normal[station]
    along = np.array((n[1], -n[0]))
    front = -side * n
    right = -side * along
    wall = road[station] - front * walls[int(side > 0)][station]
    origin = wall - front * setback
    # Match goldstone._Mesh.vertices, even on a cached scenery load. Only
    # the corners of the four deployed outrigger pads touch the ground.
    pads = (origin + _PADS @ np.array((right, front))).astype("f4")
    level = max(terrain.sample(*origin), terrain.sample(*pads.T).max())
    pivot = np.array((*(origin + PIVOT * right), level))
    rest_xy = pivot[:2] + (reach + 0.29) * (front * cos(slew) + right * sin(slew))
    rest = np.array((*rest_xy, level + height - 4.8 - 1.31))
    pickup = wall + 1.5 * front
    # This strip is clear of the public stands, TV towers and tree lines at
    # all five sites. Keep the car parallel to the wall for the receiving team.
    landing = wall - 9 * front - 3.8 * along
    return _Mount(
        pivot,
        rest,
        np.array((*pickup, terrain.sample(*pickup))),
        np.array((*landing, terrain.sample(*landing))),
        atan2(along[1], along[0]),
        level + height,
    )


def crane_pose(job, now, road, normal, walls, terrain):
    """Car origin, car heading and hook saddle in absolute world coordinates."""
    return _mount(job.crane, road, normal, walls, terrain).pose(job, now)


_SEAT = (-1.01, 0.50, 2.40)
_CHIN = np.add(_SEAT, (0, 0, 0.49)) + rotation(x=-0.12)[:3, :3] @ (0, 0.038, 0.612)
_BOOM = 8.3


def _cab():
    """A seated operator between twin levers, looking out along the hoist."""
    site = _Site(_Mesh(), (0, 0), (0, 1))
    turntable(site, staffed=True)
    # Counterweight, white work lamps and the swivel pins through the boom.
    for side in (-1, 1):
        site.box(-1.01 + side * 0.46, 1.77, 3.87, 0.15, 0.10, 0.11, _WHITE, 0.7)
        site.box(side * 0.56, -0.68, 2.93, 0.17, 0.58, 0.34, _YELLOW)
        for i in range(4):
            x = side * (0.06 + 0.31 * i)
            site.mesh.quad(
                (x, -2.38, 2.43),
                (x + side * 0.16, -2.38, 2.43),
                (x + side * 0.38, -2.38, 3.11),
                (x + side * 0.22, -2.38, 3.11),
                _WHITE,
            )
    m = Hardware()
    m.box((0, -0.17, 0.59), (0.49, 0.10, 0.61), _INK)
    m.box((0, 0.09, 0.33), (0.51, 0.47, 0.10), 0x41475C)
    m.box((0, 0.72, 0.47), (0.73, 0.16, 0.20), _INK)
    for x in (-0.20, 0, 0.20):
        m.rod((x, 0.62, 0.50), (x, 0.65, 0.50), 0.053, _WHITE, caps=True, n=12)
        m.rod((x, 0.613, 0.50), (x + 0.03, 0.613, 0.52), 0.006, _RED)

    def side(sign):
        x = 0.264 * sign
        m.box((x, 0.28, 0.44), (0.09, 0.39, 0.19), _INK)
        m.rod((x, 0.38, 0.53), (x, 0.44, 0.75), 0.014, STEEL)
        m.rod((x, 0.435, 0.73), (x, 0.456, 0.81), 0.025, _RED, caps=True)
        return Side(
            (sign * 0.17, 0.39, 0.47),
            ((sign * 0.17, 0.52), -sign * 0.1, 0),
            (x, 0.13, 0.70),
            (x, 0.417, 0.735),
        )

    stance = Stance(0.49, 0.12, 0, 0, side(-1), side(1))
    uniform = Uniform(0xED4C18, _WHITE, _YELLOW, _INK, long_sleeves=True)
    head = Head(
        0xCA8557, _INK, moustache=True, cap_colour=_YELLOW, headset=True, microphone=True
    )
    body, face = person(stance, head, uniform)
    cab = np.vstack((site.mesh.vertices(), move(body, _SEAT), move(m.finish(), _SEAT)))
    return cab, move(face, np.subtract(_SEAT, _CHIN))


def _section(index):
    """Fixed-length nested box sections, each measured back from its collar."""
    m = Hardware()
    w = (0.82, 0.66, 0.49, 0.34)[index]
    length = _BOOM if not index else 8.0
    colour = _YELLOW if index < 2 else _INK
    m.box((0, -length / 2, 0), (w, length, 1.19 * w), colour)
    m.box((0, -0.13, 0), (w + 0.105, 0.26, 1.19 * w + 0.10), _RED)
    m.box((0, -0.32, 0), (w + 0.02, 0.08, 1.19 * w + 0.02), _WHITE)
    for side in (-1, 1):
        m.box((side * w / 2, -length / 2, -0.34 * w), (0.036, length, 0.035), STEEL)
        for z in (-0.39 * w, 0.39 * w):
            x = side * (w / 2 + 0.04)
            m.rod((x, -0.13, z), (x * 1.085, -0.13, z), 0.036, STEEL, caps=True)
    if index:
        return m.finish()
    # Keep the contractor's name on the fixed sleeve, clear of moving collars.
    paint = _Mesh()
    for side in (-1, 1):
        face = _Site(paint, (side * (w / 2 + 0.009), -length / 2), (side, 0))
        face.lettering("RECOVERY", (0, 0, 0.05), 0.114, (0, -0.073), _INK)
    return np.vstack((m.finish(), paint.vertices()))


@lru_cache(maxsize=1)
def _hardware():
    cab, head = _cab()
    parts = {"cab": cab, "head": head}
    for i in range(4):
        parts[i] = _section(i)
    for name, length, radius, paint in (
        ("ram", 2.76, 0.17, _YELLOW),
        ("piston", -2.6, 0.105, STEEL),
        ("rope", 1, 0.024, _INK),
    ):
        m = Hardware()
        m.rod((0, 0, 0), (0, length, 0), radius, paint, n=10, caps=True)
        if name == "ram":
            m.rod((0, 2.63, 0), (0, 2.77, 0), 0.185, _INK, n=12, caps=True)
        parts[name] = m.finish()
    tip, lines = Hardware(), Hardware()
    tip.box((0, -0.10, 0.02), (0.70, 0.54, 0.64), _YELLOW)
    tip.box((0, -0.10, 0.43), (0.22, 0.22, 0.22), _RED)
    for side in (-1, 1):
        x = side * 0.17
        tip.rod((x - 0.05, 0.12, 0), (x + 0.05, 0.12, 0), 0.17, _INK, n=16, caps=True)
        tip.rod((0, 0.12, 0), (side * 0.38, 0.12, 0), 0.077, STEEL, n=10, caps=True)
        lines.rod((x, 0, 0), (x, 0, 1), 0.0285, _INK)
    parts["tip"], parts["falls"] = tip.finish(), lines.finish()
    block = _Site(_Mesh(), (0, 0), (0, 1))
    travelling_block(block, 0, 1.31)  # origin at the saddle of the J
    parts["hook"] = block.mesh.vertices()
    return parts


def _at(base, x, y, z, pitch=0, yaw=0):
    out = base @ rotation(yaw, x=pitch)
    out[:3, 3] = (base @ (x, y, z, 1))[:3]
    return out


def _parts(mount, hook):
    """Solve the turntable, telescope, hydraulic cylinder and cable payout."""
    dx, dy, _ = hook - mount.pivot
    reach = hypot(dx, dy) - 0.29
    base = rotation(atan2(-dx, dy))
    base[:3, 3] = mount.pivot
    yield "cab", base
    pitch = atan2(hook[2] - mount.pivot[2] - _CHIN[2], reach)
    yield "head", _at(base, *_CHIN, pitch=pitch, yaw=atan2(_CHIN[0], reach))

    # Luff the jib as the telescoping sections run out. The four rigid
    # sections overlap at full reach. No section or collar changes length.
    height = mount.height + 2.5 * _ease(reach, 10, 19)
    rise = height - mount.pivot[2] - 2.98
    run = reach + 0.69
    boom = _at(base, 0, -0.69, 2.98, pitch=atan2(rise, run))
    extend = (hypot(run, rise) - _BOOM) / 3
    for i in range(4):
        yield i, _at(boom, 0, _BOOM + extend * i, 0)

    # The piston pin is fixed to the outer sleeve. Orient both halves of
    # the ram between their pins rather than scaling a single cylinder.
    pin = _at(boom, 0, 5.50, -0.44)
    offset = base[:3, :3].T @ (pin[:3, 3] - base[:3, 3])
    tilt = atan2(offset[2] - 2.30, offset[1] - 1.52)
    yield "ram", _at(base, 0, 1.52, 2.30, pitch=tilt)
    yield "piston", _at(base, *offset, pitch=tilt)
    up = height - mount.pivot[2] + 0.32 - 3.45
    span = reach - 0.18 + 1.76
    rope = _at(base, 0, -1.76, 3.45, pitch=atan2(up, span))
    rope[:3, 1] *= hypot(span, up)
    yield "rope", rope
    yield "tip", _at(base, 0, reach, height - mount.pivot[2])
    block = base.copy()
    block[:3, 3] = hook
    falls = block.copy()
    falls[2, 3] += 1.31
    falls[2, 2] = height - hook[2] - 1.31
    yield "falls", falls
    yield "hook", block


class Cranes:
    def __init__(self, gpu, track, terrain):
        road, normal, _ = cross_sections(track)
        walls = wall_distances(track)
        self.mounts = {s: _mount(s, road, normal, walls, terrain) for s in SITES}
        self.meshes = {k: gpu._mesh(v) for k, v in _hardware().items()}
        self.parked = {s: self._pose(m, m.rest) for s, m in self.mounts.items()}
        self.previous = None

    def _pose(self, mount, hook):
        return tuple((self.meshes[k], model) for k, model in _parts(mount, hook))

    def frame(self, jobs, now):
        key = tuple(j for j in jobs if j.ready - 5 < now < j.end)
        stamp = (key, now)
        if stamp != self.previous:
            active = {job.crane: job for job in key}
            parts = []
            for station, parked in self.parked.items():
                if station in active:
                    mount = self.mounts[station]
                    hook = mount.pose(active[station], now)[2]
                    parts.extend(self._pose(mount, hook))
                else:
                    # Only the head turns. Reuse the complete parked machinery.
                    motion = idle(f"crane/{station}", now)
                    mesh, head = parked[1]
                    parts.append(parked[0])
                    parts.append((mesh, head @ rotation(motion.yaw, x=motion.pitch)))
                    parts.extend(parked[2:])
            self.parts = tuple(parts)
            self.previous = stamp
        return self.parts

    @staticmethod
    def draw(matrix, planes, parts, layer):
        if not parts:
            return
        # Cull complete cranes. An off-camera cab can have a load in full view.
        count = len(parts) // len(SITES)
        centres = np.array([model[:, 3] for _, model in parts[::count]])
        radii = 32 * np.linalg.norm(planes[:, :3], axis=1)
        for i in np.flatnonzero((centres @ planes.T >= -radii).all(axis=1)):
            for mesh, model in parts[i * count : (i + 1) * count]:
                matrix.write(model.T.tobytes())
                mesh[layer].render()
