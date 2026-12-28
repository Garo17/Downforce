"""Crew skeleton checks in the worker's local frame. No GPU required."""

import unittest
from itertools import islice
from math import sin

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_mesh import ROLES
from downforce.crew_motion import _LOOSEN, _TIGHTEN, WheelChange, _gun
from downforce.crew_rig import FOREARM, SHIN, THIGH, UPPER_ARM, pose, rig
from downforce.scene3d import rotation


def _foot(x, y, pitch=0):
    m = rotation(x=-pitch)
    m[:3, 3] = x, y, 0.212 * sin(pitch)
    return m


def _end(matrix, length):
    return matrix[:3, 3] + length * matrix[:3, 1]


class CrewRigTests(unittest.TestCase):
    feet = _foot(-0.18, 0.1), _foot(0.18, -0.1)

    def test_absolute_glove_rotation_keeps_the_grip_and_elbow_fixed(self):
        hands = ((-0.3, 0.55, 0.96), (0.3, 0.56, 0.98))
        wrists = (rotation(0.6, 0.2)[:3, :3], rotation(-0.7, x=0.4)[:3, :3])
        args = ("carrier", (0, 0, 0.84), 0.36, 0, 0, self.feet, hands)
        rest = pose(*args, twist=0.3)
        turned = pose(*args, twist=0.3, wrists=wrists)
        for i, side in enumerate(("left_", "right_")):
            arm = turned[side + "forearm"]
            glove = turned[side + "hand"]
            np.testing.assert_array_equal(arm, rest[side + "forearm"])
            np.testing.assert_array_equal(glove[:3, :3], wrists[i])
            np.testing.assert_allclose(glove[:3, 3], _end(arm, FOREARM), atol=1e-6)
            np.testing.assert_allclose(glove[:3, 3], hands[i], atol=1e-6)

    def test_fresh_and_alternate_workers_reuse_the_same_skeleton(self):
        for role in ("gun", "carrier", "jack"):
            base = rig(role, NAVY)
            alternate = rig(role, NAVY, variant="alternate")
            self.assertEqual(list(base), list(alternate))
            self.assertFalse(np.array_equal(base["head"], alternate["head"]))
        fresh = rig("carrier", NAVY, variant="fresh")
        original = rig("carrier", NAVY)
        self.assertEqual(list(fresh), list(original))
        for name in ("head", "left_upper_arm", "right_forearm", "right_shoe"):
            self.assertFalse(np.array_equal(fresh[name], original[name]))
        for part in fresh.values():
            self.assertFalse(part.flags.writeable)
            self.assertTrue(np.isfinite(part).all())

    def test_mesh_order_articulation_and_planted_feet(self):
        hands = ((-0.27, 0.47, 0.98), (0.27, 0.42, 1.11))
        for role in ROLES:
            with self.subTest(role=role):
                meshes = rig(role, NAVY)
                self.assertIs(meshes, rig(role, NAVY))
                bones = pose(role, (0, 0, 0.89), 0.26, -0.4, 0.1, self.feet, hands, twist=0.3)
                self.assertEqual(list(meshes), list(bones))
                for name, mesh in meshes.items():
                    self.assertFalse(mesh.flags.writeable)
                    linear = bones[name][:3, :3]
                    np.testing.assert_allclose(linear.T @ linear, np.eye(3), atol=2e-6)
                    self.assertGreater(np.linalg.det(linear), 0)
                np.testing.assert_allclose(bones["head"][:3, :3], rotation(-0.4, x=0.1)[:3, :3])
                for i, prefix in enumerate(("left_", "right_")):
                    thigh, shin = bones[prefix + "thigh"], bones[prefix + "shin"]
                    arm, wrist = bones[prefix + "upper_arm"], bones[prefix + "forearm"]
                    ankle = self.feet[i][:3, 3] + 0.086 * self.feet[i][:3, 2]
                    np.testing.assert_allclose(_end(thigh, THIGH), shin[:3, 3], atol=1e-6)
                    np.testing.assert_allclose(_end(shin, SHIN), ankle, atol=1e-6)
                    np.testing.assert_allclose(_end(arm, UPPER_ARM), wrist[:3, 3], atol=1e-6)
                    np.testing.assert_allclose(_end(wrist, FOREARM), hands[i], atol=1e-6)

    def test_gunner_braces_right_knee_while_reaching(self):
        feet = _foot(-0.306, 0.33), _foot(0.155, -0.23, 1.16)
        hands = ((-0.032, 0.604, 0.275), (0.024, 0.755, 0.305))
        knees = []
        for dy in (-0.02, 0.0, 0.02):
            bones = pose("gun", (0, dy, 0.452), 0.74, 0, -0.5, feet, hands, kneel=True)
            knees.append(bones["right_shin"][:3, 3])
            self.assertAlmostEqual(knees[-1][2], 0.103)
            clearance = bones["left_forearm"][:3, 3] - bones["left_shin"][:3, 3]
            self.assertGreater(np.linalg.norm(clearance), 0.155)
        np.testing.assert_array_equal(knees[0], knees[-1])

    def test_gun_knees_move_continuously_in_both_directions(self):
        count = len(rig("gun", NAVY))
        for corner in range(4):
            for a, b in ((_LOOSEN[corner] + 0.055, 0.326), (0.654, _TIGHTEN[corner] - 0.03)):
                frames = []
                for t in np.linspace(a, b, 101):
                    parts = _gun(corner, (NAVY, True), rotation(), WheelChange(t), True, False)
                    frames.append(
                        [
                            p.model
                            for p in islice(parts, count)
                            if p.name.endswith(("_shin", "_thigh"))
                        ]
                    )
                legs = np.array(frames)
                self.assertEqual(legs.shape, (101, 4, 4, 4))
                step = np.linalg.norm(np.diff(legs[:, :, :3, 3], axis=0), axis=-1)
                self.assertLess(step.max(), 0.04)
                lengths = np.linalg.norm(legs[:, :, :3, 1], axis=-1)
                np.testing.assert_allclose(lengths, 1, atol=0.01)

    def test_extension_preserves_grip_without_twisting_or_shearing(self):
        rest = (-0.206, 0, 1.393)
        previous = None
        for length in (0.679, 0.68, 0.681, 0.72):
            hand = np.add(rest, (-length, 0, 0))
            bones = pose("jack", (0, 0, 0.9), 0, 0, 0, self.feet, (hand, (0.25, 0.5, 1.05)))
            lower = bones["left_forearm"]
            np.testing.assert_allclose(_end(lower, FOREARM), hand, atol=1e-6)
            axis = lower[:3, :3]
            stretch = max(length / (UPPER_ARM + FOREARM), 1)
            np.testing.assert_allclose(axis.T @ axis, np.diag((1, stretch**2, 1)), atol=1e-6)
            if previous is not None:
                self.assertGreater(previous @ axis[:, 0], 0.98)
            previous = axis[:, 0]
