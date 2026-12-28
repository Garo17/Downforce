"""Wren School Motor Club blouses on the shared pit crew skeleton."""

from functools import lru_cache
from itertools import pairwise
from math import copysign, sin

import numpy as np

from . import human_mesh as human
from .car_mesh import _circle, _Mesh, _unit
from .catgirl_uniform import _forearm
from . import crew_gear
from .crew_cloth import limb as _limb_loft, loft as _smooth_loft, cut as _cut, normals as _normals
from .crew_mesh import _wren

_COTTON = 0xF5F3F7
_THREAD = 0xFFF8EE
_SEAM = 0xC9C4D1
_SCARF = (0xA82036, 0xBD2A3C, 0xD43849, 0xB22337)

# Height, half width, front depth and back depth. The bottom is tucked in.
_PROFILE = np.array(
    [
        (0.110, 0.143, 0.111, 0.114),
        (0.143, 0.162, 0.125, 0.123),
        (0.166, 0.166, 0.128, 0.128),
        (0.194, 0.156, 0.116, 0.119),
        (0.232, 0.153, 0.112, 0.113),
        (0.281, 0.159, 0.121, 0.114),
        (0.328, 0.170, 0.133, 0.118),
        (0.371, 0.180, 0.138, 0.119),
        (0.417, 0.189, 0.134, 0.117),
        (0.457, 0.197, 0.123, 0.109),
        (0.493, 0.205, 0.111, 0.101),
        (0.524, 0.189, 0.096, 0.095),
        (0.545, 0.159, 0.081, 0.083),
        (0.560, 0.136, 0.069, 0.073),
        (0.572, 0.112, 0.062, 0.061),
        (0.578, 0.061, 0.054, 0.054),
    ]
)


def _fold_depth(x, z):
    """The loose cotton gathers slightly where it tucks into the waistband."""
    return (0.002 + 0.004 * np.exp(-(((z - 0.172) / 0.080) ** 2))) * sin(
        87 * x + 22 * z
    )


def _depth(x, z, side=1):
    width = np.interp(z, _PROFILE[:, 0], _PROFILE[:, 1])
    depth = np.interp(z, _PROFILE[:, 0], _PROFILE[:, 2 if side > 0 else 3])
    arc = (1 - min(1, abs(x / width)) ** (2 / 0.86)) ** 0.35
    return float(side * arc * (depth + _fold_depth(x, z)))


def _front(x, z, lift):
    return x, _depth(x, z) + lift, z


def _collar_edge(x, y, z):
    """Signed distance into the sailor collar from its V or square hem."""
    x = abs(x)
    front = (z - 0.388 - 0.76 * x - 0.50 * x * x) * 0.78
    back = min(z - 0.382, 0.159 - x)
    across = min(1.0, max(0.0, (y + 0.036) / 0.075))
    return back + across * (front - back)


def _panel_edge(x, y, z):
    return min(y - 0.030, 0.010 + 0.34 * (z - 0.388) - abs(x))


def _face(m, colour, vertices):
    if vertices:
        m.face(
            colour, [v[:3] for v in vertices], 0.07, [_unit(v[3:]) for v in vertices]
        )


def _shirt(m, team, skin):
    panel_colour = human.cloth_shade(team, 0.70)
    section = [
        (copysign(abs(x) ** 0.86, x), copysign(abs(y) ** 0.70, y))
        for x, y in _circle(40)
    ]
    rings = np.array(
        [
            [
                (
                    x * width,
                    y * ((front if y > 0 else back) + _fold_depth(x * width, z)),
                    z,
                )
                for x, y in section
            ]
            for z, width, front, back in _PROFILE
        ]
    )
    vertices = np.concatenate((rings, _normals(rings)), axis=2)
    m.face(_COTTON, rings[0, ::-1], 0.07)
    for a, b in pairwise(vertices):
        for j in range(len(section)):
            for triangle in ((a[j - 1], a[j], b[j]), (a[j - 1], b[j], b[j - 1])):
                # Cut the stripes into the fabric mesh so they lie flush
                # over the shoulder and around the corners of the back flap.
                edge = [(*v, _collar_edge(*v[:3])) for v in triangle]
                panel = [np.asarray(v) for v in edge]
                for threshold, colour in (
                    (0.000, _COTTON),
                    (0.006, team),
                    (0.011, _THREAD),
                    (0.017, team),
                    (0.022, _THREAD),
                ):
                    if not panel:
                        break
                    band, panel = _cut(panel, [v[-1] - threshold for v in panel])
                    _face(m, colour, [v[:6] for v in band])
                if panel:
                    cloth, insert = _cut(panel, [_panel_edge(*v[:3]) for v in panel])
                    _face(m, team, [v[:6] for v in cloth])
                    _face(m, panel_colour, [v[:6] for v in insert])
    m.face(team, rings[-1], 0.07)

    neck = [
        [(x * width, offset + y * depth, z) for x, y in _circle(20)]
        for z, offset, width, depth in (
            (0.565, 0.002, 0.056, 0.049),
            (0.582, 0.007, 0.053, 0.049),
            (0.613, 0.018, 0.044, 0.047),
            (0.649, 0.029, 0.044, 0.045),
        )
    ]
    _smooth_loft(m, neck, [skin] * (len(neck) - 1))


def _scarf_fold(m, rows):
    """A length of folded cloth. Each row is two edges and a raised ridge."""
    surface = np.array(
        [
            [
                _front(
                    x0 + t * (x1 - x0), z0 + t * (z1 - z0), lift + fold * sin(t * np.pi)
                )
                for t in (0, 0.22, 0.47, 0.72, 1)
            ]
            for x0, z0, x1, z1, lift, fold in rows
        ]
    )
    normals = np.cross(np.gradient(surface, axis=0), np.gradient(surface, axis=1))
    normals *= np.sign(normals[:, :, 1:2])
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    for i in range(len(surface) - 1):
        for j, colour in enumerate(_SCARF):
            corners = (i, i + 1, i + 1, i), (j, j, j + 1, j + 1)
            m.face(colour, surface[corners], 0.11, normals[corners])


def _scarf(m):
    for sign in (-1, 1):
        _scarf_fold(
            m,
            [
                (sign * x0, z0, sign * x1, z1, lift, fold)
                for x0, z0, x1, z1, lift, fold in (
                    (0.128, 0.480, 0.130, 0.477, 0.004, 0.001),
                    (0.096, 0.455, 0.117, 0.436, 0.007, 0.008),
                    (0.050, 0.417, 0.087, 0.406, 0.008, 0.012),
                    (0.009, 0.389, 0.039, 0.374, 0.011, 0.012),
                )
            ],
        )
    _scarf_fold(
        m,
        (
            (-0.021, 0.378, 0.007, 0.360, 0.013, 0.013),
            (-0.039, 0.344, 0.003, 0.326, 0.016, 0.013),
            (-0.054, 0.315, -0.023, 0.302, 0.018, 0.009),
            (-0.074, 0.277, -0.072, 0.277, 0.014, 0.001),
        ),
    )
    _scarf_fold(
        m,
        (
            (-0.005, 0.371, 0.018, 0.377, 0.019, 0.013),
            (0.004, 0.337, 0.042, 0.349, 0.018, 0.014),
            (0.022, 0.300, 0.049, 0.316, 0.022, 0.009),
            (0.050, 0.261, 0.052, 0.262, 0.027, 0.001),
        ),
    )
    m.ball(_front(0, 0.378, 0.018), (0.027, 0.018, 0.021), 0xBF2D40, 0.13, 14, 8)


def _pocket(m, colour, accent, branded):
    # Edge stitching, raised fabric pocket and the embroidered club badge.
    outline = (
        (0.058, 0.409),
        (0.140, 0.405),
        (0.135, 0.336),
        (0.098, 0.324),
        (0.060, 0.335),
    )
    face = [_front(x, z, 0.006) for x, z in outline]
    centre = _front(0.099, 0.371, 0.007)
    for a, b in pairwise([*face, face[0]]):
        m.face(0xEFEEF3, (centre, a, b), 0.07, [(0, 1, 0)] * 3)
        m.rod(a, b, 0.0014, _SEAM, n=5, shine=0.07, caps=True)
    if not branded:
        return
    wordmark = _Mesh()
    _wren(wordmark, 1, 0.100, 0.0114, colour)
    for x, _, z, nx, ny, nz, r, g, b, shine in wordmark.vertices:
        m.vertices.append((*_front(x, z - 0.048, 0.009), nx, ny, nz, r, g, b, shine))
    for sign in (-1, 1):
        for points in (
            ((0.004, 0.382), (0.010, 0.389), (0.030, 0.393), (0.022, 0.386)),
            ((0.004, 0.377), (0.010, 0.383), (0.023, 0.384), (0.016, 0.378)),
            ((0.002, 0.374), (0.007, 0.377), (0.017, 0.376), (0.010, 0.372)),
        ):
            wing = [_front(0.100 + sign * x, z, 0.010) for x, z in points]
            m.face(accent, wing, 0.26, [(0, 1, 0)] * len(wing))
    crest = [
        _front(x, z, 0.011)
        for x, z in (
            (0.100, 0.388),
            (0.107, 0.381),
            (0.100, 0.370),
            (0.093, 0.381),
        )
    ]
    m.face(accent, crest, 0.28, [(0, 1, 0)] * len(crest))


def _upper_arm(m, colour, skin, length):
    for rows in (
        (
            (-0.186, 0.020, _COTTON),
            (-0.143, 0.050, _COTTON),
            (-0.068, 0.071, _COTTON),
            (0.055, 0.080, _COTTON),
            (0.220, 0.081, _COTTON),
            (0.370, 0.076, _COTTON),
            (0.505, 0.070, _COTTON),
            (0.574, 0.073, _COTTON),
            (0.610, 0.072, colour),
            (0.629, 0.072, _THREAD),
            (0.656, 0.071, colour),
            (0.675, 0.071, _THREAD),
            (0.721, 0.070, colour),
            (0.734, 0.066, colour),
        ),
        ((0.640, 0.058, skin), (0.780, 0.056, skin), (1.0, 0.049, skin)),
    ):
        _limb_loft(m, rows, length)
    m.ball((0, length, 0), (0.049, 0.047, 0.049), skin, 0.10, 12, 7)


@lru_cache(maxsize=32)
def upper_body(role, colour, branded, accent, skin):
    """Torso, short sleeves, bare forearms and gloves at the stock anchors."""
    from .crew_rig import FOREARM, UPPER_ARM

    torso, upper, lower = _Mesh(), _Mesh(), _Mesh()
    _shirt(torso, colour, skin)
    _scarf(torso)
    _pocket(torso, colour, accent, branded)
    _upper_arm(upper, colour, skin, UPPER_ARM)
    _forearm(lower, colour, skin, FOREARM - 0.023)
    sleeve, forearm = upper.finish(), lower.finish()
    parts = {"torso": torso.finish()}
    for prefix, sign in (("left_", -1), ("right_", 1)):
        parts[prefix + "upper_arm"] = sleeve
        parts[prefix + "forearm"] = forearm
        parts[prefix + "hand"] = crew_gear.glove(role, sign, colour)
    return parts
