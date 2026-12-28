"""Paired sight lines and gestures, sampled from the same clock as race control."""

import unittest
from math import pi
from random import getstate
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import marshal_mesh as marshal
from downforce.adelaide import CIRCUIT
from downforce.adelaide_event import RaceControl, Signals
from downforce.race_control import POSTS, Neutral
from downforce.scene3d import rotation
from downforce.spectator_events import Moment
from downforce.staff_attention import Cue, StaffAttention
from downforce.staff_conversation import Gesture, exchange
from downforce.storm import Conditions
from downforce.terrain import Terrain
from downforce.track import Track


def _car(x=9, y=14, speed=37, number=7, vacant=False):
    return SimpleNamespace(
        number=number, x=x, y=y, z=0, speed=speed, heading=0, vacant=vacant
    )


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.left, self.right = rotation(), rotation()
        self.right[0, 3] = 1.05
        self.bases = self.left, self.right
        self.keys = [f"post/{i}" for i in range(48)]

    def test_flag_duty_stops_both_marshals_pointing_in_view_and_shadow(self):
        def mesh(_, dynamic=False):
            return tuple(Mock() for _ in range(3 if dynamic else 2))

        track = Track(CIRCUIT)
        control = RaceControl(SimpleNamespace(_mesh=mesh), track, Terrain(track))
        self.assertEqual(set(control.observers), set(POSTS))
        station = 133
        camera = np.eye(4)
        camera[:3, 3] = -control.centres[control.stations.index(station), :3]
        base = np.frombuffer(control.posts[station], "f4").reshape(4, 4).T
        partner = control.observers[station][2]
        event = Moment("pass", 0, *control.road[station])
        for t in np.arange(1, 65, 0.1):
            recent = event._replace(time=t - 1)
            conditions = Conditions(t, crowd_events=(recent,))
            cue = StaffAttention(t, (), conditions)
            pair = exchange(f"post/{station}", t, cue, base, partner)
            if any(g.point > 0.85 for g in pair):
                break
        else:
            self.fail("Post did not point towards a nearby overtake")
        quiet = control.frame(Signals(t, False), conditions)
        caution = Neutral("yellow", ((station, "double"),), None, False)
        busy = control.frame(Signals(t, False, neutral=caution), conditions)
        transforms = []
        for layer in (0, 1):
            matrix = Mock()
            finger = control.finger[layer].render
            finger.side_effect = lambda matrix=matrix: transforms.append(
                matrix.write.call_args.args[0]
            )
            control.draw(matrix, camera, quiet, shadow=bool(layer))
            finger.assert_called_once_with()
            control.draw(matrix, camera, busy, shadow=bool(layer))
            finger.assert_called_once_with()
            self.assertEqual(control.observer_arm[layer].render.call_count, 2)
        self.assertEqual(transforms[0], transforms[1])

    def test_turns_replies_and_pauses_are_staggered_and_seekable(self):
        state = getstate()
        time = np.arange(-5, 32, 0.1)
        attention = StaffAttention(0, ())
        frames = np.array(
            [[exchange(k, t, attention, *self.bases) for k in self.keys] for t in time]
        )
        turn = frames[..., 2] > 0.5
        speech = frames[..., 3] > 0.2
        self.assertFalse(speech.all(axis=2).any())
        self.assertGreater(speech.any(axis=0).all(axis=1).sum(), 22)
        self.assertLess(turn.mean(axis=(1, 2)).max(), 0.4)
        self.assertTrue((frames[..., 0][turn] != 0).all())
        self.assertFalse(frames[..., 4].any())
        self.assertGreater(turn.all(axis=2).any(axis=0).sum(), 40)
        self.assertTrue(((frames[..., 0] * (-1, 1))[turn] > 1.45).all())
        delays = []
        begun = turn.any(axis=2)
        for i, pair in np.argwhere(begun[1:] & ~begun[:-1]) + (1, 0):
            if i + 10 < len(time):
                both = turn[i : i + 10, pair].all(axis=1)
                self.assertTrue(both.any())
                delays.append(both.argmax())
        self.assertGreaterEqual(min(delays), 2)
        self.assertGreater(np.ptp(delays), 2)
        self.assertEqual(getstate(), state)
        for i in (58, 0, -1, 58):
            reverse = [
                exchange(k, time[i], attention, *self.bases)
                for k in reversed(self.keys)
            ]
            np.testing.assert_array_equal(reverse, frames[i, ::-1])

    def test_one_free_hand_and_two_sight_lines_follow_a_real_target(self):
        traffic = StaffAttention(0, (_car(),))
        key = self.keys[0]
        hands = set()
        for now in np.arange(0, 95, 0.1):
            pair = exchange(key, now, traffic, *self.bases)
            self.assertLessEqual(sum(g.point > 0 for g in pair), 1)
            if min(g.weight for g in pair) < 0.99 or max(g.point for g in pair) < 0.99:
                continue
            hands.add(next(g.hand for g in pair if g.point))
            self.assertTrue(all(g.yaw < -0.45 and g.pitch < 0 for g in pair))
            free = exchange(key, now, traffic, *self.bases, point_hands=(False, True))
            self.assertEqual(free[0].point, 0)
            self.assertGreater(free[1].point, 0.98)
            timed = now
        self.assertEqual(hands, {-1, 1})
        for car in (_car(y=-11), _car(y=95), _car(speed=2), _car(vacant=True)):
            idle = StaffAttention(timed, (car,))
            self.assertFalse(
                any(g.point for g in exchange(key, timed, idle, *self.bases))
            )
        visit = StaffAttention(timed, (_car(),), Conditions(timed, in_pits=(7,)))
        self.assertFalse(any(g.point for g in exchange(key, timed, visit, *self.bases)))
        passed = Moment("pass", timed - 1.4, -10, 15)
        incident = Moment("crash", timed - 0.7, 0, 12)
        for event in (passed, incident):
            source = StaffAttention(timed, (), Conditions(timed, crowd_events=(event,)))
            pair = exchange(key, timed, source, *self.bases)
            if event.kind == "crash":
                self.assertEqual(pair, (Gesture(), Gesture()))
            else:
                self.assertTrue(all(g.yaw > 0.55 for g in pair))
                self.assertGreater(max(g.point for g in pair), 0.98)

    def test_rotated_posts_and_team_priority(self):
        cars = (_car(-14, 15), _car(14, 15, number=10))
        angle = 0.78 * pi
        bases = [rotation(angle) @ b for b in self.bases]
        for car in cars:
            car.x, car.y = (rotation(angle) @ (car.x, car.y, 0, 1))[:2]
        source = StaffAttention(0, cars)
        for t in np.arange(0, 60, 0.1):
            a = exchange("marshal", t, source, *bases, numbers=(7, None))
            if max(g.point for g in a) > 0.95:
                b = exchange("marshal", t, source, *bases, numbers=(10, None))
                self.assertTrue(all(g.yaw > 0.4 for g in a))
                self.assertTrue(all(g.yaw < -0.4 for g in b))
                return
        self.fail("No point in the sampled window")

    def test_marshal_sleeve_glove_and_finger_sweep_clear_of_rail_and_chest(self):
        points = np.unique(marshal.signal_arm()[:, :3], axis=0)
        elbow = (*marshal.ELBOW, 1)
        for index in range(1, 20):
            shoulder = (*marshal._shoulder(index), 1)
            for yaw in (-1.36, -0.5, 0, 0.5, 1.36):
                for reach in (0, 0.5, 1):
                    gesture = Gesture(yaw, -0.3, reach, point=reach)
                    body, _, sleeve, arm = marshal.post_pose(
                        index, -1, 1.6, Cue(yaw, -0.3, 0.8), gesture
                    )
                    np.testing.assert_allclose(
                        body @ shoulder, sleeve @ shoulder, atol=1e-6
                    )
                    np.testing.assert_allclose(arm @ elbow, sleeve @ elbow, atol=1e-6)
                    xyz = points @ arm[:3, :3].T + arm[:3, 3]
                    rail = (abs(xyz[:, 1] - 0.5166) < 0.03) & (xyz[:, 2] < 0.96)
                    self.assertFalse(rail.any())
                    local = (xyz - body[:3, 3]) @ body[:3, :3]
                    self.assertFalse(
                        ((abs(local[:, 0]) < 0.18) & (local[:, 1] < 0.17)).any()
                    )
                    if reach == 1:
                        tip = marshal.pointing_finger(arm, reach)
                        self.assertLess(
                            abs(np.arctan2(-tip[0, 1], tip[1, 1]) - yaw), 0.26
                        )
