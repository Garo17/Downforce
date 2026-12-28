"""Track maintenance figures posed on the race clock."""

from dataclasses import dataclass
from functools import lru_cache
from math import asin, atan2, cos, hypot, pi, remainder, sin, tau

import numpy as np

from . import crew_rig
from . import human_mesh as human
from .adelaide import PIT_IN, PIT_OUT, PIT_WALL
from .car_mesh import _Mesh
from .crew_motion import ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL
from .rescue_mesh import STRIDE, _stride
from .scene3d import rotation
from .track_design import WALL_THICKNESS_M

APPROACH = 2.5
WITHDRAW = 2.5
WORK = {"oil": 4.5, "debris": 3.0}


def safe_window(hazard, cars):
    """Leave time to withdraw even if a car accelerates round a blind bend.

    Bound travel by distance, including for cars currently pointing away.
    The margin covers the next dispatch check and the walk to the barrier.
    """
    seconds = WITHDRAW + 0.9
    for car in cars:
        reach = 16 + seconds * hypot(car.vx, car.vy) + 0.5 * 10 * seconds**2
        if hypot(car.x - hazard.x, car.y - hazard.y) <= reach:
            return False
    return True


_NAVY, _VEST, _ENAMEL = 0x203B61, 0xCAF22B, 0xE84F17
_HEADS = (
    Head(0xB5744C, 0x402519, moustache=True, trim=_VEST, sunglasses=True),
    Head(
        0xE8A679, 0x79432C, 72, cap_colour=_NAVY, peak=IVORY, trim=_VEST, headset=True
    ),
)


def _vest(m):
    # Two reflective bands, radio on the chest, belt pouches at the back.
    for side in (-1, 1):
        m.box((0, side * 0.144, 0.25), (0.246, 0.01, 0.043), IVORY)
        m.box((side * 0.102, -0.139, 0.079), (0.088, 0.05, 0.135), INK)
        m.box((side * 0.102, -0.168, 0.108), (0.092, 0.012, 0.036), _NAVY)
    m.box((-0.087, 0.155, 0.389), (0.075, 0.047, 0.141), INK)
    m.rod((-0.11, 0.166, 0.458), (-0.128, 0.16, 0.576), 0.006, INK)
    for i in range(4):
        m.box((-0.087, 0.18, 0.437 - i * 0.01), (0.053, 0.003, 0.004), METAL)


def _worker(index):
    # Reuse the full pit skeleton, including its two-link arm and leg solves.
    rig = crew_rig.rig("carrier", _NAVY, False, variant="fresh").copy()
    head = _HEADS[index]
    shirt = human.Uniform(_VEST, INK, long_sleeves=True)
    torso = _Mesh()
    torso.vertices.extend(human._shirt(shirt, head.skin, _vest))
    torso.ball((0, 0, 0), (0.196, 0.144, 0.137), shirt.trousers, 0.08, 12, 6)
    human._limb(
        torso,
        (0, 0, 0.51),
        (0, 0.018, 0.669),
        [(0, 0.073, head.skin), (1, 0.058, head.skin)],
    )
    rig["torso"] = torso.finish()
    rig["head"] = head_mesh(head)
    shoe = _Mesh()
    human._shoe(shoe, (0, 0), 0, 0, human.Shoes(INK, INK, METAL, _NAVY, INK))
    rig["left_shoe"] = rig["right_shoe"] = shoe.finish()
    return rig


def _brush():
    m = _Mesh()
    m.box((0, 0, 0.079), (0.62, 0.097, 0.037), 0xBE8749)
    m.box((0, 0, 0.1), (0.18, 0.075, 0.018), _ENAMEL)
    for i in range(26):
        x = (i - 12.5) * 0.023
        m.box((x, 0, 0.032), (0.022, 0.089, 0.064), (0x44281C, INK, 0x755032)[i % 3])
    return m.finish()


def _pan():
    """Long-handled steel dustpan with its mouth facing the sweeper."""
    m = _Mesh()
    m.box((0, 0.081, 0.018), (0.56, 0.29, 0.024), METAL)
    m.box((0, -0.065, 0.098), (0.56, 0.02, 0.178), _ENAMEL)
    for side in (-1, 1):
        m.box((side * 0.271, 0.076, 0.068), (0.018, 0.282, 0.115), _ENAMEL)
        m.rod((side * 0.22, -0.073, 0.14), (0, 0, 0.16), 0.012, INK)
    return m.finish()


def _handle():
    m = _Mesh()
    for lower, upper, r, paint in (
        (0, 0.122, 0.029, METAL),
        (0.118, 1.21, 0.018, 0xDCA361),
        (1.21, 1.373, 0.023, INK),
        (1.373, 1.396, 0.024, _ENAMEL),
    ):
        m.rod((0, 0, lower), (0, 0, upper), r, paint, n=10, caps=True)
    return m.finish()


def _pail():
    """Tip the can of absorbent about the two grips on its sides."""
    m = _Mesh()
    for a, b, radius, colour in (
        (-0.165, 0.135, 0.155, _ENAMEL),
        (-0.045, 0.013, 0.157, IVORY),
        (0.135, 0.145, 0.161, METAL),
        (0.145, 0.147, 0.147, 0xC69861),
    ):
        m.rod((0, 0, a), (0, 0, b), radius, colour, n=16, caps=True)
    m.rod((-0.25, 0, 0), (0.25, 0, 0), 0.024, INK, caps=True)
    return m.finish()


def _sand(stream):
    """Loose grains or the scattered coating on the tarmac."""
    rng = np.random.default_rng(712)
    m = _Mesh()
    if stream:
        for x, y, z in rng.uniform(-1, 1, (22, 3)):
            colour = (0xD4AF75, 0xECCD8E, 0xBD9469)[int(rng.integers(3))]
            m.box(
                (x * 0.054, y * 0.044, z * 0.049), (0.011, 0.014, 0.018), colour, 0.04
            )
        return m.finish()
    # Scatter flakes densely at the impact point and feather the outer edge.
    for x, y, h, a, size in rng.normal(size=(2200, 5)).tolist():
        if x * x + y * y > 6.4:
            continue
        colour = (0xDDC697, 0xC6B083, 0xE7D3A7, 0xAF9767)[int(h * 3) % 4]
        x, y, z = x * 0.302, y * 0.239, 0.029 + 0.002 * h
        r = 0.012 + 0.009 * abs(size)
        u, v = r * cos(a * 4), r * sin(a * 4)
        m.face(
            colour,
            (
                (x + u, y + v, z),
                (x - v, y + u, z + 0.004),
                (x - u, y - v, z),
                (x + v * 0.6, y - u * 0.6, z),
            ),
            0.04,
        )
    return m.finish()


def _fragments():
    """Short pieces of broken bodywork lying across the dustpan."""
    m = _Mesh()
    for i, colour in enumerate((0x8D3F18, INK, _NAVY, IVORY, INK, 0xEFA426)):
        m.box(
            ((i - 2.5) * 0.071, 0.062 + sin(7 * i) * 0.043, 0.048),
            (0.058, 0.10 + 0.04 * cos(i), 0.03),
            colour,
        )
    return m.finish()


@lru_cache(maxsize=1)
def _workers():
    return _worker(0), _worker(1)


def _upload_workers(gpu):
    buffers = {}
    people = []
    for worker in _workers():
        bones = {}
        for key, vertices in worker.items():
            if id(vertices) not in buffers:
                buffers[id(vertices)] = gpu._mesh(vertices)
            bones[key] = buffers[id(vertices)]
        people.append(bones)
    return people


@lru_cache(maxsize=1)
def _models():
    return (
        _workers(),
        {
            "brush": _brush(),
            "pan": _pan(),
            "fragments": _fragments(),
            "shaft": _handle(),
            "pail": _pail(),
            "sand": _sand(False),
            "stream": _sand(True),
        },
    )


def _at(x, y, z, yaw=0, pitch=0):
    m = rotation(yaw, x=pitch)
    m[:3, 3] = x, y, z
    return m


def _face(vector):
    return atan2(-vector[0], vector[1])


def _walk(age, length):
    # A short ease at either end, with a constant ground speed in between.
    t = min(1.0, max(0.0, age / length))
    if t < 0.2:
        return t * t / 0.32
    if t > 0.8:
        return 1 - (1 - t) ** 2 / 0.32
    return (t - 0.1) / 0.8


@dataclass(frozen=True, slots=True)
class CleanupRoute:
    xy: np.ndarray
    along: np.ndarray
    outward: np.ndarray
    distance: float
    escape_outward: np.ndarray
    escape_wall: float

    def target(self, helper):
        return self.xy + self.along * (1.1 if helper else -1.0)


def cleanup_route(job, road, normal, walls, direction):
    xy = np.array((job.x, job.y))
    dx, dy = road.T
    index = int(np.argmin((dx - job.x) ** 2 + (dy - job.y) ** 2))
    n = normal[index]
    along = direction * np.array((n[1], -n[0]))
    across = (xy - road[index]) @ n
    left, right = walls[0][index] + across, walls[1][index] - across
    divider = PIT_IN < remainder(index, len(road)) < PIT_OUT and across < PIT_WALL
    if divider:
        right = PIT_WALL - across
    outward = n if right < left else -n
    wall = min(left, right)
    # The verge at the pit divider is part of the ordinary staging route.
    # A struck worker needs cover clear of traffic in the live lane as well.
    escape_outward, escape_wall = (-n, left) if divider else (outward, wall)
    return CleanupRoute(
        xy, along, outward, max(0.0, min(11.0, wall - 0.75)), escape_outward, escape_wall
    )


@dataclass(frozen=True, slots=True)
class CleanupMotion:
    position: np.ndarray
    yaw: float
    age: float
    back: float
    shift: float
    walked: float

    @property
    def heading(self):
        return self.yaw + pi / 2

    def ground(self, terrain):
        x, y = map(float, self.position)
        return x, y, terrain.sample(x, y)


def cleanup_motion(job, route, now, helper):
    stop = job.finished if job.recall is None else job.recall
    age = min(now, stop) - job.started
    back = max(0.0, now - stop)
    travel = _walk(age, APPROACH)
    retreat = _walk(back, WITHDRAW)
    shift = route.distance * travel * (1 - retreat)
    position = route.target(helper) + route.outward * (route.distance - shift)
    yaw = _face(-route.along if helper else route.along)
    yaw += remainder(_face(-route.outward) - yaw, tau) * (
        1 - ease(age, APPROACH - 0.47, APPROACH)
    )
    yaw += remainder(_face(route.outward) - yaw, tau) * ease(back, 0.0, 0.51)
    walked = route.distance * travel * (1 + retreat)
    return CleanupMotion(position, yaw, age, back, shift, walked)


def cleanup_escape(route, terrain, helper, position):
    target = route.target(helper)

    def point(outset, lift=0.0):
        x, y = map(float, target + route.escape_outward * outset)
        return x, y, terrain.sample(x, y) + lift

    # Run out to the wall, cross the crest, and drop into its sheltered strip.
    wall = max(0.75, route.escape_wall)
    return (
        position,
        point(wall - 0.65),
        point(wall - 0.10, 1.25),
        point(wall + WALL_THICKNESS_M, 1.25),
        point(wall + WALL_THICKNESS_M + 1.60),
    )


def cleanup_hazard_key(hazard):
    return (
        f"cleanup:{hazard.kind}:{hazard.source}:{float(hazard.dropped)}:"
        f"{float(hazard.x)}:{float(hazard.y)}"
    )


def cleanup_key(job, helper):
    return f"{cleanup_hazard_key(job)}:{float(job.started)}:{int(helper)}"


def active_cleanup_hits(hits, now):
    return {
        hit.key: hit for hit in hits
        if hit.key.startswith("cleanup:") and hit.elapsed <= now < hit.end
    }


def _feet(surface, base, phase, walking):
    for side in (-1, 1):
        step, heel, rise = _stride((phase + (0.5 if side > 0 else 0)) % 1)
        heel *= walking
        x = side * (0.187 - 0.074 * walking)
        y = step * 0.86 * walking - side * (1 - walking) * 0.13
        pos = base[:2, 3] + base[:2, :2] @ (x, y)
        z = surface(*pos) - base[2, 3] + rise * walking
        z += max(0.212 * sin(heel), -0.08 * sin(heel))
        yield _at(x, y, z, -side * (0.2 - 0.15 * walking), -heel)


class Cleanup:
    """A sweeper and a second marshal with a dustpan or an absorbent pail."""

    def __init__(self, gpu, road, normal, walls, terrain, reverse):
        self.road, self.normal, self.walls = road, normal, walls
        self.terrain, self.direction = terrain, -1 if reverse else 1
        _, tools = _models()
        self.people = _upload_workers(gpu)
        self.tools = {key: gpu._mesh(vertices) for key, vertices in tools.items()}

    def _surface(self, model):
        """Follow the crown of the road across the width of each tool."""
        x, y = model[:2, 3]
        height = self.terrain.sample
        for j in (0, 1):
            dx, dy = model[:2, j] * 0.3
            model[2, j] = (height(x + dx, y + dy) - height(x - dx, y - dy)) / 0.6
        return model

    def _pour(self, parts, base, pail, t):
        # Ballistic clumps leave the rim every 40 ms. The race clock fixes
        # the position of each grain across the main, reflection and shadow views.
        x, y, z = (pail @ _at(0, 0.14, 0.147))[:3, 3]
        for i in range(11):
            age = 0.040 * (i + t * 25 % 1)
            h = z - 0.65 * age - 4.905 * age**2
            if h < 0.028 or age > t:
                break
            yaw = (t - age) * 13
            cluster = _at(x + age * 0.22 * sin(yaw), y + 0.91 * age, h, yaw=yaw)
            parts.append((self.tools["stream"], base @ cluster))

    def _work(self, parts, base, helper, oil, active, cycle, t, bob):
        """Attach palms to moving handles. The bristles only lift on the backstroke."""
        if helper and oil:
            tilt = active * (1.42 + 0.084 * sin(8 * t))
            pail = _at(0, 0.45 + 0.16 * active, 1.03 + bob, pitch=-tilt)
            parts.append((self.tools["pail"], base @ pail))
            if tilt > 1.1:
                self._pour(parts, base, pail, t)
            return [pail[:3, 3] + s * 0.205 * pail[:3, 0] for s in (-1, 1)]
        x = 0 if helper else 0.087 * sin(t * 3.7) * active
        reach = 0.73 if helper else 0.87 - 0.255 * cos(cycle)
        y = 0.59 + (reach - 0.59) * active
        z = self.terrain.sample(*(base[:2, 3] + base[:2, :2] @ (x, y))) - base[2, 3]
        z += (0.19 + bob) * (1 - active)
        if not helper:
            z += 0.078 * active * max(0, -sin(cycle)) ** 2
        head = self._surface(base @ _at(x, y, z))
        parts.append((self.tools["pan" if helper else "brush"], head))
        if helper and t > 0.42:
            parts.append((self.tools["fragments"], head))
        shaft = _at(
            x, y, z + (0.145 if helper else 0.087), pitch=asin((y - 0.36) / 1.4)
        )
        parts.append((self.tools["shaft"], base @ shaft))
        return [shaft[:3, 3] + h * shaft[:3, 2] for h in (0.94, 1.256)]

    def _person(self, parts, job, route, now, helper):
        motion = cleanup_motion(job, route, now, helper)
        base = _at(*motion.ground(self.terrain), motion.yaw)
        phase = motion.walked / (0.86 * STRIDE) + helper * 0.38
        walking = ease(motion.shift, 0, 0.31) * ease(
            route.distance - motion.shift, 0, 0.27
        )
        bob = walking * 0.037 * sin(phase * tau) ** 2
        t = motion.age - APPROACH
        oil = job.kind == "oil"
        cycle = tau * (t - (0.46 if oil else 0)) * 1.21
        active = ease(t, -0.2, 0.14) * (1 - ease(motion.back, 0, 0.24))
        if oil and helper:
            active *= 1 - ease(t, 1.27, 1.83)
        hands = self._work(parts, base, helper, oil, active, cycle, t, bob)
        lean = 0.112 + active * (0.18 if helper else 0.194 - 0.089 * cos(cycle))
        joints = crew_rig.pose(
            "gun",
            (0, 0, 0.872 + bob - 0.024 * active),
            lean,
            0.13 * sin(t * 2.38),
            -0.074 - active * 0.54,
            _feet(self.terrain.sample, base, phase, walking),
            hands,
            twist=walking * 0.084 * sin(phase * tau) + active * 0.085 * sin(cycle),
        )
        for bone, placement in joints.items():
            parts.append((self.people[helper][bone], base @ placement))

    def frame(self, poses, jobs, now, *, npc_hits=()):
        parts = []
        struck = active_cleanup_hits(npc_hits, now)
        for job in jobs:
            if not job.started <= now < job.end:
                continue
            route = cleanup_route(job, self.road, self.normal, self.walls, self.direction)
            for helper in (False, True):
                if not struck or cleanup_key(job, helper) not in struck:
                    self._person(parts, job, route, now, helper)
            if job.kind == "oil":
                stop = job.finished if job.recall is None else job.recall
                spread = ease(min(now, stop) - job.started - APPROACH, 0.15, 1.83)
                spread *= 1 - ease(now - stop, 0, 0.8)
                if spread > 0.02:
                    ground = _at(
                        job.x, job.y, self.terrain.sample(job.x, job.y), _face(route.along)
                    )
                    ground[:2, :2] *= spread
                    self._surface(ground)
                    parts.append((self.tools["sand"], ground))
        return tuple(parts)
