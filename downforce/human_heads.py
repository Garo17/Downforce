"""Faces, hair and trackside accessories. Local +Y looks forward from the chin."""

from dataclasses import KW_ONLY, dataclass
from functools import lru_cache
from itertools import pairwise

import numpy as np

from . import crew_portrait
from .car_mesh import _circle, _Mesh

_BLACK = 0x141820


@dataclass(frozen=True, slots=True)
class Head:
    """Facial dimensions in mm, colours in sRGB. Cap faces forward (+1),
    backward (-1) or is absent (0). Part sets the sweep of uncovered hair.
    """

    skin: int
    hair: int
    jaw: int = 64
    _: KW_ONLY
    moustache: bool = False
    brow: int = 142
    nose: int = 125
    part: int = 1
    cap: int = 1
    cap_colour: int = 0xFFFDF1
    peak: int = 0x20334A
    trim: int = 0xFF661D
    chevrons: bool = False
    sunglasses: bool = False
    headset: bool = False
    microphone: bool = False
    earcup: int | None = None
    pit: bool = False
    haircut: str = "side part"
    iris: int = 0x624B36


def _join(m, a, b, colour, shine=0.08):
    for i in range(len(a)):
        m.face(colour, (a[i - 1], a[i], b[i], b[i - 1]), shine)


def _face(m, head):
    flesh, hair, jaw = head.skin, head.hair, head.jaw
    # Cross sections from the chin to the crown. The two central edges form
    # the ridge of the nose and the next pair run down the sides of the muzzle.
    rings = []
    for z, tip, bridge, muzzle, cheek, width, back in (
        (0, 82, 81, 79, 68, 36, 12),
        (13, 96, 95, 93, 80, jaw - 11, -13),
        (33, 92, 92, 91, 78, jaw, -37),
        (51, 102, 102, 98, 86, jaw + 3, -57),
        (68, 100, 100, 97, 88, 72, -78),
        (76, 121, 112, 102, 90, 75, -91),
        (85, head.nose, 118, 100, 93, 78, -96),
        (103, 116, 104, 96, 92, 81, -99),
        (121, 107, 97, 91, 86, 80, -102),
        (140, 105, 103, 101, 94, 81, -103),
        (167, 98, 97, 96, 88, 83, -98),
        (203, 75, 74, 73, 67, 72, -80),
        (225, 41, 40, 38, 27, 46, -52),
    ):
        side = [
            (8, bridge),
            (18, muzzle),
            (width * 0.57, cheek),
            (width * 0.87, cheek * 0.68),
            (width, 8),
            (width * 0.87, back * 0.61),
            (width * 0.55, back * 0.9),
        ]
        ring = [(0, tip, z), *((-x, y, z) for x, y in side), (0, back, z)]
        ring.extend((x, y, z) for x, y in reversed(side))
        rings.append(ring)
    # Blend light across the cheeks, avoiding a diagonal seam in each quad.
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    normals = np.cross(around, np.gradient(rings, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    for j, (a, b) in enumerate(pairwise(rings)):
        na, nb = normals[j], normals[j + 1]
        for i in range(len(a)):
            m.face(
                flesh, (a[i - 1], a[i], b[i], b[i - 1]), 0.08, (na[i - 1], na[i], nb[i], nb[i - 1])
            )
    m.face(flesh, rings[0][::-1], 0.06)
    m.face(hair, rings[-1], 0.06)

    def patch(colour, *points, depth=0):
        for s in (-1, 1):
            face = [(x * s, y, z) for x, y, z in (points[0], *points[1:][::s])]
            if depth:
                _join(m, [(x, y - depth, z) for x, y, z in face], face, colour, 0.03)
            m.face(colour, face, 0.03)

    # Recessed eyes underneath a forward brow. Both lids slope up at
    # the temples, with a narrow wedge of white either side of the iris.
    patch(hair, (13, 96, 116), (18, 95, 123), (36, 93, 127), (51, 86, 122), (34, 94, 112), depth=7)
    patch(0xF4DCC0, (16, 97, 116), (33, 95, 123), (47, 91, 121), (32, 96, 114), depth=4)
    patch(0x25191A, (25, 98, 115), (25, 98, 122), (36, 96, 124), (36, 96, 116), depth=3)
    brow = head.brow
    patch(
        hair,
        (39, 101, brow - 9),
        (10, 105, 128),
        (9, 107, 137),
        (39, 102, brow),
        (58, 88, 137),
        depth=9,
    )
    patch(0x6A3527, (6, 117, 76), (14, 112, 81), (18, 106, 77))
    patch(0x915443, (0, 98, 41), (0, 104, 52), (27, 96, 45), (13, 99, 42), depth=6)
    patch(0x522C24, (0, 105, 47), (0, 105, 52), (21, 101, 50), (30, 96, 43), depth=7)
    if head.moustache:
        patch(
            hair,
            (19, 104, 51),
            (0, 109, 52),
            (0, 108, 67),
            (10, 107, 71),
            (27, 100, 63),
            (38, 92, 38),
            depth=12,
        )


def _hair(m, head):
    # Uneven locks over the nape and temples, clear of the ear cushions.
    def lock(x, y, z, w, d, h):
        m.ball((x, y, z), (w, d, h), head.hair, 0.08, n=7, m=4)

    lock(0, -43, 133, 94, 77, 92)
    for s in (-1, 1):
        lock(s * 43, -77, 97, 44, 45, 57)
        lock(s * 72, -42, 118, 27, 45, 56)
        lock(s * 69, 43, 151, 21, 29, 47)
        lock(s * 46, 19, 182, 43, 56, 38)
    if not head.cap:
        for s in (-1, 1):
            lock(s * 70, -37, 167, 28, 60, 42)
            lock(s * 58, -92, 99, 25, 34, 31)
            lock(s * 23, -102, 89, 30, 24, 25)
        lock(0, 10, 205, 91, 94, 47)
        for i in range(-2, 3):
            level = (i % 2) * 14 + i * head.part * 6
            lock(i * 33, 78 - i * i * 5, 202 + level, 36, 36, 37)
            lock(i * 35, -62 + i * i * 5, 198 + level, 36, 48, 38)
        lock(55 * head.part, 80, 181, 22, 27, 34)
    else:
        lock(0, 40, 190, 80, 62, 24)


def _cap(m, head):
    direction, colour = head.cap, head.peak
    rings = [
        [(w * x, d * y, z) for x, y in _circle(16)]
        for z, w, d in (
            (162, 98, 113),
            (169, 99, 114),
            (207, 94, 110),
            (236, 69, 78),
            (247, 33, 43),
        )
    ]
    for a, b in pairwise(rings):
        _join(m, a, b, head.cap_colour)
    m.face(head.cap_colour, rings[-1], 0.08)
    m.face(head.cap_colour, rings[0][::-1], 0.08)
    m.rod((0, 0, 247), (0, 0, 253), 9, colour, n=8, caps=True)

    # Sandwich a piping line between the upper and lower peak.
    outline = [(86, 45), (86, 113), (72, 167), (48, 186), (0, 193)]
    outline += [(-x, y) for x, y in reversed(outline[:-1])]
    peak = [
        [
            (direction * x, direction * y, 173 - y * 0.068 - abs(x) * 0.11 + offset)
            for x, y in outline
        ]
        for offset in (-4, 0, 3)
    ]
    _join(m, peak[0], peak[1], head.trim)
    _join(m, peak[1], peak[2], colour)
    m.face(colour, peak[-1], 0.08)
    m.face(colour, peak[0][::-1], 0.08)
    if head.chevrons:
        for s in (-1, 1):
            points = ((0, 115, 181), (0, 115, 193), (34, 110, 205), (25, 112, 193))
            m.face(colour, [(s * direction * x, direction * y, z) for x, y, z in points[::s]], 0.04)
    # Adjustable rear opening.
    m.ball((0, -direction * 108, 183), (38, 8, 20), _BLACK, 0.05, n=8, m=4)
    m.box((0, -direction * 115, 169), (69, 6, 11), head.cap_colour)


def _headset(m, head):
    # Continuous padded band from cup to cup over the hair or cap.
    band = []
    for x, z, dx, dz in (
        (116, 140, 9, 0),
        (105, 201, 9, 2),
        (85, 230, 6, 6),
        (55, 244, 3, 9),
        (0, 247, 0, 9),
    ):
        band.append([(x, 9, z), (x, -21, z), (x + dx, -21, z + dz), (x + dx, 9, z + dz)])
    for s in (-1, 1):
        arc = [[(s * x, y, z) for x, y, z in ring[::s]] for ring in band]
        for a, b in pairwise(arc):
            _join(m, a, b, 0x26272E, 0.27)
        cups = [
            [(s * x, y * r - 2, z * r * 1.19 + 111) for y, z in _circle(12)[::s]]
            for x, r in ((76, 42), (91, 55), (105, 56), (108, 50), (128, 48), (135, 41), (138, 25))
        ]
        shell = (0x30333B, 0x22262D) if head.earcup is None else (head.earcup, head.earcup)
        finishes = (_BLACK, 0x27272A, 0x5F6267, _BLACK, *shell)
        for (a, b), c in zip(pairwise(cups), finishes, strict=True):
            _join(m, a, b, c, 0.29)
        m.face(shell[-1], cups[-1], 0.29)
        m.box((s * 139, 0, 110), (3, 37, 8), head.trim)
    if head.microphone:
        boom = [(122, 21, 87), (113, 77, 55), (82, 131, 41), (42, 143, 40)]
        for a, b in pairwise(boom):
            m.rod(a, b, 4, _BLACK)
        m.ball(boom[-1], (18, 12, 13), _BLACK, 0.06, n=8, m=5)


def _sunglasses(m):
    """Dark teardrop lenses, metal rims and a double bridge above the nose."""
    rim = 0xB29A6B
    outline = (
        (12, 135),
        (30, 140),
        (57, 139),
        (72, 132),
        (71, 118),
        (60, 100),
        (44, 92),
        (28, 95),
        (16, 109),
        (10, 125),
    )

    def lens(side, scale):
        # Angle each lens back towards its temple, clear of brow and cheek.
        points = []
        for x, z in outline[::side]:
            x = 40 + (x - 40) * scale
            z = 117 + (z - 117) * scale
            points.append((side * x, 125 - 0.38 * x, z))
        return points

    for s in (-1, 1):
        outer, glass = lens(s, 1), lens(s, 0.89)
        _join(m, [(x, y - 3, z) for x, y, z in outer], outer, _BLACK)
        _join(m, outer, glass, rim, 0.65)
        # A slight optical curve moves the highlight across each lens.
        normals = np.array([(x + s * 36, 200, z - 117) for x, _, z in glass])
        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        m.face(0x152533, glass, 0.87, normals)
        temple = [(s * 71, 98, 131), (s * 92, 64, 131), (s * 93, 8, 127), (s * 90, -6, 115)]
        for a, b in pairwise(temple):
            m.rod(a, b, 2.7, _BLACK)
    for z in (125, 135):
        m.rod((-13, 121, z), (13, 121, z), 1.7, rim)


@lru_cache(maxsize=48)
def head_mesh(head: Head):
    """Build one rigid head. Convert the small sculpting dimensions from mm to m."""
    m = _Mesh()
    if head.pit:
        crew_portrait.build(m, head)
    else:
        _face(m, head)
        _hair(m, head)
        if head.cap:
            _cap(m, head)
        if head.headset:
            _headset(m, head)
        else:
            for side in (-1, 1):
                m.ball((side * 81, 9, 98), (14, 23, 33), head.skin, 0.08, n=8, m=5)
    if head.sunglasses:
        _sunglasses(m)
    data = m.finish().copy()
    data[:, :3] *= 0.001
    data.setflags(write=False)
    return data
