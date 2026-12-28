"""Contacts and follow-through as the car leaves the box, sampled at 60 Hz."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, crew
from downforce.scene3d import WHEEL_NAMES


class DepartureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        poses = {}
        for tick in range(241):
            for part in crew(WheelChange(1 + tick / 420), NAVY, True, True):
                if part.name[:2] in WHEEL_NAMES and "/Hose" not in part.name:
                    poses.setdefault(part.name, []).append(part.model)
        cls.poses = {name: np.stack(frames) for name, frames in poses.items()}

    def test_rear_removers_duck_first_without_letting_go_of_the_slick(self):
        duck = {}
        for index, wheel in enumerate(WHEEL_NAMES):
            prefix = f"{wheel} remover/"
            inside, free = "left_hand", "right_hand"
            if index in (1, 2):
                inside, free = free, inside
            palm = self.poses[prefix + inside]
            glove = self.poses[prefix + free][:60, 2, 3]
            head = self.poses[prefix + "head"][:60, 2, 3]
            self.assertLess(np.abs(palm - palm[0]).max(), 1e-6)
            self.assertGreater(glove.max() - glove[0], 0.11)
            self.assertGreater(head[0] - head.min(), 0.07)
            duck[wheel] = head.argmin()
        self.assertLess(max(duck["RL"], duck["RR"]), min(duck["FL"], duck["FR"]))

    def test_fitters_recoil_with_planted_feet_and_clear_the_descending_arm(self):
        for index, wheel in enumerate(WHEEL_NAMES):
            free = "left_hand" if index % 2 else "right_hand"
            glove = self.poses[f"{wheel} fitter/{free}"][:60, 2, 3]
            self.assertGreater(glove.max() - glove[0], 0.15)
            for job in ("fitter", "remover"):
                for shoe in ("left_shoe", "right_shoe"):
                    # The last fitter finishes his backstep just after release.
                    foot = self.poses[f"{wheel} {job}/{shoe}"][6:]
                    self.assertLess(np.abs(foot - foot[0]).max(), 1e-6)
        gap = (
            self.poses["RL fitter/left_hand"][:, :3, 3]
            - self.poses["RL gun/right_forearm"][:, :3, 3]
        )
        self.assertGreater(np.linalg.norm(gap, axis=1).min(), 0.2)

    def test_gunners_signal_then_recover_the_support_grip(self):
        for wheel in WHEEL_NAMES:
            prefix = f"{wheel} gun/"
            socket = self.poses[prefix + "Socket"]
            trigger = self.poses[prefix + "left_hand"]
            support = self.poses[prefix + "right_hand"]
            self.assertGreater(support[0, 2, 3], 1.4)
            self.assertGreater(socket[:60, 2, 3].max() - socket[0, 2, 3], 0.08)
            self.assertLess(np.ptp(self.poses[prefix + "right_shin"][:43, 2, 3]), 1e-6)
            np.testing.assert_allclose(
                trigger[:, :, 3], socket @ [-0.028, -0.277, -0.084, 1], atol=1e-6
            )
            np.testing.assert_allclose(
                support[75:, :, 3], socket[75:] @ [0.02, -0.14, -0.055, 1], atol=1e-6
            )

    def test_follow_the_car_then_turn_back_without_snapping(self):
        for wheel in WHEEL_NAMES:
            for job in ("gun", "remover", "fitter"):
                prefix = f"{wheel} {job}/"
                gaze = self.poses[prefix + "head"][:, :3, 1]
                self.assertGreater(gaze[90, 0], 0.9)
                self.assertLess(abs(gaze[-1, 0]), 0.7)
                self.assertLess(np.linalg.norm(np.diff(gaze, axis=0), axis=1).max(), 0.08)
                for bone in ("left_hand", "right_hand"):
                    path = self.poses[prefix + bone][:, :3, 3]
                    self.assertLess(np.linalg.norm(np.diff(path, axis=0), axis=1).max(), 0.07)
