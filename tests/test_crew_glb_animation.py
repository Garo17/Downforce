"""Round-trip the crew's rigid-part animation without a graphics context."""

import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.crew_glb import write_animation


def _export(frames, fps=24, **kwargs):
    with TemporaryDirectory() as folder:
        path = Path(folder) / "crew.glb"
        write_animation(path, frames, fps, **kwargs)
        data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    scene = json.loads(data[20 : 20 + size])
    binary = data[28 + size :]

    def samples(index):
        field = scene["accessors"][index]
        view = scene["bufferViews"][field["bufferView"]]
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[field["type"]]
        dtype = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[field["componentType"]]
        return np.frombuffer(binary, dtype, field["count"] * width, view["byteOffset"]).reshape(
            -1, width
        )

    return scene, samples


class CrewAnimationTests(unittest.TestCase):
    def setUp(self):
        self.mesh = np.zeros((3, 10), dtype="f4")
        self.mesh[1, 0] = self.mesh[2, 1] = 1
        self.mesh[:, 5] = 1

    def test_glass_keeps_opacity_independent_of_opaque_paint(self):
        self.mesh[:, 9] = (0.25, 0.25, 0.68)
        part = (self.mesh, np.eye(4))
        scene, read = _export([{"TV/body": part, "TV/screen": part}], glass={"TV/screen"})
        paint, glass = (mesh["primitives"][0] for mesh in scene["meshes"])
        self.assertEqual(read(paint["attributes"]["COLOR_0"]).shape[1], 3)
        self.assertEqual(scene["materials"][glass["material"]]["alphaMode"], "BLEND")
        rgba = read(glass["attributes"]["COLOR_0"])
        np.testing.assert_allclose(np.sort(rgba[:, 3]), (0.25, 0.25, 0.68))

    def test_rotation_over_a_full_turn_and_varying_bone_length(self):
        angles = np.deg2rad([0, 80, 160, 180, 240, 300, 360])
        axis = np.array([1, -2, 3]) / np.sqrt(14)
        skew = np.cross(axis, np.eye(3)).T

        def frames():
            # Reuse the same transform buffer, including the tyre metadata row.
            model = np.eye(4)
            for i, a in enumerate(angles):
                rotation = np.eye(3) + np.sin(a) * skew + (1 - np.cos(a)) * (skew @ skew)
                model[:3, :3] = rotation * [1.25, 0.9, 1 + i / 10]
                model[:3, 3] = [1, -1, i]
                model[3] = [0, -1, 0.306, i / 100]
                yield {"FL gun/left arm": (self.mesh, model)}

        scene, read = _export(frames())
        (clip,) = scene["animations"]
        self.assertEqual(len({s["input"] for s in clip["samplers"]}), 1)
        tracks = {c["target"]["path"]: clip["samplers"][c["sampler"]] for c in clip["channels"]}
        index = tracks["rotation"]["input"]
        t = np.arange(len(angles))
        np.testing.assert_allclose(read(index).ravel(), t / 24)
        self.assertEqual(scene["accessors"][index]["max"], [0.25])
        xyz = -np.sin(angles[:, None] / 2) * axis[[0, 2, 1]]
        expected = np.column_stack([xyz, np.cos(angles / 2)])
        np.testing.assert_allclose(read(tracks["rotation"]["output"]), expected, atol=1e-6)
        np.testing.assert_allclose(
            read(tracks["translation"]["output"]), np.array([[1, i, -1] for i in t])
        )
        np.testing.assert_allclose(
            read(tracks["scale"]["output"]), np.array([[1.25, 1 + i / 10, 0.9] for i in t])
        )

    def test_extended_apron_uses_full_width_indices(self):
        apron = np.tile(self.mesh, (21846, 1))
        apron[:, 0] = np.arange(len(apron))
        scene, read = _export([{"Pit box/Apron": (apron, np.eye(4))}])
        index = scene["meshes"][0]["primitives"][0]["indices"]
        self.assertEqual(scene["accessors"][index]["componentType"], 5125)
        np.testing.assert_array_equal(read(index).ravel()[-3:], [65537, 65536, 65535])

    def test_mesh_sharing_grouping_and_constant_tracks(self):
        def frames():
            for i in range(2):
                model = np.eye(4)
                model[0, 3] = i
                yield {
                    "DF-89/chassis": (self.mesh, np.eye(4)),
                    "FL gun/hand": (self.mesh, model),
                    "FL gun/glove": (self.mesh.copy(), np.eye(4)),
                }

        scene, _ = _export(frames())
        nodes = scene["nodes"]
        car, gun = [nodes[i] for i in scene["scenes"][0]["nodes"]]
        self.assertEqual((car["name"], gun["name"]), ("DF-89", "FL gun"))
        self.assertEqual([nodes[i]["name"] for i in gun["children"]], ["hand", "glove"])
        hand = gun["children"][0]
        self.assertEqual(len(scene["meshes"]), 2)
        self.assertEqual(nodes[car["children"][0]]["mesh"], nodes[hand]["mesh"])
        (channel,) = scene["animations"][0]["channels"]
        self.assertEqual(channel["target"], {"node": hand, "path": "translation"})
        self.assertNotIn("matrix", nodes[hand])
        self.assertEqual(nodes[hand]["rotation"], [0, 0, 0, 1])
        still, _ = _export([next(frames())])
        self.assertNotIn("animations", still)
