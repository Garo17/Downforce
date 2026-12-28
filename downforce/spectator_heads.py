"""Low-poly grandstand portraits. Model in mm, looking along +Y, from the chin."""

from functools import lru_cache

from .car_mesh import _Mesh

# The crowd shader substitutes these four swatches per seat.
SKIN, HAIR, CAP, SHIRT = 0xFF0000, 0x00FF00, 0x0000FF, 0xFF00FF
WHITE, INK = 0xFFFFEE, 0x131723

# Hat, hair, glasses, moustache, open mouth.
_LOOKS = (
    ("peak", "short", False, False, True),
    ("peak", "short", True, True, False),
    ("sun", "bob", True, False, False),
    ("bare", "part", False, False, False),
    ("back", "short", True, False, True),
    ("bare", "long", False, False, True),
    ("peak", "long", True, False, False),
    ("sun", "short", False, True, True),
    ("bare", "sweep", True, True, False),
    ("peak", "bob", False, False, False),
    ("bare", "bob", True, False, True),
    ("back", "long", False, False, False),
    ("peak", "short", False, True, False),
    ("bare", "part", True, False, True),
    ("sun", "long", False, False, False),
    ("bare", "sweep", False, False, True),
)
VARIANTS = len(_LOOKS)


def _ring(width, front, back, z):
    """Octagonal cross-section with a flat brow and room behind the ears."""
    side = [
        (0.55 * width, front),
        (width, 36),
        (0.94 * width, -back * 0.56),
        (0.5 * width, -back),
    ]
    return [(s * x, y, z) for s in (-1, 1) for x, y in side[::-s]]


def _join(m, a, b, colour):
    for i in range(len(a)):
        m.face(colour, (a[i - 1], a[i], b[i], b[i - 1]), 0.06)


def _features(m, glasses, moustache, cheer):
    def pair(colour, *points):
        # Mirror across the nose, reversing winding on the opposite cheek.
        for s in (-1, 1):
            m.face(colour, [(s * x, y, z) for x, y, z in points[::s]], 0.05)

    pair(SKIN, (0, 126, 80), (0, 98, 136), (19, 96, 72))
    pair(SKIN, (0, 126, 80), (19, 96, 72), (0, 95, 69))
    if glasses:
        # Wraparound arms, navy lenses and a sharp sky reflection.
        pair(
            INK,
            (10, 117, 107),
            (9, 117, 134),
            (69, 94, 134),
            (66, 95, 110),
            (51, 101, 97),
            (26, 111, 97),
        )
        pair(INK, (69, 94, 124), (69, 94, 134), (89, -6, 123), (89, -6, 115))
        pair(0x6A93AC, (18, 116, 126), (17, 116, 131), (57, 101, 131), (38, 108, 122))
        m.face(
            INK, ((14, 118, 133), (14, 118, 124), (-14, 118, 124), (-14, 118, 133)), 0.1
        )
    else:
        pair(HAIR, (11, 100, 133), (17, 100, 143), (42, 100, 143), (58, 83, 132))
        pair(0xFBE1C7, (15, 100, 117), (28, 100, 124), (47, 99, 119), (31, 100, 112))
        pair(INK, (23, 102, 113), (23, 102, 124), (37, 102, 124), (36, 102, 113))
        pair(INK, (16, 101, 121), (24, 102, 126), (44, 101, 126), (51, 94, 122))

    # A turned-up corner and a strip of teeth remain visible at racing distance.
    lower = 28 if cheer else 40
    pair(0x4C2725, (0, 95, lower), (0, 100, 51), (32, 99, 58), (17, 96, lower + 2))
    pair(WHITE, (0, 100, 43), (0, 101, 49), (26, 100, 54), (16, 99, 45))
    if moustache:
        pair(
            HAIR, (0, 104, 53), (0, 105, 68), (26, 103, 64), (39, 96, 41), (19, 102, 53)
        )


def _hair(m, brow, style):
    """An unbroken outer silhouette from the temples around the nape."""
    length = {"bob": -4, "long": -85}.get(style)
    if length is None:
        # Four facets per ear, inset into the cheek and sideburn.
        ear = [(74, -18, 117), (76, -13, 63), (76, 24, 73), (80, 20, 129)]
        for side in (-1, 1):
            rim = [(side * x, y, z) for x, y, z in ear[::side]]
            for i in range(4):
                m.face(SKIN, (rim[i - 1], rim[i], (side * 98, 6, 105)), 0.05)
        return
    hem = _ring(108, 83, 127, length)
    for i in range(2, 7):
        m.face(HAIR, (hem[i - 1], hem[i], brow[i], brow[i - 1]), 0.06)
    for side, i in ((-1, 1), (1, 6)):
        tip = (side * 82, 65, length + 8)
        m.face(HAIR, [tip, hem[i], brow[i]][::-side], 0.04)


def _crown(m, brow, hat, hair):
    if hat == "bare":
        part = -1 if hair in ("part", "long") else 1
        top = _ring(58, 64, 69, 229)
        top = [(x + part * 11, y, z + part * x * 0.15) for x, y, z in top]
        _join(m, brow, top, HAIR)
        m.face(HAIR, top, 0.06)
        # Swept fringe, with one point just above the eyebrow.
        if hair == "bob":
            fringe = ((63, 78, 147), (-54, 94, 147), (-32, 92, 206), (42, 94, 208))
        elif hair == "sweep":
            fringe = ((66, 72, 143), (-57, 92, 174), (-45, 114, 216), (28, 106, 232))
        else:
            fringe = ((68, 73, 143), (-52, 104, 171), (-37, 97, 213), (42, 99, 218))
        locks = [(part * x, y, z) for x, y, z in fringe[::part]]
        _join(m, [(x * 0.74, y - 64, z - 18) for x, y, z in locks], locks, HAIR)
        m.face(HAIR, locks, 0.05)
        return

    base = _ring(99, 108, 115, 164)
    top = _ring(69, 76, 86, 239)
    _join(m, brow, base, CAP)
    if hat == "sun":
        # A soft, drooping brim and contrasting hatband.
        brim = _ring(159, 166, 158, 147)
        _join(m, brim, base, WHITE)
        band = _ring(96, 106, 112, 187)
        _join(m, base, band, SHIRT)
        _join(m, band, top, WHITE)
        m.face(WHITE, top, 0.06)
        return

    band = _ring(96, 106, 111, 207)
    _join(m, base, band, CAP)
    _join(m, band, top, CAP)
    m.face(CAP, top, 0.06)
    # A curved peak with a narrow white sandwich edge and double racing stripe.
    direction = -1 if hat == "back" else 1
    edge = ((87, 56), (86, 139), (54, 184), (-54, 184), (-86, 139), (-87, 56))
    peak = [
        (direction * x, direction * y, 173 - 0.11 * abs(x) - 0.058 * y) for x, y in edge
    ]
    bottom = [(x, y, z - 5) for x, y, z in peak]
    _join(m, bottom, peak, WHITE)
    m.face(SHIRT, peak, 0.06)
    m.face(INK, bottom[::-1], 0.02)
    for x in (-24, 0):
        m.face(
            WHITE,
            [
                (direction * (x + dx), direction * 110, z)
                for dx, z in ((16, 181), (0, 181), (13, 202), (29, 202))
            ],
            0.04,
        )


@lru_cache(maxsize=VARIANTS)
def head(variant: int):
    """Read-only XYZ, normal, sRGB swatches and finish, in local metres."""
    hat, hair, glasses, moustache, cheer = _LOOKS[variant]
    m = _Mesh()
    jaw = 49 if hair in ("long", "bob") else 60
    chin = _ring(jaw, 84, 47, 0)
    chin = [(x, y, max(0, 27 - 0.44 * y)) for x, y, z in chin]
    cheeks = _ring(82, 98, 103, 84)
    brow = _ring(93, 96, 114, 165)
    m.face(SKIN, chin[::-1], 0.06)
    _join(m, chin, cheeks, SKIN)
    for i in range(8):
        colour = SKIN if i in (0, 1, 7) else HAIR
        m.face(colour, (cheeks[i - 1], cheeks[i], brow[i], brow[i - 1]), 0.06)
    _features(m, glasses, moustache, cheer)
    _hair(m, brow, hair)
    _crown(m, brow, hat, hair)
    vertices = m.finish().copy()
    vertices[:, :3] *= 0.001
    vertices.setflags(write=False)
    return vertices
