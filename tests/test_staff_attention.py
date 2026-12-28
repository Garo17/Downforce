"""Local, camera-independent reactions of marshals and pit staff."""

import random
import unittest
from math import pi
from types import SimpleNamespace

import numpy as np

from downforce import marshal_mesh
from downforce.damage import Hazard
from downforce.intervention import Call
from downforce.scene3d import rotation
from downforce.spectator_events import Moment
from downforce.staff_attention import Cue, StaffAttention
from downforce.storm import Conditions


def _car(x, y, number=7, speed=40, heading=0, vacant=False):
    return SimpleNamespace(
        number=number, x=x, y=y, z=0, speed=speed, heading=heading, vacant=vacant
    )


class StaffAttentionTests(unittest.TestCase):
    def test_turn_through_pass_on_both_sides_of_road(self):
        for yaw in (0, pi, -1.19):
            base = rotation(yaw)
            base[:3, 3] = (25, 87, 2)
            bearings = []
            for x in range(-29, 30):
                point = base @ (x, 12, 0, 1)
                car = _car(*point[:2], heading=yaw)
                cue = StaffAttention(x / 40, (car,)).watch("marshal/1", base)
                bearings.append(cue.yaw * cue.weight)
                self.assertLess(cue.pitch, 0)
            self.assertGreater(bearings[5], 0.7)
            self.assertLess(bearings[-5], -0.7)
            self.assertLess(np.abs(np.diff(bearings)).max(), 0.12)

    def test_pack_preference_and_snapshot_ignore_camera_order_and_seeks(self):
        a, b = _car(-14, 12), _car(14, 12, 8)
        base = rotation()
        state = random.getstate()
        both = StaffAttention(1, (a, b))
        reverse = StaffAttention(1, (b, a))
        a.x = 450
        first = both.watch("engineer", base, number=7)
        self.assertGreater(first.yaw, 0.5)
        self.assertLess(both.watch("engineer", base, number=8).yaw, -0.3)
        self.assertEqual(first, reverse.watch("engineer", base, number=7))
        self.assertEqual(state, random.getstate())

    def test_no_distraction_from_boxes_parked_cars_or_distant_incidents(self):
        cars = (
            _car(0, 12),
            _car(0, 12, 8, speed=0),
            _car(0, 18, 9, vacant=True),
            _car(1, -18, 10),
            _car(170, 1, 11),
        )
        conditions = Conditions(
            9,
            in_pits=(7,),
            crowd_events=(
                Moment("crash", 8, 1, 100),
                Moment("crash", 8, 0, -15),
                Moment("pass", 8, 0, 12),
            ),
        )
        cue = StaffAttention(9, cars, conditions).watch("rescue/42/True", rotation())
        self.assertEqual(cue[:5], (0,) * 5)

    def test_impact_interrupts_car_tracking_in_a_staggered_wave(self):
        crash = Moment("crash", 4, 13, 12)
        car = _car(-10, 15)

        def group(t):
            source = StaffAttention(t, (car,), Conditions(t, crowd_events=(crash,)))
            return [
                source.watch(f"wall/{first}/{i}", rotation())
                for first in range(7, 33, 2)
                for i in range(4)
            ]

        before, early, peak, late = map(group, (4, 4.46, 5.06, 6.5))
        self.assertTrue(all(c.yaw > 0 and not c.alert for c in before))
        self.assertGreater(sum(c.flinch > 0.1 for c in early), 5)
        self.assertGreater(sum(c.alert == 0 for c in early), 5)
        self.assertTrue(all(c.yaw < 0 and c.alert > 0.9 for c in peak))
        self.assertGreater(sum(c.alert == 0 for c in late), 5)
        self.assertGreater(sum(c.alert > 0.3 for c in late), 5)
        self.assertEqual({c.style for c in peak}, set(range(6)))
        self.assertEqual(group(10), before)
        self.assertEqual(group(4.46), early)

    def test_new_debris_and_dispatch_draw_attention_without_a_crash(self):
        debris = Hazard("debris", -10, 8, 1, 65, 0, 3)
        call = Call(0, 150, 154, 10, 8, 3, False, False)
        for data, sign in (
            (Conditions(4, (debris,)), 1),
            (Conditions(4, responses=(call,)), -1),
        ):
            cue = StaffAttention(4, (), data).watch("marshal/5", rotation())
            self.assertGreater(cue.alert, 0.5)
            self.assertGreater(sign * cue.yaw, 0)
            self.assertEqual(cue.flinch, 0)
            self.assertFalse(
                StaffAttention(12, (), data).watch("marshal/5", rotation()).weight
            )

    def test_head_aims_through_baked_pose_without_detaching_flag_arm(self):
        points = np.unique(marshal_mesh.signal_arm()[:, :3], axis=0)
        elbow = (*marshal_mesh.ELBOW, 1)
        for i in range(1, 21):
            for approach in (1, -1):
                heading = marshal_mesh._gaze(i, approach)
                forward = rotation(heading, x=marshal_mesh._pitch(i))[:3, 1]
                for yaw in (1.2, -1.2):
                    cue = Cue(yaw, -0.16, 1, 1, 0.8, i % 6)
                    body, head, arm = marshal_mesh.waiting(i, approach, 3.7, cue)
                    active = marshal_mesh.signalling_head(i, approach, 3.7, cue)
                    for neck in (head, active):
                        look = neck[:3, :3] @ forward
                        self.assertLess(look[0] * yaw, -0.85)
                    np.testing.assert_allclose(arm @ elbow, body @ elbow, atol=1e-6)
                    p = points @ arm[:3, :3].T + arm[:3, 3]
                    self.assertFalse(
                        ((np.abs(p[:, 1] - 0.5166) < 0.03) & (p[:, 2] < 0.96)).any()
                    )
