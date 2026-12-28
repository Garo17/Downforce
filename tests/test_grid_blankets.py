"""Contact with each tyre, the mechanic's hands and the ground during the walk."""

import unittest

import numpy as np

from downforce import crew_rig
from downforce.grid_blankets import sample
from downforce.scene3d import tyre_half_width
from downforce.vehicle import Car


def _world(gear):
    _, vertices, model = gear
    return vertices[:, :3] @ model[:3, :3].T + model[:3, 3]


class BlanketTests(unittest.TestCase):
    def test_coils_clear_both_slick_sizes_and_stay_in_the_hands(self):
        for front, r in ((True, 0.306), (False, 0.344)):
            x = Car.FRONT if front else -Car.REAR
            half = tyre_half_width(front, True)
            for side in (-1, 1):
                y = side * Car.HALF_TRACK
                _, (fitted,) = sample(front, side, 0)
                cover = _world(fitted)
                self.assertGreater(cover[:, 2].max(), 2 * r)
                self.assertLess(cover[:, 2].min(), r / 2)
                self.assertGreater(np.ptp(cover[:, 1]), 2 * half)
                centre = (cover.min(axis=0) + cover.max(axis=0)) / 2
                np.testing.assert_allclose(centre[:2], (x, y), atol=1e-5)
                for t in np.arange(3.05, 10.0, 0.05):
                    bones, (gear,) = sample(front, side, t)
                    pts = _world(gear)
                    self.assertTrue(np.isfinite(gear[1]).all())
                    self.assertGreater(pts[:, 2].min(), 0)
                    # Every vertex clears either the tread or a sidewall.
                    tread = np.hypot(pts[:, 0] - x, pts[:, 2] - r) - r
                    wall = abs(pts[:, 1] - y) - half
                    self.assertGreater(np.maximum(tread, wall).min(), 0)
                    for hand in ("left_hand", "right_hand"):
                        delta = pts - bones[hand][:3, 3]
                        self.assertLess(np.linalg.norm(delta, axis=1).min(), 0.06)
                    if t > 5.55:
                        self.assertGreater(pts[:, 2].min(), 0.80)

    def test_mechanic_turns_and_walks_clear_with_planted_feet(self):
        expected = set(crew_rig.rig("carrier", 0xBB4444, False))
        for side in (-1, 1):
            for front in (True, False):
                for t in np.arange(0, 10.1, 0.06):
                    bones, _ = sample(front, side, t)
                    self.assertEqual(set(bones), expected)
                    scales = np.linalg.det(np.stack(list(bones.values()))[:, :3, :3])
                    self.assertLess(abs(scales - 1).max(), 1e-5)
                    a, b = (bones[k][:3, 3] for k in ("left_shoe", "right_shoe"))
                    self.assertEqual(min(a[2], b[2]), 0)
                    self.assertGreater(np.linalg.norm(a - b), 0.23)
                self.assertGreater(bones["torso"][1, 3] * side, 6)
                self.assertGreater(bones["torso"][1, 1] * side, 0.95)

    def test_replay_seek_reuses_geometry_across_the_grid(self):
        bones, (gear,) = sample(True, -1, 3.87)
        sample(False, 1, 9.5)
        after, (same,) = sample(True, -1, 3.87)
        _, (other,) = sample(True, 1, 3.87)
        for name, matrix in bones.items():
            np.testing.assert_array_equal(matrix, after[name])
        self.assertEqual(gear[0], other[0])
        self.assertIs(gear[1], other[1])
        self.assertIs(gear[1], same[1])
        np.testing.assert_array_equal(gear[2], same[2])
