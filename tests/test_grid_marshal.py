"""Grid-board visibility, hand contact and walking without a graphics context."""

import unittest

import numpy as np

from downforce.crew_rig import rig
from downforce.grid_marshal import sample
from tests.test_marshal_mesh import _check_mesh


class GridMarshalTests(unittest.TestCase):
    def test_countdown_hinges_around_fixed_handles(self):
        _, initial = sample(0)
        for t, facing in ((4, -1), (4.5, 0), (5, 1), (9, 1)):
            (_, frame, handles), (_, panel, sign) = sample(t)[1]
            self.assertIs(frame, initial[0][1])
            self.assertIs(panel, initial[1][1])
            # The axle stays fixed. Its positive end points to the right
            # of the driver and the face seen from the car changes once.
            np.testing.assert_allclose(sign[:, (0, 3)], handles[:, (0, 3)])
            self.assertGreater(sign[1, 0], 0.99)
            self.assertAlmostEqual(sign[0, 1], facing, delta=0.02)
            self.assertAlmostEqual(sign[2, 2], -facing, delta=0.02)

    def test_start_delayed_does_not_show_the_seconds_plate(self):
        seen = {}
        for stalled in (False, True):
            for t in (0, 4.5, 5.75, 2):
                _, props = sample(t, stalled)
                for key, vertices, matrix in props:
                    if key not in seen:
                        _check_mesh(self, vertices)
                        seen[key] = vertices
                    self.assertIs(vertices, seen[key])
                    if stalled:
                        self.assertLess(matrix[0, 1], -0.99)
        self.assertEqual(len(seen), 3)

    def test_hands_stay_on_grips_and_feet_are_planted_until_clear(self):
        bones = rig("chief", 0xF97920, False).keys()
        for stalled, depart in ((False, 9), (True, 6)):
            last = {}
            for t in np.arange(0, depart + 4.01, 0.04):
                person, props = sample(t, stalled)
                self.assertEqual(person.keys(), bones)
                # A long stride or overextended arm would scale a limb.
                matrices = np.stack(list(person.values()))
                self.assertEqual(matrices.dtype, np.float32)
                np.testing.assert_allclose(np.linalg.det(matrices), 1, atol=1e-5)
                grip = props[0][2]
                planted = {}
                for side, x in (("left", -0.497), ("right", 0.497)):
                    palm = person[side + "_hand"][:, 3]
                    np.testing.assert_allclose(palm, grip @ (x, 0, 0, 1), atol=1e-6)
                    boot = person[side + "_shoe"]
                    if boot[2, 3] < 1e-6:
                        planted[side] = boot
                        if side in last:
                            np.testing.assert_allclose(last[side], boot, atol=1e-6)
                self.assertTrue(planted)
                if t < depart:
                    self.assertEqual(len(planted), 2)
                last = planted
            self.assertGreater(person["torso"][1, 3], 5.9)
            self.assertGreater(grip[1, 3], 6)
