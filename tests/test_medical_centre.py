"""The medical centre is seekable, including patient, instruments and staff."""

import unittest

import numpy as np

from downforce import medical_centre as bay
from downforce.crew_motion import _point
from downforce.incident_camera import IncidentCamera
from downforce.medical_crew import _driver, _stretcher


def frame(t, number=8):
    return {key: (mesh, pose) for key, mesh, pose in bay.parts(t, number)}


class CentreTests(unittest.TestCase):
    def test_ambulance_handover_preserves_the_actual_patient(self):
        for n in (7, 8, 19, 32):
            view = frame(1, n)
            self.assertIs(view["litter"][0], _stretcher())
            self.assertIn(("tag", n), view)
            for part, data in zip(("jacket", "legs"), _driver(n), strict=True):
                self.assertIs(view[("driver", n, part)][0], data)
            for i in range(3):
                self.assertIn(("staff", i, "head"), view)

    def test_clock_controls_movement_and_replay_without_mesh_rebuilds(self):
        wide = frame(1.1)
        close = frame(3.7)
        handover = frame(6.1)
        again = frame(1.1)
        for key, (mesh, pose) in wide.items():
            self.assertFalse(mesh.flags.writeable)
            self.assertEqual(mesh.shape[1], 10)
            self.assertTrue(np.isfinite(mesh).all())
            self.assertIs(mesh, again[key][0])
            np.testing.assert_array_equal(pose, again[key][1])
        for part in ("sweep", "pen", "dial", ("staff", 1, "right_hand")):
            self.assertFalse(np.array_equal(wide[part][1], close[part][1]))
        for part in ("chart", ("staff", 0, "right_hand"), ("staff", 2, "head")):
            self.assertFalse(np.array_equal(wide[part][1], handover[part][1]))
        self.assertIn("pulse", wide)
        self.assertNotIn("pulse", close)

    def test_gloves_match_chart_and_monitor_controls(self):
        for t in np.linspace(0, 8, 27):
            view = frame(t)
            for key, hand, anchor in (
                ("chart", "left_hand", (-0.138, -0.036, 0.009)),
                ("pen", "right_hand", (0.025, -0.039, 0.082)),
            ):
                np.testing.assert_allclose(
                    _point(view[key][1], anchor),
                    view["staff", 2, hand][1][:3, 3],
                    atol=1e-6,
                )
            if 3.2 < t < 4.2:
                grip = view["staff", 1, "right_hand"][1][:3, 3]
                np.testing.assert_allclose(
                    grip, _point(view["dial"][1], (0, 0.047, 0)), atol=1e-6
                )
            for key, (mesh, pose) in view.items():
                if not isinstance(key, tuple) or key[0] != "staff":
                    continue
                np.testing.assert_allclose(np.linalg.det(pose[:3, :3]), 1, atol=1e-5)
                if key[1] == 1:
                    xyz = mesh[:, :3] @ pose[:3, :3].T + pose[:3, 3]
                    case = (
                        (xyz[:, 0] > -1.536)
                        & (xyz[:, 1] < -0.04)
                        & (xyz[:, 2] > 1.04)
                        & (xyz[:, 2] < 1.563)
                    )
                    self.assertFalse(case.any(), (t, key))

    def test_heads_and_instruments_fit_the_camera_cuts(self):
        camera = object.__new__(IncidentCamera)
        for t, roles, props in (
            (1.2, (0, 1, 2), ("chart", "sweep")),
            (3.8, (0, 1), ("sweep", "dial")),
            (6.4, (0, 2), ("pen", "chart")),
        ):
            camera._compose((1280, 768), np.eye(4), *bay.shot(t), (0, 0, 0))
            view = frame(t)
            for k in [("staff", i, "head") for i in roles] + list(props):
                mesh, pose = view[k]
                world = mesh[:, :3] @ pose[:3, :3].T + pose[:3, 3]
                clip = world @ camera.matrix[:, :3].T + camera.matrix[:, 3]
                self.assertLess(np.abs(clip[:, :2] / clip[:, 3:]).max(), 0.91, k)
