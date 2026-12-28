"""Sculpt-space expressions and hair shapes for the Adelaide rigs.

All fields are in centimetres in the artist's original head coordinates.
The high-resolution Blender keys and reduced in-game mesh use the same fields.
"""

import numpy as np
from mathutils import Euler

# Chin origin and XYZ rest orientation in each posed Blender scene.
HEAD = {
    "amber": ((0, -1.4, 155.65), (-3, 0, 0)),
    "07": ((9.38, -1.64, 154.54), (-5, 7.3, 20.5)),
    "blue": ((3.1, -1.75, 155.7), (-1, -8, 4)),
    "pearl": ((0, -1.4, 155.65), (-3, 0, 0)),
    "red": ((0, -1.22, 155.44), (-5.5, 0, 0)),
}
GROUPS = {"Face": 0, "Portrait": 0, "Eyes": 1, "Hair": 2}
CHANNELS = (
    ("Smile", "Brow lift", "Corner lift"),
    ("Look left", "Look right", "Look down"),
    ("Hair sway", "Hair bounce", "Hair twist"),
)


def head_frame(name):
    origin, angles = HEAD[name]
    return np.array(origin), np.array(Euler(np.radians(angles), "XYZ").to_matrix())


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fit_cap(name, positions):
    # Keep the scalp under 07's swept hairline when the cap is simplified.
    if name == "07":
        centre, axes = head_frame(name)
        _, y, z = ((positions * 100 - centre) @ axes).T
        inset = smooth(z, 14.6, 17.2) * smooth(y, -3, -6)
        positions += 0.0055 * inset[:, None] * axes[:, 1]


def _face(name, p):
    # Shared fields keep the separate lips, teeth, freckles, brows and skin
    # together. Fade to zero before reaching the nose, earrings and eye rims.
    x, y, z = p.T
    u = np.abs(x)
    front = smooth(y, -2.7, -6)
    width = {"07": 3.20, "blue": 3.01, "red": 2.84, "pearl": 2.59, "amber": 3.43}[name]
    lip = smooth(u, 5.7, width) * smooth(z, 7.4, 5.6) * smooth(z, 0, 2.6) * front
    corner = smooth(u, 0.3, width) * lip
    cheek = np.exp(-(((u - 4.45) / 2.28) ** 2 + ((z - 7.5) / 2.2) ** 2))
    cheek *= front * smooth(z, 9.97, 8.6)
    # Lift corners and widen the smile. A subtle change in the centre of the
    # opening reveals the upper teeth as the lower lip settles.
    line = {"07": 4.28, "blue": 4.29, "red": 4.25, "pearl": 4.16, "amber": 4.86}[name]
    opening = 0.145 * np.tanh((z - line) / 0.72) * (lip - corner)
    # Already-smiling characters show more of the change in their cheeks.
    spread, corner_rise = (0.062, 0.30) if name in ("blue", "07", "amber") else (0.080, 0.39)
    smile = np.column_stack(
        (
            spread * x * lip + 0.057 * np.sign(x) * cheek,
            0.064 * corner - 0.165 * cheek,
            corner_rise * corner + opening + 0.33 * cheek,
        )
    )
    arch = smooth(z, 11.5, 12.74) * smooth(z, 16.2, 13.4)
    arch *= smooth(u, 0, 1.7) * smooth(u, 7.7, 4.7) * front
    arch *= 0.85 + (0.15 if name == "red" else -0.15) * np.sign(x)
    brow = np.column_stack((x * 0.016 * arch, -0.032 * arch, 0.51 * arch))
    lift = np.column_stack(
        (0.10 * corner, 0.04 * corner, 0.235 * (corner + 0.48 * cheek))
    )
    lift *= smooth(x if name != "blue" else -x, -0.5, 2.8)[:, None]
    return smile, brow, lift


def _eyes(p, materials):
    # The irises, pupils and highlights were sculpted on curved, almond-shaped
    # whites. Slide those layers along the white at a fixed fraction of the
    # opening, preserving the lash line and each layer's separation in depth.
    x, _, z = p.T
    whites = p[(materials == 0) & (x > 0)]
    # Each scleral strip has eleven samples. A cheek adjustment can put two
    # points from the same strip on opposite sides of a rounding boundary.
    columns = whites[np.argsort(whites[:, 0])].reshape(-1, 11, 3)
    order = np.argsort(columns[:, :, 2], axis=1)
    columns = np.take_along_axis(columns, order[:, :, None], axis=1)
    grid = columns[:, :, 0].mean(axis=1)
    assert np.ptp(columns[:, :, 0], axis=1).max() < np.diff(grid).min() * 0.5
    assert np.all(np.diff(columns[:, :, 2], axis=1) > 0)

    def bounds(u):
        return [np.interp(u, grid, columns[:, i, 2]) for i in (0, -1)]

    def depth(u, h):
        j = (np.clip(h, 0, 1) * 10).astype(int).clip(0, 9)
        i = np.searchsorted(grid, u).clip(1, len(grid) - 1)
        t = (u - grid[i - 1]) / (grid[i] - grid[i - 1])
        near = columns[i - 1, j, 1]
        a = near + t * (columns[i, j, 1] - near)
        b = columns[i - 1, j + 1, 1] * (1 - t) + columns[i, j + 1, 1] * t
        return a + (b - a) * (10 * h - j)

    iris = (materials >= 1) & (materials <= 5)
    u = np.abs(x[iris])
    assert u.min() - 0.36 > grid[0] and u.max() + 0.36 < grid[-1]
    bottom, top = bounds(u)
    h = (z[iris] - bottom) / (top - bottom)
    before = depth(u, h)

    def move(dx, down=0):
        q = np.abs(x[iris] + dx)
        low, high = bounds(q)
        v = h - down * np.maximum(0, 4 * h * (1 - h))
        out = np.zeros_like(p)
        out[iris, 0] = dx
        out[iris, 1] = depth(q, v) - before
        out[iris, 2] = low + (high - low) * v - z[iris]
        return out

    # A steeper socket near the inner corner increases travel in depth.
    # Shorten the horizontal excursion for both eyes together when needed.
    for distance in (0.36, 0.33, 0.30, 0.27):
        left, right = move(distance), move(-distance)
        if max(np.linalg.norm(d, axis=1).max() for d in (left, right)) < 0.595:
            return left, right, move(0, 0.13)
    raise ValueError("Gaze leaves the 6 mm motion envelope")


def _length(name, p):
    """Free length below the part or tie, in the local head frame."""
    x, y, z = p.T
    if name == "amber":
        # Keep the tie and swept fringe pinned. The short temple curls
        # respond much less than the free lengths behind the shoulders.
        tail = smooth(y, 7, 13) * smooth(z, 24, -20)
        wisps = smooth(y, 1, -4) * smooth(z, 10, -5) * smooth(abs(x), 5, 8)
        return np.maximum(tail, .13 * wisps)
    if name == "07":
        return smooth(z, 19, -3) * smooth(np.hypot(x, y), 7.6, 11.7)
    if name == "red":
        return smooth(z, 16, -2) * smooth(np.hypot(x, y), 7, 11)
    return smooth(z, 16, -21 if name == "blue" else -17)


def response(name, positions, offset):
    """Continuous index into the five spring responses, shared with Blender."""
    centre, axes = head_frame(name)
    p = (positions * 100 - centre) @ axes
    if name == "amber":
        # A long tail swings farther per band. Limit the phase advance so
        # hanging lengths can't be classified as part of the fixed tie.
        offset = np.maximum(offset, -.15)
    return np.clip(3.65 * _length(name, p) + offset, 0, 4)


def _hair(name, p):
    x, y, z = p.T
    ends = _length(name, p)
    if name == "07":
        # Only the outer loops above the tie can flex. Keep its core pinned.
        halo = smooth(np.hypot(x, y - 4), 10, 15) * smooth(z, 14, 21)
        free = 2.05 * ends + .23 * halo
        bounce = 1.23 * ends + .14 * halo
    elif name == "red":
        free, bounce = 1.67 * ends, .69 * ends
    elif name == "amber":
        free, bounce = 5.1 * ends, 2.1 * ends
    else:
        # Keep the front locks close to the collarbone. The waves behind
        # the shoulders are free to travel further through the turn.
        drape = .62 + .38 * smooth(y, -8, 4)
        free = (4.1 if name == "blue" else 3.7) * ends * drape
        bounce = 1.27 * ends * drape
    sway = np.column_stack((free, .018 * x * free, -.017 * x * free))
    rise = np.column_stack((.032 * x * bounce, .65 * bounce, bounce))
    twist = np.column_stack((-(y - 2) * free, x * free, .37 * x * bounce)) * .058
    return sway, rise, twist


def deltas(name, part, positions, materials):
    centre, axes = head_frame(name)
    p = (positions * 100 - centre) @ axes
    if part == "Hair":
        fields = _hair(name, p)
    elif part == "Eyes":
        fields = _eyes(p, materials)
    else:
        fields = _face(name, p)
    return (np.stack(fields, axis=1) @ axes.T * 0.01).astype("f4")


def _normals(p, faces):
    a, b, c = p[faces].transpose(1, 0, 2)
    area = np.cross(b - a, c - a)
    n = np.zeros_like(p)
    for idx in faces.T:
        np.add.at(n, idx, area)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def targets(name, part, vertices, materials, faces):
    # Three position/normal pairs per vertex. The part selects the matching
    # row of the animation table. All other vertices use zero deltas.
    group = np.full(len(vertices), GROUPS.get(part, 0), "u1")
    data = np.zeros((len(vertices), 3, 6), "f2")
    if part in GROUPS:
        p = vertices[:, :3]
        base = _normals(p, faces)
        for i, change in enumerate(deltas(name, part, p, materials).transpose(1, 0, 2)):
            data[:, i, :3] = change
            data[:, i, 3:] = _normals(p + change, faces) - base
    if part == "Eyes":
        assert np.linalg.norm(data[:, :, :3].astype("f4"), axis=2).max() < 0.006
    return group, data
