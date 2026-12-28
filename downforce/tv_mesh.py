"""Adelaide outside broadcast equipment. +Y is the optical axis, Z is up."""

from dataclasses import replace
from functools import lru_cache
from itertools import pairwise

import numpy as np

from .car_mesh import _circle, _Mesh
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL, Shoes, Side, Stance, Uniform, move, person
from .scene3d import rotation

AXIS = 1.49  # tilt spindle above the tower deck
_BACK = 0.99  # stance behind the tripod
_BLUE, _NAVY, _RED, _GOLD = 0x18499F, 0x212E48, 0xEE3026, 0xFFC423
_RUBBER, _SLATE, _SHELL = 0x10141D, 0x394252, 0xE5E4DC
_FACES = (
    Head(0xD18D5D, 0x382723, 69, nose=133, moustache=True),
    Head(0xEEB789, 0x74382C, 56, brow=147, cap=0),
    Head(0x945B44, 0x231B1D, 63, nose=117, cap=-1),
    Head(0xE7A377, 0x37221F, 71, cap=0, moustache=True, part=-1),
    Head(0xBD8053, 0x151820, 60, brow=147),
    Head(0xEAB784, 0xBF905E, 62, cap=-1),
    Head(0xCF885A, 0x7E7269, 68, nose=129, cap=0),
)


def _ident(m, point, normal):
    """Slanted TV lettering with a pair of coloured bars on the equipment and shirts."""

    def stripe(a, b, lo=0, hi=1, shift=0, colour=IVORY):
        corners = ((a, lo), (b, lo), (b + shift, hi), (a + shift, hi))
        m.face(colour, [point(u + 0.13 * v, v) for u, v in corners], 0.1, [normal] * 4)

    stripe(-1.32, -1.16, colour=_RED)
    stripe(-1.11, -0.95, colour=_GOLD)
    stripe(-0.88, 0, 0.76)
    stripe(-0.57, -0.31, hi=0.76)
    stripe(0.27, 0.54, shift=-0.24)
    stripe(0.54, 0.79, shift=0.26)


def _patches(m):
    m.box((0, -0.143, 0.402), (0.245, 0.007, 0.094), _NAVY, 0.07)
    _ident(m, lambda u, v: (-0.082 * u, -0.148, 0.368 + 0.068 * v), (0, -1, 0))
    # Laminated accreditation and the belt intercom pack.
    m.box((-0.083, 0.145, 0.358), (0.071, 0.009, 0.104), _GOLD, 0.19)
    m.box((-0.083, 0.151, 0.344), (0.062, 0.004, 0.048), IVORY)
    m.box((-0.083, 0.152, 0.404), (0.022, 0.008, 0.029), METAL)
    m.box((-0.083, 0.155, 0.342), (0.039, 0.002, 0.008), INK)
    m.box((0.091, -0.152, 0.096), (0.091, 0.056, 0.139), _RUBBER)
    for i in range(4):
        m.box((0.091, -0.182, 0.138 - 0.011 * i), (0.067, 0.004, 0.006), _SLATE)
    for x in (0.069, 0.109):
        m.rod((x, -0.165, 0.151), (x, -0.165, 0.182), 0.012, INK, caps=True)


def grip_axis(remote):
    """A point on the line through both palms, in the equipment frame."""
    return (0, 0.362, 1.20) if remote else (0, -0.438, 1.25)


def _operator(index, remote):
    head = replace(
        _FACES[index % len(_FACES)],
        headset=True,
        microphone=True,
        peak=_BLUE,
        cap_colour=IVORY if index % 3 == 0 else _NAVY,
        trim=_RED,
    )
    uniform = Uniform(_BLUE, _RED, trousers=_NAVY, shoes=Shoes(stripe=_BLUE, heel=_RED))
    hips = (0.915, 0.888, 0.934)[index % 3]
    width = (1.04, 0.95, 1, 0.98)[index % 4]

    def arm(s):
        # A staggered stance clears the tripod and the crane's diagonal outrigger.
        elbow = (s * 0.418, 0.107, 1.164) if remote else (s * 0.407, 0.223, 1.188)
        _, y, z = grip_axis(remote)
        palm = (s * 0.205, y, z) if remote else (s * 0.31, _BACK + y, z)
        return Side(
            (s * 0.157, 0.092 - s * 0.062, 0.473),
            ((s * 0.18, -s * 0.084), -s * 0.22, 0),
            elbow,
            palm,
        )

    stance = Stance(
        hips,
        0.155 if remote else 0.225,
        0,
        -0.61 if remote else -0.13,
        arm(-1),
        arm(1),
        width,
    )
    lower, upper, face = person(stance, head, uniform, markings=_patches, split_hips=True)
    pivot = np.array((0, 0, hips), dtype="f4")
    pivot += rotation(x=-stance.lean)[:3, :3] @ (0, 0.038, 0.612)
    if not remote:
        offset = (0, -_BACK, 0)
        lower, upper, face = (move(data, offset) for data in (lower, upper, face))
        pivot += offset
    return lower, upper, face, pivot


def _grip(m, x, y, z, colour):
    m.rod((x, y, z - 0.083), (x, y, z + 0.088), 0.021, _RUBBER, n=8, caps=True)
    m.rod((x, y, z + 0.082), (x, y, z + 0.092), 0.014, colour, caps=True)


def _joined(*parts):
    vertices = np.concatenate(parts)
    vertices.setflags(write=False)
    return vertices


def crane(index):
    """The remote operator looks down into the monitor beside the jib pedestal."""
    base, body, face, _ = crane_parts(index)
    return _joined(base, body, face)


def crane_parts(index):
    m = _Mesh()
    for s in (-1, 1):
        x = s * 0.205
        _grip(m, x, 0.39, 1.2, _RED if s > 0 else _GOLD)
        m.box((x, 0.43, 1.109), (0.086, 0.155, 0.044), _SLATE)
        m.rod((x, 0.39, 1.128), (x, 0.39, 1.145), 0.032, INK, caps=True)
    legs, body, face, pivot = _operator(index + 3, True)
    return _joined(legs, m.finish()), body, face, pivot


def tower(index):
    """The operator, pan bars and hooded CRT yaw around the fixed tripod."""
    base, body, face, _ = tower_parts(index)
    return _joined(base, body, face)


def tower_parts(index):
    m = _Mesh()
    z = AXIS - 0.25
    # Set the crosspiece behind the pivot so the front of the lens can dip.
    m.rod((0, 0, z), (0, 0, z + 0.019), 0.097, _SLATE, n=16, caps=True)
    m.rod((0, 0, z + 0.018), (0, 0, z + 0.03), 0.063, METAL, n=16, caps=True)
    m.box((0, -0.049, z + 0.043), (0.49, 0.084, 0.035), INK)
    for s in (-1, 1):
        x = s * 0.23
        m.box((x, 0, AXIS - 0.09), (0.04, 0.134, 0.24), _SLATE)
        m.rod((x, 0, AXIS), (s * 0.274, 0, AXIS), 0.087, _RUBBER, n=12, caps=True)
        m.rod((x, 0, AXIS), (s * 0.282, 0, AXIS), 0.051, METAL, n=10, caps=True)
        m.rod((s * 0.253, 0, AXIS), (s * 0.31, -0.41, 1.17), 0.014, METAL, n=8)
        _grip(m, s * 0.31, -0.41, 1.25, _RED if s > 0 else _GOLD)
    # The display stays horizontal as the lens tilts on its own trunnions.
    m.rod((0, -0.05, z + 0.057), (0, -0.47, z + 0.057), 0.022, INK)
    m.rod((0, -0.47, z + 0.04), (0, -0.47, 1.53), 0.019, METAL)
    m.box((0, -0.467, 1.557), (0.252, 0.132, 0.184), _SLATE)
    m.box((0, -0.539, 1.557), (0.211, 0.015, 0.143), 0x7AA5A8, 0.66)
    m.box((0, -0.554, 1.647), (0.252, 0.128, 0.013), _RUBBER)
    for x in (-0.119, 0.119):
        m.box((x, -0.562, 1.557), (0.014, 0.103, 0.174), _RUBBER)
    legs, body, face, pivot = _operator(index, False)
    return _joined(legs, m.finish()), body, face, pivot


def _hood(m):
    """Chamfered rectangular sunshade flaring out around recessed coated glass."""

    def rim(y, w, h):
        d = 0.027
        return [
            (x, y, z)
            for x, z in (
                (w, h - d),
                (w - d, h),
                (d - w, h),
                (-w, h - d),
                (-w, d - h),
                (d - w, -h),
                (w - d, -h),
                (w, d - h),
            )
        ]

    rings = [
        rim(0.614, 0.191, 0.176),
        rim(0.798, 0.23, 0.203),
        rim(0.798, 0.216, 0.189),
        rim(0.645, 0.177, 0.163),
    ]
    for (a, b), colour in zip(pairwise(rings), (INK, _SLATE, _RUBBER), strict=True):
        for i in range(8):
            m.face(colour, (a[i - 1], b[i - 1], b[i], a[i]), 0.09)
    m.face(_RUBBER, rings[-1][::-1], 0.07)
    # A stepped bezel, coloured reflections and a dark central pupil.
    outer = [(0.161 * x, 0.645, 0.161 * z) for x, z in _circle(24)]
    for y, radius, colour in (
        (0.65, 0.161, _SLATE),
        (0.656, 0.153, _RUBBER),
        (0.661, 0.144, 0x515865),
        (0.665, 0.141, INK),
        (0.671, 0.128, 0x277579),
        (0.675, 0.11, 0x14325C),
        (0.679, 0.081, 0x352E56),
        (0.682, 0.067, 0x080D20),
    ):
        inner = [(radius * x, y, radius * z) for x, z in _circle(24)]
        for i in range(len(inner)):
            m.face(colour, (outer[i - 1], inner[i - 1], inner[i], outer[i]), 0.75)
        outer = inner
    m.face(_RUBBER, outer[::-1], 0.75)
    for x, z, r in ((0.063, 0.063, 0.024), (0.035, 0.032, 0.009)):
        m.ball((x, 0.684, z), (r, 0.003, 0.62 * r), 0x9FCADB, 0.87, 8, 4)


@lru_cache(maxsize=2)
def camera(remote=False):
    """Box lens and sensor body. Origin at the intersection of the pan and tilt axes."""
    m = _Mesh()
    m.box((0, -0.101, 0), (0.325, 0.429, 0.278), 0x9AA9B4)
    m.box((0, -0.328, 0), (0.295, 0.037, 0.253), _SLATE)
    m.box((0, 0.113, 0), (0.369, 0.077, 0.33), _RUBBER)
    m.box((0, 0.382, 0), (0.398, 0.487, 0.354), _SHELL)
    m.box((0, 0.606, 0), (0.401, 0.021, 0.358), _RED)
    # The larger remote forks sit outside the narrower fluid head on the deck.
    span = 0.298 if remote else 0.216
    m.rod((-span, 0, 0), (span, 0, 0), 0.061, METAL, n=12, caps=True)
    m.box((0, -0.07, 0.16), (0.158, 0.115, 0.046), _RUBBER)
    m.box((0, -0.07, 0.203), (0.125, 0.088, 0.046), 0xFF221A, 0.53)
    for s in (-1, 1):
        m.box((0, -0.07 + s * 0.044, 0.203), (0.103, 0.005, 0.027), 0xFF6051, 0.53)
        # Lifting handles and catches on the lens case.
        x = s * 0.136
        for y in (0.22, 0.476):
            m.box((x, y, 0.204), (0.029, 0.034, 0.064), _SLATE)
            m.box((s * 0.2, y, 0.139), (0.014, 0.05, 0.038), METAL)
        m.rod((x, 0.213, 0.229), (x, 0.485, 0.229), 0.018, INK, n=8, caps=True)
        m.box((s * 0.199, 0.365, 0.018), (0.006, 0.316, 0.146), _BLUE)
        _ident(
            m,
            lambda u, v, s=s: (s * 0.204, 0.365 - s * u * 0.101, v * 0.105 - 0.034),
            (s, 0, 0),
        )
        for j in range(7):
            m.box((s * 0.163, -0.264 + 0.021 * j, 0.062), (0.006, 0.011, 0.095), INK)
        for y in (-0.263, -0.217, -0.171):
            m.rod(
                (s * 0.16, y, -0.064), (s * 0.18, y, -0.064), 0.019, _SLATE, caps=True
            )
    _hood(m)
    return m.finish()
