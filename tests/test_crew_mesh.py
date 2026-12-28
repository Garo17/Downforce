"""Check the DF-89 crew and their portable scene without a graphics context."""

import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from downforce.crew_mesh import ROLES, equipment, worker
from tools.crew_glb import write_glb
from tools.preview_pit_crew import lineup


class CrewMeshTests(unittest.TestCase):
    def check_mesh(self, data):
        self.assertEqual(data.dtype, np.float32)
        self.assertFalse(data.flags.writeable)
        self.assertTrue(np.isfinite(data).all())
        self.assertEqual(data.shape[1], 10)
        self.assertGreaterEqual(data[:, 2].min(), -1e-6)
        np.testing.assert_allclose(np.linalg.norm(data[:, 3:6], axis=1), 1, atol=2e-6)
        faces = data.reshape(-1, 3, 10)
        a, b, c = faces[:, :, :3].transpose(1, 0, 2)
        dot = (np.cross(b - a, c - a) * faces[:, :, 3:6].mean(axis=1)).sum(axis=1)
        self.assertTrue((dot > 0).all(), "Zero-area face or inverted normal")

    def test_workers_and_axle_poses(self):
        for role in ROLES:
            axles = (None, "front", "rear") if role in ("gun", "carrier") else (None,)
            for axle in axles:
                with self.subTest(role=role, axle=axle):
                    body, head = worker(role, axle=axle)
                    self.check_mesh(body)
                    self.check_mesh(head)
                    self.assertAlmostEqual(body[:, 2].min(), 0, delta=1e-6)

    def test_equipment_clears_the_floor_except_at_contact_points(self):
        for role in ROLES:
            axles = (False, True) if role in ("gun", "carrier") else (False,)
            for front in axles:
                with self.subTest(role=role, front=front):
                    tool = equipment(role, front=front)
                    self.check_mesh(tool)
                    if role == "carrier":
                        self.assertGreater(tool[:, 2].min(), 0)
                        self.check_mesh(equipment(role, front=front, wet=True))
                    else:
                        # The flexible hose can sit a few millimetres above the concrete.
                        self.assertAlmostEqual(tool[:, 2].min(), 0, delta=0.003)

    def test_glb_has_four_workers_with_separately_selectable_parts(self):
        groups = lineup()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "crew.glb"
            write_glb(path, groups)
            data = path.read_bytes()
        magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
        self.assertEqual((magic, version, length, kind), (b"glTF", 2, len(data), b"JSON"))
        scene = json.loads(data[20 : 20 + size])
        binary = struct.unpack_from("<I4s", data, 20 + size)
        self.assertEqual(binary, (len(data) - size - 28, b"BIN\0"))
        nodes = scene["nodes"]
        roots = [nodes[i] for i in scene["scenes"][scene["scene"]]["nodes"]]
        self.assertCountEqual(
            [root["name"] for root in roots],
            ("Lollipop", "Wheel gun", "Tyre carrier", "Front jack"),
        )
        meshes = []
        for root in roots:
            parts = groups[root["name"]][1]
            children = [nodes[i] for i in root["children"]]
            self.assertEqual(len(children), 3)
            self.assertCountEqual([child["name"] for child in children], parts)
            for child in children:
                meshes.append(child["mesh"])
                primitive = scene["meshes"][child["mesh"]]["primitives"][0]
                count = scene["accessors"][primitive["indices"]]["count"]
                self.assertEqual(count, len(parts[child["name"]]))
        self.assertEqual(len(set(meshes)), 12)
