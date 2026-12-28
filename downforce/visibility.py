"""Conservative frustum culling of the circuit's resident triangle streams."""

import numpy as np

from .goldstone import FLAG_WIDTH, PENNANT_DROP


def tiled_indices(indices):
    """Group the road and DEM grid quads spatially, keeping both triangles intact."""
    quads = indices.reshape(-1, 6)
    # Each cell starts with its top-left, top-right and lower-left vertex.
    # Derive the row stride from that first triangle, even for a DEM with holes.
    stride = quads[0, 2] - quads[0, 0]
    row, col = np.divmod(quads[:, 0], stride)
    tile = (row // 48) * (stride // 48 + 1) + col // 48
    # The TV masts follow the last DEM cell and use their own vertex layout.
    tile[quads[:, 2] - quads[:, 0] != stride] = tile.max() + 1
    return quads[np.argsort(tile, kind="stable")].ravel()


def _blocks(vertices, indices):
    """Bound short runs in submission order, keeping shared terrain vertices."""
    count = len(vertices) if indices is None else indices.size
    # Street furniture is generated one structure at a time. Larger batches
    # work for the spatially tiled roads and hills with less per-frame cost.
    starts = np.arange(0, count, 3 * (96 if indices is None else 384))
    if indices is not None:
        indices = indices.ravel()
    # Gather just one component at a time. Expanding all the indexed vertices
    # would duplicate the large surface mesh during loading.
    bounds = np.empty((6, len(starts)), dtype="f4")
    for axis in range(3):
        points = vertices[:, axis]
        if indices is not None:
            points = points[indices]
        bounds[axis] = np.minimum.reduceat(points, starts)
        bounds[axis + 3] = np.maximum.reduceat(points, starts)
    # Allow a metre for the shader's animated leaves, plus rounding
    # when the GPU subtracts kilometre-scale world and camera coordinates.
    padding = np.ones(len(starts), "f4")
    if indices is None and vertices.shape[1] == 10:
        flex = vertices[:, 9] * 1024
        cloth = (flex >= 3) & (flex <= 4)
        if cloth.any():
            # Each animated point is within its arc length of its hoist.
            # The rest point can be the same distance on the other side.
            length = np.where(vertices[cloth, 5] < 0, PENNANT_DROP, FLAG_WIDTH)
            sway = np.zeros_like(flex)
            sway[cloth] = 2 * length * (flex[cloth] - 3)
            padding += np.maximum.reduceat(sway, starts)
    bounds[:3] -= padding
    bounds[3:] += padding
    return np.append(starts, count), bounds


class _Static:
    def __init__(self, vao, vertices, indices, hills):
        self.vao = vao
        self.hills = hills
        self.starts, self.bounds = _blocks(vertices, indices)

    def ranges(self, matrix):
        """Visible (first, count) pairs, measured in vertices or indices."""
        m = np.asarray(matrix, dtype="f4")
        # The hills vertex shader replaces clip Z. Retain both side and
        # vertical plane pairs and let the GPU handle its custom depth range.
        axes = m[:2] if self.hills else m[:3]
        planes = np.vstack((m[3] + axes, m[3] - axes))
        # The corner farthest along an inward normal maximises the signed
        # distance. No plane normalisation needed, even for an infinite far plane.
        n = planes[:, :3]
        corners = np.hstack((np.minimum(n, 0), np.maximum(n, 0)))
        distance = np.einsum("ij,jk->ik", corners, self.bounds)
        visible = (distance >= -planes[:, 3:4]).all(axis=0)
        # A few extra triangles cost less than another draw. Preserve the
        # original order of overlapping decals and coplanar geometry.
        visible[1:-1] |= visible[:-2] & visible[2:]
        edges = np.flatnonzero(np.diff(visible, prepend=False, append=False))
        spans = self.starts[edges].reshape(-1, 2)
        spans[:, 1] -= spans[:, 0]
        return spans.tolist()

    def render(self, matrix=None):
        if matrix is None:
            # Reflections without a supplied matrix still need the full scene.
            self.vao.render()
            return
        for first, count in self.ranges(matrix):
            self.vao.render(first=first, vertices=count)


def static_vao(vao, vertices, indices=None, *, hills=False):
    """The renderer still owns the original VAO and its release lifecycle."""
    count = len(vertices) if indices is None else indices.size
    if count < 4096:
        return vao
    return _Static(vao, vertices, indices, hills)


def render_visible(vao, matrix):
    if isinstance(vao, _Static):
        vao.render(matrix)
    else:
        vao.render()
