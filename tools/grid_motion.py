"""Sample the constrained rigs in Blender after running tools/bake_grid.py.

blender -b --factory-startup --python-exit-code 1 -P tools/grid_motion.py
The game needs only the resulting downforce/data/grid_*.npz files.
"""

import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bake_grid import DEST, NAMES, ROOT, open_rig
from grid_acting import perform
from grid_cloth import performance
from grid_steps import apply, offset, turn_angle


def export(name):
    arm = open_rig(name)
    sc = bpy.context.scene
    (eyes,) = (o for o in arm.children if o.name.endswith(" | Eyes"))
    blink = eyes.data.shape_keys.key_blocks["Blink"]
    with np.load(DEST / f"{name}.npz") as src:
        mesh = {k: src[k] for k in src.files}
    bones = list(mesh.pop("bones"))
    used, ids = np.unique(mesh["joints"], return_inverse=True)
    mesh["joints"] = ids.reshape(mesh["joints"].shape).astype("u1")
    pose = [arm.pose.bones[str(bones[i])] for i in used]
    inverse = [b.bone.matrix_local.inverted() for b in pose]
    assert len(pose) <= 32 and sc.render.fps == 24
    apply(arm, name)
    poses, lids = [], []
    for f in range(1, 241):
        sc.frame_set(f)
        travel = Matrix.Translation(offset(name, f))
        poses.append([(travel @ b.matrix @ bind)[:3] for b, bind in zip(pose, inverse)])
        lids.append(blink.value)
    # Transposed 3x4 affine matrices, contiguous for GLSL mat4x3 arrays.
    skin = np.asarray(poses, dtype="f4").transpose(0, 1, 3, 2).copy()
    turns = np.array([turn_angle(name, f) for f in range(1, len(skin) + 1)])
    head = [b.name for b in pose].index("head")
    acting, lids, follow = perform(name, skin[:, head].transpose(0, 2, 1), turns, lids)
    cloth = performance(name, pose, skin, turns)
    assert np.isfinite(cloth).all()
    assert np.isfinite(acting).all() and "morph" in mesh
    assert np.isfinite(skin).all() and max(lids) > 0.98
    path = ROOT / "downforce" / "data" / f"grid_{name}.npz"
    temp = path.with_suffix(".tmp.npz")
    np.savez_compressed(
        temp, **mesh, skin=skin, lids=lids, acting=acting, follow=follow, cloth=cloth
    )
    temp.replace(path)
    print(path, len(pose), "joints", skin.shape, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else ()
    for name in args or NAMES:
        export(name)
