"""Clearance and weight transfer between two visits to the same DF-89 stall."""

import unittest

import numpy as np

from downforce.adelaide_1989 import Car1989
from downforce.car_1989_mesh import NAVY
from downforce.crew_motion import WheelChange
from downforce.front_jack import front_jack
from downforce.pit3d import Work, _service
from downforce.rear_jack import rear_jack
from downforce.scene3d import Pose


class JackHandoverTests(unittest.TestCase):
    kits = ((NAVY, True), (NAVY, True, "catgirls"))

    @classmethod
    def setUpClass(cls):
        cls.car = Pose.sample(1, Car1989(0, 0, 0))

    def queued(self, age):
        return Work(
            self.car,
            "service",
            age / 7,
            2,
            age / 7,
            True,
            None,
            None,
            age,
            extended=True,
        )

    def release(self, age):
        change = WheelChange(1 + age / 7)
        change.next_car = True
        return change

    def test_switch_to_next_visit_preserves_both_operators_and_tools(self):
        for kit in self.kits:
            for operator in (front_jack, rear_jack):
                before = operator(kit, self.release(-1e-7))
                after = operator(kit, _service(self.queued(0)))
                for a, b in zip(before, after, strict=True):
                    self.assertEqual(a.name, b.name)
                    np.testing.assert_allclose(
                        a.model, b.model, atol=2e-5, err_msg=a.name
                    )

    def test_operators_keep_a_planted_foot_and_bent_knees_through_the_turn(self):
        for kit in self.kits:
            for operator in (front_jack, rear_jack):
                for t in np.arange(-36, 65) / 60:
                    change = self.release(t) if t < 0 else _service(self.queued(t))
                    pose = {
                        p.name.split("/")[-1]: p.model for p in operator(kit, change)
                    }
                    where = (operator.__name__, kit, t)
                    self.assertAlmostEqual(
                        min(pose[s + "_shoe"][2, 3] for s in ("left", "right")),
                        0,
                        places=5,
                        msg=where,
                    )
                    for side in ("left_", "right_"):
                        thigh, shin = (
                            pose[side + bone][:3, 1] for bone in ("thigh", "shin")
                        )
                        self.assertLess(thigh @ shin, 0.985, where)
                    for name, m in pose.items():
                        if name.endswith(("arm", "thigh", "shin")):
                            self.assertAlmostEqual(
                                np.linalg.norm(m[:3, 1]),
                                1,
                                places=5,
                                msg=(*where, name),
                            )

    def test_queued_nose_and_rear_wing_clear_crew_and_trolley_until_parked(self):
        # Check the stationary nose for the whole first service, then the moving
        # car until it comes to rest. Only then may the saddle go underneath.
        for kit in self.kits:
            for t in np.r_[np.linspace(-7, -0.1, 47), np.arange(-12, 90) / 120]:
                job = self.queued(max(0, t))
                change = self.release(t) if t < 0 else _service(job)
                for part in rear_jack(kit, change):
                    m = part.model
                    x, y, z = (part.vertices[:, :3] @ m[:3, :3].T + m[:3, 3]).T
                    hit = (
                        (abs(y) < 0.96)
                        & (z < 1.03)
                        & (x > job.x - 2)
                        & (x < job.x + 2.44)
                    )
                    self.assertFalse(hit.any(), (kit, t, part.name))
