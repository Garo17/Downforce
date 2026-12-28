"""Starting grid gestures, equipment alignment and exits in DF-89 coordinates."""

import unittest

import numpy as np

from downforce.crew_rig import rig
from downforce.grid_engineers import engineer, starter


class GridEngineersTests(unittest.TestCase):
    def test_crew_fits_rigs_through_turn_and_walk(self):
        for sample, role in ((engineer, "chief"), (starter, "gun")):
            meshes = rig(role, 0x192649, False)
            for t in np.arange(-5 if sample is starter else 0, 12.6, 0.05):
                bones, _ = sample(t)
                self.assertEqual(bones.keys(), meshes.keys())
                matrices = np.asarray(list(bones.values()))
                self.assertEqual(matrices.dtype, np.float32)
                # Unit determinants keep the segment lengths and rule out
                # reflected rigs when the pair head for opposite verges.
                np.testing.assert_allclose(np.linalg.det(matrices), 1, atol=0.001)
                for foot in ("left_shoe", "right_shoe"):
                    sole = meshes[foot][:, :3] @ bones[foot][2, :3] + bones[foot][2, 3]
                    self.assertGreaterEqual(sole.min(), -0.001)

    def test_engineer_braces_at_rail_and_uses_headset(self):
        for t in (0, 0.85, 2.25, 3.75, 5):
            bones, props = engineer(t)
            self.assertFalse(props)
            np.testing.assert_allclose(
                bones["left_hand"][:3, 3], (0.036, -0.267, 0.626), atol=0.001
            )
            self.assertLess(bones["head"][2, 3], 1.2)
        listening, _ = engineer(2.25)
        cup = listening["head"] @ (0.138, -0.002, 0.111, 1)
        self.assertLess(np.linalg.norm(cup - listening["right_hand"][:, 3]), 0.04)
        self.assertGreater(np.linalg.norm(cup - engineer(4.3)[0]["right_hand"][:, 3]), 0.3)

    def test_drive_rocks_in_socket_then_leaves_with_both_hands(self):
        _, ((_, mesh, engaged),) = starter(0)
        self.assertTrue(np.isfinite(mesh).all())
        for t in (0, 5.19, 5.25, 6.4, 6.88, 7.35, 8.0, 10.6, 11.4, 6.1):
            bones, ((_, vertices, motor),) = starter(t)
            self.assertIs(mesh, vertices)
            if t < 6.43:
                np.testing.assert_allclose(motor[:3, 3], (-1.488, 0.102, 0.275), atol=1e-5)
                np.testing.assert_allclose(motor[:3, 1], (1, 0, 0), atol=1e-5)
            for part, x in (("left_hand", -0.174), ("right_hand", 0.174)):
                grip = motor @ (x, -0.61, 0.124, 1)
                np.testing.assert_allclose(bones[part][:, 3], grip, atol=1e-5)
        self.assertFalse(np.allclose(starter(5.19)[1][0][2], engaged))
        self.assertLess(starter(6.88)[1][0][2][0, 3], -1.70)

    def test_workers_and_starter_clear_opposite_sides(self):
        for sample, side, time in ((engineer, -1, 10.4), (starter, 1, 11.4)):
            bones, props = sample(time)
            self.assertGreater(min(side * transform[1, 3] for transform in bones.values()), 5.5)
            for _, mesh, model in props:
                y = mesh[:, :3] @ model[1, :3] + model[1, 3]
                self.assertGreater((side * y).min(), 5.5)
            self.assertGreater(side * sample(time + 1.5)[0]["torso"][1, 3], 8)

    def test_stalled_car_approach_faces_track_and_matches_ignition_cue(self):
        start = starter(-5)[0]["torso"]
        self.assertAlmostEqual(start[1, 3], 4.1, places=2)
        self.assertLess(start[1, 1], -0.95)
        self.assertAlmostEqual(starter(-2)[0]["torso"][1, 3], 0.1, delta=0.05)
        seated, ((_, _, shaft),) = starter(0)
        for t in np.arange(-5, 0, 0.025):
            bones, ((_, _, motor),) = starter(t)
            self.assertLess(motor[0, 3], -1.488)
            for part, x in (("left_hand", -0.174), ("right_hand", 0.174)):
                grip = motor @ (x, -0.61, 0.124, 1)
                np.testing.assert_allclose(bones[part][:, 3], grip, atol=1e-5)
        for t in (-0.00001, 4.64):
            bones, ((_, _, motor),) = starter(t)
            np.testing.assert_allclose(motor, shaft, atol=1e-5)
            for part, model in bones.items():
                np.testing.assert_allclose(model, seated[part], atol=1e-5)
