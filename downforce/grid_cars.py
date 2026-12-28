"""DF-89 display lists for the fixed starting grid during the Adelaide walk."""

from math import hypot

import numpy as np

from . import damage3d
from .car_mesh import _circle, _Mesh
from .scene3d import tyre_half_width
from .wheel_1989_mesh import rim_for


def _distant_wheel(front, rim):
    """Keep the loaded tyre silhouette and rim colours, omit lettering and spokes."""
    mesh = _Mesh()
    width = tyre_half_width(front, True)
    radius = 0.306 if front else 0.344
    circle = _circle(16)
    for side in (-1, 1):
        y, r = 0.79 * width, 0.043
        ring = [(x * r, side * y, z * r) for x, z in circle]
        mesh.face(rim.nut, ring if side < 0 else ring[::-1], 0.51)
        for inset, outer, colour, gloss in (
            (0.87, 0.15, rim.face, 0.38),
            (0.91, 0.17, rim.lip, 0.63),
            (0.96, 0.94 * radius, 0x222428, 0.10),
            (0.64, radius, 0x292B2F, 0.12),
            (0.0, radius, 0x303235, 0.10),
        ):
            next_y = inset * width
            nr, ny = y - next_y, side * (outer - r)
            scale = 1 / hypot(nr, ny)
            normals = [(x * nr * scale, ny * scale, z * nr * scale) for x, z in circle]
            edge = [(x * outer, side * next_y, z * outer) for x, z in circle]
            for i in range(len(circle)):
                a, b = normals[i - 1], normals[i]
                mesh.face(
                    colour,
                    (ring[i - 1], edge[i - 1], edge[i], ring[i]),
                    gloss,
                    (a, a, b, b),
                )
            ring, y, r = edge, next_y, outer
    return mesh.finish()


def _prepare(gpu, poses, paint, origin):
    from .renderer3d import _uniform

    centres = np.array([(p.x, p.y, p.z + 0.55, 1) for p in poses])
    distance = np.linalg.norm(centres[:, :2] - origin, axis=1)
    models = []
    for p, metres in zip(poses, distance, strict=True):
        # Prepare the full field once so a camera cut (including the first
        # cockpit mirror) never has to compile a new livery or build a wheel.
        model = [(mesh, _uniform(m)) for mesh, m in damage3d.parts(gpu, p, paint)]
        if metres > 20 and not (p.wet or p.puncture or p.brakes or getattr(p, "wheel_loss", None)):
            rim = rim_for(p.number)
            for i in range(1, 5):
                front = i <= 2
                key = ("grid wheel", front, rim)
                if key not in gpu.bodies:
                    gpu.bodies[key] = gpu._mesh(_distant_wheel(front, rim))
                model[i] = gpu.bodies[key], model[i][1]
        models.append(model)
    # Also keep offscreen casters covering the 46 m square moving shadow
    # map, including its diagonal, car length and oblique sun projection.
    return centres, distance <= 39, models


def parked_parts(gpu, view, poses, paint):
    """Reuse posed links and uniforms across shots. The renderer invalidates
    the cache on leaving the walk, before the live suspension starts moving.
    """
    key = poses, paint, view.origin
    if getattr(gpu, "parked", None) is None or gpu.parked[0] != key:
        gpu.parked = key, _prepare(gpu, poses, paint, view.origin)
    centres, casters, models = gpu.parked[1]
    # A 2.8 m sphere encloses even the longest DF-89 nose and endplates.
    m = view.matrix
    planes = np.vstack((m[3] - m[:3], m[3] + m[:3]))
    radius = 2.8 * np.linalg.norm(planes[:, :3], axis=1)
    visible = (centres @ planes.T >= -radius).all(axis=1)
    return [part for i in np.flatnonzero(visible | casters) for part in models[i]]
