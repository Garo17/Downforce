"""Render a painted height layer as one continuous surface in track metres.

The simulation retains the original layer. Filter its quantisation steps once,
then use the very same triangles for tyres, structures and the road renderer.
"""

import math

import numpy as np


def profile(track, count=147):
    """Sample one circuit in driving order with the finish matching the start."""
    if getattr(track, "decks", ()):
        indices = np.rint(np.linspace(0, len(track.route), count)).astype(int) % len(track.route)
        return track.route_elevations[indices]
    if "height" not in track.layers or not track.route:
        return None
    route = np.asarray(track.route)
    indices = np.rint(np.linspace(0, len(route), count)).astype(int) % len(route)
    x, y = (route[indices] * 2).astype(int).T
    return track.layers["height"][y, x]


def _filtered(values, axis):
    # A binomial filter with clamped ends, never the far edge of the image.
    a = np.swapaxes(values, 0, axis)
    out = a * 6
    for i, w in ((1, 4), (2, 1)):
        out[i:] += a[:-i] * w
        out[:-i] += a[i:] * w
        out[:i] += a[0] * w
        out[-i:] += a[-1] * w
    return np.swapaxes(out, 0, axis) / 16


class Terrain:
    def __init__(self, track):
        self.width, self.height = track.width, track.height
        self.decks = getattr(track, "decks", ())
        self.low = self.high = 0.0
        self.field = None
        heights = track.layers.get("height")
        if heights is None:
            return
        self.low, self.high = float(heights.min()), float(heights.max())
        if self.high == self.low:
            return
        # Typically one metre spacing. Bound vertex storage for large paintings.
        # Adelaide's street crown is finer than its underlying height survey.
        surveyed = getattr(track, "adelaide", False)
        step = 2.5 if surveyed else max(1.0, math.sqrt(self.width * self.height / 480000))
        nx = math.ceil(self.width / step)
        ny = math.ceil(self.height / step)
        self.sx, self.sy = nx / self.width, ny / self.height
        levels = heights
        for _ in range(0 if surveyed else 3):
            for axis in (0, 1):
                levels = _filtered(levels, axis)
        # Source coordinates are pixel centres, vertices include both image edges.
        rows, cols = levels.shape
        x = np.linspace(-0.5, cols - 0.5, nx + 1).clip(0, cols - 1)
        y = np.linspace(-0.5, rows - 0.5, ny + 1).clip(0, rows - 1)
        ix, iy = x.astype(int), y.astype(int)
        u, v = (x - ix).astype("f4"), (y - iy).astype("f4")[:, None]
        row = levels[:, ix] * (1 - u) + levels[:, np.ceil(x).astype(int)] * u
        self.field = row[iy] * (1 - v) + row[np.ceil(y).astype(int)] * v

    @property
    def flat(self):
        return self.high == self.low == 0

    def sample(self, x, y):
        """Height at world XY. Clamp outside the map to the extended border."""
        a = self.field
        if np.isscalar(x) and np.isscalar(y):
            if a is None:
                return self.low
            ny, nx = a.shape
            fx = max(0.0, min(float(x) * self.sx, nx - 1.0))
            fy = max(0.0, min(float(y) * self.sy, ny - 1.0))
            i, j = min(int(fx), nx - 2), min(int(fy), ny - 2)
            u, v = fx - i, fy - j
            # Diagonal from the upper right to lower left of each cell.
            if u + v <= 1:
                return (1 - u - v) * float(a[j, i]) + u * float(a[j, i + 1]) + v * float(a[j + 1, i])
            return (
                (u + v - 1) * float(a[j + 1, i + 1])
                + (1 - u) * float(a[j + 1, i])
                + (1 - v) * float(a[j, i + 1])
            )
        if a is None:
            return np.full(np.broadcast(x, y).shape, self.low, dtype="f4")
        ny, nx = a.shape
        fx = np.clip(np.asarray(x) * self.sx, 0, nx - 1)
        fy = np.clip(np.asarray(y) * self.sy, 0, ny - 1)
        i, j = np.minimum(fx.astype(int), nx - 2), np.minimum(fy.astype(int), ny - 2)
        u, v = fx - i, fy - j
        return np.where(
            u + v <= 1,
            (1 - u - v) * a[j, i] + u * a[j, i + 1] + v * a[j + 1, i],
            (u + v - 1) * a[j + 1, i + 1] + (1 - u) * a[j + 1, i] + (1 - v) * a[j, i + 1],
        )

    def road_sample(self, x, y, reference):
        """Sample the same bridge level as the physics, falling back to terrain."""
        if not self.decks:
            return self.sample(x, y)

        def contact(px, py):
            for deck in self.decks:
                hit = deck.contact(px, py, reference)
                if hit is not None:
                    return hit[0]
            return self.sample(px, py)

        if np.isscalar(x) and np.isscalar(y):
            return contact(x, y)
        pairs = np.broadcast(x, y)
        return np.fromiter((contact(px, py) for px, py in pairs), float, pairs.size).reshape(pairs.shape)

    def mesh(self, border=700):
        """An indexed grid, with one extra ring reaching beyond the chase camera."""
        if self.field is None:
            z = np.full((2, 2), self.low, dtype="f4")
            x, y = [-border, self.width + border], [-border, self.height + border]
            dx = dy = np.zeros_like(z)
        else:
            field = self.field
            rows, cols = field.shape
            x = np.r_[-border, np.linspace(0, self.width, cols), self.width + border]
            y = np.r_[-border, np.linspace(0, self.height, rows), self.height + border]
            z = np.pad(field, 1, mode="edge")
            dy, dx = (np.pad(g, 1, mode="edge") for g in np.gradient(field, 1 / self.sy, 1 / self.sx))
        rows, cols = z.shape
        vertices = np.ones((rows, cols, 10), dtype="f4")
        vertices[..., 0] = x
        vertices[..., 1] = np.asarray(y)[:, None]
        vertices[..., 2] = z
        vertices[..., 3] = -dx
        vertices[..., 4] = -dy
        vertices[..., 3:6] /= np.sqrt(1 + dx * dx + dy * dy)[..., None]
        vertices[..., 9] = 0
        start = np.arange(z.size, dtype="u4").reshape(z.shape)[:-1, :-1, None]
        indices = start + np.array([0, 1, cols, cols, 1, cols + 1], dtype="u4")
        return vertices.reshape(-1, 10), indices.reshape(-1)
