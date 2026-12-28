"""School Motor Club portraits. Model in millimetres in the Wren chin frame."""

from functools import lru_cache
from itertools import pairwise

from .car_mesh import _circle, _Mesh
from .catgirl_faces import Portrait, face
from .catgirl_hair import _crown, _fringe, _lock, _nape, _ponytail, _surface
from .catgirl_rig import _finish_head
from .human_heads import Head, _headset

PORTRAITS = {
    "gun": Portrait(0xFFD0B5, 0x29253F, 0x191728, 0x59516E, 0xA85811, 0xFFCD45),
    "chief": Portrait(0xFFD3BC, 0x763C39, 0x472134, 0xC4765A, 0x843E29, 0xF2AA5C),
    "carrier": Portrait(0xFFDAC8, 0x302C50, 0x201E39, 0x605681, 0x714C94, 0xDFA6FF),
    "jack": Portrait(0xF9BF9F, 0xAD4D2D, 0x6F3027, 0xF09057, 0x804220, 0xF5B552),
}


def _pins(m):
    for a, b in (((-88, 88, 171), (-48, 110, 149)), ((-89, 91, 149), (-50, 114, 171))):
        m.rod(a, b, 2.8, 0xFFC331, n=7, caps=True)
        for tip in (a, b):
            m.ball(tip, (3.0, 3.0, 3.0), 0xFFDB62, 0.65, 6, 4)


def _spectacles(m):
    # Open wire frames, with a shallow wrap towards the temples. The upper
    # edge sits just behind the fringe and the bridge clears the nose.
    wire = 0x57313A
    for s in (-1, 1):
        rim = []
        for u, v in _circle(28):
            x = 38 + 31 * u
            rim.append((s * x, 119 - 0.24 * x, 99 + 29 * v))
        for a, b in pairwise([*rim, rim[0]]):
            m.rod(a, b, 1.75, wire, n=6, shine=0.54)
        m.rod(rim[0], (s * 85, 83, 100), 2.1, wire, n=6)
        m.rod((s * 85, 83, 100), (s * 91, 10, 111), 1.9, wire, n=6)
        m.ball(rim[0], (2.8, 2.5, 2.5), 0xE6AF64, 0.63, 7, 4)
        m.rod((s * 7, 117, 100), (0, 118, 103), 1.85, wire, n=6)


def _plait(m, look, s):
    # Curve over the shoulder before narrowing into the red elastic.
    _lock(
        m,
        look.shade,
        [
            (s * 75, -39, 140, 23),
            (s * 92, 5, 78, 29),
            (s * 92, 46, 35, 24),
            (s * 92, 96, -14, 13),
            (s * 96, 136, -83, 8),
        ],
        thick=0.68,
    )
    for i, (x, y, z) in enumerate(
        (
            (92, 23, 58),
            (91, 48, 34),
            (90, 77, 11),
            (89, 100, -12),
            (91, 118, -35),
            (94, 132, -57),
            (96, 140, -78),
        )
    ):
        r = 20 - i * 1.15
        d = s * (-1) ** i
        _lock(
            m,
            look.hair if i % 2 else 0x403A61,
            [
                (s * x - d * 11, y - 21, z + 20, 9),
                (s * x + d * 7, y + 4, z, r),
                (s * x + d * 10, y + 12, z - 13, r * 0.88),
                (s * x - d * 6, y + 15, z - 28, 5),
            ],
            thick=0.9,
        )
    m.ball((s * 96, 145, -96), (17, 17, 9), 0xB92B3B, 0.16, 10, 6)
    m.rod((s * 96, 145, -96), (s * 96, 145, -93), 17.5, 0xFF8761, n=12)
    _lock(
        m,
        look.hair,
        [
            (s * 96, 145, -97, 12),
            (s * 102, 151, -124, 16),
            (s * 99, 156, -146, 9),
            (s * 84, 158, -158, 0.7),
        ],
        thick=0.8,
    )


def _headband(m, look):
    # The cloth rises in front and dips below the mass of hair at the nape.
    hoops = []
    for height, width in ((-15, 0), (-13, 3), (-5, 4), (10, 3), (14, 0)):
        hoops.append(
            [
                ((109 + width) * x, (119 + width) * y - 4, 131 + 28 * y + height + 4 * x)
                for x, y in _circle(36)
            ]
        )
    _surface(m, hoops, 0xFFFBF6, gloss=0.04)
    for s in (-1, 1):

        def curl(colour, path, s=s):
            _lock(m, colour, [(s * x, y, z, r) for x, y, z, r in path])

        # Fanned-out, windswept tufts clear of the eyes and band.
        curl(
            look.hair, [(12, 24, 237, 17), (60, 50, 222, 30), (100, 48, 185, 16), (127, 25, 180, 1)]
        )
        curl(look.hair, [(39, 22, 231, 7), (89, 23, 204, 26), (109, 12, 159, 19), (128, 6, 144, 1)])
        curl(look.hair, [(50, 66, 208, 9), (88, 71, 178, 16), (96, 65, 122, 10), (82, 66, 97, 1)])
        curl(look.hair, [(0, 47, 234, 10), (41, 90, 209, 24), (77, 94, 180, 11), (100, 84, 174, 1)])
        curl(look.light, [(20, 85, 229, 0.6), (46, 104, 210, 3), (72, 103, 188, 0.7)])
        curl(
            look.hair, [(78, 21, 168, 10), (100, 30, 117, 12), (101, 33, 85, 9), (117, 24, 80, 0.8)]
        )
    _lock(
        m,
        look.hair,
        [
            (9, 37, 238, 15),
            (-21, 94, 206, 27),
            (-36, 119, 162, 15),
            (-24, 121, 130, 7),
            (-10, 115, 124, 0.6),
        ],
    )
    _lock(m, look.light, [(-5, 98, 223, 1), (-26, 123, 188, 3), (-30, 126, 156, 0.5)])
    _lock(
        m, look.hair, [(-4, 42, 235, 15), (21, 105, 204, 18), (32, 123, 165, 6), (43, 116, 149, 1)]
    )
    _lock(m, look.hair, [(-12, 34, 233, 7), (2, 44, 261, 6), (36, 45, 262, 4), (54, 41, 247, 0.6)])


@lru_cache(maxsize=16)
def head(role, colour, accent):
    look = PORTRAITS[role]
    mesh = _Mesh()
    face(mesh, role, look, fang=False)
    _crown(mesh, look)
    _nape(mesh, role, look)
    if role == "jack":
        _headband(mesh, look)
    else:
        _fringe(mesh, role, look, pins=False)
    if role == "chief":
        _ponytail(mesh, role, look, -1)
        _headset(mesh, Head(look.skin, look.hair, earcup=colour, trim=accent, microphone=True))
    elif role == "carrier":
        _spectacles(mesh)
        for side in (-1, 1):
            _plait(mesh, look, side)
    elif role == "gun":
        _pins(mesh)
    return _finish_head(mesh, size=1.025, seat=-0.003)
