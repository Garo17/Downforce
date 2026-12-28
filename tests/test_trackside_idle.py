"""Individual movement during the quiet parts of a lap."""

import random
import unittest
from itertools import pairwise

import numpy as np

from downforce import marshal_mesh, pit_board_operator, wall_people
from downforce.grid_crew import _waiting
from downforce.scene3d import rotation
from downforce.trackside_idle import idle, personal_time


class IdleTests(unittest.TestCase):
    def test_independent_gestures_and_pauses_survive_seeks_and_draw_order(self):
        state = random.getstate()
        keys = [f"staff/{i}" for i in range(80)]
        poses = {key: idle(key, 18.25) for key in keys}
        busy = [p for p in poses.values() if p.strength > 0.25]
        self.assertGreater(len(busy), 15)
        self.assertLess(len(busy), 65)
        self.assertEqual({p.gesture for p in busy}, set(range(6)))
        speeds = {round(personal_time(k, 1) - personal_time(k, 0), 2) for k in keys}
        self.assertGreater(len(speeds), 20)
        # Advance far enough to evict the old actions before seeking back.
        for t in range(50, 500, 10):
            for key in keys:
                idle(key, t)
        self.assertEqual(poses, {key: idle(key, 18.25) for key in reversed(keys)})
        self.assertEqual(random.getstate(), state)

    def test_new_gesture_settles_before_the_next_including_prestart(self):
        times = np.arange(-36, 80, 1 / 60)
        samples = [idle("marshal/7", t) for t in times]
        movement = np.asarray([p[:4] for p in samples])
        self.assertLess(np.abs(np.diff(movement, axis=0)).max(), 0.06)
        for a, b in pairwise(samples):
            if a.gesture != b.gesture:
                self.assertLess(max(a.strength, b.strength), 0.01)

    def test_marshals_keep_elbows_connected_and_gloves_clear_of_the_rail(self):
        points = np.unique(marshal_mesh.signal_arm()[:, :3], axis=0)
        elbow = (*marshal_mesh.ELBOW, 1)
        for i in range(1, 20):
            for t in np.arange(-3, 60, 0.5):
                body, _, arm = marshal_mesh.waiting(i, (-1) ** i, t)
                np.testing.assert_allclose(arm @ elbow, body @ elbow, atol=1e-6)
                p = points @ arm[:3, :3].T + arm[:3, 3]
                self.assertFalse(
                    ((np.abs(p[:, 1] - 0.5166) < 0.03) & (p[:, 2] < 0.96)).any()
                )

    def test_operator_can_listen_without_moving_the_lowered_board(self):
        t = next(t for t in range(120) if idle("board/0", t)[-2:] == (0, 1))
        for approach, hand in ((1, "left_hand"), (-1, "right_hand")):
            motion = pit_board_operator.Motion(0, 0, 0, 0, 0, t)
            bones, board = pit_board_operator.pose(0, approach, motion)
            ear = bones["head"] @ (-approach * 0.165, 0, 0.114, 1)
            np.testing.assert_allclose(bones[hand][:, 3], ear, atol=1e-6)
            other, tray = pit_board_operator.pose(
                0, approach, motion._replace(elapsed=t + 4)
            )
            np.testing.assert_array_equal(board, tray)
            self.assertFalse(np.array_equal(bones["head"], other["head"]))
            # Card work takes over both the look and the working glove.
            motion = motion._replace(work=0.7, look=1)
            a, _ = pit_board_operator.pose(0, approach, motion)
            b, _ = pit_board_operator.pose(0, approach, motion._replace(elapsed=t + 4))
            for joint in a:
                np.testing.assert_array_equal(a[joint], b[joint])

    def test_scorers_write_at_different_paces_with_the_same_race_clock(self):
        def sample(first):
            bones = wall_people.pose(3, 13.4, "watch", 0, 0, first=first)
            dial = np.linalg.inv(bones["left_hand"]) @ bones["needle"]
            return bones["right_hand"][:3, 3], dial

        pens, dials = zip(*(sample(first) for first in range(7, 33, 2)), strict=True)
        self.assertGreater(np.ptp(pens, axis=0)[0], 0.08)
        for dial in dials:
            np.testing.assert_allclose(dial, dials[0], atol=1e-6)

    def test_grid_glances_leave_shared_bones_and_tools_alone(self):
        bones = {"head": rotation(), "right_hand": rotation(0.3)}
        job = (bones, ("starter",))
        a, kit = _waiting(job, "grid/7/starter", 3, 1)
        b, _ = _waiting(job, "grid/19/starter", 3, 1)
        self.assertFalse(np.array_equal(a["head"], b["head"]))
        np.testing.assert_array_equal(bones["head"], rotation())
        self.assertIs(a["right_hand"], bones["right_hand"])
        self.assertIs(kit, job[1])
        self.assertIs(_waiting(job, "grid/7/starter", 9, 0), job)
