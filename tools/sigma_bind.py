"""Extract a full-resolution, skinned film rig from SIGMA's packed racing suit.

Use the same Python with bpy, Pillow and NumPy as tools/import_sigma.py.
"""

import io
import sys
from pathlib import Path

import bpy
import numpy as np
from import_sigma import AXES, BODY, HEAD, SCALE, array
from PIL import Image

BUILD = Path(__file__).resolve().parents[1] / "build/sigma_entry"
KEYS = ("Blink.L", "Blink.R", "EyeAim.X", "EyeAim.Z", "Smirk", "BrowUp.R")
# Packed colour plates and the hair strips have very different aspect ratios.
PLATES = {
    "Grand Prix 1989": (8, 8, 2048, 2048),
    "Skin / cel face": (8, 2072, 2032, 1258),
    "Bob / fine cut": (2072, 8, 1344, 3796),
    "Eye white - cel shade L": (8, 3346, 768, 384),
    "Eye white - cel shade R": (792, 3346, 768, 384),
    "Spiral aperture": (3432, 8, 640, 640),
    "Skin / ear shell": (3432, 664, 640, 320),
    "Skin / neck": (3432, 1000, 640, 488),
    "Bob / shaded": (3432, 1504, 640, 464),
    "Bob / temple": (3432, 1984, 448, 336),
    "Iris inlay": (3432, 2336, 512, 512),
    "Mouth / inner colour": (3432, 2864, 512, 256),
}


def export(path):
    bpy.ops.wm.open_mainfile(
        filepath=str(path.resolve()), use_scripts=False, load_ui=False
    )
    bones = bpy.data.objects["SIGMA | pose rig"].data.bones
    names = list(bones.keys())
    pivots = np.array([b.head_local for b in bones]) @ AXES * SCALE
    parent = [names.index(b.parent.name) if b.parent else -1 for b in bones]
    rgb = np.zeros((4096, 4096, 3), "u1")
    tiles = {}

    def swatch(mat):
        if mat.name not in tiles:
            image = next(
                (n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None
            )
            tile = next(
                (
                    box
                    for key, box in PLATES.items()
                    if image and image.name.startswith(key)
                ),
                None,
            )
            if tile:
                x, y, w, h = tile
                with Image.open(io.BytesIO(image.packed_file.data)) as src:
                    px = np.asarray(
                        src.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
                    )[::-1]
                rgb[y - 5 : y + h + 5, x - 5 : x + w + 5] = np.pad(
                    px, ((5, 5), (5, 5), (0, 0)), mode="edge"
                )
                tiles[mat.name] = (x + 0.5, y + 0.5), (w - 1, h - 1)
            else:
                v = np.power(mat.diffuse_color[:3], 1 / 2.2) * 255
                if mat.name.startswith("Skin / hands"):
                    v = (53, 51, 64)
                i = len(tiles)
                x, y = 32 + (i % 30) * 60, 3780 + (i // 30) * 60
                rgb[y - 26 : y + 26, x - 26 : x + 26] = v
                tiles[mat.name] = (x, y), (0, 0)
        return tiles[mat.name]

    rows, indices = [], []
    base = 0
    for name in list(HEAD | BODY) + [
        o.name
        for o in bpy.context.scene.objects
        if o.name.startswith(("Grand Prix | Trousers", "Grand Prix | Boot"))
    ]:
        obj = bpy.data.objects[name]
        mesh = obj.data
        p = array(mesh.vertices, "co", 3) @ AXES * SCALE
        n = array(mesh.vertices, "normal", 3) @ AXES
        w = np.zeros((len(p), len(names)), "f4")
        groups = [
            names.index(g.name) if g.name in names else 0 for g in obj.vertex_groups
        ]
        for v in mesh.vertices:
            for g in v.groups:
                w[v.index, groups[g.group]] += g.weight
        w[w.sum(1) == 0, names.index("head")] = 1
        j = np.argsort(-w, axis=1)[:, :4]
        w = np.take_along_axis(w, j, axis=1)
        w /= w.sum(1)[:, None]
        loops = array(mesh.loop_triangles, "loops", 3, "i4")
        verts = array(mesh.loops, "vertex_index", 1, "i4").ravel()
        face = array(mesh.loop_triangles, "material_index", 1, "i4").ravel()
        uv = (
            array(mesh.uv_layers.active.data, "uv", 2)
            if mesh.uv_layers.active
            else np.zeros((len(verts), 2))
        )
        tag = np.zeros(len(verts))
        for i, m in enumerate(mesh.materials):
            idx = loops[face == i].ravel()
            offset, size = swatch(m)
            uv[idx] = (offset + np.clip(uv[idx], 0, 1) * size) / 4096
            if m.name.startswith(("Light /", "Hairclip / ice")):
                tag[idx] = 3
            elif name.startswith(("Face |", "Ears |")):
                tag[idx] = 1
            elif name.startswith("Bob |"):
                tag[idx] = 2
        use = face != mesh.materials.find("Face / jawline")
        if name.startswith("Body |"):
            use &= p[verts[loops], 2].max(1) > 1.065
        # Preserve UV seams while merging duplicate face corners.
        _, ix, back = np.unique(
            np.column_stack((verts, uv, tag)).astype("f4"),
            axis=0,
            return_index=True,
            return_inverse=True,
        )
        vi = verts[ix]
        if name.startswith("Face |"):
            n = p - (0, 0, 1.235)
            n /= np.linalg.norm(n, axis=1)[:, None]
        if name == "Face | performance controls":
            morph = np.array(
                [
                    (
                        array(mesh.shape_keys.key_blocks[k].data, "co", 3)
                        @ AXES
                        * SCALE
                        - p
                    )[vi]
                    for k in KEYS
                ],
                "f4",
            )
            first = base
        rows.append(
            np.column_stack((p[vi], n[vi], uv[ix], tag[ix], j[vi], w[vi])).astype("f4")
        )
        indices.append(back.ravel()[loops[use]].ravel() + base)
        base += len(vi)
    BUILD.mkdir(parents=True, exist_ok=True)
    np.savez(
        BUILD / "bind.npz",
        vertices=np.concatenate(rows),
        indices=np.concatenate(indices).astype("i4"),
        names=names,
        pivots=pivots,
        parent=parent,
        rgb=rgb,
        keys=KEYS,
        first=first,
        morph=morph,
    )
    print(
        base,
        "vertices",
        len(names),
        "bones",
        len(np.concatenate(indices)) // 3,
        "triangles",
    )


if __name__ == "__main__":
    export(Path(sys.argv[1]))
