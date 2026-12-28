"""Wren maid crew portraits in the common chin frame, with +Y forwards."""

from functools import lru_cache
from math import cos, sin, tau

from .car_mesh import _circle, _Mesh
from .catgirl_faces import Portrait, _oval, face
from .catgirl_hair import _crown, _fringe, _lock, _nape, _surface
from .catgirl_rig import _finish_head
from .human_heads import Head, _headset
from .schoolgirl_heads import _spectacles

PORTRAITS = {
    "gun": Portrait(0xFFD0B6, 0x2C2949, 0x211E36, 0x514A6F, 0xB36920, 0xFFCC56),
    "chief": Portrait(0xFFD5BA, 0xC38750, 0x91603B, 0xE7B67F, 0x426FAA, 0x9BCFFF),
    "carrier": Portrait(0xFFDBC8, 0x9A83B0, 0x715F8D, 0xC0ABD4, 0x7642A0, 0xDE9DFF),
    "jack": Portrait(0xFAC3A5, 0xB25D36, 0x823D29, 0xE28C56, 0x436635, 0xB6CD69),
}


def _headdress(m, *, forward=0, flare=0):
    # The band follows the front of the crown. The fan of gathered cotton
    # flares upwards and back from its base, with a rolled outer hem.
    angles = [-1.34 + 2.68 * i / 108 for i in range(109)]
    band, piping, cotton, hem = [], [], [], []
    for i, a in enumerate(angles):
        s, c = sin(a), cos(a)
        x, y, z = 105 * s, 49 + 14 * c + forward, 135 + 112 * c
        pleat = tau * i / 9
        full = c**0.52
        height = (19 + 18 * full + flare) * (0.86 + 0.14 * cos(pleat))
        crest = 9 * sin(pleat) * full

        def point(radial, depth, x=x, y=y, z=z, sin_a=s, cos_a=c):
            return (x + radial * sin_a, y + depth, z + radial * cos_a)

        if i % 3 == 0:
            band.append([point(3.8 * u, -8.6 * v) for u, v in _circle(10)])
            piping.append([point(1.1 + 1.7 * u, 7.5 - 1.55 * v) for u, v in _circle(7)])
        cotton.append(
            [
                point(-1, -4),
                point(height * 0.29, -12 + crest * 0.33),
                point(height * 0.68, -19 + crest * 0.80),
                point(height - 3, -22 + crest),
                point(height, -19 + crest),
                point(height - 3, -15 + crest),
                point(height * 0.66, -12 + crest * 0.78),
                point(height * 0.28, -6 + crest * 0.33),
                point(0, 0),
            ][::-1]
        )
        hem.append([point(height - 1 + 1.6 * u, -17.5 + crest - 1.6 * v) for u, v in _circle(7)])

    for rings, tint in (
        (band, 0x292640),
        (piping, 0xC2B2CB),
        (cotton, 0xFFF6F5),
        (hem, 0xFFF0EF),
    ):
        _surface(m, rings, tint, gloss=0.065)
        m.face(tint, rings[0][::-1], 0.065)
        m.face(tint, rings[-1], 0.065)


def _bob(m, look):
    _nape(m, "gun", look)
    for side in (-1, 1):
        for i in range(3):
            _lock(
                m,
                look.shade if i == 0 else look.hair,
                [
                    (side * (72 + 4 * i), 44 - 12 * i, 180 + 10 * i, 9),
                    (side * (94 + 5 * i), 53 - 17 * i, 121, 16),
                    (side * (109 + 4 * i), 51 - 17 * i, 55 - 4 * i, 11),
                    (side * (91 + 8 * i), 62 - 17 * i, 6 + 5 * i, 0.8),
                ],
                out=(side, 1, 0),
            )
    for offset in (0, 13):
        a, b = (-83, 99, 169 + offset), (-49, 118, 155 + offset)
        m.rod(a, b, 2.9, 0xEBAF28, n=7, caps=True)
        m.rod((-83, 101, 170 + offset), (-50, 120, 156.5 + offset), 1.1, 0xFFE497, n=5)
        for p in (a, b):
            m.ball(p, (2.9, 2.9, 2.9), 0xFFD464, 0.24, 7, 5)


def _updo(m, look):
    centre = (-73, -85, 216)
    m.ball(centre, (60, 51, 62), look.hair, 0.10, 18, 11)
    # Broad ribbons of hair wrap the bun, crossing over a tucked end.
    for i in range(8):
        path = []
        a = i * tau / 8
        for radial, depth, sweep, width in (
            (0.23, 47, -0.67, 5),
            (0.75, 39, -0.39, 15),
            (1.01, 6, 0, 18),
            (0.93, -27, 0.28, 16),
            (0.73, -44, 0.52, 13),
            (0.33, -50, 0.71, 5),
            (0.11, -48, 0.83, 0.6),
        ):
            path.append(
                (
                    centre[0] + 60 * cos(a + sweep) * radial,
                    centre[1] + depth,
                    centre[2] + 62 * sin(a + sweep) * radial,
                    width,
                )
            )
        _lock(
            m,
            (look.hair, 0xCB945E, look.hair, 0xBA804C)[i % 4],
            path,
            out=(cos(a), 0.22, sin(a)),
            thick=0.48,
        )
    for i in range(-2, 3):
        _lock(
            m,
            look.hair,
            [
                (i * 24, -47, 214, 19),
                (i * 37 - 2, -88 + 13 * abs(i), 169, 26),
                (i * 28 + 5, -114 + 11 * abs(i), 110, 26),
                (i * 21 + 12, -104 + 12 * abs(i), 66, 18),
                (i * 17 + 23, -83 + 11 * abs(i), 54 + 5 * abs(i), 0.9),
            ],
            out=(0, -1, 0),
            thick=0.38,
        )
    for side in (-1, 1):
        _lock(
            m,
            look.hair,
            [
                (side * 41, -65, 218, 15),
                (side * 88, -55, 172, 23),
                (side * 95, -25, 120, 18),
                (side * 80, 13, 75, 9),
                (side * 62, 33, 46, 1),
            ],
            out=(side, 0.18, 0),
        )
        _lock(
            m,
            look.hair,
            [
                (side * 69, 65, 185, 14),
                (side * 88, 72, 137, 11),
                (side * 79, 74, 91, 6),
                (side * 86, 48, 55, 5),
                (side * 61, 68, 30, 0.6),
            ],
        )


def _braid(m, look):
    _nape(m, "carrier", look)
    spine = (
        (92, 3, 101),
        (104, 22, 77),
        (107, 49, 49),
        (108, 75, 18),
        (102, 98, -10),
        (96, 119, -38),
        (94, 134, -63),
        (94, 142, -87),
    )
    _lock(
        m,
        look.shade,
        [(x, y, z, 25 - i * 2) for i, (x, y, z) in enumerate(spine)],
        thick=0.70,
    )
    for i, (x, y, z) in enumerate(spine):
        r = 20 - i * 1.15
        for s in (-1, 1):
            lead = (3 if s == 1 else -3) * (-1) ** i
            _lock(
                m,
                look.hair if lead > 0 else 0x8B76A0,
                [
                    (x + s * r * 0.83, y - 11, z + r + lead, r * 0.44),
                    (x + s * r * 0.75, y + 5, z + r * 0.50 + lead, r * 0.71),
                    (x + s * r * 0.32, y + 14, z - r * 0.32 + lead, r * 0.63),
                    (x - s * r * 0.35, y + 12, z - r * 0.94 + lead, r * 0.37),
                ],
                thick=0.86,
            )
    m.ball((94, 147, -99), (15, 14, 7), 0xC78E85, 0.15, 10, 6)
    _lock(
        m,
        look.hair,
        [
            (94, 147, -100, 10),
            (104, 151, -122, 15),
            (99, 156, -146, 9),
            (86, 157, -157, 0.8),
        ],
        thick=0.85,
    )


def _ponytail(m, look):
    root = (59, -80, 204)
    m.ball(root, (31, 25, 27), 0x383047, 0.10, 12, 8)
    for i in range(5):
        sweep = i - 2
        _lock(
            m,
            (look.shade, look.hair, look.hair, 0xC37243, look.hair)[i],
            [
                (*root, 21),
                (102 + 3 * sweep, -101 - 9 * sweep, 205 + 7 * sweep, 28),
                (136 + 7 * sweep, -107 - 11 * sweep, 175 + 5 * sweep, 28),
                (148 + 9 * sweep, -105 - 9 * sweep, 127 - 4 * sweep, 23),
                (135 + 12 * sweep, -83 - 11 * sweep, 86 - 8 * sweep, 14),
                (143 + 11 * sweep, -67 - 8 * sweep, 56 - 10 * sweep, 8),
                (155 + 13 * sweep, -51 - 6 * sweep, 50 - 12 * sweep, 0.8),
            ],
            out=(0.28, 1, 0.15),
            thick=0.8,
        )
    _lock(
        m,
        look.light,
        [
            (78, -80, 225, 0.7),
            (124, -90, 237, 3),
            (156, -88, 218, 3),
            (167, -71, 185, 2),
            (177, -54, 177, 0.6),
        ],
    )
    for shift in (-1, 1):
        _lock(
            m,
            look.hair,
            [
                (140 + 11 * shift, -111 - 10 * shift, 181, 7),
                (157 + 13 * shift, -101 - 6 * shift, 144, 9),
                (156 + 17 * shift, -92, 110, 5),
                (171 + 13 * shift, -77, 91 + 10 * shift, 3),
                (182 + 7 * shift, -63, 100 + 16 * shift, 0.6),
            ],
        )


@lru_cache(maxsize=16)
def head(role, colour, accent):
    """Return an immutable triangle array in the petite rig's head frame."""
    look = PORTRAITS[role]
    mesh = _Mesh()
    face(mesh, role, look, fang=False)
    _crown(mesh, look)
    _fringe(mesh, role, look, pins=False)
    if role == "gun":
        _bob(mesh, look)
    elif role == "chief":
        _updo(mesh, look)
        _headset(
            mesh,
            Head(look.skin, look.hair, earcup=colour, trim=accent, microphone=True),
        )
    elif role == "carrier":
        _braid(mesh, look)
        _spectacles(mesh)
    elif role == "jack":
        _nape(mesh, role, look)
        _ponytail(mesh, look)
        for x, z, r in (
            (-22, 83, 0.8),
            (-15, 81, 1.2),
            (-10, 85, 0.7),
            (-3, 81, 0.85),
            (5, 83, 0.9),
            (11, 80, 1.1),
            (17, 85, 1.0),
            (22, 82, 0.75),
        ):
            _oval(mesh, x, z, r, r * 0.90, 0xB6674D, 1.5)
    if role == "jack":
        # The lifted fringe needs a little more clearance below the outer hem.
        _headdress(mesh, forward=10, flare=5)
    else:
        _headdress(mesh)
    return _finish_head(mesh, size=1.025, seat=-0.003)
