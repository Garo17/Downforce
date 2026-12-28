"""The pit interview must replay from the clock with both hands on the gear."""

import unittest

import numpy as np

from downforce import media_pit
from downforce.constructors_1989 import team_for
from downforce.crew_motion import _point
from downforce.incident_camera import IncidentCamera


def transforms(t):
    return {key[1:]: frame for key, _, frame in media_pit.parts(t, 7, "RACE")}


class InterviewTests(unittest.TestCase):
    def test_five_people_and_the_selected_constructor(self):
        heads = set()
        for number in range(7, 33, 2):
            people = {
                k[1]: mesh
                for k, mesh, _ in media_pit.parts(1.1, number, "RACE")
                if k[-1] == "head"
            }
            self.assertEqual(
                set(people),
                {"camera", "sound", "reporter", "assistant", team_for(number).code},
            )
            heads.add(id(people[team_for(number).code]))
        self.assertEqual(len(heads), 13)

    def test_mic_and_lens_pass_between_speakers(self):
        for t, speaker in (
            (1.4, "reporter"),
            (3.5, team_for(7).code),
            (7, team_for(7).code),
            (8.34, "reporter"),
        ):
            pose = transforms(t)
            camera = pose["camera",]
            head = pose[speaker, "head"]
            axis = _point(head, (0, 0.084, -0.045)) - camera[:3, 3]
            self.assertGreater(
                np.dot(axis / np.linalg.norm(axis), camera[:3, 1]), 0.9999
            )
            mouth = _point(head, (0, 0.105, 0.05))
            foam = _point(pose["microphone",], (0, 0, 0.217))
            self.assertTrue(0.085 < np.linalg.norm(mouth - foam) < 0.31)

    def test_rigid_links_and_grips_through_the_handover(self):
        home = transforms(0)
        for t in np.linspace(0, 8.4, 29):
            pose = transforms(t)
            for name, matrix in pose.items():
                if name[0] == "lead" or name[-1] == "wire":
                    continue
                self.assertAlmostEqual(
                    np.linalg.det(matrix[:3, :3]), 1, places=4, msg=str(name)
                )
                if name[-1].endswith("shoe"):
                    np.testing.assert_array_equal(home[name], matrix)
            for role, hand, prop, grip in (
                ("reporter", "left_hand", "microphone", (0, 0, 0)),
                ("sound", "left_hand", "boom", (0, 0.344, 0)),
                ("sound", "right_hand", "boom", (0, -0.344, 0)),
                ("camera", "left_hand", "camera", (-0.051, 0.304, -0.083)),
                ("camera", "right_hand", "camera", (0.112, 0.205, -0.041)),
            ):
                np.testing.assert_allclose(
                    pose[role, hand][:3, 3], _point(pose[prop,], grip), atol=1e-6
                )

    def test_establishing_shot_contains_whole_crew_after_seek(self):
        cam = IncidentCamera.__new__(IncidentCamera)
        cam._compose((1280, 768), np.eye(4), *media_pit.SHOTS[0], (0, 0, 0))
        first = list(media_pit.parts(4.2, 12, "RACE"))
        list(media_pit.parts(42, 27, "FINISH"))
        for item, saved in zip(media_pit.parts(4.2, 12, "RACE"), first, strict=True):
            key, mesh, transform = item
            self.assertEqual(key, saved[0])
            self.assertIs(mesh, saved[1])
            self.assertFalse(mesh.flags.writeable)
            self.assertTrue(np.isfinite(mesh).all())
            np.testing.assert_array_equal(transform, saved[2])
            points = np.column_stack((mesh[:, :3], np.ones(len(mesh)))) @ transform.T
            self.assertTrue((points[:, 2] >= -1e-6).all())
            clip = points @ cam.matrix.T
            self.assertTrue((np.abs(clip[:, :2]) < clip[:, 3:4]).all(), str(key))
