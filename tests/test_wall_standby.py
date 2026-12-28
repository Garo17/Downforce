"""The two-person apron call stages the equipment outside the through lane."""

import unittest

import numpy as np

from downforce.constructors_1989 import TEAMS
from downforce.wall_standby import _GRIPS, _motion, _point, _supply, parts


class StandbyTests(unittest.TestCase):
    def test_team_kit_and_replay(self):
        team = TEAMS[0]
        self.assertFalse(list(parts(team, -0.1)))
        self.assertFalse(list(parts(team, 9)))
        staged = list(parts(team, 4.5))
        other = {key: v for key, v, _ in parts(TEAMS[-1], 3.7)}
        for (key, v, m), (again, vertices, matrix) in zip(
            staged, parts(team, 4.5), strict=True
        ):
            self.assertEqual(key, again)
            self.assertIs(vertices, v)
            self.assertEqual(matrix.dtype, np.float32)
            np.testing.assert_array_equal(matrix, m)
            self.assertEqual(v.shape[1], 10)
            self.assertTrue(np.isfinite(v).all())
            if key in other:
                self.assertIs(other[key], v)
            if key[-1] == "torso":
                expected = np.array([(team.base >> j) & 255 for j in (16, 8, 0)]) / 255
                self.assertTrue(np.any(np.isclose(v[:, 6:9], expected).all(axis=1)))

    def test_ground_gear_and_clearances(self):
        for t in np.arange(0, 9, 0.09):
            for key, v, m in parts(TEAMS[0], t):
                world = v[:, :3] @ m[:3, :3].T + m[:3, 3]
                self.assertLess(abs(world[:, 0]).max(), 3.6, key)
                self.assertGreaterEqual(world[:, 1].min(), 0, key)
                self.assertLess(world[:, 1].max(), 4.5, key)
                self.assertGreaterEqual(world[:, 2].min(), -1e-5, key)
                if key[-1] == "slick" and 3.61 <= t < 5.45:
                    self.assertAlmostEqual(float(world[:, 2].min()), 0.0, places=6)

    def test_hand_contacts_and_air_line(self):
        for t in np.arange(0, 9, 0.045):
            gun = _motion(t, False)
            fitter = _motion(t, True)
            for bones in (gun, fitter):
                det = np.linalg.det(np.asarray(list(bones.values())))
                np.testing.assert_allclose(det, 1, atol=1e-5)
            for i, part in enumerate(("left_hand", "right_hand")):
                if not i or t <= 3.72 or t >= 5.34:
                    np.testing.assert_allclose(
                        gun[part][:3, 3], _point(gun["wrench"], _GRIPS[i]), atol=1e-6
                    )
                radius = np.linalg.norm(fitter[part][:3, 3] - fitter["slick"][:3, 3])
                self.assertAlmostEqual(float(radius), 0.353, places=5)
            end = _point(gun["wrench"], (0, -0.285, -0.165))
            for link in _supply(gun["wrench"], gun["torso"]):
                np.testing.assert_allclose(end, link[:3, 3], atol=1e-6)
                end = _point(link, (0, 0, 1))
            np.testing.assert_allclose(end, (2.98, 0.584, 0.286), atol=1e-6)
        self.assertGreater(_motion(4.58, False)["right_hand"][2, 3], 1.7)

    def test_walk_plant_and_return(self):
        for carrier in (False, True):
            seq = [_motion(t, carrier) for t in np.arange(0, 9, 1 / 60)]
            self.assertLess(seq[0]["torso"][1, 3], 1)
            self.assertGreater(seq[240]["torso"][1, 3], 3)
            self.assertLess(seq[-1]["torso"][1, 3], 1)
            shoes = np.asarray(
                [[pose[s + "_shoe"][:3, 3] for s in ("left", "right")] for pose in seq]
            )
            np.testing.assert_allclose(shoes[:, :, 2].min(axis=1), 0, atol=1e-6)
            steps = np.linalg.norm(np.diff(shoes, axis=0), axis=-1)
            self.assertLess(steps.min(axis=1).max(), 0.006)
