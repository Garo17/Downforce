"""Surface construction shared by the pit uniforms. All dimensions in metres."""

import numpy as np

from .car_mesh import _circle


def normals(rings):
    """Smooth across a closed section, without wrapping from hem to collar."""
    around = np.roll(rings, -1, axis=1) - np.roll(rings, 1, axis=1)
    n = np.cross(around, np.gradient(rings, axis=0))
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def loft(m, rings, colours, shine=0.09):
    """Join successive contours. Keep a hard edge on each end cap."""
    rings = np.asarray(rings)
    ns = normals(rings)
    m.face(colours[0], rings[0, ::-1], shine)
    for i, colour in enumerate(colours):
        for j in range(rings.shape[1]):
            corners = (i, i, i + 1, i + 1), (j - 1, j, j, j - 1)
            m.face(colour, rings[corners], shine, ns[corners])
    m.face(colours[-1], rings[-1], shine)


def limb(m, rows, length, shine=0.09, *, sides=18):
    """A sleeve or leg with +Y pointing towards the hand or boot."""
    rings = [
        [(x * r, t * length, -z * r) for x, z in _circle(sides)] for t, r, _ in rows
    ]
    loft(m, rings, [colour for _, _, colour in rows[1:]], shine)


def cut(vertices, distance):
    """Split a panel at a seam, interpolating all its vertex attributes."""
    if min(distance) >= 0:
        return [], vertices
    if max(distance) <= 0:
        return vertices, []
    below, above = [], []
    for i, v in enumerate(vertices):
        a, b = distance[i - 1], distance[i]
        if a * b < 0:
            cross = vertices[i - 1] + a / (a - b) * (v - vertices[i - 1])
            below.append(cross)
            above.append(cross)
        if b <= 0:
            below.append(v)
        if b >= 0:
            above.append(v)
    return below, above
