"""Pit cutaway gaze follows the cars rendered in the local lane."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange, crew
from downforce.pit3d import PitBox, Work
from downforce.pit_approach import distance, lane_pose
from downforce.pit_background import background
from downforce.pit_chief import _chief
from downforce.pit_traffic import traffic, traffic_poses
from downforce.scene3d import Pose
from downforce.staff_attention import StaffAttention
from downforce.vehicle import Car


class PitServiceAttentionTests(unittest.TestCase):
    def test_fast_lane_gaze_sweeps_across_staff_at_different_times(self):
        def frame(seconds):
            cars = tuple(traffic_poses(seconds))
            positions = {
                part.name: part.model[:3, 3]
                for part in traffic(seconds, poses=cars)
                if part.name.endswith("/Car")
            }
            for car in cars:
                np.testing.assert_allclose(
                    positions[f"Fast lane {car.number}/Car"], (car.x, car.y, car.z)
                )
            attention = StaffAttention(seconds, cars)
            return {part.name: part.model for part in background(NAVY, seconds, attention)}

        approach = frame(2.45)
        centre = frame(2.94)
        departure = frame(3.42)
        timer = "Pit lane/Timing 01 head"
        engineer = "Pit lane/Engineer 02 head"
        for name in (timer, engineer):
            self.assertLess(approach[name][0, 1], -0.2)
            self.assertGreater(departure[name][0, 1], 0.2)
            np.testing.assert_array_equal(frame(2.45)[name], approach[name])
        # The car reaches the timer first. The engineer is still looking up-lane.
        self.assertGreater(centre[timer][0, 1], 0)
        self.assertLess(centre[engineer][0, 1], 0)

    def test_rigged_crew_hold_contacts_as_idle_heads_follow_a_car(self):
        car = Pose.sample(0, Car1989(0, 0, 0))
        for phase in (-0.32, 0.15, 1.33):
            with self.subTest(phase=phase):
                travel = 7 * (min(0, phase) + max(0, phase - 1))
                local = lane_pose(car, distance(travel), travel)
                if phase == 0.15:
                    # A fast-lane passer cannot distract the crew at the hubs.
                    local = next(traffic_poses(2.80))
                active = StaffAttention(phase * 7, (local,))
                neutral = {p.name: p.model for p in crew(WheelChange(phase), NAVY, True, True)}
                changed = []
                for part in crew(WheelChange(phase), NAVY, True, True, attention=active):
                    if not np.array_equal(part.model, neutral[part.name]):
                        changed.append(part.name)
                        self.assertTrue(part.name.endswith("/head"))
                        np.testing.assert_array_equal(part.model[:3, 3], neutral[part.name][:3, 3])
                if phase == 0.15:
                    self.assertFalse(changed)
                else:
                    self.assertGreaterEqual(len(changed), 4)

    def test_chief_follows_the_pass_while_cupping_the_headset(self):
        def frame(phase, attention=None):
            parts = _chief((NAVY, True), WheelChange(phase), attention, 7)
            return {p.name: p.model for p in parts}

        for phase in (0.37, 0.45):
            seconds = phase * 7
            sight = StaffAttention(seconds, traffic_poses(seconds))
            active = frame(phase, sight)
            neutral = frame(phase)
            self.assertGreater(np.linalg.norm(active["Chief/head"] - neutral["Chief/head"]), 0.1)
            cup = active["Chief/head"] @ (0.18, -0.002, 0.11, 1)
            np.testing.assert_allclose(active["Chief/right_hand"][:, 3], cup, atol=1e-6)
            np.testing.assert_array_equal(active["Chief/Paddle"], neutral["Chief/Paddle"])

    def test_compact_pit_uses_local_positions_for_the_separate_heads(self):
        car = Pose.sample(0, Car(0, 0, 0))
        car = replace(car, x=940, y=-480)
        box = PitBox(Mock())

        def heads(phase, progress):
            work = Work(car, phase, progress, 0, None, False, None, None, 0)
            view = SimpleNamespace(
                work=[work],
                box=None,
                locations=[work.x],
                crew89=False,
                wren=False,
                team=0,
                crew_variant="standard",
            )
            with patch("downforce.damage3d.parts", return_value=()):
                parts = list(box.parts(view, 0))
            # The six articulated mechanics have role-specific heads.
            heads = {
                mesh for key, mesh in box.models.items()
                if key[0] == "compact" and key[-1] == "head"
            }
            return [m for part, m in parts if part in heads]

        box.gpu._mesh.side_effect = lambda vertices: object()
        approach, departure = heads("in", 0.20), heads("out", 0.66)
        self.assertEqual(len(approach), 6)
        self.assertEqual(len(departure), 6)
        self.assertEqual(len(departure), 6)
        self.assertLess(approach[2][0, 1], -0.05)
        self.assertGreater(departure[2][0, 1], 0.05)
