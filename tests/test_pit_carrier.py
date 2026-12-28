"""Grip, bracing and footwork of the eight tyre handlers."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY, team_for
from downforce.crew_motion import WheelChange, _at
from downforce.pit_audio import _WHEELS
from downforce.pit_carrier import carrier
from downforce.vehicle import Car


def pose(index, fresh, phase):
    local = WheelChange(phase).corner(index)
    parts = carrier(index, (NAVY, True), _at(0, 0), local, False, fresh)
    return {part.name.partition("/")[2]: part.model[:3, 3] for part in parts}


class CarrierTests(unittest.TestCase):
    def test_next_tyre_moves_in_while_the_old_one_rolls_clear(self):
        for index in range(4):
            old = WheelChange(0.475).corner(index)
            self.assertEqual(old.across, 1)
            moving = WheelChange(0.563).corner(index)
            self.assertLess(moving.across, 1)
            self.assertEqual(moving.hoist, 0)
            run = WheelChange.roll_clear(moving.phase, index)
            self.assertGreater(run, 0)
            self.assertLess(run, WheelChange.runoff[index])

    def test_used_tyre_rolls_under_a_fixed_grip_without_sliding(self):
        for index in range(4):
            front = index < 2
            axle = Car.FRONT if front else -Car.REAR
            direction = 1 if index % 2 == 0 else -1
            inside = "left_hand" if index in (0, 3) else "right_hand"
            for flat in (False, True):
                radius = (0.306 if front else 0.344) * (0.67 if flat else 1)
                grip = None
                for phase in np.linspace(0.52, 0.75, 25):
                    change = WheelChange(phase)
                    local = change.corner(index)
                    _, (x, y), _ = change.positions(front)
                    wheel = _at(x, -direction * y, radius)
                    change.position_spare(wheel, index)
                    dx = wheel[0, 3] - x
                    angle = np.arctan2(wheel[0, 2], wheel[0, 0])
                    self.assertAlmostEqual(angle * radius, dx, places=6)
                    base = _at(axle, 0, yaw=np.pi if direction < 0 else 0)
                    parts = carrier(index, (NAVY, True), base, local, flat, False)
                    palm = next(part.model[:3, 3] for part in parts if part.name.endswith(inside))
                    patch = wheel[:3, :3].T @ (palm - wheel[:3, 3])
                    if grip is None:
                        grip = patch
                    np.testing.assert_allclose(patch, grip, atol=1e-6)
                self.assertAlmostEqual(abs(dx), WheelChange.runoff[index], places=6)

    def test_suspension_only_settles_after_the_jacks_release(self):
        drop = [WheelChange(t / 420) for t in range(380, 421)]
        self.assertTrue(all(not sample.settling for sample in drop if sample.lift))
        heights = [sample.settling for sample in drop]
        self.assertLess(min(heights), -0.006)
        self.assertGreater(min(heights), -0.011)
        self.assertGreater(max(heights), 0)
        self.assertEqual(heights[-1], 0)

    def test_balance_parked_tyre_with_one_palm(self):
        for index in range(4):
            for fresh, waiting, holding in [(True, 0.15, 0.563), (False, 0.85, 0.465)]:
                for phase, contacts in [(waiting, 1), (holding, 2)]:
                    frame = pose(index, fresh, phase)
                    gaps = [
                        abs(frame[side + "_hand"][1] + WheelChange.depth)
                        for side in ("left", "right")
                    ]
                    self.assertEqual(sum(gap < 0.001 for gap in gaps), contacts)
                    if contacts == 1:
                        self.assertGreater(max(gaps), 0.25)

    def test_left_rear_arms_absorb_the_second_push(self):
        # A missed engagement pushes both hands back. The hips keep advancing.
        frames = [pose(2, True, tick / 420) for tick in range(290, 311)]
        for part in ("left_hand", "right_hand", "torso"):
            travel = np.diff([frame[part][1] for frame in frames])
            if part == "torso":
                self.assertGreaterEqual(travel.min(), 0)
            else:
                self.assertLess(travel.min(), -0.003)
                self.assertGreater(travel.max(), 0.03)

    def test_front_fitters_steady_the_sidepods_then_clear_in_sequence(self):
        for number in range(7, 27, 2):
            pods = team_for(number).pods
            width, height, nose, edge, *_ = pods
            for index, hand in enumerate(("left_hand", "right_hand")):
                base = _at(Car.FRONT, 0, yaw=index * np.pi)
                grips = []
                for phase in (0.81, 0.845, 0.88):
                    change = WheelChange(phase)
                    parts = carrier(
                        index, (NAVY, True), base, change.corner(index), False, True, pods
                    )
                    glove = next(part for part in parts if part.name.endswith(hand))
                    palm = glove.model[:3, 3]
                    grips.append(palm)
                    self.assertLess(palm[0], nose)
                    self.assertLess(abs(palm[1]), width - edge)
                    # Measure the fingertips, rather than the centre of the glove.
                    bottom = (glove.vertices[:, :3] @ glove.model[2, :3]).min() + palm[2]
                    self.assertAlmostEqual(bottom, height + change.lift, delta=0.001)
                np.testing.assert_allclose(grips[0], grips[1], atol=1e-6)
                np.testing.assert_allclose(grips[0], grips[2], atol=1e-6)
        for index, hand in enumerate(("left_hand", "right_hand")):
            first = pose(index, True, 0.81)
            loaded = pose(index, True, 0.845)
            self.assertGreater(first["head"][2] - loaded["head"][2], 0.02)
            self.assertLess(pose(index, True, 0.96)[hand][1], -1.3)
        self.assertGreater(pose(0, True, 0.918)["left_hand"][1], -0.65)
        self.assertLess(pose(1, True, 0.918)["right_hand"][1], -0.9)

    def test_seating_sounds_and_board_follow_the_wheel_change(self):
        pull = WheelChange(0.32)
        self.assertGreater(
            min(pull.corner(i).withdraw for i in (0, 1)),
            max(pull.corner(i).withdraw for i in (2, 3)),
        )
        seated = []
        for phase, tool, pan in _WHEELS:
            if tool == "hub":
                index = (0 if pan > 0 else 2) + (abs(pan) > 0.50)
                seated.append(index)
                self.assertGreater(WheelChange(phase - 0.007).corner(index).withdraw, 0)
                self.assertEqual(WheelChange(phase).corner(index).withdraw, 0)
        self.assertEqual(seated, [0, 1, 3, 2])
        last = max(WheelChange.corner_signal(i) for i in seated)
        self.assertEqual(WheelChange(last).release, 0)
        self.assertGreater(WheelChange(last + 0.04).release, 0)
        self.assertEqual(WheelChange(1).release, 1)

    def test_no_head_snap_or_sliding_support_foot(self):
        # Real-time samples of the seven-second stop at 60 frames per second.
        for index in range(4):
            for fresh in (False, True):
                previous = pose(index, fresh, 0)
                for tick in range(1, 421):
                    frame = pose(index, fresh, tick / 420)
                    # Support can switch between samples. Each boot must stay
                    # fixed for as long as its sole is on the ground.
                    soles = ("left_shoe", "right_shoe")
                    self.assertAlmostEqual(min(frame[k][2] for k in soles), 0, places=6)
                    for key in soles:
                        if max(frame[key][2], previous[key][2]) < 1e-6:
                            self.assertLess(np.linalg.norm(frame[key] - previous[key]), 1e-5)
                    self.assertLess(np.linalg.norm(frame["head"] - previous["head"]), 0.055)
                    previous = frame
