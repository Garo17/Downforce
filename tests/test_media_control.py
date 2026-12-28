"""Coverage of the television producer, vision mixer and audio operator."""

import unittest

import numpy as np

from downforce import media_control as desk
from downforce.incident_camera import IncidentCamera
from downforce.scene3d import rotation


class TelevisionGalleryTests(unittest.TestCase):
    def test_tubes_follow_rank_when_numbers_change_and_blank_empty_slots(self):
        for numbers in ((9, 12, 14), (12, 9, 14), (7,), ()):
            parts = list(desk.parts(3.3, numbers, "FINISH"))
            feeds = [
                (key[-1], frame[0, 3]) for key, _, frame in parts if key[1] == "feed"
            ]
            self.assertEqual(
                [n for n, _ in feeds], list(numbers) + [None] * (3 - len(numbers))
            )
            np.testing.assert_allclose([x for _, x in feeds], desk._X)
            self.assertEqual(
                [k[2] for k, _, _ in parts if k[1] == "car"], list(numbers)
            )
            self.assertEqual(any(k[1] == "tally" for k, _, _ in parts), bool(numbers))
        for name in ("GRID", "RACE", "RED FLAG", "YELLOW", "SAFETY CAR", "FINISH"):
            self.assertGreater(len(desk._status(name)), 0)

    def test_red_tally_matches_the_camera_key_at_each_cut(self):
        for source in range(3):
            t = 4 * source
            state = {key[1]: m for key, _, m in desk.parts(t, (7, 8, 15), "RACE")}
            self.assertAlmostEqual(state["tally"][0, 3], desk._X[source])
            frame, bones = desk._pose(1, t)
            p = frame @ bones["left_hand"]
            np.testing.assert_allclose(p[:2, 3], state["button"][:2, 3], atol=1e-5)
            self.assertLess(abs(p[2, 3] - state["button"][2, 3]), 0.03)

    def test_faders_track_the_mixers_and_producer_signals_at_the_cut(self):
        for t in np.arange(0, 12, 0.12):
            for i in range(3):
                frame, bones = desk._pose(i, t)
                np.testing.assert_allclose(
                    np.linalg.det(list(bones.values())), 1, atol=1e-5
                )
                if i != 2:
                    palm = frame @ bones["right_hand"]
                    self.assertAlmostEqual(
                        palm[0, 3], desk._STATIONS[i] - desk._FADER, places=5
                    )
                    self.assertAlmostEqual(
                        palm[1, 3] - 0.042, desk._fader(i, t), places=5
                    )
                else:
                    np.testing.assert_allclose(
                        bones["right_hand"][:, 3],
                        bones["head"] @ (0.163, -0.019, 0.104, 1),
                        atol=1e-6,
                    )
        self.assertGreater(desk._pose(2, 3.3)[1]["left_hand"][2, 3], 1.6)
        self.assertLess(desk._pose(2, 4.1)[1]["left_hand"][2, 3], 1.15)

    def test_meshes_replay_and_the_wide_shot_keeps_heads_and_crts_in_frame(self):
        shot = IncidentCamera.__new__(IncidentCamera)
        shot._compose((1280, 768), rotation(), *desk.SHOTS[0], (0, 0, 0))
        first = list(desk.parts(2.3, (32, 18, 9), "YELLOW"))
        list(desk.parts(7.8, (31, 19, 9), "RED FLAG"))
        again = list(desk.parts(2.3, (32, 18, 9), "YELLOW"))
        for (key, v, m), (k2, v2, m2) in zip(first, again, strict=True):
            self.assertEqual(k2, key)
            self.assertIs(v, v2)
            self.assertFalse(v.flags.writeable)
            self.assertTrue(np.isfinite(v).all())
            np.testing.assert_array_equal(m, m2)
            if key[-1] == "head" or key[1] in ("feed", "status"):
                p = np.column_stack((v[:, :3], np.ones(len(v)))) @ (shot.matrix @ m).T
                self.assertTrue((np.abs(p[:, :2]) < p[:, 3, None]).all())

    def test_producer_cue_and_earpiece_clear_both_sides_of_the_frame(self):
        wide = IncidentCamera.__new__(IncidentCamera)
        wide._compose((1280, 768), rotation(), *desk.SHOTS[0], (0, 0, 0))
        for t in np.arange(0, 12, 0.3):
            for key, v, m in desk.parts(t, (9, 12, 15), "RACE"):
                if key[1] != 2:
                    continue
                p = np.column_stack((v[:, :3], np.ones(len(v)))) @ (wide.matrix @ m).T
                self.assertTrue((np.abs(p[:, 0]) < p[:, 3] * 0.96).all())
