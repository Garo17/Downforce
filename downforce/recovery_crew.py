"""Riggers and lifting tackle, sampled on the race clock."""

from functools import lru_cache
from itertools import pairwise
from math import atan2, cos, hypot, pi, sin, tau

import numpy as np

from . import crew_rig as rig
from . import human_mesh as human
from .car_mesh import _circle, _Mesh
from .crew_motion import ease
from .human_heads import Head, head_mesh
from .human_mesh import INK, IVORY, METAL
from .livery_1989 import lettering
from .rescue_mesh import STRIDE, _stride
from .scene3d import rotation

_GOLD, _RED, _NAVY = 0xFFB815, 0xC32119, 0x223858
_WEB = 0xFF601D
_GEAR = human.Uniform(
    _GOLD,
    IVORY,
    yoke=_NAVY,
    trousers=_NAVY,
    seams=INK,
    gloves=0xD59556,
    shoes=human.Shoes(INK, 0x11111A, 0xA1592A, 0x896D42, 0x33291E),
    long_sleeves=True,
)
_FACES = (
    Head(0xC5835A, 0x39251C, 72, cap=0, moustache=True, sunglasses=True),
    Head(0xE9AC80, 0x704427, 61, cap=0, nose=131),
    Head(0x99583F, 0x241B21, 65, cap=0, headset=True, microphone=True),
)
# Two transverse slings pass beneath the floor between the axles.
_SPAN, _EDGE, _CLIP = 0.54, 0.736, 0.54
_LOOP = 0.146
_DROP = 1.24
_AISLE = 1.18


def _helmet(index, *, badge="EET", colour=None, wearer=None):
    """Bright hard hats with a swept peak, side gutters and raised crown ribs."""
    m = _Mesh()
    colour = colour or (IVORY, _GOLD, 0xED5627)[index]
    rings = []
    for z, width, depth, peak, paint in (
        (0.138, 0.104, 0.115, 0.00, INK),
        (0.143, 0.125, 0.137, 0.039, INK),
        (0.152, 0.126, 0.137, 0.039, colour),
        (0.158, 0.112, 0.125, 0.00, colour),
        (0.173, 0.111, 0.125, 0.00, _NAVY),
        (0.211, 0.102, 0.113, 0.00, colour),
        (0.249, 0.070, 0.081, 0.00, colour),
        (0.259, 0.042, 0.055, 0.00, colour),
    ):
        rings.append(
            (
                [
                    (x * width, y * depth + peak * max(0, y) ** 3, z + 0.019 * y)
                    for x, y in _circle(16)
                ],
                paint,
            )
        )
    human._loft(m, rings)
    for x in (-0.03, 0.03):
        ridge = ((x, -0.09, 0.222), (x, -0.043, 0.254), (x, 0.04, 0.263), (x, 0.097, 0.244))
        for a, b in pairwise(ridge):
            m.rod(a, b, 0.008, colour, n=6)
    m.box((0, 0.123, 0.205), (0.075, 0.009, 0.036), _NAVY)
    lettering(m, badge, IVORY, lambda u, v: (0.057 * u, 0.128, 0.205 + 0.02 * v), (0, 1, 0))
    face = head_mesh(wearer or _FACES[index]).reshape(-1, 3, 10)
    m.vertices.extend(face[face[:, :, 2].min(axis=1) <= 0.145].reshape(-1, 10))
    return m.finish()


def _patches(m):
    for x, text in ((-0.070, "EAST"), (0.078, "END")):
        lettering(
            m,
            text,
            IVORY,
            lambda u, v, x=x: (-x - u * 0.134, -0.145, 0.405 + 0.052 * v),
            (0, -1, 0),
        )
    m.box((0, 0.145, 0.278), (0.013, 0.009, 0.32), _RED)
    for s in (-1, 1):
        m.box((0, 0.145 * s, 0.198), (0.24, 0.015, 0.041), IVORY)
        m.box((0.083 * s, 0.144, 0.296), (0.098, 0.013, 0.07), 0xEA8713)
        m.box((0.083 * s, 0.152, 0.317), (0.102, 0.008, 0.032), _GOLD)
    lettering(
        m, "EET", IVORY, lambda u, v: (-0.078 + u * 0.096, 0.146, 0.404 + 0.035 * v), (0, 1, 0)
    )
    # A belt radio, speaker grille and rubber aerial.
    m.box((0.11, -0.147, 0.109), (0.079, 0.064, 0.168), INK)
    for i in range(4):
        m.box((0.11, -0.18, 0.128 + i * 0.012), (0.061, 0.004, 0.005), human.SEAM)
    m.rod((0.12, -0.163, 0.19), (0.12, -0.183, 0.335), 0.007, INK, caps=True)


@lru_cache(maxsize=1)
def _meshes():
    """Shared boots, sleeves and trousers. Only the heads and collars differ."""
    meshes = {}
    for index, face in enumerate(_FACES):
        torso = _Mesh()
        torso.ball((0, 0, 0), (0.196, 0.144, 0.137), _NAVY, 0.08, 12, 6)
        torso.vertices.extend(human._shirt(_GEAR, face.skin, _patches))
        human._limb(
            torso,
            (0, 0, 0.51),
            (0, 0.018, 0.669),
            [(0, 0.073, face.skin), (1, 0.058, face.skin)],
            10,
        )
        meshes["torso", index] = torso.finish()
        meshes["head", index] = _helmet(index)
    shoe, shin, thigh, upper, lower = (_Mesh() for _ in range(5))
    origin = np.zeros(3)
    human._shoe(shoe, (0, 0), 0, 0, _GEAR.shoes)
    human._shin(shin, (0, rig.SHIN, 0), origin, _GEAR)
    human._limb(
        shin,
        (0, rig.SHIN, 0),
        origin,
        [
            (-0.13, 0.058, INK),
            (0.15, 0.081, INK),
            (0.25, 0.082, 0x453B2E),
            (0.32, 0.084, _GOLD),
            (0.39, 0.085, IVORY),
            (0.43, 0.086, _GOLD),
        ],
    )
    human._thigh(thigh, (0, rig.THIGH, 0), origin, _GEAR)
    human._upper_arm(upper, origin, (0, rig.UPPER_ARM, 0), None, _GEAR)
    human.forearm(lower, origin, (0, rig.FOREARM - 0.023, 0), None, _GEAR)
    meshes.update(
        shoe=shoe.finish(),
        shin=shin.finish(),
        thigh=thigh.finish(),
        upper_arm=upper.finish(),
        forearm=lower.finish(),
        left_hand=rig._glove("gun", -1, _GEAR),
        right_hand=rig._glove("chief", 1, _GEAR),
    )
    meshes.update(_tackle())
    return meshes


def _tackle():
    """A steel master link, stitched orange flat webbing and quick-release pins."""
    link, belt, clip = _Mesh(), _Mesh(), _Mesh()
    loop = [(0.102 * x, 0, -0.043 + 0.126 * z) for x, z in _circle(20)]
    for a, b in pairwise([*loop, loop[0]]):
        link.rod(a, b, 0.019, METAL, n=8)
    link.rod((-0.089, 0, -0.147), (0.089, 0, -0.147), 0.025, INK, caps=True)
    # Each belt's unit Y axis runs along the webbing.
    belt.box((0, 0.5, 0), (0.08, 1, 0.013), _WEB, 0.16)
    for s in (-1, 1):
        belt.box((0.031 * s, 0.5, 0), (0.006, 0.996, 0.015), 0x912619, 0.09)
    belt.box((0, 0.072, 0), (0.083, 0.112, 0.018), _GOLD)
    clip.box((0, 0, 0), (0.118, 0.066, 0.095), INK)
    clip.rod((-0.072, 0, 0), (0.072, 0, 0), 0.031, METAL, n=8, caps=True)
    clip.box((0, 0.032, 0), (0.065, 0.023, 0.046), _RED)
    return {"link": link.finish(), "belt": belt.finish(), "clip": clip.finish()}


def _at(xyz, yaw=0):
    m = rotation(yaw)
    m[:3, 3] = xyz
    return m


def _foot(side, gait, walk):
    y, pitch, rise = _stride((gait + (0.5 if side > 0 else 0)) % 1)
    pitch *= walk
    m = rotation(-side * (0.18 - 0.14 * walk), x=-pitch)
    m[:3, 3] = (
        side * (0.181 - 0.069 * walk),
        0.078 * side * (1 - walk) + 0.84 * y * walk,
        rise * walk + max(0.212 * sin(pitch), -0.08 * sin(pitch)),
    )
    return m


def _bones(t, hand_height, reach, signal, target, travel=0.0, walk=0.0):
    """Reach from a squat, then stand well clear and give the hoist signal."""
    gait = travel / (0.84 * STRIDE)
    swing = cos(tau * gait) * walk
    bend = reach * ease(hand_height, 1.14, 0.65)
    height = 0.902 + (0.009 - 0.026 * cos(tau * gait) ** 2) * walk - 0.253 * bend
    lean = 0.063 + 0.095 * walk + 0.20 * reach + 0.59 * bend
    palms = []
    for s in (-1, 1):
        rest = np.array((s * 0.311, 0.13 + s * 0.22 * swing, 0.797 + 0.11 * abs(swing)))
        grip = (0.051 * s, _AISLE - _EDGE - 0.021, hand_height + 0.024 * s)
        palm = (1 - reach) * rest + reach * np.array(grip)
        if s > 0:
            wave = (0.32 + 0.11 * sin(6 * t), 0.16 + 0.10 * cos(6 * t), 1.929)
            palm = (1 - signal) * palm + signal * np.array(wave)
        palms.append(palm)
    dx, dy, dz = target
    yaw = max(-1.0, min(1.0, atan2(-dx, dy))) * (1 - walk * 0.72)
    pitch = max(-0.85, min(0.58, atan2(dz - height - 0.6, hypot(dx, dy))))
    feet = [_foot(s, gait, walk) for s in (-1, 1)]
    return rig.pose(
        "gun",
        (0.023 * swing, -0.091 * bend, height),
        lean,
        yaw * (1 - reach),
        pitch * (1 - reach) - 0.76 * reach,
        feet,
        palms,
        twist=0.12 * swing + 0.043 * sin(4 * t) * reach,
    )


class RecoveryCrew:
    def __init__(self, gpu, terrain):
        self.terrain = terrain
        self.parts = {key: gpu._mesh(data) for key, data in _meshes().items()}

    def _worker(self, index, base, joints):
        for name, matrix in joints.items():
            if name in ("torso", "head"):
                key = (name, index)
            elif name.endswith("_hand"):
                key = name
            else:
                key = name.split("_", 1)[1]
            yield self.parts[key], base @ matrix

    def _belt(self, car, a, b):
        # Mount in car space to keep the webbing's broad face aligned on
        # either side of the circuit, including during the swivel's swing.
        return self.parts["belt"], car @ rig._bone(a, b, 1.0)

    def _slings(self, origin, heading, hook, fitted, tension, wrap):
        car = _at(origin, heading)
        yield self.parts["link"], _at(hook, heading + pi / 2)
        top = car[:3, :3].T @ np.subtract(hook, origin) - (0, 0, _LOOP)
        # The riggers bring the pins down to the slings beneath the floor.
        # As the winch takes the load, the webs straighten.
        for end in (-1, 1):
            span = end * _SPAN
            for side in (-1, 1):
                pin = np.array((span, side * _EDGE, _CLIP))
                loose = top + (span, side * _EDGE, -_DROP)
                stop = fitted * pin + (1 - fitted) * loose
                sag = np.array((end * 0.12, side * 0.18, -0.12))
                mid = (top + stop) * 0.5 + (1 - tension) * sag
                yield self._belt(car, stop, mid)
                yield self._belt(car, mid, top)
                yield self.parts["clip"], car @ _at(stop, 0 if side > 0 else pi)
                if wrap > 0.01:
                    foot = np.array((span, side * _EDGE, 0.054))
                    yield self._belt(car, foot, foot + wrap * (pin - foot))
            if wrap > 0.01:
                yield self._belt(car, (span, -_EDGE, 0.054), (span, _EDGE, 0.054))

    def frame(
        self,
        job,
        now,
        position_xyz,
        heading,
        hook_xyz,
        pickup_xyz,
        pickup_heading,
        landing_xyz=None,
    ):
        """Keep the ground crew anchored at pickup as the load swings away."""
        t, down = now - job.ready, now - job.landed
        if t < -3 or now >= job.end:
            return ()
        side = job.side
        fitted = ease(t, 2.82, 3.85) * (1 - ease(down, 0.55, 2))
        tension = ease(t, 5.12, 6) * (1 - ease(down, 0, 0.5))
        wrap = ease(t, 2.35, 3.71) * (1 - ease(down, 0.56, 1.62))
        result = []
        if hook_xyz is not None:
            result.extend(self._slings(position_xyz, heading, hook_xyz, fitted, tension, wrap))
        target = np.array(hook_xyz if hook_xyz is not None else position_xyz)
        pickup = _at(pickup_xyz, pickup_heading)
        if t < 12:
            for index, end in enumerate((1, -1)):
                age = t - 0.11 * index
                incoming = ease(age, -3, -0.10)
                back = ease(age, 4.06, 5.81)
                leave = ease(age, 8.5, 12)
                dist = 3.4 * (1 - incoming) + 3.04 * back + 4.2 * leave
                offset = pickup[:3, :3] @ (end * (_SPAN + dist), -side * _AISLE, 0)
                point = pickup_xyz + offset
                point[2] = self.terrain.sample(*point[:2])
                # Face the car on the final step, then turn out before retreating.
                turn = 1 - ease(age, -0.73, -0.04) - ease(age, 3.97, 4.59)
                turn += 1.69 * (ease(age, 5.36, 6.04) - ease(age, 8.34, 8.91))
                yaw = pickup_heading + (pi if side < 0 else 0) + end * side * pi / 2 * turn
                base = _at(point, yaw)
                walk = min(1.0, 2 * (sin(pi * incoming) + sin(pi * back) + sin(pi * leave)))
                travel = 3.4 * incoming + 3.04 * back + 4.2 * leave
                reach = ease(age, 1.93, 2.83) - ease(age, 3.9, 4.22)
                signal = (ease(t, 5.52, 6.02) - ease(t, 7.32, 7.86)) * (index == 0)
                loose = min(1.34, target[2] - _LOOP - _DROP - pickup_xyz[2])
                hand = _CLIP * fitted + loose * (1 - fitted) + pickup_xyz[2] - point[2]
                look = base[:3, :3].T @ (target - point)
                joints = _bones(age, hand, reach, signal, look, travel, walk)
                result.extend(self._worker(index, base, joints))
        if landing_xyz is not None:
            point = landing_xyz + pickup[:3, 1] * (2.8 * side)
            point[2] = self.terrain.sample(*point[:2])
            base = _at(point, pickup_heading + (pi if side > 0 else 0))
            signal = ease(down, -5.3, -4.6) - ease(down, 0, 0.5)
            look = base[:3, :3].T @ (target - point)
            result.extend(self._worker(2, base, _bones(t, 0, 0, signal, look)))
        return tuple(result)
