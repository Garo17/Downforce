"""Save non-destructive, editable Blender takes of the game performances.

Run after grid_motion.py with Blender 4.5 in background mode. Both the rest
rigs and the original six-second loop files are left untouched.
"""

import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grid_cloth
from bake_grid import NAMES, RIGS, ROOT, _read, open_rig, sleeve_sides
from grid_detail import CHANNELS, GROUPS, deltas, fit_cap, response
from grid_steps import apply, offset, turn_angle

OUTPUT = RIGS.parent / "Grid walk" / "Performance" / "Blender"


def _keys(key, values):
    key.slider_min, key.slider_max = -1.25, 1.25
    for i, value in enumerate(values, 1):
        key.value = float(value)
        key.keyframe_insert("value", frame=i, group=key.name)


def _sculpt(obj, name, part, acting, lids, follow):
    mesh = obj.data
    p = _read(mesh.vertices, "co")
    materials = None
    if part == "Eyes":
        # Each layer of the eye has its own vertices and one material.
        materials = np.zeros(len(p), "i4")
        ids = _read(mesh.loop_triangles, "vertices", dtype=np.int32)
        materials[ids] = _read(mesh.loop_triangles, "material_index", 1, np.int32)
        mesh.shape_keys.animation_data_clear()
        blink = mesh.shape_keys.key_blocks["Blink"]
        _keys(blink, lids)
        blink.slider_min, blink.slider_max = 0, 1
    else:
        if part == "Face":
            fit_cap(name, p)
            mesh.vertices.foreach_set("co", p.ravel())
        obj.shape_key_add(name="Basis", from_mix=False)
    group = GROUPS[part]
    change = deltas(name, part, p, materials)
    bands = [("", 1, acting[:, group])]
    if part == "Hair":
        offset = _read(mesh.attributes["response"].data, "value", 1)
        index = response(name, p, offset[:, 0])[:, None]
        # Linear interpolation between adjacent spring samples, as in the GPU.
        bands = [
            (" / " + zone, np.maximum(0, 1 - abs(index - j)), follow[:, j])
            for j, zone in enumerate(("Roots", "Upper", "Middle", "Lower", "Tips"))
        ]
    for suffix, weight, values in bands:
        for i, label in enumerate(CHANNELS[group]):
            shape = obj.shape_key_add(name=label + suffix, from_mix=False)
            shape.data.foreach_set("co", (p + change[:, i] * weight).astype("f4").ravel())
            _keys(shape, values[:, i])
    _linear(mesh, name, part)


def _fabric(obj, name, part, cloth):
    mesh = obj.data
    p = _read(mesh.vertices, "co")
    zone, change = grid_cloth.fields(name, part, p, sleeve_sides(mesh))
    obj.shape_key_add(name="Basis", from_mix=False)
    for region in np.unique(zone):
        mask = zone == region
        for i, label in enumerate(grid_cloth.LABELS[region]):
            shape = obj.shape_key_add(name=label, from_mix=False)
            points = p.copy()
            points[mask] += change[mask, i]
            shape.data.foreach_set("co", points.ravel())
            _keys(shape, cloth[:, region, i])
    _linear(mesh, name, part)


def _linear(mesh, name, part):
    action = mesh.shape_keys.animation_data.action
    action.name = f"{name} | {part} performance"
    for curve in action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def save(name):
    arm = open_rig(name)
    scene = bpy.context.scene
    with np.load(ROOT / "downforce" / "data" / f"grid_{name}.npz") as data:
        acting, lids, follow = data["acting"], data["lids"], data["follow"]
        cloth = data["cloth"]
    apply(arm, name)
    scene.frame_end = len(acting)
    scene.frame_set(1)
    for obj in arm.children:
        part = obj.name.split(" | ")[-1]
        if part in GROUPS:
            _sculpt(obj, name, part, acting, lids, follow)
        elif part in grid_cloth.PARTS:
            _fabric(obj, name, part, cloth)

    # The game supplies a mirrored transform at the slot on the grid.
    # For a solo take in Blender's coordinate system, author its turn here.
    arm.rotation_mode = "XYZ"
    for f in range(145, len(acting) + 1):
        angle = turn_angle(name, f)
        arm.rotation_euler.z = angle
        arm.location = Matrix.Rotation(angle, 3, "Z") @ Vector(offset(name, f))
        arm.keyframe_insert("rotation_euler", index=2, frame=f, group="Travel")
        arm.keyframe_insert("location", frame=f, group="Travel")
    arm.animation_data.action.name = f"{name} | Adelaide grid walk"
    arm["Playback"] = "Frames 1–240 at 24 fps. Turn begins on 145. One complete take."
    for marker in list(scene.timeline_markers):
        if marker.name == "Loop":
            scene.timeline_markers.remove(marker)
    scene.timeline_markers.new("Turn off grid", frame=145)
    scene.timeline_markers.new("Clear the lane", frame=170)
    scene.frame_set(1)
    # Track the travelling armature in the viewport without rotating the
    # editor's view with every step. Keep the pose controls ready to edit.
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.lock_object = arm
            space.lock_bone = "spine"
            space.region_3d.view_distance = 4.6 if name == "blue" else 3.75
            space.overlay.show_overlays = False
    if scene.camera:
        follow = scene.camera.constraints.new("COPY_LOCATION")
        follow.target = arm
        follow.use_offset = True
    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / f"{NAMES[name]}-walk.blend"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    print("Saved", path, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else ()
    for name in args or NAMES:
        save(name)
