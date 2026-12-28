"""Post-race press room, including retirements and replay seeks."""

import unittest

import numpy as np

from downforce import media_press as press
from downforce.incident_camera import IncidentCamera


def _frame(now, numbers):
    return {key: (mesh, matrix) for key, mesh, matrix in press.parts(now, numbers)}


class PressRoomTests(unittest.TestCase):
    def test_only_actual_finishers_attend(self):
        self.assertFalse(_frame(0, ()))
        self.assertIsNone(press.speaker(7, ()))
        for results in ((32,), (14, 21), (19, 11, 22, 9)):
            entries = results[:3]
            shot = _frame(0, results)
            guests = [key[1] for key in shot if key[-1] == "head" and key[1] > 0]
            self.assertEqual(guests, list(entries))
            self.assertTrue(
                all(("press", actor, "head") in shot for actor in (0, -1, -2))
            )
            for i, car in enumerate(entries):
                start = 6 * i
                self.assertIsNone(press.speaker(start + 1, entries))
                self.assertEqual(press.speaker(start + 2, entries), car)
                self.assertEqual(press.speaker(start + 5.99, entries), car)
                lights = _frame(start + 3, entries)["press", "light"][1]
                np.testing.assert_allclose(lights[0, 3], press._SEATS[i])

    def test_questions_gestures_and_replay(self):
        numbers = (16, 8, 32)
        question = _frame(1, numbers)
        answer = _frame(3.1, numbers)
        another = _frame(7, numbers)
        again = _frame(1, numbers)
        for actor, frame in ((-1, question), (-2, another)):
            self.assertGreater(frame["press", actor, "left_hand"][1][2, 3], 1.5)
            self.assertLess(answer["press", actor, "left_hand"][1][2, 3], 0.9)
        for key, (mesh, matrix) in question.items():
            self.assertFalse(mesh.flags.writeable)
            self.assertEqual(mesh.shape[1], 10)
            self.assertTrue(np.isfinite(mesh).all())
            self.assertIs(mesh, again[key][0])
            np.testing.assert_array_equal(matrix, again[key][1])
        for part in ("head", "left_hand", "right_hand"):
            key = ("press", 16, part)
            self.assertFalse(np.array_equal(question[key][1], answer[key][1]))

    def test_nameplates_and_heads_fit_their_shots(self):
        camera = object.__new__(IncidentCamera)
        for slot, x in enumerate((*press._SEATS, press._HOST), 1):
            camera._compose((1280, 768), np.eye(4), *press.SHOTS[slot], (0, 0, 0))
            points = [
                (x + dx, 0.48, h, 1) for dx in (-0.238, 0.238) for h in (0.8, 0.934)
            ]
            points.append((x, -0.2, 1.46, 1))
            clip = np.asarray(points) @ camera.matrix.T
            self.assertLess(np.abs(clip[:, :2] / clip[:, 3:]).max(), 0.94)

    def test_forearms_clear_the_desk_on_every_turn(self):
        for now in np.arange(0, 18, 0.37):
            for key, mesh, matrix in press.parts(now, (9, 16, 14)):
                if key[-1] not in ("left_forearm", "right_forearm"):
                    continue
                xyz = mesh[:, :3] @ matrix[:3, :3].T + matrix[:3, 3]
                above = xyz[:, 1] <= 1.785 if key[1] < 0 else xyz[:, 1] >= 0.085
                self.assertTrue((xyz[above, 2] >= 0.80).all())
