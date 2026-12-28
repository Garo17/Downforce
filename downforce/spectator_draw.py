"""Cull consecutive seats, then submit one instanced draw per visible pose."""

import numpy as np

from . import spectator_family_mesh, spectator_flags, spectator_mesh, spectator_shader
from .spectator_attention import Attention, Batch
from .spectator_pairs import mechanics, neighbours, parents
from .spectators import BEARERS, CARER, CHILD, FAMILY_POSES, LAP_CHILD, POSES

_DISTANT = 2 * POSES
_FAMILY = _DISTANT + 2
_MODELS = [(role, pose) for role, poses in FAMILY_POSES.items() for pose in poses]


def _model(index):
    if index < _FAMILY:
        return spectator_mesh.model(index)
    role, pose = _MODELS[index - _FAMILY]
    if role == CARER:
        return spectator_family_mesh.adult(pose)
    return spectator_family_mesh.child(pose, role == LAP_CHILD)


def _place_fans(seats):
    """Match neighbours before offsetting children from their levelled seats."""
    # Only the draw needs the three extra values. The scenery cache keeps
    # its original sixteen columns. Match each lap child to their adult
    # before their positions diverge.
    rows = np.zeros((len(seats), 19), dtype="f4")
    rows[:, :16] = seats
    parent = parents(rows[:, :16])
    left, right = neighbours(rows[:, :16], parent)
    crew_left, crew_right = mechanics(rows)
    left = np.concatenate((left, crew_left))
    right = np.concatenate((right, crew_right))
    # Sit near the front lip of the chair, or on top of the adult's thighs.
    for role, forward, lift in ((CHILD, 0.055, 0), (LAP_CHILD, 0.31, 0.155)):
        mask = rows[:, 13] == role
        scale = rows[mask, 14]
        rows[mask, 0] -= rows[mask, 5] * forward * scale
        rows[mask, 1] += rows[mask, 4] * forward * scale
        rows[mask, 2] += lift * scale
    children = np.flatnonzero(parent >= 0)
    adults = parent[children]
    # A shared seed lets two independent draws agree on the same exchange,
    # even across detail levels, the mirror, and the moving shadow map.
    # Positive links are families, negative links are adult neighbours.
    rows[children, 16] = rows[adults, 16] = 1 + rows[children, 7]
    rows[left, 16] = rows[right, 16] = -(1 + rows[left, 7])
    first = np.concatenate((children, left))
    second = np.concatenate((adults, right))
    eyes = rows[:, :3].copy()
    eyes[:, 2] += np.where(rows[:, 15] >= POSES, 1.58, 0.80) * rows[:, 3]
    for src, dst in ((first, second), (second, first)):
        dx, dy, dz = (eyes[dst] - eyes[src]).T
        x, y, breadth = rows[src, 4:7].T
        rows[src, 17] = np.arctan2(-(dx * x + dy * y) / breadth, dy * x - dx * y)
        rows[src, 18] = np.arctan2(dz, np.hypot(dx, dy))
    return rows


class Crowd:
    def __init__(self, gpu, seats):
        self.main = gpu.main
        ctx, keep = gpu.ctx, gpu._keep
        self.seats = _place_fans(seats)
        self.attendance = None
        self.occupied = np.ones(len(seats), dtype=bool)
        self.walkers = None
        self.walk_shadows = {}
        self.attention = Attention(gpu)
        # Bound small runs of adjacent seats including the complete pole sweep.
        # No dependence on camera direction, so mirror culling works too.
        group_size = 12
        starts = np.arange(0, len(seats), group_size)
        radius = self.seats[:, 3:4] * (2.6, 2.6, 3.6)
        lo = np.minimum.reduceat(self.seats[:, :3] - radius, starts, axis=0)
        hi = np.maximum.reduceat(self.seats[:, :3] + radius, starts, axis=0)
        self.bounds = np.ascontiguousarray(np.hstack((lo, hi)).T, dtype="f4")
        self.groups = np.arange(len(seats)) // group_size
        self.anchors = np.ascontiguousarray(self.seats[:, :4].T)
        self.bearers = self.seats[:, 13] >= 0
        self.types = self.seats[:, 15].astype(np.intp)
        # Family members share the seated silhouette at distance and in the
        # shadow pass. Only the detailed draw needs separate meshes.
        self.silhouettes = _DISTANT + self.types // POSES
        for index, (role, pose) in enumerate(_MODELS, _FAMILY):
            self.types[(self.seats[:, 13] == role) & (self.types == pose)] = index

        layers = spectator_flags.atlas()
        self.flags = keep(ctx.texture_array(layers.shape[2::-1], 3, layers))
        self.flags.repeat_x = self.flags.repeat_y = False
        self.flags.build_mipmaps()
        self.flags.anisotropy = gpu.anisotropy

        # The near sun map uses the same animated torso and head as the view.
        # Draw the compact silhouettes regardless of the beauty pass LOD.
        self.depth = keep(
            ctx.program(
                vertex_shader=spectator_shader.SHADOW,
                fragment_shader="#version 330\nvoid main(){}",
            )
        )
        self.shadows = {}
        self.batches = {}
        for index in range(_FAMILY + len(_MODELS)):
            distant = _DISTANT <= index < _FAMILY
            members = (self.silhouettes if distant else self.types) == index
            count = np.count_nonzero(members)
            if count == 0:
                continue
            vertices, indices = np.unique(_model(index), axis=0, return_inverse=True)
            mesh = keep(ctx.buffer(np.ascontiguousarray(vertices)))
            elements = keep(ctx.buffer(indices.astype("u4")))
            batch = Batch(gpu, self.attention, count)
            cues = (
                batch.cues,
                "3f 3f 3f 4f /i",
                "watch",
                "reaction",
                "pointing",
                "exchange",
            )
            if distant or index < BEARERS[0]:
                shadow = keep(
                    ctx.vertex_array(
                        self.depth,
                        [
                            (mesh, "3f 24x 1f", "position", "polish"),
                            (
                                batch.rows,
                                "4f 4f 16x 4f 12x /i",
                                "seat",
                                "stance",
                                "look",
                            ),
                            cues,
                        ],
                        index_buffer=elements,
                    )
                )
                if distant:
                    self.shadows[index] = members, batch, shadow
                else:
                    self.walk_shadows[index] = shadow
            vao = keep(
                ctx.vertex_array(
                    self.main,
                    [
                        (mesh, "3f 3f 3f 1f", "position", "normal", "colour", "polish"),
                        (
                            batch.rows,
                            "4f 4f 4f 4f 12x /i",
                            "seat",
                            "stance",
                            "wardrobe",
                            "look",
                        ),
                        cues,
                    ],
                    index_buffer=elements,
                )
            )
            self.batches[index] = batch, vao

    def open_stands(self, track, terrain):
        from .spectator_attendance import Attendance

        self.attendance = Attendance(self.seats, track, terrain)
        self.occupied = self.attendance.present

    def prepare(self, now, conditions):
        if self.attendance is None:
            return
        self.attendance.prepare(
            now,
            getattr(conditions, "start_hour", 15),
            getattr(conditions, "sun_rate", 1),
        )
        active = self.attendance.moving
        if not active:
            self.walkers = None
            return
        # Use a copy of each seat, preserving its original portrait, scale,
        # clothes and handedness across the walk, the turn and sitting down.
        rows = self.seats[[t.seat for t, _, _ in active]]
        cues = np.empty((len(active), 13), dtype="f4")
        rows[:, 13] = -6
        for i, (ticket, leaving, elapsed) in enumerate(active):
            pose, cues[i] = ticket.path.sample(elapsed, leaving)
            rows[i, :3] = pose[:3]
            rows[i, 4:6] = pose[3:]
        self.walkers = rows, cues

    def _walk(self, matrix, shadow=False):
        if self.walkers is None:
            return
        rows, cues = self.walkers
        planes = np.vstack((matrix[3] + matrix[:3], matrix[3] - matrix[:3]))
        n = planes[:, :3]
        visible = (
            rows[:, :3] @ n.T + planes[:, 3] >= -1.36 * np.linalg.norm(n, axis=1)
        ).all(axis=1)
        # Each walking instance vacates a seat in the same batch. Reuse the
        # buffer capacity with explicit joint cues instead of track attention.
        for index in np.unique(rows[visible, 15].astype(int)):
            keep = visible & (rows[:, 15] == index)
            batch, vao = self.batches[index]
            batch.rows.orphan()
            batch.rows.write(rows[keep])
            batch.cues.orphan()
            batch.cues.write(cues[keep])
            if shadow:
                vao = self.walk_shadows[index]
            vao.render(instances=int(keep.sum()))

    def shadow(self, camera, matrix, elapsed):
        visible = self._visible_groups(matrix)[self.groups] & self.occupied
        if not visible.any() and self.walkers is None:
            return
        self.depth["camera"].write(camera)
        self.depth["fan_time"].value = elapsed
        for members, batch, vao in self.shadows.values():
            data = self.seats[visible & members]
            if len(data):
                batch.draw(vao, data)
        self._walk(matrix, shadow=True)

    def _visible_groups(self, matrix):
        planes = np.vstack((matrix[3] + matrix[:3], matrix[3] - matrix[:3]))
        n = planes[:, :3]
        corners = np.hstack((np.minimum(n, 0), np.maximum(n, 0)))
        distance = np.einsum("ij,jk->ik", corners, self.bounds)
        return (distance >= -planes[:, 3:4]).all(axis=0)

    def visible(self, matrix, height):
        m = np.asarray(matrix, dtype="f4")
        visible = self._visible_groups(m)
        # A torso is about 0.4 metres wide. Skip it below one pixel, using
        # each fan's own scale so entire stands don't switch at once.
        x, y, z, size = self.anchors
        w = m[3, 0] * x + m[3, 1] * y + m[3, 2] * z + m[3, 3]
        pixels = height * 0.5 * np.linalg.norm(m[1, :3]) * size
        keep = np.flatnonzero(
            visible[self.groups]
            & self.occupied
            & (w > -2.6 * size)
            & (pixels >= 2.5 * w)
        )
        if not len(keep):
            return
        # Switch from the simple silhouette once a face spans a few pixels.
        # Keep flag bearers animated even on the opposite side of the circuit.
        distant = (pixels[keep] < 20 * w[keep]) & ~self.bearers[keep]
        types = self.types[keep]
        types[distant] = self.silhouettes[keep[distant]]
        order = np.argsort(types, kind="stable")
        rows = self.seats[keep[order]]
        first = 0
        for index, count in enumerate(np.bincount(types)):
            if count:
                yield index, rows[first : first + count]
                first += count

    def draw(self, matrix, height):
        self.flags.use(15)
        self.main["audience"].value = True
        try:
            for index, data in self.visible(matrix, height):
                batch, vao = self.batches[index]
                batch.draw(vao, data)
            self._walk(matrix)
        finally:
            self.main["audience"].value = False
