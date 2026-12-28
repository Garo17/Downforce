"""Race-control geometry and pass selection without an OpenGL context."""

import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.flag_signals import FlagSignals, _double_yellow, _sc_board
from downforce.marshal_mesh import (
    ELBOW,
    MOTION,
    marshal,
    signal_arm,
    signalling_arm,
    signalling_body,
)
from downforce.race_control import POSTS
from downforce.storm import Conditions
from tests.test_marshal_mesh import _check_mesh


def _mesh(data, *, dynamic=False):
    views = tuple(SimpleNamespace(data=data, render=Mock()) for _ in range(2))
    return (*views, Mock()) if dynamic else views


class FlagSignalTests(unittest.TestCase):
    def test_crosswind_keeps_the_pair_separated_and_the_safety_board_clear(self):
        signals = FlagSignals(SimpleNamespace(_mesh=_mesh))
        posts = dict.fromkeys((0, 133), np.eye(4, dtype="f4").tobytes())
        states = {0: "safety", 133: "double"}
        for direction in (-1, 1):
            for tick in range(MOTION):
                now = tick / 60
                sheets = signals.sample(
                    now,
                    dict.fromkeys(posts, tick),
                    states,
                    posts,
                    Conditions(now, cloud_wind=(direction, 0)),
                    (),
                )
                arm = signalling_body(0, tick) @ signalling_arm(0, tick, True)
                points = sheets[0][:, :3] @ arm[:3, :3].T + arm[:3, 3]
                self.assertGreater(points[:, 2].min(), 1.03)
                upper = signalling_body(1, tick, True)
                pair = sheets[133][:, :3] @ upper[:3, :3].T + upper[:3, 3]
                high, low = np.split(pair, 2)
                self.assertLess(high[:, 0].max(), 0)
                self.assertGreater(low[:, 0].min(), 0)
                self.assertGreater(high[:, 2].mean() - low[:, 2].mean(), 0.70)
                self.assertGreater(pair[pair[:, 1] < 1.68, 2].min(), 0.75)

    def test_both_strokes_are_visible_and_join_their_elbows_throughout(self):
        heights = []
        for tick in range(MOTION):
            data = _double_yellow(tick)
            _check_mesh(self, data)
            self.assertGreater(data[:, 2].min(), 0)
            radius = np.linalg.norm(data[:, :3] - (0, 0, 1.4), axis=1)
            self.assertLess(radius.max(), 3)
            flags = []
            for sign, arm in zip((1, -1), np.split(data, 2)):
                elbow = np.multiply(ELBOW, (sign, 1, 1))
                self.assertLess(np.linalg.norm(arm[:, :3] - elbow, axis=1).min(), 0.073)
                yellow = arm[(arm[:, 6] > 1) & (arm[:, 7] > 1)]
                self.assertGreater(len(yellow), 0)
                self.assertTrue((sign * yellow[:, 0] > 0).all())
                self.assertGreater(yellow[yellow[:, 1] < 1.68, 2].min(), 0.75)
                flags.append(yellow[:, 2].mean())
            self.assertGreater(flags[0] - flags[1], 0.70)
            heights.append(flags)
        self.assertTrue((np.ptp(heights, axis=0) > 0.3).all())
        np.testing.assert_allclose(_double_yellow(0), _double_yellow(MOTION), atol=1e-6)

    def test_two_handed_pose_replaces_the_resting_arm_at_every_post(self):
        signals = FlagSignals(SimpleNamespace(_mesh=_mesh))
        for index, side in enumerate((1, *POSTS.values())):
            body, head = marshal(index, side)
            pair = signals.prepare(index, side)
            self.assertLess(len(pair[0].data), len(body) + len(head))
            np.testing.assert_array_equal(pair[0].data[-len(head) :], head)
            post = np.eye(4, dtype="f4").tobytes()
            sheet = signals.sample(
                1, {0: 3}, {0: "double"}, {0: post}, None, (), side < 0
            )[0]
            _check_mesh(self, sheet)
            self.assertEqual(len(sheet), 2 * len(signals.high[3]))
            for layer in (0, 1):
                signals.draw(
                    "double",
                    MOTION + 3,
                    layer,
                    index == 0,
                    index=index,
                    approach=side,
                    sheet=sheet,
                )
                pair[layer].render.assert_called_once_with()
                count = signals.double_count
                wave = signals.double[side][layer]
                wave.render.assert_called_with(vertices=count, first=3 * count)
                high = wave.data[3 * count : 3 * count + count // 2]
                self.assertTrue((side * high[:, 0] > 0).all())
                signals.arm[layer].render.assert_not_called()

    def test_red_and_green_keep_the_same_wave_at_the_line_and_on_course(self):
        signals = FlagSignals(SimpleNamespace(_mesh=_mesh))
        for state, channel in (("green", 7), ("red", 6)):
            for layer in (0, 1):
                for finish, tick in ((False, 19), (True, 54)):
                    sheet = signals.templates[state][tick]
                    signals.draw(state, tick, layer, finish, sheet=sheet)
                    mesh = signals.arm[layer]
                    count = signals.arm_count
                    mesh.render.assert_called_with(vertices=count, first=tick * count)
                    stream, uploaded = signals.streams[0]
                    self.assertIs(uploaded, sheet)
                    stream[layer].render.assert_called_with(vertices=len(sheet))
                    parts = [mesh.data.reshape(MOTION, count, 10)[tick], sheet]
                    original = signal_arm(math.tau * tick / MOTION)
                    np.testing.assert_array_equal(
                        np.vstack(parts)[:, :6], original[:, :6]
                    )
                    self.assertTrue((parts[1][:, channel] > 1).all())
                for board in signals.boards.values():
                    board[layer].render.assert_not_called()

    def test_safety_car_adds_a_board_to_a_single_yellow_in_both_directions(self):
        signals = FlagSignals(SimpleNamespace(_mesh=_mesh))
        for finish, approach in signals.boards:
            board = _sc_board(finish, approach)
            _check_mesh(self, board)
            self.assertLess(np.linalg.norm(board[:, :3] - (0, 0, 1.4), axis=1).max(), 3)
            for layer in (0, 1):
                sheet = signals.templates["safety"][0]
                signals.draw("safety", 0, layer, finish, approach=approach, sheet=sheet)
                signals.boards[finish, approach][layer].render.assert_called_once_with()
                stream, uploaded = signals.streams[0]
                stream[layer].render.assert_called_with(vertices=len(sheet))
                self.assertTrue((uploaded[:, 6:8] > 1).all())
                self.assertGreater(uploaded[uploaded[:, 1] < 1.68, 2].min(), 0.75)
