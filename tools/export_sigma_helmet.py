"""Export SIGMA's standalone Wren 07 helmet to Blender and binary glTF.

Run from the project root with Blender's bpy module available:
    python -m tools.export_sigma_helmet

Or run inside Blender:
    blender -b --python-exit-code 1 --python tools/export_sigma_helmet.py

Use --mesh-python if the game dependencies live in a separate Python. The
project's .venv is used automatically when it exists.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = (
    ROOT / "output/Adelaide 1989/SIGMA/Wren 07 helmet/SIGMA - Wren 07 helmet.blend"
)
GAME_PYTHON = ROOT / (
    ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
)
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))


def geometry():
    from tools import sigma_helmet

    return {
        "shell": sigma_helmet.shell(),
        "rim": sigma_helmet.visor_rim(),
        "visor": sigma_helmet.visor(),
        "hinge": sigma_helmet.HINGE,
        "raised": sigma_helmet.visor_pose(1),
    }


def load_geometry(game_python):
    if game_python is None:
        return geometry()
    with tempfile.TemporaryDirectory(prefix="sigma-helmet-") as temp:
        path = Path(temp) / "mesh.npz"
        subprocess.run(
            [
                str(game_python),
                "-B",
                "-m",
                "tools.export_sigma_helmet",
                "--mesh-data",
                str(path),
            ],
            cwd=ROOT,
            check=True,
        )
        with np.load(path) as data:
            return dict(data)


def frame_viewport():
    import bpy
    from mathutils import Vector

    rotation = Vector((1, -0.72, 0.31)).to_track_quat("Z", "Y")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            view = area.spaces.active
            view.overlay.show_overlays = False
            view.shading.type = "MATERIAL"
            view.shading.studio_light = "studio.exr"
            view.clip_start = 0.001
            view.clip_end = 25
            view.region_3d.view_perspective = "ORTHO"
            view.region_3d.view_location = (0, 0, 0.014)
            view.region_3d.view_distance = 0.48
            view.region_3d.view_rotation = rotation


def portable_paint(obj):
    mesh = obj.data
    colour = mesh.color_attributes["Livery"]
    rgba = np.empty((len(colour.data), 4), dtype="f4")
    colour.data.foreach_get("color", rgba.ravel())

    # Standard glTF uses vertex alpha for opacity. Retain our per-face
    # roughness with PBR material slots and keep every paint vertex opaque.
    corners = np.empty(len(mesh.loops), dtype="i4")
    first_corner = np.empty(len(mesh.polygons), dtype="i4")
    mesh.loops.foreach_get("vertex_index", corners)
    mesh.polygons.foreach_get("loop_start", first_corner)
    roughness, slots = np.unique(rgba[corners[first_corner], 3], return_inverse=True)
    rgba[:, 3] = 1
    colour.data.foreach_set("color", rgba.ravel())

    template = mesh.materials[0]
    mesh.materials.clear()
    for value in roughness:
        material = template.copy()
        material.name = f"{obj.name} | Roughness {value:.3f}"
        tree = material.node_tree
        socket = tree.nodes["Principled BSDF"].inputs["Roughness"]
        tree.links.remove(socket.links[0])
        socket.default_value = value
        mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", slots.astype("i4"))


def portable_visor(obj):
    # An alpha-blended thin sheet renders in core glTF viewers.
    mesh = obj.data
    mesh.color_attributes.remove(mesh.color_attributes["Livery"])
    material = mesh.materials[0]
    material.surface_render_method = "BLENDED"
    tree = material.node_tree
    tree.nodes.clear()
    shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Base Color"].default_value = (0.69, 0.86, 0.96, 1)
    shader.inputs["Roughness"].default_value = 0.07
    shader.inputs["IOR"].default_value = 1.58
    shader.inputs["Alpha"].default_value = 0.10
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])


def build(data, destination):
    import bpy
    from mathutils import Matrix

    from tools.sigma_take import WORLD, clear_visor, static_mesh

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "SIGMA | Wren 07 helmet"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "METERS"

    helmet = bpy.data.collections.new(scene.name)
    scene.collection.children.link(helmet)
    shell = static_mesh(helmet, "Helmet shell", data["shell"])
    rim = static_mesh(helmet, "Visor rim", data["rim"])
    visor = static_mesh(helmet, "Clear visor", data["visor"])
    clear_visor(visor.data.materials[0])

    hinge = bpy.data.objects.new("Visor hinge", None)
    helmet.objects.link(hinge)
    hinge.empty_display_type = "PLAIN_AXES"
    hinge.empty_display_size = 0.045
    hinge.parent = shell
    hinge.location = WORLD[:3, :3] @ data["hinge"]
    hinge.lock_location = (True, True, True)
    hinge.lock_rotation = (True, False, True)
    hinge.lock_scale = (True, True, True)
    for component in (rim, visor):
        component.data.transform(Matrix.Translation(-hinge.location))
        component.parent = hinge

    # Convert the source rotation with the same handedness change as the mesh.
    opened = Matrix(WORLD @ data["raised"] @ WORLD).to_euler("XYZ")
    scene.frame_start, scene.frame_end = 1, 25
    scene.render.fps = 24
    hinge.keyframe_insert(data_path="rotation_euler", frame=1)
    hinge.rotation_euler = opened
    hinge.keyframe_insert(data_path="rotation_euler", frame=25)
    action = hinge.animation_data.action
    action.name = "Visor | Closed to raised"
    for curve in action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    scene.timeline_markers.new("Closed", frame=1)
    scene.timeline_markers.new("Raised", frame=25)
    scene.frame_set(1)

    bpy.context.view_layer.objects.active = hinge
    hinge.select_set(True)
    frame_viewport()
    bpy.context.preferences.filepaths.save_version = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.wm.save_as_mainfile(
        filepath=str(destination), compress=True, copy=True
    )
    if result != {"FINISHED"}:
        raise RuntimeError(f"Could not save {destination}")

    for obj in (shell, rim):
        portable_paint(obj)
    portable_visor(visor)
    glb = destination.with_suffix(".glb")
    result = bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format="GLB",
        export_animations=True,
        export_frame_range=True,
        export_anim_slide_to_zero=True,
        export_cameras=False,
        export_lights=False,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(f"Could not save {glb}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    parser.add_argument(
        "--mesh-python",
        type=Path,
        default=GAME_PYTHON if GAME_PYTHON.is_file() else None,
    )
    parser.add_argument("--mesh-data", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(
        sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None
    )
    if args.mesh_data is not None:
        np.savez(args.mesh_data, **geometry())
        return
    if args.output.suffix.lower() != ".blend":
        parser.error("--output must name a .blend file")
    game_python = args.mesh_python.resolve() if args.mesh_python else None
    build(load_geometry(game_python), args.output.resolve())

    # Both files are closed before the Windows bpy wheel's teardown runs.
    import bpy

    if sys.platform == "win32" and not bpy.app.binary_path:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)


if __name__ == "__main__":
    main()
