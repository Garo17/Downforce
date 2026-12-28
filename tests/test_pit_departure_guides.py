"""Departure reactions and the space available to the accelerating DF-89."""

import unittest
from dataclasses import replace

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange
from downforce.front_jack import front_jack
from downforce.pit3d import Work, _ease, _service
from downforce.pit_approach import distance, lane_pose
from downforce.pit_chief import _chief
from downforce.rear_jack import rear_jack
from downforce.scene3d import Pose, rotation

GUIDES = (front_jack, rear_jack, _chief)


def _pose(operator, seconds):
    parts = operator((NAVY, True), WheelChange(1 + seconds / 7))
    return {part.name.split("/")[-1]: part.model for part in parts}


class DepartureGuideTests(unittest.TestCase):
    def test_rear_operator_ducks_then_looks_down_the_fast_lane(self):
        first, duck, clear, follow = (_pose(rear_jack, t) for t in (0, 0.25, 0.8, 2.8))
        self.assertLess(duck["head"][0, 3], first["head"][0, 3] - 0.10)
        self.assertLess(duck["head"][2, 1], -0.5)
        self.assertGreater(clear["head"][2, 3] - duck["head"][2, 3], 0.11)
        self.assertLess(clear["head"][1, 1], -0.4)
        self.assertGreater(follow["head"][0, 1], 0.98)
        self.assertGreater(follow["head"][1, 1], 0)

    def test_front_operator_and_chief_react_as_the_car_passes(self):
        front, track = (_pose(front_jack, t) for t in (0.8, 1.5))
        self.assertGreater(front["head"][1, 3] - track["head"][1, 3], 0.13)
        self.assertLess(front["head"][2, 1], -0.38)
        self.assertGreater(track["head"][0, 1], 0.2)
        # The operator turns to follow the tail without dragging the jack.
        for part in ("Lever", "Trolley", "left_shoe", "right_shoe"):
            np.testing.assert_array_equal(front[part], track[part])
        send, recoil, watch = (_pose(_chief, t) for t in (0.55, 1.15, 1.7))
        self.assertLess(send["head"][0, 1], -0.8)
        self.assertLess(recoil["head"][2, 3], send["head"][2, 3] - 0.05)
        self.assertGreater(watch["head"][0, 1], 0.9)
        self.assertGreater(watch["head"][2, 1] - recoil["head"][2, 1], 0.18)

    def test_departure_keeps_natural_limb_lengths_and_continuous_motion(self):
        for operator in GUIDES:
            last = _pose(operator, 0)
            for tick in range(1, 241):
                pose = _pose(operator, tick / 60)
                axes = np.stack(list(pose.values()))[:, :3, :3]
                np.testing.assert_allclose(np.linalg.det(axes), 1, atol=2e-6)
                for bone in ("head", "left_hand", "right_hand"):
                    step = pose[bone][:3, 3] - last[bone][:3, 3]
                    self.assertLess(np.linalg.norm(step), 0.06, (operator, tick, bone))
                last = pose

    def test_jacks_and_chief_clear_the_departing_car_even_on_a_double_stop(self):
        body = Pose.sample(0, Car1989(0, 0, 0))
        queued = Work(body, "service", 0, 2, 0, True, None, None, 0, extended=True)
        for handover in (False, True):
            for t in np.linspace(0, 1.5, 91):
                x = distance(t)
                if handover:
                    job = replace(queued, service_age=t, tyre=t / 7, progress=t / 7)
                    change = _service(job)
                    x += 5.8 * _ease(t, 0, 0.75) * (1 - _ease(t, 0.78, 2.5))
                else:
                    change = WheelChange(1 + t / 7)
                # Test vertices against a box around the car in its moving
                # frame, including the beginning of the turn out of the stall.
                car = lane_pose(body, x, t)
                axes = rotation(car.heading)[:3, :3]
                for operator in GUIDES:
                    for part in operator((NAVY, True), change):
                        m = part.model
                        local = m[:3, 3] - (x, car.y, 0)
                        points = part.vertices[:, :3] @ (m[:3, :3].T @ axes) + local @ axes
                        u, v, z = points.T
                        hit = (u >= -2) & (u <= 2.44) & (abs(v) < 0.96) & (z <= 1.03)
                        self.assertFalse(hit.any(), (handover, t, part.name))
