"""The fire service bay must replay without moving its grip points or event clock."""

import unittest
from itertools import pairwise

import numpy as np

from downforce import fire_engine as engine
from downforce.crew_motion import _point
from downforce.incident_camera import IncidentCamera


class FireEngineTests(unittest.TestCase):
    def test_four_staff_reuse_their_meshes_and_only_the_call_board_changes(self):
        seen = {}
        for seconds, number in ((5.1, 32), (1.0, 7), (3.03, 8), (1.0, 7)):
            names = set()
            for key, mesh, pose in engine.parts(seconds, number):
                self.assertTrue(np.isfinite(mesh).all())
                self.assertTrue(np.isfinite(pose).all())
                self.assertIs(mesh, seen.setdefault(key, mesh))
                if isinstance(key, tuple) and key[1] == "head":
                    names.add(key[0])
            self.assertEqual(names, {"command", "driver", "hose", "pump"})
            self.assertIn(("call", number), seen)
        self.assertEqual(
            len([k for k in seen if isinstance(k, tuple) and k[0] == "call"]), 3
        )

    def test_hose_reaches_both_hands_and_has_no_breaks(self):
        for t in np.linspace(0, 6, 17):
            parts = list(engine.parts(t, 8))
            line = [model for key, _, model in parts if key == "hose"]
            poses = {key: model for key, _, model in parts}
            np.testing.assert_allclose(line[0][:3, 3], engine._SOCKET, atol=1e-6)
            for start, end in pairwise(line):
                np.testing.assert_allclose(
                    _point(start, (0, 1, 0)), end[:3, 3], atol=1e-6
                )
            nozzle = poses["nozzle"]
            np.testing.assert_allclose(
                _point(line[-1], (0, 1, 0)), _point(nozzle, (0, -0.185, 0)), atol=1e-6
            )
            for side, y in (("left", 0.34), ("right", 0)):
                np.testing.assert_allclose(
                    _point(nozzle, (0, y, 0)),
                    poses["hose", side + "_hand"][:3, 3],
                    atol=1e-6,
                )

    def test_pump_and_steering_track_hands_and_commander_raises_radio(self):
        radio = []
        for t in np.linspace(0, 6, 37):
            poses = {key: model for key, _, model in engine.parts(t, 8)}
            for key, model in poses.items():
                if isinstance(key, tuple):
                    np.testing.assert_allclose(
                        model[:3, :3].T @ model[:3, :3], np.eye(3), atol=1e-5
                    )
            for role, tool, radius in (
                ("pump", "valve", 0.186),
                ("driver", "steering", -0.184),
            ):
                for side, sign in (("left", 1), ("right", -1)):
                    np.testing.assert_allclose(
                        _point(poses[tool], (sign * radius, 0, 0)),
                        poses[role, side + "_hand"][:3, 3],
                        atol=1e-6,
                    )
            np.testing.assert_allclose(
                poses["radio"][:3, 3], poses["command", "left_hand"][:3, 3], atol=1e-6
            )
            radio.append(poses["radio"][2, 3])
        self.assertGreater(max(radio) - min(radio), 0.35)

    def test_all_three_camera_positions_frame_the_action(self):
        for t, keys in (
            (
                1.25,
                (
                    "engine",
                    ("driver", "head"),
                    ("command", "head"),
                    ("hose", "head"),
                    ("pump", "head"),
                ),
            ),
            (
                3.15,
                ("valve", "nozzle", ("call", 8), ("hose", "head"), ("pump", "head")),
            ),
            (5.1, ("radio", ("command", "head"), ("command", "right_hand"))),
        ):
            camera = IncidentCamera.__new__(IncidentCamera)
            camera._compose((1280, 768), np.eye(4), *engine.shot(t), (0, 0, 0))
            parts = {key: (mesh, frame) for key, mesh, frame in engine.parts(t, 8)}
            for key in keys:
                mesh, frame = parts[key]
                matrix = camera.matrix @ frame
                clip = mesh[:, :3] @ matrix[:, :3].T + matrix[:, 3]
                self.assertTrue((np.abs(clip[:, :2]) < clip[:, 3:]).all(), key)
