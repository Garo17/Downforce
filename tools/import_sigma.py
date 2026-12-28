"""Bake SIGMA's seated DF-89 mesh and rig. Run with bpy 4.2, NumPy and Pillow.

python tools/import_sigma.py "output/Adelaide 1989/SIGMA/SIGMA - Wren 07.blend"
Only the upper body is visible above the solid cockpit floor. The input is
opened read-only and never saved. All positions are in metres.
"""

import io
import sys
from math import radians
from pathlib import Path
from typing import ClassVar

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

OUTPUT = Path(__file__).resolve().parents[1] / "downforce/data/sigma_1989.npz"
# Keep the face and eyes together so the helmet can turn with them.
FACE = {
    "Face | cheeks, jaw and nose": 0.14,
    "Face | performance controls": 0.14,
}
# Only the original bob, not the other hairstyles stored on the rig.
HEAD = {
    **FACE,
    "Ears | helix and concha": 0.12,
    "Hairclip | luminous capital sigma • right": 1,
    "Comms | right earpiece": 0.3,
    "Bob | temple underlayers": 0.12,
    "Bob | layered fringe and tapered locks": 0.16,
    "Bob | underlying volume": 0.10,
    "Bob | crown loops and flyaways": 0.32,
    "Bob | crown part and swept layers": 0.18,
    "Bob | fringe points and cheek wisps": 0.25,
    "Bob | turned ends and loose strands": 0.18,
    "Bob | soft part and curled underlayers": 0.15,
}
BODY = {
    "Body | neck, shoulders and midriff": 0.12,
    "Grand Prix | Jacket": 0.24,
    "Grand Prix | Collar": 0.24,
    "Grand Prix | Belt": 0.15,
    "Grand Prix | Sleeve.L": 0.26,
    "Grand Prix | Sleeve.R": 0.26,
    "Hand | palm and fingers.L": 0.16,
    "Hand | palm and fingers.R": 0.16,
}

# Blender +X left / -Y forward to car +X forward / +Y right.
AXES = Matrix(((0, -1, 0), (-1, 0, 0), (0, 0, 1)))
SCALE = 0.90
SEAT = Vector((0.047, 0, 0.604))

# Bind in the seated pose. The rest of the skeleton stays in the seat.
JOINTS = (
    "fixed",
    "upper_arm.L",
    "forearm.L",
    "hand.L",
    "upper_arm.R",
    "forearm.R",
    "hand.R",
    "hair.bob.L",
    "hair.bob.R",
    "hair.lock.L",
    "hair.lock.R",
    "hair.nape",
    "hair.fringe",
    "hair.crown.01",
    "hair.crown.02",
)


def pose():
    bones = bpy.data.objects["SIGMA | pose rig"].pose.bones

    def turn(name, rotation):
        b = bones[name]
        b.matrix = (
            Matrix.Translation(b.head)
            @ rotation.to_4x4()
            @ b.bone.matrix_local.to_3x3().to_4x4()
        )
        bpy.context.view_layer.update()

    # Recline from the hips, keeping the eyes on the road.
    turn("hips", Matrix.Rotation(radians(-19), 3, "X"))
    turn("neck", Matrix.Rotation(radians(8), 3, "X"))
    turn("head", Matrix.Rotation(radians(4), 3, "X"))
    pivot = (bones["upper_arm.R"].head + bones["upper_arm.L"].head) / 2

    def aim(name, target):
        b = bones[name]
        rest = b.bone.tail_local - b.bone.head_local
        goal = pivot + AXES @ ((Vector(target) - SEAT) / SCALE)
        turn(name, rest.rotation_difference(goal - b.head).to_matrix())

    for side, sign in (("R", 1), ("L", -1)):
        aim("upper_arm." + side, (0.178, 0.135 * sign, 0.49))
        aim("forearm." + side, (0.34, 0.145 * sign, 0.584))
        # Palm outside the wheel. Close the fingers around its 30 mm rim.
        turn("hand." + side, Matrix.Rotation(radians(-90), 3, "X"))
        for finger in ("index", "middle", "ring", "little"):
            for i, angle in enumerate((29, 93, 138), 1):
                turn(
                    f"{finger}.0{i}.{side}",
                    Matrix.Rotation(radians(angle * sign), 3, "Z")
                    @ Matrix.Rotation(radians(-90), 3, "X"),
                )
    return pivot


class Atlas:
    # Packed RGB in OpenGL row order. Leave room for gutters between tiles.
    size = (1536, 1024)
    regions: ClassVar = {
        "Grand Prix 1989": (0, 0, 1024, 1024),
        "Skin / cel face": (1028, 0, 504, 312),
        "Bob / fine cut": (1028, 316, 244, 704),
        "Eye white - cel shade L": (1276, 316, 256, 128),
        "Eye white - cel shade R": (1276, 448, 256, 128),
        "Spiral aperture": (1276, 580, 128, 128),
        "Skin / ear shell": (1276, 712, 192, 96),
        "Skin / neck": (1276, 812, 144, 112),
        "Bob / shaded": (1408, 580, 124, 88),
    }

    def __init__(self):
        self.rgb = np.full((self.size[1], self.size[0], 3), 47, "u1")
        self.tiles = {}
        self.swatches = 0

    def tile(self, mat):
        if mat.name in self.tiles:
            return self.tiles[mat.name]
        image = next(
            (n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None
        )
        region = next(
            (
                r
                for key, r in self.regions.items()
                if image and image.name.startswith(key)
            ),
            None,
        )
        if region:
            x, y, w, h = region
            with Image.open(io.BytesIO(image.packed_file.data)) as src:
                tile = src.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
                self.rgb[y : y + h, x : x + w] = np.asarray(tile)[::-1]
            mapping = (x, y), (w, h)
        else:
            # Tiny details and solid inks use a single colour each.
            i = self.swatches
            self.swatches += 1
            x, y = 1280 + 24 * (i % 10), 928 + 24 * (i // 10)
            colour = np.power(mat.diffuse_color[:3], 1 / 2.2) * 255
            if mat.name.startswith("Skin / hands"):
                colour = (46, 44, 58)  # graphite racing gloves
            self.rgb[y : y + 24, x : x + 24] = colour
            mapping = (x + 12, y + 12), (0, 0)
        self.tiles[mat.name] = mapping
        return mapping


def array(collection, field, width, dtype="f4"):
    values = np.empty(len(collection) * width, dtype)
    collection.foreach_get(field, values)
    return values.reshape(-1, width)


def skin(obj, mesh):
    """Keep the original elbow blends and the individual locks' root weights."""
    weights = np.zeros((len(mesh.vertices), len(JOINTS)), "f4")
    if obj.name.startswith("Hand |"):
        # Hold the grip, including the thumb and all three finger joints.
        weights[:, JOINTS.index("hand." + obj.name[-1])] = 1
    else:
        groups = [
            JOINTS.index(g.name) if g.name in JOINTS else 0 for g in obj.vertex_groups
        ]
        for vertex in mesh.vertices:
            for group in vertex.groups:
                weights[vertex.index, groups[group.group]] += group.weight
    weights[weights.sum(axis=1) == 0, 0] = 1
    joints = np.argsort(-weights, axis=1)[:, :4]
    weights = np.take_along_axis(weights, joints, axis=1)
    weights /= weights.sum(axis=1, keepdims=True)
    return np.column_stack((joints, weights))


def piece(obj, ratio, pivot, atlas):
    if ratio < 1:
        mod = obj.modifiers.new("Cockpit detail", "DECIMATE")
        mod.ratio = ratio
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    xyz = array(mesh.vertices, "co", 3)
    normal = array(mesh.vertices, "normal", 3)
    pos = (xyz - pivot) @ AXES * SCALE + SEAT
    loops = array(mesh.loop_triangles, "loops", 3, "i4")
    vertices = array(mesh.loops, "vertex_index", 1, "i4").ravel()
    uv = (
        array(mesh.uv_layers.active.data, "uv", 2)
        if mesh.uv_layers.active
        else np.zeros((len(vertices), 2))
    )
    materials = array(mesh.loop_triangles, "material_index", 1, "i4").ravel()
    for i, mat in enumerate(mesh.materials):
        offset, size = atlas.tile(mat)
        idx = loops[materials == i].ravel()
        uv[idx] = (offset + np.clip(uv[idx], 0, 1) * size) / atlas.size
    # The source draws its inverted outline shell with backface culling.
    # The game renders both sides, so leave that shell out of the bake.
    keep = materials != mesh.materials.find("Face / jawline")
    if obj.name.startswith("Body |"):
        keep &= pos[vertices[loops], 2].max(axis=1) > 0.57
    triangles = loops[keep, ::-1].ravel()
    normal = normal @ AXES
    if obj.name.startswith("Face |"):
        # The lids and lip overlays share the soft shading of the face below.
        normal = pos - (0.042, 0, 0.79)
        normal /= np.linalg.norm(normal, axis=1)[:, None]
    data = np.column_stack(
        (pos[vertices], normal[vertices], uv, skin(obj, mesh)[vertices])
    )

    return data[triangles].astype("f4")


def export(source):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), use_scripts=False)
    pivot = pose()
    bones = bpy.data.objects["SIGMA | pose rig"].pose.bones
    pivots = [(bones[name].head - pivot) @ AXES * SCALE + SEAT for name in JOINTS[1:]]
    atlas = Atlas()
    rows = [
        piece(bpy.data.objects[name], ratio, pivot, atlas)
        for name, ratio in (HEAD | BODY).items()
    ]
    vertices, indices = np.unique(np.concatenate(rows), axis=0, return_inverse=True)
    assert np.isfinite(vertices).all() and len(vertices) < 65536
    np.savez_compressed(
        OUTPUT,
        vertices=vertices[:, :8],
        indices=indices.astype("u2").ravel(),
        face_end=sum(len(row) for row in rows[: len(FACE)]),
        body_start=sum(len(row) for row in rows[: len(HEAD)]),
        rgb=atlas.rgb,
        names=JOINTS,
        pivots=np.asarray([(0, 0, 0), *pivots], "f4"),
        joints=vertices[:, 8:12].astype("u1"),
        weights=vertices[:, 12:16],
    )
    print(OUTPUT, len(vertices), "vertices,", indices.size // 3, "triangles")


if __name__ == "__main__":
    export(Path(sys.argv[1]))
