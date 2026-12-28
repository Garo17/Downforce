"""Export DOWNFORCE's posed crew meshes as a self-contained glTF 2.0 scene."""

import json
import struct
from pathlib import Path

import numpy as np

# Exchange Y and Z on both sides of each world transform.
_AXES = [0, 2, 1, 3]
_ARRAY_BUFFER, _ELEMENT_ARRAY_BUFFER = 34962, 34963


class _Scene:
    def __init__(self):
        self.data = bytearray()
        self.views, self.accessors, self.meshes, self.nodes, self.roots = [], [], [], [], []
        self.has_glass = False

    def accessor(self, values, *, target=None, bounds=False):
        view = {"buffer": 0, "byteOffset": len(self.data), "byteLength": values.nbytes}
        if target is not None:
            view["target"] = target
        self.views.append(view)
        self.data.extend(values.tobytes())
        self.data.extend(bytes(-len(self.data) % 4))
        field = {
            "bufferView": len(self.views) - 1,
            # Use the encoded width. NumPy's C unsigned long can be 32 or 64 bits.
            "componentType": {"<f4": 5126, "<u2": 5123, "<u4": 5125}[values.dtype.str],
            "count": len(values),
            "type": "SCALAR" if values.ndim == 1 else f"VEC{values.shape[1]}",
        }
        if bounds:
            columns = values.reshape(len(values), -1)
            field.update(min=columns.min(axis=0).tolist(), max=columns.max(axis=0).tolist())
        self.accessors.append(field)
        return len(self.accessors) - 1

    def group(self, name, **transform):
        children = []
        self.roots.append(len(self.nodes))
        self.nodes.append({"name": name, **transform, "children": children})
        return children

    def mesh(self, name, source, *, glass=False):
        # The glass pass uses the last channel for opacity instead of gloss.
        columns = [0, 2, 1, 3, 5, 4, 6, 7, 8]
        if glass:
            columns.append(9)
            self.has_glass = True
        vertices = np.asarray(source, dtype="<f4")[:, columns]
        if not len(vertices) or len(vertices) % 3 or not np.isfinite(vertices).all():
            raise ValueError(f"Invalid triangle data for {name}")
        vertices, remap = np.unique(vertices, axis=0, return_inverse=True)
        rgb = vertices[:, 6:9]
        rgb[:] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        # The axis swap reverses handedness. Keep the face normals outward.
        order = remap.reshape(-1, 3)[:, ::-1].ravel()
        indices = order.astype("<u2" if len(vertices) <= 65535 else "<u4")
        attributes = {
            "POSITION": self.accessor(vertices[:, :3], target=_ARRAY_BUFFER, bounds=True),
            "NORMAL": self.accessor(vertices[:, 3:6], target=_ARRAY_BUFFER),
            "COLOR_0": self.accessor(vertices[:, 6:], target=_ARRAY_BUFFER),
        }
        index = self.accessor(indices, target=_ELEMENT_ARRAY_BUFFER)
        primitive = {"attributes": attributes, "indices": index, "material": int(glass)}
        self.meshes.append({"name": name, "primitives": [primitive]})
        return len(self.meshes) - 1

    def save(self, path, *, double_sided=False, animation=None):
        material = {"pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.78}}
        if double_sided:
            # Thin surfaces such as flags must be visible from either side.
            material["doubleSided"] = True
        scene = {
            "asset": {"version": "2.0", "generator": "DOWNFORCE"},
            "scene": 0,
            "scenes": [{"nodes": self.roots}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": [material],
            "accessors": self.accessors,
            "bufferViews": self.views,
            "buffers": [{"byteLength": len(self.data)}],
        }
        if self.has_glass:
            scene["materials"].append({
                "name": "Glass",
                "alphaMode": "BLEND",
                "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.11},
            })
        if animation:
            scene["animations"] = [animation]
        header = json.dumps(scene, separators=(",", ":"), allow_nan=False).encode()
        header += b" " * (-len(header) % 4)
        with Path(path).open("wb") as stream:
            stream.write(struct.pack("<4sII", b"glTF", 2, 28 + len(header) + len(self.data)))
            stream.write(struct.pack("<I4s", len(header), b"JSON"))
            stream.write(header)
            stream.write(struct.pack("<I4s", len(self.data), b"BIN\0"))
            stream.write(self.data)


def write_glb(path, groups, *, double_sided=False):
    """Write {role: (world matrix, {part: _Mesh.finish()})} in metres."""
    scene = _Scene()
    for role, (transform, parts) in groups.items():
        matrix = np.asarray(transform)[np.ix_(_AXES, _AXES)]
        children = scene.group(role, matrix=matrix.T.ravel().tolist())
        for name, source in parts.items():
            children.append(len(scene.nodes))
            scene.nodes.append({"name": name, "mesh": scene.mesh(name, source)})
    scene.save(path, double_sided=double_sided)


def _quaternions(rotations):
    """Convert a run of proper rotations to continuous glTF (x, y, z, w)."""
    (xx, xy, xz), (yx, yy, yz), (zx, zy, zz) = rotations.transpose(1, 2, 0)
    # This symmetric matrix is 4 q q^T. Its largest diagonal entry selects
    # a well-conditioned row even when the turn passes through 180 degrees.
    rows = np.array(
        [
            [1 + xx - yy - zz, xy + yx, xz + zx, zy - yz],
            [xy + yx, 1 - xx + yy - zz, yz + zy, xz - zx],
            [xz + zx, yz + zy, 1 - xx - yy + zz, yx - xy],
            [zy - yz, xz - zx, yx - xy, 1 + xx + yy + zz],
        ]
    ).transpose(2, 0, 1)
    best = rows.diagonal(axis1=1, axis2=2).argmax(axis=1)
    q = rows[np.arange(len(rows)), best]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    dots = (q[1:] * q[:-1]).sum(axis=1)
    q[1:] *= np.cumprod(np.where(dots < 0, -1, 1))[:, None]
    return q


def _tracks(matrices):
    # Ignore the fourth row. Wheels store tyre deformation there.
    world = matrices[:, _AXES[:3], :][:, :, _AXES]
    axes = world[:, :, :3]
    scale = np.linalg.norm(axes, axis=1)
    if not np.isfinite(world).all() or np.any(scale <= 0):
        raise ValueError("Expected a finite pose with positive scales")
    rotation = axes / scale[:, None, :]
    if not np.allclose(np.linalg.det(rotation), 1, atol=1e-5):
        raise ValueError("Expected rotation and scale without reflection or shear")
    return {"translation": world[:, :, 3], "rotation": _quaternions(rotation), "scale": scale}


def write_animation(path, frames, fps, *, name="Pit stop", glass=()):
    """Write sampled {"role/part": (mesh, world matrix)} frames as one glTF clip."""
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError("Expected a positive frame rate")
    frames = iter(frames)
    first = next(frames, None)
    if not first:
        raise ValueError("Expected at least one frame with parts")
    scene = _Scene()
    groups, meshes, nodes = {}, {}, {}
    for key, (mesh, _) in first.items():
        role, _, part = key.partition("/")
        if role not in groups:
            groups[role] = scene.group(role)
        mesh_key = (id(mesh), key in glass)
        if mesh_key not in meshes:
            meshes[mesh_key] = scene.mesh(part or key, mesh, glass=key in glass)
        nodes[key] = len(scene.nodes)
        groups[role].append(nodes[key])
        scene.nodes.append({"name": part or key, "mesh": meshes[mesh_key]})

    # Copy only the transforms while consuming the frame generator. Poses
    # and transient mesh buffers may be reused by the caller on the next tick.
    poses = [np.stack([first[key][1] for key in nodes])]
    for frame in frames:
        if frame.keys() != nodes.keys():
            raise ValueError("Animated node names changed between frames")
        poses.append(np.stack([frame[key][1] for key in nodes]))
    poses = np.asarray(poses, dtype=float)
    times = None
    samplers, channels = [], []
    for index, matrices in zip(nodes.values(), poses.swapaxes(0, 1), strict=True):
        for prop, samples in _tracks(matrices).items():
            samples = samples.astype("<f4")
            scene.nodes[index][prop] = samples[0].tolist()
            if np.allclose(samples, samples[0], rtol=0, atol=1e-6):
                continue
            if times is None:
                seconds = (np.arange(len(poses)) / fps).astype("<f4")
                times = scene.accessor(seconds, bounds=True)
            target = {"node": index, "path": prop}
            channels.append({"sampler": len(samplers), "target": target})
            samplers.append({"input": times, "output": scene.accessor(samples)})
    clip = {"name": name, "samplers": samplers, "channels": channels} if channels else None
    scene.save(path, animation=clip)
