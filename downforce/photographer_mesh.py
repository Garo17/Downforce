"""Adelaide press photographers, with separate planted feet, torso and 35 mm SLR."""

from dataclasses import replace
from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

import numpy as np

from .car_mesh import _circle, _Mesh
from .goldstone import _LETTERS
from .human_heads import Head
from .human_mesh import INK, IVORY, METAL, Shoes, Side, Stance, Uniform, forearm, person
from .scene3d import rotation

# Pivot through the back of the camera. Its eyecup is 42 mm above the optical
# axis. The hands ride with the lens, nested into the cuffs at mid travel.
EYE = (0.0, 0.21, 1.58)
HIPS = 0.905
_SHUTTER = (-0.10, 0.065, -0.018)
_SUPPORT = (0.014, 0.22, -0.069)
_GOLD, _BINDING, _RED = 0xFFC232, 0x1B3144, 0xC52323
_RUBBER, _BODY, _GLOVE, _GREY = 0x10131A, 0x252B35, 0x3C3D44, 0x596674
_FACES = (
    Head(0xC78A65, 0x36271C, 68, moustache=True, nose=133),
    Head(0xE7A171, 0x693D31, 60, part=-1),
    Head(0xE8B188, 0x5A534C, 72, brow=145, moustache=True),
    Head(0x9C6543, 0x1C1716, 65, nose=119),
    Head(0xDC986A, 0x372419, 62, brow=137),
    Head(0xEBB992, 0xAE703F, 57, nose=116, part=-1),
    Head(0xB67451, 0x231816, 69, brow=146, moustache=True),
)


def hood(long_lens):
    """Distance from the pivot to the front of the shade along local +Y."""
    return 0.58 if long_lens else 0.36


def _bib(m):
    # Navy PRESS tape across the chest and back, read from either side.
    for side in (-1, 1):
        m.box((0, side * 0.146, 0.405), (0.264, 0.012, 0.096), _BINDING, 0.08)
        for n, letter in enumerate("PRESS"):
            for j, bits in enumerate(_LETTERS[letter]):
                for i in range(5):
                    if bits & (16 >> i):
                        x = side * ((n - 2) * 6 + i - 2) * 0.008
                        z = 0.405 + (3 - j) * 0.01
                        m.face(
                            IVORY,
                            [
                                (x + u, side * 0.153, z + v)
                                for u, v in (
                                    (-0.004, -0.005),
                                    (0.004, -0.005),
                                    (0.004, 0.005),
                                    (-0.004, 0.005),
                                )
                            ],
                            0.07,
                            [(0, side, 0)] * 4,
                        )
    # Laminated pass, film pockets, padded spare lens pouch on the belt.
    m.box((-0.082, 0.146, 0.277), (0.088, 0.012, 0.115), IVORY)
    m.box((-0.082, 0.154, 0.314), (0.086, 0.004, 0.024), _RED)
    m.box((-0.082, 0.154, 0.336), (0.021, 0.008, 0.029), METAL)
    m.box((-0.101, 0.154, 0.272), (0.031, 0.004, 0.044), _GREY)
    for i in range(3):
        m.box((-0.063, 0.154, 0.284 - 0.012 * i), (0.03, 0.005, 0.005), INK)
    for x in (0.041, 0.099):
        m.box((x, 0.144, 0.248), (0.054, 0.033, 0.108), 0xD68D1F, 0.08)
        m.box((x, 0.149, 0.297), (0.057, 0.036, 0.039), _GOLD, 0.08)
        m.rod((x, 0.166, 0.292), (x, 0.171, 0.292), 0.006, METAL, caps=True)
    m.box((0.176, 0, 0.063), (0.071, 0.083, 0.101), INK)
    for z, h, r, tint in (
        (-0.089, 0.177, 0.073, _BODY),
        (0.052, 0.035, 0.078, INK),
        (0.077, 0.01, 0.079, _RED),
    ):
        m.rod((0.242, 0, z), (0.242, 0, z + h), r, tint, n=12, shine=0.09, caps=True)


def photographer(index, long_lens):
    """Return planted legs, turning upper body and independently pitched camera."""
    lower, shirt, face, camera, _ = photographer_parts(index, long_lens)
    upper = np.concatenate((shirt, face))
    upper.setflags(write=False)
    return lower, upper, camera


def photographer_parts(index, long_lens):
    """Keep the head independent for looks away from the viewfinder."""
    head = replace(
        _FACES[index % len(_FACES)],
        cap=-1 if index % 4 in (0, 3) else 0,
        cap_colour=IVORY if long_lens else _BINDING,
        peak=_BINDING if long_lens else _RED,
        trim=_GOLD,
    )
    clothes = Uniform(
        _GOLD,
        _BINDING,
        yoke=_GOLD,
        gloves=_GLOVE,
        trousers=(0x334866, 0x3B4141, 0x6B5743)[index % 3],
        shoes=Shoes(stripe=_BINDING, heel=_GOLD),
    )
    # A raised shooting elbow and a tucked supporting elbow. A slight turn
    # of the head places the right eye against the pentaprism, clear of the nose.
    spread = (0.19, 0.156, 0.179)[index % 3]
    stance = Stance(
        HIPS,
        0.105,
        0.29,
        -0.075,
        Side(
            (-0.15, -0.002, 0.48),
            ((-spread, -0.112), 0.33, 0),
            (-0.328, 0.322, 1.335),
            None,
        ),
        Side(
            (0.15, 0.19, 0.48), ((spread, 0.098), -0.18, 0), (0.191, 0.305, 1.212), None
        ),
        (1.0, 0.94, 0.97, 1.04)[index % 4],
    )

    def sleeves(m):
        pitch = rotation(x=-0.1)[:3, :3]
        for side, palm in ((stance.left, _SHUTTER), (stance.right, _SUPPORT)):
            forearm(m, side.elbow, EYE + pitch @ palm, head.skin, clothes)
        # The loose strap returns to the collar outside the viewfinder.
        for s in (-1, 1):
            path = (
                (0.098 * s, 0.06, 1.445),
                (0.132 * s, 0.174, 1.413),
                (0.139 * s, 0.237, 1.375),
                (0.115 * s, 0.267, 1.393),
                (0.084 * s, 0.272, 1.579),
            )
            for a, b in pairwise(path):
                m.rod(a, b, 0.009, _RUBBER, n=5, shine=0.08)

    lower, shirt, face = person(
        stance, head, clothes, markings=_bib, equipment=sleeves, split_hips=True
    )
    pivot = np.array((0, 0, HIPS), dtype="f4")
    pivot += rotation(x=-stance.lean)[:3, :3] @ (0, 0.038, 0.612)
    return lower, shirt, face, _camera(long_lens), pivot


def _hands(m):
    m.ball(_SHUTTER, (0.036, 0.046, 0.053), _GLOVE, 0.12, 9, 6)
    m.ball((-0.071, 0.033, 0.001), (0.024, 0.015, 0.033), _BODY, 0.11, 7, 4)
    for i, z in enumerate((0.032, 0.007, -0.014, -0.034)):
        y = 0.092 if i == 0 else 0.112
        m.rod((-0.112, 0.087, z), (-0.078, y, z), 0.011, _GLOVE, caps=True)
        m.ball((-0.078, y, z), (0.013, 0.011, 0.011), _GLOVE, 0.11, 6, 4)
    m.ball(_SUPPORT, (0.045, 0.052, 0.035), _GLOVE, 0.12, 9, 6)
    for i in range(4):
        y = 0.191 + i * 0.021
        m.rod((0.018, y, -0.078), (-0.044, y, -0.042), 0.011, _GLOVE, caps=True)
        m.rod((-0.044, y, -0.042), (-0.05, y, -0.013), 0.011, _GLOVE, caps=True)
    m.rod((0.041, 0.19, -0.063), (0.05, 0.199, 0), 0.014, _GLOVE, caps=True)


def _lens(m, long_lens):
    """Interchangeable telephoto or zoom barrel with a hollow, baffled hood."""
    shell = 0xECE5D1 if long_lens else _BODY
    front = hood(long_lens)
    rim = 0.085 if long_lens else 0.064
    glass = front - (0.103 if long_lens else 0.066)
    rows = [
        (0.099, 0.046, METAL),
        (0.113, 0.046, METAL),
        (0.115, 0.048, _BODY),
        (0.132, 0.048, _BODY),
        (0.135, 0.05, shell),
        (0.162, 0.05, shell),
        (0.163, 0.051, _RUBBER),
        (0.177, 0.051, _RUBBER),
        (0.18, 0.05, shell),
        (0.261, 0.05, shell),
    ]
    if long_lens:
        rows.extend(
            (
                (0.271, 0.056, shell),
                (0.355, 0.056, _RUBBER),
                (0.36, 0.055, shell),
                (0.384, 0.055, shell),
            )
        )
    rows.extend(
        (
            (glass - 0.029, rim - 0.009, shell),
            (glass - 0.018, rim - 0.009, _RED if long_lens else _GOLD),
            (glass - 0.015, rim, _RUBBER),
            (glass, rim, _BODY),
            (front - 0.014, rim, shell),
            (front, rim, _RUBBER),
            (front, rim - 0.007, _GREY),
            (glass, rim - 0.007, _RUBBER),
            (glass, rim - 0.016, _BODY),
            (glass + 0.002, rim - 0.018, 0x275D6A),
            (glass + 0.004, rim - 0.026, 0x1B3156),
            (glass + 0.005, rim * 0.48, 0x402F58),
            (glass + 0.006, rim * 0.34, 0x0A1126),
        )
    )
    previous = None
    for y, radius, colour in rows:
        ring = [(radius * x, y, -radius * z) for x, z in _circle(20)]
        if previous:
            for i in range(20):
                m.face(
                    colour, (previous[i - 1], previous[i], ring[i], ring[i - 1]), 0.19
                )
        previous = ring
    m.face(0x080D15, ring, 0.82)
    m.ball((0.29 * rim, glass + 0.007, 0.31 * rim), (0.011, 0.001, 0.006), 0xB2DFEA)
    m.ball((0.12 * rim, glass + 0.008, 0.22 * rim), (0.003, 0.001, 0.003), IVORY)
    # Focus scale inset into the barrel above the supporting hand.
    m.box((0, 0.212, 0.049), (0.035, 0.057, 0.005), _BODY)
    for i in range(7):
        m.box(
            (0, 0.194 + i * 0.006, 0.052),
            (0.021 if i % 3 == 0 else 0.009, 0.002, 0.002),
            IVORY,
        )


@lru_cache(maxsize=2)
def _camera(long_lens):
    m = _Mesh()
    m.box((0, 0.071, -0.01), (0.17, 0.068, 0.097), _BODY)
    m.box((0, 0.069, -0.068), (0.166, 0.066, 0.026), _RUBBER)
    m.box((-0.076, 0.084, -0.012), (0.04, 0.073, 0.094), _RUBBER)
    m.box((-0.076, 0.11, 0.025), (0.039, 0.026, 0.009), _RED)
    m.rod((-0.076, 0.094, 0.033), (-0.076, 0.094, 0.04), 0.009, METAL, caps=True)
    for s in (-1, 1):
        m.rod(
            (0.084 * s, 0.061, 0.006),
            (0.092 * s, 0.061, 0.006),
            0.011,
            METAL,
            caps=True,
        )
    for x in (-0.054, 0.06):
        m.rod((x, 0.063, 0.036), (x, 0.063, 0.05), 0.017, _GREY, n=10, caps=True)
    m.box((0, 0.068, 0.044), (0.066, 0.078, 0.044), _RUBBER)
    m.box((0, 0.018, 0.042), (0.042, 0.032, 0.033), INK)
    # Hot shoe, swivelling flash head, red autofocus assist and ribbed diffuser.
    m.box((0, 0.065, 0.072), (0.042, 0.041, 0.014), METAL)
    m.box((0, 0.069, 0.126), (0.06, 0.054, 0.096), _BODY)
    m.box((0, 0.098, 0.121), (0.046, 0.006, 0.037), 0x7E1524)
    m.box((0, 0.081, 0.187), (0.093, 0.091, 0.059), _RUBBER)
    m.box((0, 0.128, 0.187), (0.083, 0.006, 0.045), 0xB4C3CB)
    for i in range(5):
        m.box((0, 0.132, 0.17 + i * 0.0085), (0.079, 0.002, 0.003), IVORY)
    _lens(m, long_lens)
    _hands(m)
    return m.finish()


@lru_cache(maxsize=2)
def flash(long_lens):
    """An overexposed flash tube and small diffraction spikes at the hot shoe."""
    m = _Mesh()
    m.ball((0, 0.14, 0.187), (0.052, 0.032, 0.034), 0xFFFFFF, 0.1)
    first_ray = len(m.vertices)
    for i in range(8):
        a = i * pi / 4 + (0.11 if long_lens else -0.13)
        radius = (0.17, 0.105, 0.143, 0.084)[i % 4]
        x, z = cos(a), sin(a)
        m.face(
            0xC6E9FF,
            [
                (x * r - z * d, 0.15, 0.187 + z * r + x * d)
                for r, d in ((0, -0.012), (0, 0.012), (radius, 0))
            ],
        )
    data = m.finish().copy()
    data[:, 6:9] *= 3.4
    data[first_ray + 2 :: 3, 6:9] = (0.47, 0.74, 1.0)
    data.setflags(write=False)
    return data
