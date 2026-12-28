"""Rear jack clearances, support and grip through the 1989 service cycle."""

import unittest

import numpy as np

from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange
from downforce.crew_rig import FOREARM
from downforce.rear_jack import GRIP, rear_jack


def _world(part):
    return part.vertices[:, :3] @ part.model[:3, :3].T + part.model[:3, 3]


class RearJackTests(unittest.TestCase):
    def test_carrier_lane_and_approach_clearance(self):
        for t in np.linspace(-1, 0, 101):
            parts = rear_jack((NAVY, True), WheelChange(t / 7))
            x, y, z = np.concatenate([_world(part) for part in parts]).T
            # Allow a conservative two metres of body behind the car origin.
            self.assertFalse(((x >= -2 - 4.5 * t**2) & (abs(y) <= 0.95)).any(), t)
            self.assertFalse(((y > 1.1) & (x > -2.24)).any(), t)
            self.assertGreaterEqual(z.min(), -1e-6)
            if t < -0.7:
                self.assertGreater(y.min(), 1.30)

    def test_saddle_seats_between_strakes_and_follows_the_chassis(self):
        for p in np.linspace(-0.11, 1.11, 123):
            change = WheelChange(p)
            parts = {a.name.split("/")[1]: a for a in rear_jack((NAVY, True), change)}
            for part in parts.values():
                self.assertGreater(_world(part)[:, 0].min(), -3.39, p)
                self.assertAlmostEqual(np.linalg.norm(part.model[:3, 1]), 1, delta=0.02)
            x, y, z = np.concatenate([_world(parts[k]) for k in ("Trolley", "Saddle")]).T
            inside = x >= -1.61
            self.assertLess(abs(y[inside]).max(initial=0), 0.1445, p)
            floor = np.interp(x, [-1.61, -1.32], [0.161, 0.102]) + change.lift
            self.assertFalse((z[inside] > floor[inside] + 1e-6).any(), p)
            if change.lift:
                self.assertGreaterEqual(np.count_nonzero(abs(z - floor) < 1e-6), 6)
            for s, side in ((-1, "left"), (1, "right")):
                palm = parts[side + "_forearm"].model @ (0, FOREARM, 0, 1)
                grip = parts["Lever"].model @ (s * 0.115, *GRIP[1:], 1)
                np.testing.assert_allclose(palm, grip, atol=1e-6)
