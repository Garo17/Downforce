"""Air-line continuity through the lunges and the two boot crossovers."""

import unittest
from math import pi

import numpy as np

from downforce import pit_lines
from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, _at, _gun, crew
from downforce.scene3d import WHEEL_NAMES
from downforce.vehicle import Car
from tools.crew_glb import _tracks


class PitLineTests(unittest.TestCase):
    def test_connected_from_gun_to_boom_at_export_rate(self):
        # Exercise each articulated gun at 60 Hz on the seven-second clock.
        for i, label in enumerate(WHEEL_NAMES):
            front = i < 2
            base = _at(Car.FRONT if front else -Car.REAR, 0, yaw=pi if i % 2 else 0)
            inlet = (0, 0.89 - 0.285, (0.361 if front else 0.399) - 0.165, 1)
            supply = (pit_lines.BOOMS[i // 2], (-1) ** (i + 1) * pit_lines.DROP, pit_lines.HEIGHT)
            poses, outlets = [], []
            for tick in range(-95, 576):
                change = WheelChange(tick / 420)
                gun = _gun(i, (NAVY, True), base, change, True, False)
                models = {part.name: part.model for part in gun}
                poses.append([models[f"{label} gun/Hose {j:02}"] for j in range(16)])
                outlets.append((models[label + " gun/Wrench"] @ inlet)[:3])
            links = np.asarray(poses)
            start = links[:, :, :3, 3]
            end = start + links[:, :, :3, 2]
            np.testing.assert_allclose(start[:, 0], outlets, atol=1e-6)
            np.testing.assert_allclose(start[:, 1:], end[:, :-1], atol=1e-6)
            np.testing.assert_allclose(end[:, -1] - supply, 0, atol=1e-6)
            self.assertGreaterEqual(start[:, :, 2].min(), 0.011)
            self.assertLess(np.linalg.norm(np.diff(start, axis=0), axis=-1).max(), 0.11)
            for link in links.swapaxes(0, 1):
                q = _tracks(link)["rotation"]
                self.assertGreater((q[1:] * q[:-1]).sum(axis=1).min(), 0.97)

    def test_removers_step_clear_of_hose(self):
        for phase in np.linspace(0.224, 0.258, 35):
            models = {p.name: p.model for p in crew(WheelChange(phase), NAVY, True, True)}
            for label in ("FR", "RL"):
                boot = models[f"{label} remover/right_shoe"]
                links = np.stack([models[f"{label} gun/Hose {i:02}"] for i in range(8)])
                samples = (
                    links[:, None, :3, 3] + links[:, None, :3, 2] * np.linspace(0, 1, 17)[:, None]
                )
                local = (samples - boot[:3, 3]) @ boot[:3, :3]
                # Bounding box of the court shoe expanded by the hose radius.
                gap = abs(local - (0, 0.066, 0.0625)) - (0.075, 0.157, 0.0735)
                self.assertGreater(gap.max(axis=-1).min(), 0, (label, phase))
