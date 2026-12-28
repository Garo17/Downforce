"""Body language and planted contacts at 60 Hz on the run to the box."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, _at
from downforce.pit_carrier import carrier
from downforce.scene3d import WHEEL_NAMES
from downforce.strategy import ENTRY
from downforce.vehicle import Car


def approach(index, fresh):
    axle = Car.FRONT if index < 2 else -Car.REAR
    base = _at(axle, 0, yaw=np.pi if index % 2 else 0)
    poses = {}
    for tick in range(-round(ENTRY * 60), 1):
        change = WheelChange(tick / 420).corner(index)
        for part in carrier(index, (NAVY, True), base, change, False, fresh):
            poses.setdefault(part.name.partition("/")[2], []).append(part.model)
    return {bone: np.stack(frames) for bone, frames in poses.items()}


class ArrivalTests(unittest.TestCase):
    def test_removers_look_upstream_then_crouch_rears_first(self):
        crouch = {}
        for index, name in enumerate(WHEEL_NAMES):
            head = approach(index, False)["head"]
            # Head +Y is the gaze direction. The car approaches from -X.
            sight = head[:, 0, 1]
            height = head[:, 2, 3]
            watch = np.flatnonzero(sight < -0.94)[0]
            crouch[name] = np.flatnonzero(height < height[0] - 0.08)[0]
            self.assertLess(watch, crouch[name])
            self.assertGreater(sight[-1], -0.8)
        self.assertLess(crouch["RL"], crouch["FL"])
        self.assertLess(crouch["RR"], crouch["FR"])
        self.assertEqual(len(set(crouch.values())), 4)

    def test_fitters_raise_one_glove_and_keep_the_other_on_the_tread(self):
        for index in range(4):
            pose = approach(index, True)
            inside, free = pose["left_hand"], pose["right_hand"]
            if index in (1, 2):
                inside, free = free, inside
            self.assertLess(np.abs(inside - inside[0]).max(), 1e-6)
            self.assertAlmostEqual(abs(inside[0, 1, 3]), WheelChange.depth, places=6)
            self.assertGreater(free[:, 2, 3].max() - free[0, 2, 3], 0.15)

    def test_no_boot_slide_or_elbow_flip_before_the_stop(self):
        for index in range(4):
            for fresh in (False, True):
                for bone, matrices in approach(index, fresh).items():
                    if bone.endswith("shoe"):
                        self.assertLess(np.abs(matrices - matrices[0]).max(), 1e-6)
                    if bone.endswith(("forearm", "upper_arm")):
                        basis = matrices[:, :3, :3]
                        self.assertLess(np.linalg.norm(basis, axis=1).max(), 1.002)
                        step = np.diff(basis, axis=0)
                        self.assertLess(np.linalg.norm(step, axis=(1, 2)).max(), 0.20)
