"""Observation room over the timing line, sampled on the simulation clock."""

from functools import lru_cache
from math import cos, pi, sin, tau

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from . import tower_mesh as tower
from .adelaide import cross_sections
from .car_mesh import _Mesh
from .crew_motion import ease
from .goldstone import _Site
from .human_heads import Head, head_mesh
from .human_mesh import INK, METAL, Uniform, move
from .scene3d import rotation
from .tower_mesh import BLUE, GOLD, NAVY, RED, WHITE
from .trackside_idle import idle, personal_time

_CREW = (
    Head(0xDB9667, 0x77716B, 71, moustache=True, cap=0, headset=True, microphone=True),
    Head(0x965435, 0x2C2221, 60, part=-1, cap=0, headset=True, trim=GOLD),
    Head(0xE8A475, 0x844C30, 65, cap=0, sunglasses=True, headset=True, microphone=True, trim=BLUE),
)


def tower_transform(road, normal, terrain):
    """World frame at the director's feet. Positive Y looks over the pit wall."""
    from .adelaide_pits import CONTROL_ROOF

    # The last bay of the temporary garages is at station 8. Match the
    # highest corner supporting its level roof in goldstone._Mesh.vertices.
    vx, vy = -normal[8]
    bay = _Site(None, road[8] + 24.25 * normal[8], (vx, vy))
    corners = [bay.p(x, y, 0)[:2] for x in (-15, 15) for y in (-5.5, 5.22)]
    highest = terrain.sample(*np.asarray(corners, dtype="f4").T).max()
    x, y, roof = bay.p(*CONTROL_ROOF)
    return np.array(
        ((vy, vx, 0, x), (-vx, vy, 0, y), (0, 0, 1, highest + roof + 0.26), (0, 0, 0, 1)),
        dtype="f4",
    )


def _at(x=0, y=0, z=0, angle=0):
    model = rotation(angle)
    model[:3, 3] = (x, y, z)
    return model


def _badges(m, index):
    # Buttoned epaulettes, official's pass, pen and the director's tie bar.
    for s in (-1, 1):
        x = s * 0.155
        m.box((x, 0.009, 0.543), (0.105, 0.079, 0.017), NAVY)
        for j in range(3 if index == 0 else 1):
            m.box((x + s * (0.038 - j * 0.016), 0.009, 0.553), (0.008, 0.079, 0.006), GOLD)
        m.box((s * 0.106, 0.147, 0.307), (0.102, 0.009, 0.086), 0xD5DFE2)
        m.box((s * 0.106, 0.155, 0.341), (0.112, 0.008, 0.024), WHITE)
    m.box((-0.106, 0.158, 0.39), (0.123, 0.012, 0.046), NAVY)
    tower._label(m, ("DIR", "TIME", "COM")[index], (-0.106, 0.166, 0.391), 0.099, 0.025)
    m.box((0.095, 0.15, 0.407), (0.011, 0.009, 0.119), RED)
    m.box((0.119, 0.15, 0.401), (0.011, 0.009, 0.107), INK)
    tie = NAVY if index == 0 else 0x9E2636
    m.box((0, 0.154, 0.49), (0.053, 0.019, 0.044), tie)
    m.face(
        tie,
        [
            (0, 0.159, 0.162),
            (-0.039, 0.159, 0.2),
            (-0.017, 0.159, 0.477),
            (0.017, 0.159, 0.477),
            (0.039, 0.159, 0.2),
        ],
    )
    m.box((0, 0.164, 0.296), (0.067, 0.009, 0.009), GOLD)


def _palm(index, s, skin):
    m = _Mesh()
    # Palms are flat on desks. The director extends one index finger
    # toward pit exit and the scorer keeps a pencil between two fingers.
    m.ball((0, 0, 0), (0.047, 0.056, 0.025), skin, n=9, m=5)
    for j in range(4):
        x = s * (j - 1.5) * 0.019
        curl = 0.033 if index == 0 and s == 1 and j else 0.002
        m.rod(
            (x, 0.024, 0), (x, 0.077 - curl - 0.004 * j, -0.008 - curl), 0.011, skin, n=7, caps=True
        )
    m.rod((-s * 0.028, -0.017, -0.002), (-s * 0.058, 0.032, -0.009), 0.016, skin, n=7, caps=True)
    if index == 1 and s > 0:
        m.rod((-0.05, 0.07, -0.051), (-0.031, -0.039, 0.081), 0.006, RED, caps=True)
    return m.finish()


@lru_cache(maxsize=3)
def _official(index):
    head = _CREW[index]
    uniform = Uniform((WHITE, 0x95C4DE, 0xE2E7EC)[index], NAVY, yoke=WHITE, trousers=NAVY)
    torso, arm, sleeve = _Mesh(), _Mesh(), _Mesh()
    torso.vertices.extend(human._shirt(uniform, head.skin, lambda m: _badges(m, index)))
    torso.ball((0, 0, 0), (0.193, 0.144, 0.13), NAVY)
    human._limb(
        torso, (0, 0, 0.51), (0, 0.018, 0.669), [(0, 0.073, head.skin), (1, 0.058, head.skin)]
    )
    human._upper_arm(arm, np.zeros(3), (0, rig.UPPER_ARM, 0), head.skin, uniform)
    human._limb(
        sleeve,
        (0, 0, 0),
        (0, rig.FOREARM, 0),
        [
            (0, 0.053, head.skin),
            (0.25, 0.058, head.skin),
            (0.83, 0.036, head.skin),
            (1, 0.026, head.skin),
        ],
    )
    right = sleeve.finish()
    # Watch and leather band on the left wrist.
    sleeve.rod((0, 0.277, 0), (0, 0.305, 0), 0.042, INK, n=10)
    sleeve.rod((0, 0.29, 0.034), (0, 0.29, 0.045), 0.019, METAL, n=10, caps=True)
    return {
        "torso": torso.finish(),
        "head": head_mesh(head),
        "upper_arm": arm.finish(),
        "left_forearm": sleeve.finish(),
        "right_forearm": right,
        "left_hand": _palm(index, -1, head.skin),
        "right_hand": _palm(index, 1, head.skin),
    }


def _gesture(now, start, stop):
    return ease(now, start, start + 0.44) - ease(now, stop - 0.49, stop)


def _pose(index, phase, now):
    """The supervisor calls pit exit, the scorer writes and radio acknowledges."""
    active = phase not in ("racing", "green")
    director = index == 0
    key = f"official/{index}"
    t = now + 2.31 * index if active else personal_time(key, now)
    motion = idle(key, now)
    feet = [_at(s * 0.154, 0.419 if index == 1 else 0.079 * s, angle=-0.1 * s) for s in (-1, 1)]
    hips = (0.0, 0.0, 0.584 if index == 1 else 0.91)
    scan = 0.49 * sin(1.11 * t) + 0.16 * sin(1.92 * t)
    lean = 0.13 + 0.025 * cos(1.67 * t)
    if not active:
        lean += motion.lean
        scan = 0.45 * scan + motion.yaw
    if index == 1:
        glance = (_gesture(t % 5.52, 0, 1.88) if active else
                  motion.strength * (motion.gesture in (0, 1, 4)))
        yaw = -0.68 * glance + 0.104 * sin(2.6 * t)
        pitch = -0.75 + 0.81 * glance
        lean += 0.132 * (1 - glance)
        write = 1 - glance
        hands = (
            (-0.158, 0.409, 0.847),
            (
                0.066 + 0.073 * sin(2.16 * t),
                0.416 + write * 0.015 * cos(17 * t),
                0.862 + 0.04 * glance + 0.003 * sin(t * 9.7),
            ),
        )
        wrists = (rotation(), rotation(0.11))
    else:
        if not active:
            listen = motion.strength * (motion.gesture in ((0, 3) if director else (1, 2, 4)))
            point = 0
        elif director:
            # Hold the left earpiece while pointing up the straight.
            listen = _gesture(t % 6.18, 0.5, 4.94)
            point = _gesture(t % 6.18, 1.53, 3.47)
        else:
            listen = _gesture(t % 7.34, 0.24, 3.93)
            point = 0
        yaw = scan * (1 - 0.68 * listen) + (0.18 if director else 0.29) * listen - 0.66 * point
        pitch = -0.24 + 0.18 * cos(2.05 * t) + 0.024 * sin(8 * t)
        if not active:
            pitch += motion.pitch
        lean += 0.046 * listen
        head = hips + rotation(x=-lean)[:3, :3] @ (0, 0.038, 0.612)
        side = -1 if director else 1
        ear = head + rotation(yaw, x=pitch)[:3, :3] @ (side * 0.157, -0.016, 0.095)
        pressed = (0.216 * side, 0.483, 1.066)
        hand = pressed + listen * (ear - pressed)
        hand[0] += side * 0.061 * sin(pi * listen)
        tap = (0.5 + 0.5 * cos(t * 4.57)) ** 3
        other = np.array((-side * 0.161, 0.488, 1.067 + 0.039 * tap))
        # Arc over the near corner of the CRT before extending the arm.
        other += point * ((0.711, 0.398, 1.516 + 0.024 * scan) - other)
        other[1] -= 0.092 * sin(pi * point)
        raised = rotation(y=side * 1.35 * listen, x=0.06 * listen)
        reach = rotation(-1.16 * point, x=0.18 * point)
        hands = (hand, other) if director else (other, hand)
        wrists = (raised, reach) if director else (reach, raised)
    return rig.pose("gun", hips, lean, yaw, pitch, feet, hands, wrists=[r[:3, :3] for r in wrists])


def _lower_bodies():
    """The three planted stances do not need separate draw calls per limb."""
    uniform = Uniform(WHITE, NAVY, trousers=NAVY, shoes=human.Shoes(upper=INK, sole=INK, heel=NAVY))
    shoe, shin, thigh = _Mesh(), _Mesh(), _Mesh()
    human._shoe(shoe, (0, 0), 0, 0, uniform.shoes)
    human._shin(shin, (0, rig.SHIN, 0), (0, 0, 0), uniform)
    human._thigh(thigh, (0, rig.THIGH, 0), (0, 0, 0), uniform)
    garments = {"shoe": shoe.finish(), "shin": shin.finish(), "thigh": thigh.finish()}
    parts = []
    for i, x in enumerate(tower.STATIONS):
        pose = _pose(i, "racing", 0)
        for s in ("left_", "right_"):
            for key, data in garments.items():
                matrix = _at(x) @ pose[s + key]
                parts.append(move(data, matrix[:3, 3], matrix[:3, :3]))
    return parts


class RaceOfficials:
    def __init__(self, gpu, track, terrain):
        road, normal, _ = cross_sections(track)
        self.base = tower_transform(road, normal, terrain)
        structure = np.vstack([tower.room(road), *_lower_bodies()])
        structure.setflags(write=False)
        self.room = gpu._mesh(structure)
        self.staff = []
        for i, x in enumerate(tower.STATIONS):
            parts = {key: gpu._mesh(data) for key, data in _official(i).items()}
            parts["left_upper_arm"] = parts["right_upper_arm"] = parts.pop("upper_arm")
            self.staff.append((self.base @ _at(x), parts))
        self.board = {
            (name, lit): gpu._mesh(tower.message(name, lit))
            for name in tower.BOARD
            for lit in (False, True)
        }
        self.clock = self.base @ _at(*tower.CLOCK)
        self.hands = (
            gpu._mesh(tower.hand(0.154, 0.012, INK)),
            gpu._mesh(tower.hand(0.204, 0.006, RED)),
        )
        self.previous = None

    def frame(self, phase, now):
        if self.previous == (phase, now):
            return self.parts
        lit = phase in ("green", "racing", "red") or now % 0.8 < 0.48
        parts = [(self.room, self.base), (self.board[phase, lit], self.base)]
        for mesh, period, depth in zip(self.hands, (3600, 60), (0.0, 0.017), strict=True):
            turn = rotation(y=tau * (now % period) / period)
            turn[1, 3] = depth
            parts.append((mesh, self.clock @ turn))
        for index, (base, garments) in enumerate(self.staff):
            pose = _pose(index, phase, now)
            parts.extend((mesh, base @ pose[bone]) for bone, mesh in garments.items())
        self.parts = tuple(parts)
        self.previous = phase, now
        return self.parts
