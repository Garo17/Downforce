"""Adelaide team shirts, principals' outerwear and wired intercoms."""

from functools import lru_cache
from itertools import pairwise
from math import cos, pi, sin

from . import crew_rig, crew_workwear
from .car_mesh import _circle, _Mesh, _unit
from .constructors_1989 import NAVY
from .crew_cloth import limb, loft
from .crew_workwear import _depth
from .human_mesh import INK, IVORY, METAL, Uniform, cloth_shade
from .livery_1989 import _LABELS, lettering

PLUG = (0.136, 0.079, 0.53)
_COTTON = 0xF8F5E9
_RED = 0xCB302B


def _front(x, z, raise_by=0.004):
    return x, _depth(x, z) + raise_by, z


def _line(m, path, radius, colour):
    for a, b in pairwise(path):
        m.rod(a, b, radius, colour, n=5, shine=0.12)


def _collar(m, cloth, edge, formal):
    # Fold the collar down over the shoulder seam, clear of the jaw.
    arc = _circle(20)[8:] + _circle(20)[:3]
    rings = [
        [(x * w, y * d + 0.01, z) for x, y in arc]
        for z, w, d in ((0.539, 0.098, 0.088), (0.581, 0.081, 0.076))
    ]
    for i in range(1, len(arc)):
        m.face(
            cloth, (rings[0][i - 1], rings[0][i], rings[1][i], rings[1][i - 1]), 0.08
        )
    for s in (-1, 1):
        flap = [
            (s * x, y, z)
            for x, y, z in (
                (0.065, 0.052, 0.583),
                (0.118, 0.10, 0.52),
                (0.076, 0.148, 0.459),
                (0.022, 0.133, 0.524),
                (0.024 if formal else 0.041, 0.093, 0.574),
            )
        ]
        for i, (a, b) in enumerate(pairwise([*flap, flap[0]])):
            fold = (0.75, 0.36, 0.41, 0.80, 0.9)[i]
            m.face(
                cloth,
                (a, b, (s * 0.078, 0.145, 0.526)),
                0.075,
                [_unit((s * 0.21, 0.82, fold))] * 3,
            )
        _line(m, flap[1:4], 0.003, edge)


def _light(colour):
    r, g, b = ((colour >> shift) & 255 for shift in (16, 8, 0))
    return 0.299 * r + 0.587 * g + 0.114 * b > 157


def _tie(m, team):
    """Folded knot and bias-cut rep stripes over the buttoned Oxford shirt."""
    colour, stripe = (
        (team.trim, team.base) if _light(team.base) else (team.base, team.trim)
    )
    knot = [
        [(x * w, depth + y * 0.021, z) for x, y in _circle(8)]
        for z, w, depth in (
            (0.47, 0.018, 0.146),
            (0.528, 0.034, 0.134),
            (0.554, 0.030, 0.109),
            (0.563, 0.022, 0.086),
        )
    ]
    loft(m, knot, [colour, cloth_shade(colour, 0.88), cloth_shade(colour, 0.75)])
    rows = []
    for z, w in (
        (0.155, 0.001),
        (0.187, 0.042),
        (0.25, 0.038),
        (0.33, 0.032),
        (0.39, 0.027),
        (0.438, 0.023),
        (0.482, 0.018),
    ):
        rows.append([_front(s * w, z, 0.013 if s else 0.021) for s in (-1, 0, 1)])
    for a, b in pairwise(rows):
        for j in (0, 1):
            m.face(colour, (a[j], b[j], b[j + 1], a[j + 1]), 0.14)
    for z in (0.205, 0.264, 0.323, 0.382, 0.441):
        w = 0.055 - 0.074 * z
        for s in (-1, 1):

            def edge(t, h, w=w, z=z):
                return _front(t * w, z + t * w * 0.48 + h, 0.025 - abs(t) * 0.008)

            m.face(
                stripe,
                (edge(0, 0), edge(0, 0.009), edge(s, 0.009), edge(s, 0)),
                0.13,
                [_unit((s * 0.2, 1, 0))] * 4,
            )
    m.box((0, 0.166, 0.343), (0.061, 0.006, 0.009), 0xD9BF88, 0.57)


def _zip(m, team):
    # Twin tapes, slider and a pull tab sit over the front of the sleeveless jacket.
    heights = (0.12, 0.15, 0.184, 0.25, 0.32, 0.38, 0.43, 0.46)
    _line(m, [_front(0, z, 0.007) for z in heights], 0.008, INK)
    _line(m, [_front(0, z, 0.015) for z in heights], 0.003, METAL)
    m.box((0, 0.163, 0.441), (0.016, 0.009, 0.033), METAL, 0.36)
    for s in (-1, 1):
        _line(
            m,
            [
                _front(s * x, 0.521 - 0.59 * x, 0.006)
                for x in (0.106, 0.135, 0.164, 0.19, 0.202)
            ],
            0.005,
            team.trim,
        )
        _line(
            m,
            [
                _front(s * x, z, 0.006)
                for x, z in ((0.055, 0.19), (0.102, 0.219), (0.149, 0.249))
            ],
            0.005,
            cloth_shade(team.base, 0.67),
        )


def _badge(m, head, principal):
    # A metal clip and a photo ID with a red accreditation band for the principal.
    x = -0.093
    m.box((x, 0.145, 0.275), (0.091, 0.007, 0.12), 0xAFB4B0)
    m.box((x, 0.149, 0.275), (0.085, 0.003, 0.114), IVORY)
    m.box((x, 0.151, 0.23), (0.086, 0.003, 0.024), _RED if principal else NAVY)
    m.box((x, 0.153, 0.334), (0.023, 0.009, 0.021), METAL)
    m.box((x, 0.159, 0.337), (0.014, 0.003, 0.006), INK)
    m.box((x - 0.018, 0.152, 0.288), (0.036, 0.003, 0.049), 0x8095A4)
    m.ball((x - 0.018, 0.154, 0.293), (0.011, 0.003, 0.013), head.skin, n=7, m=4)
    m.box((x - 0.018, 0.156, 0.304), (0.022, 0.003, 0.008), head.hair)
    m.box((x - 0.018, 0.155, 0.272), (0.032, 0.003, 0.016), NAVY)
    for j in range(4):
        m.box((x + 0.021, 0.152, 0.305 - 0.012 * j), (0.026, 0.003, 0.005), INK)


def _radio(m):
    m.ball(PLUG, (0.012, 0.012, 0.012), INK, n=7, m=4)
    m.box((0.134, 0.139, 0.146), (0.077, 0.048, 0.133), INK)
    m.box((0.134, 0.165, 0.176), (0.059, 0.005, 0.023), 0x75928A)
    for j in range(4):
        m.box((0.134, 0.165, 0.111 + 0.009 * j), (0.056, 0.005, 0.004), 0x424850)
    for x, c in ((0.114, 0x313945), (0.154, _RED)):
        m.rod((x, 0.141, 0.21), (x, 0.141, 0.227), 0.01, c, n=8, caps=True)
    # A straight lead from the shoulder, then seven coils down to the belt pack.
    cable = [PLUG, _front(0.139, 0.471, 0.016)]
    for i in range(36):
        phase = 0.4 * pi * i
        cable.append(
            (0.135 + 0.01 * cos(phase), 0.15 + 0.01 * sin(phase), 0.441 - 0.0057 * i)
        )
    cable.append((0.135, 0.14, 0.211))
    _line(m, cable, 0.0036, INK)


def torso(team, head, principal):
    m = _Mesh()
    name = _LABELS[team.code][0]
    jacket = principal is not None and principal.jacket
    formal = principal is not None and not jacket
    colour = _COTTON if formal else team.base
    suit = Uniform(
        colour,
        team.trim,
        yoke=_COTTON,
        shoulders=cloth_shade(colour, 0.73) if jacket else colour,
    )
    crew_workwear._belt(m, suit, "wall")
    crew_workwear._fabric(
        m, suit, head.skin, stripe=None if principal else team.trim, buttoned=formal
    )
    _collar(
        m,
        _COTTON if principal else team.base,
        team.trim if not formal else 0xB4BDC1,
        formal,
    )
    if formal:
        _tie(m, team)
    elif jacket:
        _zip(m, team)
    else:
        _line(
            m, [_front(0, z) for z in (0.31, 0.342, 0.39, 0.43, 0.458)], 0.003, 0xA8A89C
        )
        for z in (0.36, 0.40, 0.44):
            m.rod(_front(0, z), _front(0, z, 0.011), 0.006, IVORY, n=8, caps=True)
    # Follow the chest contour so the patch stays flush in profile.
    if principal:
        edge = [
            (_front(x, 0.367, 0.006), _front(x, 0.424, 0.006))
            for x in (-0.15, -0.12, -0.08, -0.04)
        ]
        for (a, b), (c, d) in pairwise(edge):
            m.face(_COTTON, (a, b, d, c), 0.06)
        _line(m, [a for a, _ in edge], 0.003, team.trim)
    lettering(
        m,
        name,
        NAVY,
        lambda u, v: _front(-0.095 + u * 0.099, 0.396 + v * 0.032, 0.009),
        _unit((-0.22, 1, 0)),
    )
    ink = IVORY if jacket and not _light(team.base) else NAVY
    lettering(
        m,
        name,
        ink,
        lambda u, v: (
            -0.25 * u,
            _depth(-0.25 * u, 0.40 + 0.068 * v, -1) - 0.005,
            0.40 + 0.068 * v,
        ),
        (0, -1, 0),
    )
    _badge(m, head, principal)
    _radio(m)
    return m.finish()


@lru_cache(maxsize=6)
def _forearm(skin):
    m = _Mesh()
    limb(
        m,
        [
            (-0.045, 0.041, skin),
            (0.04, 0.052, skin),
            (0.2, 0.059, skin),
            (0.32, 0.057, skin),
            (0.57, 0.046, skin),
            (0.76, 0.035, skin),
            (0.86, 0.033, skin),
            (0.96, 0.026, skin),
            (1, 0.02, skin),
        ],
        crew_rig.FOREARM,
        sides=12,
    )
    return m.finish()


def arms(team, skin, principal):
    """Tucked short sleeves for the crew and rolled cotton sleeves for the boss."""
    m = _Mesh()
    colour = _COTTON if principal else team.base
    top = [
        (-0.223, 0.005, colour),
        (-0.211, 0.033, colour),
        (-0.165, 0.058, colour),
        (-0.09, 0.077, colour),
        (0.03, 0.088, colour),
        (0.20, 0.091, colour),
        (0.35, 0.084, colour),
        (0.46, 0.082, colour),
        (0.54, 0.085, colour),
    ]
    if principal:
        top += [
            (0.61, 0.076, colour),
            (0.65, 0.082, colour),
            (0.68, 0.076, 0xE0E1D9),
            (0.70, 0.082, 0xBFC5C7),
            (0.76, 0.081, colour),
            (0.79, 0.079, team.trim),
            (0.83, 0.077, colour),
            (0.84, 0.065, 0xC2C4C2),
        ]
    else:
        top += [
            (0.58, 0.084, team.trim),
            (0.62, 0.082, colour),
            (0.64, 0.082, _COTTON),
            (0.69, 0.081, colour),
            (0.7, 0.076, cloth_shade(colour, 0.76)),
        ]
    limb(m, top, crew_rig.UPPER_ARM, sides=14)
    limb(
        m,
        [(0.6, 0.068, skin), (0.76, 0.061, skin), (0.91, 0.052, skin), (1, 0.05, skin)],
        crew_rig.UPPER_ARM,
        sides=12,
    )
    m.ball((0, crew_rig.UPPER_ARM, 0), (0.052, 0.052, 0.052), skin, 0.09, n=10, m=6)
    return m.finish(), _forearm(skin)
