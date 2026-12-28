"""The air ambulance is a deterministic launch, even across replay seeks."""

import unittest

import numpy as np

from downforce.air_rescue import parts, shot
from downforce.crew_motion import _point
from downforce.helicopter_mesh import MAIN_HUB, TAIL_HUB
from downforce.incident_camera import IncidentCamera
from downforce.scene3d import rotation


def _frames(t):
    return {k: mat for k, _, mat in parts(t, 8)}


class LaunchTests(unittest.TestCase):
    def test_cached_meshes_and_assignment_board(self):
        models = {}
        for t, number in ((0, 8), (8, 32), (3, 7), (1.25, 8)):
            for k, mesh, mat in parts(t, number):
                self.assertIs(models.setdefault(k, mesh), mesh)
                self.assertTrue(np.isfinite(mesh).all())
                self.assertTrue(np.isfinite(mat).all())
        self.assertIn("beacon", models)
        for number in (7, 8, 32):
            self.assertIn(("dispatch", number), models)
        self.assertFalse(np.array_equal(models["dispatch", 7], models["dispatch", 32]))

    def test_rotors_follow_mast_and_tail_through_bank(self):
        parked = _frames(0)
        turning = _frames(0.03)
        for k in ("main", "tail"):
            self.assertFalse(np.allclose(parked[k], turning[k]))
        heights = []
        for t in np.linspace(0, 8, 41):
            frames = _frames(t)
            body = frames["airframe"]
            heights.append(body[2, 3])
            for key, hub in (("main", MAIN_HUB), ("tail", TAIL_HUB)):
                np.testing.assert_allclose(
                    frames[key][:3, 3], _point(body, hub), atol=1e-6
                )
        self.assertTrue(np.all(np.diff(heights) >= 0))
        self.assertEqual(heights[0], heights[20])
        self.assertGreater(heights[-1] - heights[0], 4)

    def test_medic_speaks_into_headset_as_pilot_keeps_cyclic(self):
        early, confirm = _frames(0), _frames(2.8)
        np.testing.assert_allclose(early[0, "right_hand"], confirm[0, "right_hand"])
        for f, at_ear in ((early, False), (confirm, True), (_frames(3.9), False)):
            ear = _point(f[1, "head"], (0.128, 0, 0.11))
            palm = f[1, "right_hand"][:3, 3]
            self.assertEqual(np.linalg.norm(ear - palm) < 0.065, at_ear)
        self.assertFalse(np.allclose(early[0, "head"], confirm[0, "head"]))

    def test_framing_tracks_the_featured_crew_and_aircraft(self):
        for t in (0, 1.25, 2.55, 3.7, 4, 5, 6, 7, 8):
            camera = IncidentCamera.__new__(IncidentCamera)
            camera._compose((1280, 768), rotation(), *shot(t), (0, 0, 0))
            f = _frames(t)
            points = [_point(f[1, "head"], (0, 0, 0.12))]
            if t < 2.25:
                points.append(_point(f[0, "head"], (0, 0, 0.12)))
            elif t >= 3.85:
                points.extend(f[k][:3, 3] for k in ("main", "tail"))
            for p in points:
                u, v, _, w = camera.matrix @ (*p, 1)
                self.assertGreater(w, 0)
                self.assertLess(max(abs(u), abs(v)) / w, 0.92)
