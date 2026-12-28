"""SIGMA's Grand Prix helmet, with a cut eye port and hinged clear shield.

The Wren 07 paint comes from the same stencils as the live driver's helmet.
The shell retains its fitted sections and hinge clearance through the full
visor travel. Colour boundaries are geometry so they survive Blender export.
All parts share helmet-local coordinates in metres, +X forward and +Y right.
"""

from functools import lru_cache
from math import cos, pi, radians, sin

import numpy as np

from downforce import sigma_livery
from downforce.car_mesh import _Mesh

HEAD_OFFSET = (0.002, 0.0, 0.105)
HINGE = np.array((0.004, 0.0, -0.009))
CREAM, TURQUOISE, INDIGO = sigma_livery.BAND, sigma_livery.STRIPE, sigma_livery.SHELL
INK, VIOLET = sigma_livery.TRIM, sigma_livery.ACCENT
GRAPHITE = 0x29282E
SEAL, FOAM = 0x14151D, 0x20222B

# Vertical station, half width, forward projection, rearward projection (mm).
_SECTIONS = np.array(
    (
        (-129, 75, 94, 96),
        (-126, 92, 107, 106),
        (-119, 106, 121, 119),
        (-107, 114, 136, 128),
        (-85, 118, 148, 137),
        (-56, 120, 152, 143),
        (-23, 122, 150, 146),
        (15, 122, 145, 144),
        (40, 120, 137, 138),
        (64, 114, 124, 126),
        (87, 102, 107, 111),
        (105, 83, 83, 91),
        (118, 61, 60, 69),
        (125, 35, 35, 45),
        (128, 18, 15, 24),
        (129, 0, -6, 6),
    )
) * (0.00097, 0.00090, 0.00094, 0.00088)
_Z, _RADII = _SECTIONS[:, 0], _SECTIONS[:, 1:]
_SLOPE = np.gradient(_RADII, _Z, axis=0)


def _profile(angle, z, offset=0.0):
    """Interpolate the shell wall and derive its normal before painting."""
    angle, z = np.broadcast_arrays(angle, z)
    i = np.clip(np.searchsorted(_Z, z) - 1, 0, len(_Z) - 2)
    h = _Z[i + 1] - _Z[i]
    u = ((z - _Z[i]) / h)[..., None]
    a, b = _RADII[i], _RADII[i + 1]
    m, n = _SLOPE[i] * h[..., None], _SLOPE[i + 1] * h[..., None]
    c = 3 * (b - a) - 2 * m - n
    d = 2 * (a - b) + m + n
    w, f, r = np.moveaxis(a + u * (m + u * (c + u * d)), -1, 0)
    dw, df, dr = np.moveaxis((m + u * (2 * c + 3 * u * d)) / h[..., None], -1, 0)
    x, y = np.cos(angle), np.sin(angle)
    length = (f + r) * 0.5
    p = np.stack(((f - r) * 0.5 + (length + offset) * x, (w + offset) * y, z), axis=-1)
    nx, ny = w * x, length * y
    nz = -nx * (df * (1 + x) + dr * (x - 1)) * 0.5 - ny * dw * y
    normals = np.stack((nx, ny, nz), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    return p, normals


def _patch(p, n, colour, shine):
    """Tessellate a two-dimensional sheet, preserving per-vertex shading."""
    if n is None:
        n = np.cross(np.gradient(p, axis=1), np.gradient(p, axis=0))
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
    rgb = (
        np.array(list(colour.to_bytes(3, "big"))) / 255
        if isinstance(colour, int)
        else colour
    )
    v = np.empty((*p.shape[:2], 10), "f4")
    v[:, :, :3], v[:, :, 3:6], v[:, :, 6:9], v[:, :, 9] = p, n, rgb, shine
    idx = np.arange(p.shape[0] * p.shape[1]).reshape(p.shape[:2])
    w = p.shape[1]
    triangles = idx[:-1, :-1, None] + (0, 1, w + 1, 0, w + 1, w)
    return v.reshape(-1, 10)[triangles.ravel()]


def _finish(parts):
    """Use the same winding as the DF-89 mesh for both renderers."""
    faces = np.concatenate(parts).reshape(-1, 3, 10)
    a, b, c = faces[:, :, :3].transpose(1, 0, 2)
    inv = (np.cross(b - a, c - a) * faces[:, :, 3:6].mean(1)).sum(1) < 0
    faces[inv] = faces[inv, ::-1]
    result = faces.reshape(-1, 10)
    result.setflags(write=False)
    return result


def _hardware():
    m = _Mesh()
    for s in (-1, 1):
        # Stacked rubber bushing, bright beveled washer and recessed screw.
        for r, start, end, colour, gloss in (
            (0.0114, 0.106, 0.115, SEAL, 0.13),
            (0.0094, 0.115, 0.117, sigma_livery.WASHER, 0.50),
            (0.0079, 0.117, 0.118, 0xB3AFAC, 0.78),
            (0.0054, 0.118, 0.1185, 0x66656D, 0.60),
        ):
            m.rod(
                (HINGE[0], s * start, HINGE[2]),
                (HINGE[0], s * end, HINGE[2]),
                r,
                colour,
                n=32,
                shine=gloss,
                caps=True,
            )
        m.face(
            SEAL,
            [
                (
                    HINGE[0] + 0.002 * i + 0.0007 * j,
                    s * 0.11865,
                    HINGE[2] + 0.0035 * i - 0.0004 * j,
                )
                for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ],
            0.15,
        )
    return m.finish()


def _liner():
    """Inset padded eye surround returning into the cheek and forehead pads."""
    arc = np.linspace(-pi, pi, 97)
    c, s = np.cos(arc), np.sin(arc)
    y = np.sign(s) * np.abs(s) ** 0.67
    z = np.sign(c) * np.abs(c) ** 0.67
    # The nose bridge projects farther than the forehead, with the sides
    # tucking behind the eye corners, in front of the ears.
    x = 0.064 - 0.031 * y**2 + 0.017 * np.maximum(-z, 0) ** 3
    rings = []
    for forward, width, height in (
        (-0.013, 0.068, 0.039),
        (-0.004, 0.064, 0.037),
        (0.003, 0.064, 0.036),
        (0.010, 0.065, 0.037),
        (0.013, 0.068, 0.039),
        (0.014, 0.073, 0.043),
        (0.014, 0.074, 0.044),
        (0.013, 0.075, 0.045),
        (0.010, 0.080, 0.051),
        # Carry the side pads forward past the temples. They meet the
        # shell behind the opening even from a low three-quarter camera.
        (0.009, 0.089, 0.062),
        (0.015, 0.099, 0.069),
        (0.017, 0.102, 0.070),
        (0.005, 0.100, 0.074),
        (-0.023, 0.096, 0.076),
        (-0.053, 0.092, 0.074),
    ):
        rings.append(np.stack((x + forward, width * y, -0.026 + height * z), axis=-1))
    surface = np.array(rings)
    rgb = np.array((0.14, 0.14, 0.18)) * np.ones_like(surface)
    rgb[3:5] += 0.064
    rgb[6] *= 0.4
    return _patch(surface, None, rgb, 0.09)


@lru_cache(1)
def shell():
    """Return the hollow shell, its padded lining and both visor pivots."""
    limit = 1.276
    arc = np.r_[
        np.linspace(-pi, -limit, 49)[:-1],
        np.linspace(-limit, limit, 97),
        np.linspace(limit, pi, 49)[1:],
    ]
    mouth = slice(48, 145)
    sweep = 1 - np.cos(arc)
    # Round the corners where the brow and lower lip approach the pivots.
    turn = np.clip((np.abs(arc) - 0.96) / (limit - 0.96), 0, 1)
    corner = 1 - np.sqrt(1 - turn**2)
    lower = -0.0595 + 0.020 * corner
    upper = 0.027 - 0.023 * corner
    jaw = -0.089 + 0.011 * sweep
    cheeks, dome = [], []
    parts = []

    def panel(low, high, segments, colour, gloss=0.40, span=slice(None), *, outer=parts):
        heights = np.linspace(low + 0 * arc, high + 0 * arc, segments + 1)[:, span]
        p, n = _profile(arc[span], heights)
        outer.append(_patch(p, n, colour, gloss))
        # A black inner surface gives the eye port real depth when the
        # helmet is held out in front of the driver.
        parts.append(_patch(p - 0.006 * n, -n, FOAM, 0.04))

    panel(_Z[0], -0.111, 6, SEAL, 0.13)
    panel(-0.111, jaw - 0.020, 4, INK)
    panel(jaw - 0.020, jaw - 0.0165, 1, VIOLET)
    panel(jaw - 0.0165, jaw - 0.014, 1, INK)
    panel(jaw - 0.014, jaw - 0.005, 3, TURQUOISE)
    panel(jaw - 0.005, jaw, 1, CREAM)
    panel(jaw, lower - 0.003, 6, INDIGO, outer=cheeks)
    panel(lower - 0.003, lower, 1, SEAL, 0.16, mouth)
    panel(upper, upper + 0.003, 1, SEAL, 0.16, mouth)
    # Carry the stripes behind the visor pivots, rising towards the nape.
    belt = HINGE[2] - 0.004 * np.cos(arc)
    for span in (slice(None, 49), slice(144, None)):
        panel(lower - 0.003, belt - 0.015, 7, INDIGO, span=span, outer=cheeks)
        panel(belt - 0.015, belt - 0.010, 1, INK, span=span)
        panel(belt - 0.010, belt, 2, TURQUOISE, span=span)
        panel(belt, belt + 0.011, 2, CREAM, span=span)
        panel(belt + 0.011, belt + 0.014, 1, INK, span=span)
        panel(belt + 0.014, upper + 0.003, 4, INDIGO, span=span)
    parts.append(sigma_livery.chin(np.concatenate(cheeks), film=True))
    panel(upper + 0.003, 0.118, 36, INDIGO, 0.46, outer=dome)
    panel(0.118, 0.12511, 10, INDIGO, 0.46, outer=dome)

    # Rolled neck bead and the four dark returns of the face opening.
    for a, h in ((arc, _Z[0]), (arc[mouth], lower[mouth]), (arc[mouth], upper[mouth])):
        p, n = _profile(a, h)
        parts.append(_patch(np.stack((p, p - 0.006 * n)), None, SEAL, 0.11))
    for sign in (-1, 1):
        p, n = _profile(sign * limit, np.linspace(lower[48], upper[48], 15))
        parts.append(_patch(np.stack((p, p - 0.006 * n)), None, SEAL, 0.11))
    # Cap the final fraction of a millimetre at the pole.
    top = _Mesh()
    p, n = _profile(arc, 0.12511)
    for j in range(len(arc) - 1):
        top.face(
            VIOLET,
            (p[j], p[j + 1], (-0.0054, 0, _Z[-1])),
            0.46,
            (n[j], n[j + 1], (0.0, 0.0, 1.0)),
        )
    dome.append(top.finish())
    parts.extend((_hardware(), _liner(), sigma_livery.crown(np.concatenate(dome), film=True)))
    return _finish(parts)


def _lens(a, t, offset):
    # The lens overhangs the coaming. At each temple it narrows into a tab
    # for the hinge. This curve also provides clearance when it swings up.
    q = np.clip(np.abs(a) / 1.688, 0, 1)
    rise = np.sqrt(1 - 0.969 * q**6)
    half = 0.049 * rise
    middle = -0.016 + 0.007 * q**2
    z = middle + t * half
    clearance = (
        0.007 * np.maximum(t, 0) ** 1.4 * np.clip((1.52 - np.abs(a)) / 0.38, 0, 1)
    )
    p, n = _profile(a, z, offset + 0.0018 * (1 - t * t) + clearance)
    return p, n


@lru_cache(1)
def visor():
    """Single optical surface. The separate opaque rim gives it thickness."""
    a = np.linspace(-1.688, 1.688, 145)
    t = np.linspace(-0.941, 0.941, 24)[:, None]
    p, n = _lens(a, t, 0.0059)
    return _finish([_patch(p, n, 0xC1E7F1, 0.10)])


@lru_cache(1)
def visor_rim():
    """Rubber seal, polished bevel and returns, all moving with the lens."""
    a = np.linspace(-1.688, 1.688, 145)
    parts = []
    for low, high, colour, shine in (
        (-1, -0.958, SEAL, 0.17),
        (-0.958, -0.941, 0x646668, 0.52),
        (0.941, 0.958, 0x646668, 0.52),
        (0.958, 1, SEAL, 0.17),
    ):
        t = np.array([low, high])[:, None]
        p, n = _lens(a, t, 0.0059)
        parts.append(_patch(p, n, colour, shine))
        p, n = _lens(a, t, 0.0038)
        parts.append(_patch(p, -n, 0x141725, 0.16))
    posts = _Mesh()
    for s in (-1, 1):
        for angle, y in ((a, s), (s * 1.688, np.linspace(-1, 1, 28))):
            edge = np.stack([_lens(angle, y, f)[0] for f in (0.0038, 0.0059)])
            parts.append(_patch(edge, None, SEAL, 0.18))
        # Low-profile tear-off posts sit just outside her sightline.
        p, n = _lens(s * 0.84, 0.39, 0.0059)
        for radius, start, end, colour in (
            (0.0041, -0.001, 0.0012, GRAPHITE),
            (0.0033, 0.0012, 0.0025, 0xA6B0BB),
            (0.0017, 0.0025, 0.0027, 0x424B5C),
        ):
            posts.rod(p + start * n, p + end * n, radius, colour, n=16, caps=True)
    parts.append(posts.finish())
    return _finish(parts)


def visor_pose(open_amount):
    """Transform relative to the shell. Zero is closed and one is raised."""
    angle = radians(-45) * min(1.0, max(0.0, open_amount))
    c, s = cos(angle), sin(angle)
    m = np.eye(4)
    m[:3, :3] = ((c, 0, s), (0, 1, 0), (-s, 0, c))
    m[:3, 3] = HINGE - m[:3, :3] @ HINGE
    return m


@lru_cache(1)
def helmet():
    """Opaque assembly for a fixed helmet. Draw visor() separately last."""
    out = np.concatenate((shell(), visor_rim()))
    out.setflags(write=False)
    return out
