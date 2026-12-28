"""Pressure checks must follow the physical stack and the simulation clock."""

import unittest
from itertools import pairwise
from types import SimpleNamespace

import numpy as np

from downforce import garage_activity as activity
from downforce import garage_mesh, pressure_gauge, wheel_1989_mesh
from downforce.car_1989_mesh import NAVY
from downforce.car_mesh import tyre_half_width
from downforce.scene3d import rotation
from downforce.staff_attention import StaffAttention

_SLOPE = SimpleNamespace(sample=lambda x, y: 0.018 * x - 0.012 * y)


def _sample(duty, index, seconds):
    w = duty.walker
    now = w.legs[index * 4 + 1].start - w.phase + seconds
    ground = None if w.key.startswith("box/") else _SLOPE
    parts = activity._parts(duty, now, StaffAttention(now, ()), rotation(), ground)
    return {p.name.rsplit("/", 1)[-1]: p.model for p in parts}


class StackPressureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carts = [
            d for d in (*activity._apron(), *activity._service(NAVY)) if d.pressure
        ]

    def test_some_stacks_skipped_and_visits_staggered_inside_empty_cart_wait(self):
        starts, holds, repeats = set(), set(), set()
        for duty in self.carts:
            w = duty.walker
            self.assertIn(None, duty.pressure)
            self.assertTrue(any(duty.pressure))
            for i, check in enumerate(duty.pressure):
                leg = w.legs[4 * i + 1]
                if check is None:
                    continue
                t = check.times
                self.assertGreater(t[0], leg.duration)
                self.assertLess(t[-1], leg.duration + leg.rest)
                starts.add(round((leg.start + t[12] - w.phase) % w.ends[-1]))
                holds.add(round(t[13] - t[12], 1))
                repeats.add(t[15] > t[13])
        self.assertGreater(len(starts), len(self.carts))
        self.assertGreater(len(holds), 3)
        self.assertEqual(repeats, {True, False})

    def test_valve_alignment_needle_hold_and_replay_on_slope_and_in_cutaway(self):
        for duty in self.carts:
            w = duty.walker
            number = garage_mesh.RIM_NUMBERS[w.variant % len(garage_mesh.RIM_NUMBERS)]
            _, shoulder, tip = wheel_1989_mesh.valve(
                wheel_1989_mesh.rim_for(number), tyre_half_width(False, True)
            )
            for i, check in enumerate(duty.pressure):
                if not check:
                    continue
                t = check.times
                docked, seated, reading, returned = (
                    _sample(duty, i, t[k]) for k in (0, 15, 17, 29)
                )
                for frame in (seated, reading, returned):
                    for name in ("trolley", "front_slick", "rear_slick"):
                        np.testing.assert_array_equal(frame[name], docked[name])
                for name in ("gauge", "needle"):
                    np.testing.assert_array_equal(docked[name], returned[name])
                wheel = seated["rear_slick"]
                gauge = seated["gauge"]
                direction = wheel[:3, :3] @ np.subtract(tip, shoulder)
                np.testing.assert_allclose(
                    gauge[:3, 2], direction / np.linalg.norm(direction), atol=1e-6
                )
                np.testing.assert_allclose(
                    gauge[:3, 3] + 0.006 * gauge[:3, 2],
                    wheel[:3, 3] + wheel[:3, :3] @ tip,
                    atol=3e-5,
                )
                self.assertGreater(reading["gauge"][2, 3] - gauge[2, 3], 0.23)
                for frame in (seated, reading):
                    np.testing.assert_allclose(
                        frame["needle"],
                        frame["gauge"] @ pressure_gauge.needle_pose(check.psi / 40),
                        atol=3e-5,
                    )
                replay = _sample(duty, i, t[15])
                for name in seated:
                    np.testing.assert_array_equal(replay[name], seated[name])

    def test_hands_reach_without_stretch_or_jumps_at_pickup_and_release(self):
        for duty in self.carts:
            i = next(k for k, v in enumerate(duty.pressure) if v)
            times = duty.pressure[i].times
            for t in times:
                before = _sample(duty, i, t - 1e-5)
                after = _sample(duty, i, t + 1e-5)
                for name in (
                    "gauge",
                    "needle",
                    "right_hand",
                    "left_hand",
                    "head",
                    "torso",
                    "left_shoe",
                    "right_shoe",
                ):
                    np.testing.assert_allclose(
                        before[name][:3, 3], after[name][:3, 3], atol=0.0002
                    )
                for name in (
                    "left_upper_arm",
                    "left_forearm",
                    "right_upper_arm",
                    "right_forearm",
                ):
                    self.assertAlmostEqual(
                        np.linalg.norm(after[name][:3, 1]), 1, delta=0.001
                    )
            for a, b in pairwise(times[2:28]):
                frame = _sample(duty, i, (a + b) / 2)
                gauge = frame["gauge"]
                wrist = frame["right_hand"][:3, 3]
                np.testing.assert_allclose(
                    gauge[:3, :3].T @ (wrist - gauge[:3, 3]),
                    (0.033, -0.019, 0.103),
                    atol=3e-5,
                )
