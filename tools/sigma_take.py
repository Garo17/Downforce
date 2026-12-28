"""Build the editable SIGMA shot with Blender 4.5.

blender -b --factory-startup --python-exit-code 1 --python tools/sigma_take.py
Optional arguments after -- are --source, --take and --output.
"""

import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/Adelaide 1989/SIGMA/SIGMA - Taking the wheel.blend"
SOURCE = OUTPUT.with_name("SIGMA - Wren 07.blend")
if not SOURCE.is_file():
    SOURCE = Path("E:/Chatbot/output/racing_suit/SIGMA-Grand-Prix-1989.blend")
TAKE = ROOT / "build/sigma_entry/take.npz"

# The renderer uses X forward, Y right. Reverse Y in the final Blender scene
# to recover its right-handed frame and preserve the lettering on the suit.
BIND = np.array(((0, -0.9, 0, 0), (-0.9, 0, 0, 0), (0, 0, 0.9, 0), (0, 0, 0, 1)))
WORLD = np.diag((1, -1, 1, 1))


def source_rig(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    rig = bpy.data.objects["SIGMA | pose rig"]
    actor = bpy.data.collections.new("01   SIGMA")
    bpy.context.scene.collection.children.link(actor)
    for obj in list(bpy.data.objects):
        if (
            obj == rig
            or obj.name.startswith(
                (
                    "Face |",
                    "Ears |",
                    "Hairclip |",
                    "Comms |",
                    "Body |",
                    "Hand |",
                    "Grand Prix |",
                    "Bob | temple underlayers",
                )
            )
            or obj.name in bpy.data.collections["Hair - Bob"].objects
        ):
            for collection in list(obj.users_collection):
                collection.objects.unlink(obj)
            actor.objects.link(obj)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        if collection != actor:
            bpy.data.collections.remove(collection)
    rig.matrix_world = Matrix(WORLD @ BIND)
    # The jacket replaces the midriff. Keep the collar and neck skin only,
    # as in the real-time film mesh, so it cannot poke out on deep bends.
    mesh = bpy.data.objects["Body | neck, shoulders and midriff"].data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    hidden = [f for f in bm.faces if max(v.co.z for v in f.verts) * 0.9 <= 1.065]
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    bm.to_mesh(mesh)
    bm.free()
    # Only the original bare-hand rig needs a substitute glove material.
    hands = [bpy.data.objects["Hand | palm and fingers." + side].data for side in "LR"]
    bare = [hand for hand in hands if hand.materials[0].name.startswith("Skin / hands")]
    if not bare:
        return rig
    glove = bpy.data.materials.new("SIGMA | Graphite driving gloves")
    glove.use_nodes = True
    shader = glove.node_tree.nodes["Principled BSDF"]
    glove.diffuse_color = (0.036, 0.033, 0.051, 1)
    shader.inputs["Base Color"].default_value = glove.diffuse_color
    shader.inputs["Roughness"].default_value = 0.68
    for hand in bare:
        hand.materials[0] = glove
    return rig


def action(owner, label):
    clip = bpy.data.actions.new(label)
    animation = owner.animation_data_create()
    animation.action = clip
    if hasattr(clip, "slots"):
        animation.action_slot = clip.slots.new(owner.id_type, owner.name)
    return clip


def curves(clip, path, values, group):
    """Samples are already time-eased. Linear segments preserve contacts."""
    values = np.asarray(values, dtype=np.float32)
    for index, channel in enumerate(values.T):
        curve = clip.fcurves.new(path, index=index, action_group=group)
        count = 1 if np.ptp(channel) < 1e-7 else len(channel)
        points = curve.keyframe_points
        points.add(count)
        xy = np.column_stack((np.arange(1, count + 1), channel[:count])).astype("f4")
        points.foreach_set("co", xy.ravel())
        for point in points:
            point.interpolation = "LINEAR"
        curve.update()


def continuous(rotations):
    q = np.asarray(rotations, float)
    opposite = np.sum(q[:-1] * q[1:], axis=1) < 0
    q[1:] *= np.cumprod(np.where(opposite, -1, 1))[:, None]
    return q


def animate(rig, take):
    names = take["names"].tolist()
    poses = np.linalg.inv(BIND) @ take["pose"] @ BIND
    skin = dict(zip(names, poses.swapaxes(0, 1), strict=True))
    clip = action(
        rig,
        "SIGMA | Return to the garage"
        if "home" in take
        else "SIGMA | Approach and entry",
    )
    disconnect = []
    for name in names:
        bone = rig.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        rest = np.array(bone.bone.matrix_local)
        # Each skin matrix maps the *rest mesh* directly to its final pose.
        # Remove the parent's motion, then express the delta in bone axes.
        parent = skin[bone.parent.name] if bone.parent else np.eye(4)
        basis = np.linalg.inv(rest) @ np.linalg.inv(parent) @ skin[name] @ rest
        if np.max(np.abs(basis - np.eye(4))) < 1e-6:
            continue
        loc, rot, scale = zip(*(Matrix(frame).decompose() for frame in basis))
        if np.max(np.abs(loc)) > 1e-6:
            if bone.bone.use_connect:
                disconnect.append(name)
            curves(clip, bone.path_from_id("location"), loc, name)
        if np.max(np.abs(np.asarray(scale) - 1)) > 1e-6:
            curves(clip, bone.path_from_id("scale"), scale, name)
        curves(clip, bone.path_from_id("rotation_quaternion"), continuous(rot), name)
    if disconnect:
        # Retain the hierarchy but allow local translations on IK joints.
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for name in disconnect:
            rig.data.edit_bones[name].use_connect = False
        bpy.ops.object.mode_set(mode="OBJECT")
    face = bpy.data.objects["Face | performance controls"].data.shape_keys
    clip = action(face, "SIGMA | Eyes and expression")
    for key, weights in zip(take["keys"].tolist(), take["face"].T, strict=True):
        curves(clip, face.key_blocks[key].path_from_id("value"), weights[:, None], key)


def add(collection, data):
    obj = bpy.data.objects.new(data.name, data)
    collection.objects.link(obj)
    return obj


def static_mesh(collection, name, vertices, luminous=False):
    # Weld only corners whose material and normals also match. Reversing
    # winding cancels the handedness change in the Y reflection.
    if luminous:
        # The game's block typeface uses overlapping rectangular strokes.
        # Layer the intersecting strokes by a hair so that they do not
        # cast opaque shadows on each other in the Cycles version.
        vertices = vertices.copy()
        walls = np.isclose(abs(vertices[:, 0] + 2.46), 2.984, atol=1e-5)
        back = np.isclose(vertices[:, 1], -14.852, atol=1e-5)
        mark = walls | back
        offsets = ((np.arange(mark.sum()) // 6) % 13) * 0.00010
        vertices[mark, :3] += offsets[:, None] * vertices[mark, 3:6]
    data, indices = np.unique(vertices, axis=0, return_inverse=True)
    data[:, [1, 4]] *= -1
    indices = indices.reshape(-1, 3)[:, ::-1].astype("i4")
    if luminous:
        # The film renderer draws both sides of each letter. Align the
        # workshop decals' geometric and shading normals for Cycles as well.
        verts = data[indices, :3]
        n = np.cross(verts[:, 1] - verts[:, 0], verts[:, 2] - verts[:, 0])
        reverse = np.sum(n * data[indices, 3:6].mean(axis=1), axis=1) < 0
        indices[reverse] = indices[reverse, ::-1]
    indices = indices.ravel()
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(data))
    mesh.vertices.foreach_set("co", data[:, :3].astype("f4").ravel())
    mesh.loops.add(len(indices))
    mesh.loops.foreach_set("vertex_index", indices)
    mesh.polygons.add(len(indices) // 3)
    mesh.polygons.foreach_set("loop_start", np.arange(0, len(indices), 3, dtype="i4"))
    mesh.update(calc_edges=True)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.normals_split_custom_set_from_vertices(data[:, 3:6].tolist())
    colour = mesh.color_attributes.new("Livery", "FLOAT_COLOR", "POINT")
    rgb = data[:, 6:9]
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    roughness = 0.88 - 0.75 * np.clip(data[:, 9], 0, 1)
    rgba = np.column_stack((linear, roughness)).astype("f4")
    colour.data.foreach_set("color", rgba.ravel())
    material = bpy.data.materials.new(name + " | Paint and roughness")
    material.use_nodes = True
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    paint = tree.nodes.new("ShaderNodeVertexColor")
    paint.layer_name = colour.name
    paint.location = (-600, 280)
    tree.links.new(paint.outputs["Color"], shader.inputs["Base Color"])
    tree.links.new(paint.outputs["Alpha"], shader.inputs["Roughness"])
    if luminous:
        power = mesh.attributes.new("Lamp", "FLOAT", "POINT")
        active = (data[:, 9] > 1.4) | ((data[:, 9] > 0.99) & (rgb.min(axis=1) > 0.93))
        power.data.foreach_set("value", (active * 3.0).astype("f4"))
        control = tree.nodes.new("ShaderNodeAttribute")
        control.attribute_name = power.name
        control.location = (-600, -110)
        tree.links.new(paint.outputs["Color"], shader.inputs["Emission Color"])
        tree.links.new(control.outputs["Fac"], shader.inputs["Emission Strength"])
    mesh.materials.append(material)
    return add(collection, mesh)


def steering(collection, take):
    rigid(collection, "Steering wheel", take["wheel"], take["wheel_pose"])


def clear_visor(material):
    """Thin sheet without the refraction of a solid block of plastic."""
    material.name = "SIGMA | Clear polycarbonate"
    material.diffuse_color = (0.69, 0.86, 0.96, 0.10)
    tree = material.node_tree
    tree.nodes.clear()
    transmit = tree.nodes.new("ShaderNodeBsdfTransparent")
    transmit.inputs["Color"].default_value = (0.93, 0.97, 0.99, 1)
    transmit.location = (-430, 20)
    reflect = tree.nodes.new("ShaderNodeBsdfAnisotropic")
    reflect.inputs["Roughness"].default_value = 0.07
    reflect.location = (-430, -140)
    fresnel = tree.nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.58
    fresnel.location = (-430, 200)
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.location = (-130, 80)
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (120, 80)
    for i, node in enumerate((fresnel, transmit, reflect)):
        tree.links.new(node.outputs[0], mix.inputs[i])
    tree.links.new(mix.outputs[0], output.inputs["Surface"])


def rigid(collection, name, mesh, matrices):
    wheel = static_mesh(collection, "Wren DF-89 | " + name, mesh)
    if name == "Visor":
        clear_visor(wheel.data.materials[0])
    wheel.rotation_mode = "QUATERNION"
    # Its rest vertices are already in Blender world space, unlike the rig.
    transforms = WORLD @ matrices @ WORLD
    loc, rot, scale = zip(*(Matrix(frame).decompose() for frame in transforms))
    clip = action(wheel, "Wren DF-89 | " + name)
    curves(clip, "location", loc, "Hub")
    curves(clip, "rotation_quaternion", continuous(rot), "Hub")
    if np.max(np.abs(np.asarray(scale) - 1)) > 1e-6:
        curves(clip, "scale", scale, "Hub")
    if name in ("Ignition", "Rain light"):
        tree = wheel.data.materials[0].node_tree
        shader = tree.nodes["Principled BSDF"]
        tree.links.new(
            shader.inputs["Base Color"].links[0].from_socket,
            shader.inputs["Emission Color"],
        )
        shader.inputs["Emission Strength"].default_value = 3


def helmet_hair(take):
    # Shrink the loose bob and clip into the shell as the crown passes over
    # the forehead. This leaves the actual eyelids and gaze animated.
    centre = Vector(np.linalg.inv(BIND[:3, :3]) @ take["packed_center"])
    for obj in list(bpy.context.scene.objects):
        if not obj.name.startswith(("Bob |", "Comms |", "Hairclip |")):
            continue
        if not obj.data.shape_keys:
            obj.shape_key_add(name="Basis", from_mix=False)
        k = obj.shape_key_add(name="Helmet", from_mix=False)
        for point in k.data:
            point.co = centre + 0.25 * (point.co - centre)
        keyframes = action(obj.data.shape_keys, obj.name + " | Under helmet")
        curves(keyframes, k.path_from_id("value"), take["tuck"][:, None], "Helmet")


def camera(scene, collection, frames):
    cam = bpy.data.cameras.new("Tracking camera")
    cam.sensor_fit = "HORIZONTAL"
    cam.clip_start = 0.025
    cam.clip_end = 1000
    cam.passepartout_alpha = 1
    scene.camera = obj = add(collection, cam)
    obj.rotation_mode = "QUATERNION"
    eyes = frames[:, :3] * (1, -1, 1)
    axes = frames[:, 3:6] * (1, -1, 1) - eyes
    rotation = continuous([Vector(v).to_track_quat("-Z", "Y") for v in axes])
    lens = cam.sensor_width * np.linalg.norm(axes, axis=1) / frames[:, 6]
    movement = action(obj, "Camera | Tracking")
    curves(movement, "location", eyes, "Dolly")
    curves(movement, "rotation_quaternion", rotation, "Aim")
    curves(action(cam, "Camera | Focal length"), "lens", lens[:, None], "Lens")
    for cut in np.flatnonzero(np.linalg.norm(np.diff(eyes, axis=0), axis=1) > 0.35):
        scene.timeline_markers.new("Cut", frame=int(cut + 2))


def lighting(scene, collection, home=False):
    scene.world = bpy.data.worlds.new("Adelaide sky")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.58, 0.74, 0.96, 1)
    bg.inputs["Strength"].default_value = 0.69
    for name, where, tint, energy, size in (
        (
            "Sun",
            (-1.68, -1.91, 1.31) if home else (5, -4, 6),
            (1, 0.70, 0.43) if home else (1, 0.84, 0.69),
            3.6 if home else 2.3,
            0,
        ),
        ("Overhead fill", (0, 1, 6), (0.72, 0.86, 1), 175, 6),
        ("Edge light", (-3, 3, 2.7), (1, 0.86, 0.71), 120, 3),
    ):
        light = bpy.data.lights.new(name, "AREA" if size else "SUN")
        light.color = tint
        light.energy = energy
        if size:
            light.size = size
        else:
            light.angle = math.radians(3)
        obj = add(collection, light)
        obj.location = where
        obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
    if home:
        for y in (6.9, 9.1, 11.3, 13.5):
            for x in (-3.82, -1.10):
                lamp = bpy.data.lights.new("Wren | Work lamp", "AREA")
                lamp.shape = "RECTANGLE"
                lamp.size, lamp.size_y = 2.15, 0.19
                lamp.color = (0.82, 0.91, 1.0)
                lamp.energy = 27
                add(collection, lamp).location = (x, y, 2.515)


def build(source, take, output):
    if source == output or output.suffix.lower() != ".blend":
        raise ValueError("Choose a separate .blend file for the animation")
    rig = source_rig(source)
    scene = bpy.context.scene
    departure = "labels" in take
    scene.name = "SIGMA | Pit exit" if departure else "SIGMA | Taking the wheel"
    home = "home" in take
    if home:
        scene.name = "SIGMA | After the flag"
    scene.frame_start, scene.frame_end = 1, len(take["pose"])
    scene.render.fps = int(take["fps"])
    scene.render.fps_base = 1
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.max_bounces = 4
    scene.cycles.use_denoising = True
    scene.render.filepath = "//frames/SIGMA-"
    scene.render.image_settings.file_format = "PNG"
    animate(rig, take)
    stage = bpy.data.collections.new("02   Wren DF-89 and paddock")
    scene.collection.children.link(stage)
    if departure:
        helmet_hair(take)
        if home:
            team = bpy.data.collections.new("04   Pit crew and flag")
            scene.collection.children.link(team)
        labels = take["labels"].tolist()
        for i, name in enumerate(labels):
            group = team if home and i > labels.index("Rain light") else stage
            rigid(group, name, take[f"mesh_{i}"], take[f"xform_{i}"])
    else:
        static_mesh(stage, "Wren DF-89 | 07", take["car"])
    static_mesh(stage, "Paddock", take["paddock"], luminous=home)
    if "wheel" in take:
        steering(stage, take)
    crew = bpy.data.collections.new("03   Camera and lighting")
    scene.collection.children.link(crew)
    camera(scene, crew, take["camera"])
    lighting(scene, crew, home)
    audio = TAKE.parent / (
        "home.wav" if home else "departure.wav" if departure else "sync.wav"
    )
    if audio.is_file():
        editor = scene.sequence_editor_create()
        strips = editor.strips if hasattr(editor, "strips") else editor.sequences
        sound = strips.new_sound("Adelaide | Pit lane and foley", str(audio), 1, 1)
        sound.sound.pack()
        scene.sync_mode = "AUDIO_SYNC"
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.overlay.show_overlays = False
            space.shading.type = "MATERIAL"
            space.shading.use_scene_lights = True
            space.shading.use_scene_world = True
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.preferences.filepaths.save_version = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, copy=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--take", type=Path, default=TAKE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(
        sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    )
    with np.load(args.take) as shot:
        build(args.source.resolve(), shot, args.output.resolve())
