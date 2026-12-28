"""Bake Adelaide's local Blender rigs into indexed, skinned game meshes.

From the project root, run Blender 4.5 in background mode with
    blender -b --factory-startup --python-exit-code 1 -P tools/bake_grid.py -- 07 blue red pearl amber

This step requires the editable Grid Rigs in output/Adelaide 1995. It writes
rest geometry in armature space (metres, Z up), independent of any animation.
"""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grid_cloth
from grid_detail import fit_cap, response, targets

ROOT = Path(__file__).resolve().parents[1]
RIGS = ROOT / "output" / "Adelaide 1995" / "Grid Rigs"
DEST = ROOT / "build" / "gridprep"
NAMES = {
    "07": "Grid07III", "blue": "GridBlueIII", "red": "GridRedV",
    "pearl": "GridPearl", "amber": "GridAmber",
}
# Triangle budgets by mesh. Leave the eyes and their matching lid topology
# intact. Keep the 07 board in full so both sides retain crisp numbers.
BUDGET = {
    "Costume": 18400,
    "Sleeve": 5200,
    "Trousers": 21500,
    # The nose, cheek tint and wispy brows are visible in the close cameras.
    "Face": 16400,
    "Figure": 13200,
    "Footwear": 3700,
    "Hair": 48700,
    "Portrait": 10600,
    "Paddock pass": 1500,
    "Parasol": 4800,
    "Sunglasses": 1800,
    "Chequers": 3800,
    # Keep the jacket's rolled cuffs and stripe boundaries at full resolution.
}


def _read(rows, name, width=3, dtype=np.float32):
    values = np.empty((len(rows), width), dtype)
    rows.foreach_get(name, values.ravel())
    return values


def _srgb(linear):
    value = np.clip(linear, 0, 1)
    return np.where(
        value <= 0.0031308, 12.92 * value, 1.055 * value ** (1 / 2.4) - 0.055
    )


def _material(mat):
    shader = mat.node_tree.nodes["Principled BSDF"].inputs
    color = shader["Base Color"].default_value
    gloss = 1 - shader["Roughness"].default_value
    metal = shader["Metallic"].default_value
    # The circuit shader adds a white specular lobe and rim at full strength.
    shine = 0.025 + 0.48 * gloss**3 + 0.52 * metal
    return (*_srgb(color[:3]), shine)


def _rest(obj):
    # These rig meshes already have transforms baked into their coordinates.
    # Keep a copy of smooth vertex normals on curved surfaces so they follow
    # edge collapse, especially on the cheeks, legs and rounded hair strands.
    mesh = obj.data
    assert np.allclose(obj.matrix_local, np.eye(4)), obj.name
    part = obj.name.split(" | ")[1]
    target = BUDGET.get(part)
    if part == "Portrait" and not obj.name.startswith("GridPearl"):
        # The other three also have articulated hoops and a separate enamel arch.
        target = 13200
    if part == "Hair" and obj.name.startswith(("Grid07", "GridAmber")):
        # Free curls and the gathered ponytail need extra edges.
        target = 68400
    if not target or target >= len(mesh.loop_triangles):
        return mesh
    if mesh.normals_domain == "POINT":
        attr = mesh.attributes.new("smooth_normal", "FLOAT_VECTOR", "POINT")
        attr.data.foreach_set("vector", _read(mesh.vertices, "normal").ravel())
    obj.modifiers.clear()
    mod = obj.modifiers.new("Game mesh", "DECIMATE")
    mod.ratio = target / len(mesh.loop_triangles)
    mod.use_collapse_triangulate = True
    depsgraph = bpy.context.evaluated_depsgraph_get()
    return obj.evaluated_get(depsgraph).data


def _skin(obj, mesh, bones):
    # A collapsed edge can combine two different sets of four influences.
    # Retain the four dominant ones and normalise after the reduction.
    palette = np.array(
        [bones.index(group.name) for group in obj.vertex_groups], np.uint8
    )
    joints = np.zeros((len(mesh.vertices), 4), np.uint8)
    weights = np.zeros((len(mesh.vertices), 4), np.float32)
    for i, v in enumerate(mesh.vertices):
        pairs = sorted(((g.weight, g.group) for g in v.groups), reverse=True)
        for slot, (w, j) in enumerate(pairs[:4]):
            joints[i, slot] = palette[j]
            weights[i, slot] = w
    totals = weights.sum(axis=1, keepdims=True)
    assert np.min(totals) > 0, obj.name
    return joints, weights / totals


def _part(obj, bones, name):
    mesh = _rest(obj)
    triangles = mesh.loop_triangles
    coords = _read(mesh.vertices, "co")
    if obj.name.endswith(" | Face"):
        fit_cap(name, coords)
    vertex = _read(triangles, "vertices", dtype=np.int32).ravel()
    material = _read(triangles, "material_index", 1, np.int32).repeat(3)
    normal = _read(mesh.vertices, "normal")
    smooth = mesh.attributes.get("smooth_normal")
    if smooth:
        original = _read(smooth.data, "vector")
        length = np.linalg.norm(original, axis=1, keepdims=True)
        aligned = (normal * original).sum(axis=1, keepdims=True) > 0.45
        normal = np.where(aligned, original / np.maximum(length, 1e-6), normal)

    # Split at hard normals and colour seams, sharing all other vertices.
    if mesh.normals_domain == "POINT":
        corner = normal[vertex]
    else:
        loops = _read(triangles, "loops", dtype=np.int32).ravel()
        corner = _read(mesh.corner_normals, "vector")[loops]
    # Tiny stitches and strands can collapse to a line or a pair of coincident
    # faces. Drop zero-area triangles and repair cancelled normals on the rest.
    a, b, c = coords[vertex.reshape(-1, 3)].transpose(1, 0, 2)
    area = np.cross(b - a, c - a)
    size = np.linalg.norm(area, axis=1)
    keep = (size > 1e-12).repeat(3)
    vertex, material, corner = vertex[keep], material[keep], corner[keep]
    bad = np.linalg.norm(corner, axis=1) < 0.5
    if bad.any():
        tri = np.flatnonzero(keep)[bad] // 3
        corner[bad] = area[tri] / size[tri, None]
    key = np.column_stack((vertex, material, corner.view(np.int32)))
    _, first, remap = np.unique(key, axis=0, return_index=True, return_inverse=True)
    picks = vertex[first]
    indices = remap.reshape(-1, 3).astype(np.uint32)
    normal = corner[first]
    palette = np.array([_material(mat) for mat in mesh.materials], np.float32)
    paint = palette[material[first]]
    tint = mesh.color_attributes.get("Tint")
    if tint:
        assert tint.domain == "POINT"
        paint[:, :3] = _srgb(_read(tint.data, "color", 4)[picks, :3])
    strand = np.zeros((len(picks), 4), "f2")
    if obj.name.endswith(" | Hair"):
        axis = _read(mesh.attributes["flow"].data, "vector")[picks]
        length = np.linalg.norm(axis, axis=1, keepdims=True)
        strand[:, :3] = axis / np.maximum(length, 1e-6)
        offset = _read(mesh.attributes["response"].data, "value", 1)[picks, 0]
        strand[:, 3] = response(name, coords[picks], offset)
        # The circuit vertex has one material scalar. Above the driver
        # atlas marker (2), it is distance across a lock in fibre spacings.
        paint[:, 3] = 4 + _read(mesh.attributes["fibre"].data, "value", 1)[picks, 0]
    vertices = np.column_stack((coords[picks], normal, paint))
    joints, weights = _skin(obj, mesh, bones)
    blink = np.zeros((len(vertices), 6), np.float32)
    if mesh.shape_keys:
        shut = mesh.shape_keys.key_blocks["Blink"]
        blink[:, :3] = _read(shut.data, "co")[picks] - coords[picks]
        closed = np.asarray(shut.normals_vertex_get(), np.float32).reshape(-1, 3)
        blink[:, 3:] = closed[picks] - normal
    print(
        obj.name, len(mesh.vertices), "points,", len(indices), "triangles", flush=True
    )
    part = obj.name.split(" | ")[1]
    if part in grid_cloth.PARTS:
        panels = sleeve_sides(mesh)
        zone, offsets = grid_cloth.targets(
            name, part, coords, vertex.reshape(-1, 3), panels
        )
        group, morph = zone[picks], offsets[picks]
    else:
        group, morph = targets(name, part, vertices, material[first], indices)
    return vertices, blink, joints[picks], weights[picks], group, morph, strand, indices


def sleeve_sides(mesh):
    panel = mesh.attributes.get("Sleeve side")
    if panel is not None:
        return _read(panel.data, "value", 1, np.int32).ravel()


def open_rig(name):
    # Keep Red's over-the-shoulder portrait rig separate from her walking take.
    variant = "-stance" if name == "red" else ""
    bpy.ops.wm.open_mainfile(filepath=str(RIGS / f"{NAMES[name]}{variant}-rig.blend"))
    (arm,) = (o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    # The editable rigs loop their own hair motion. The walk gets a new
    # response sampled from the travelling head, starting at the same rest mesh.
    for obj in arm.children:
        if obj.name.endswith(" | Hair") and obj.get("Idle sway"):
            obj.shape_key_clear()
            del obj["Idle sway"]
    if name == "red":
        from grid_jacket import fit

        fit(arm)
    return arm


def bake(name):
    arm = open_rig(name)
    bones = [b.name for b in arm.data.bones]
    parts = [_part(obj, bones, name) for obj in arm.children]
    offset = 0
    for vertices, *_, indices in parts:
        indices += offset
        offset += len(vertices)
    vertices, blink, joints, weights, group, morph, strand, indices = map(
        np.concatenate, zip(*parts)
    )
    assert np.isfinite(morph).all()
    assert np.all(np.isfinite(vertices)) and np.all(np.isfinite(blink))
    assert np.allclose(np.linalg.norm(vertices[:, 3:6], axis=1), 1)
    assert np.allclose(np.linalg.norm(vertices[:, 3:6] + blink[:, 3:], axis=1), 1)
    assert np.allclose(weights.sum(axis=1), 1)
    assert np.max(joints) < len(bones) and np.max(indices) < len(vertices)
    assert np.any(blink)
    DEST.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(
        DEST / f"{name}.npz",
        vertices=vertices,
        blink=blink,
        joints=joints,
        weights=weights,
        indices=indices,
        bones=bones,
        group=group,
        morph=morph,
        strand=strand,
    )
    print(name, len(vertices), "vertices,", len(indices), "triangles", flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else ()
    for name in args or NAMES:
        bake(name)
