"""Frame-local attention for pit-side staff, with task contacts preserved."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce import wall_people, wall_standby
from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_event import Signals
from downforce.pit_board_data import Board
from downforce.pit_board_operator import pose as operator_pose
from downforce.pit_boards import PitBoards, _motion
from downforce.staff_attention import Cue
from downforce.terrain import Terrain
from downforce.track import Track
from downforce.wall_data import Reading
from downforce.wall_teams import WallTeams


class WallAttentionTests(unittest.TestCase):
    def test_retirement_acknowledgements_stagger_and_a_crash_interrupts_cheering(self):
        reacting = []
        for i in range(4):
            at_rest = wall_people.pose(i, 11, "watch", 0, 0)
            retirement = wall_people.pose(i, 11, "out", 0.25, 0)
            reacting.append(not np.array_equal(at_rest["head"], retirement["head"]))
        self.assertIn(True, reacting)
        self.assertIn(False, reacting)
        warning = Cue(0.2, -0.2, 1, 1)
        pose = wall_people.pose(0, 11, "pass", 1, 0, attention=warning)
        self.assertLess(pose["right_hand"][2, 3], 1.3)

    def test_engineer_turns_and_braces_with_a_hand_on_the_earpiece(self):
        def pose(cue):
            return wall_people.pose(1, 20, "radio", 1, 0, attention=cue)

        towards = pose(Cue(-1, -0.1, 1))
        away = pose(Cue(1, -0.1, 1))
        self.assertGreater(towards["head"][0, 1], 0.55)
        self.assertLess(away["head"][0, 1], -0.55)
        recoil = pose(Cue(1, -0.1, 1, 0.8, 0.7, 2))
        self.assertLess(recoil["torso"][1, 3], away["torso"][1, 3] - 0.025)
        other = pose(Cue(1, -0.1, 1, 0.8, 0.7, 0))
        self.assertFalse(np.allclose(recoil["torso"], other["torso"]))
        np.testing.assert_array_equal(recoil["right_hand"], away["right_hand"])
        np.testing.assert_array_equal(recoil["left_shoe"], away["left_shoe"])
        np.testing.assert_allclose(
            recoil["left_hand"][:, 3], recoil["head"] @ (-0.165, 0, 0.114, 1), atol=1e-6
        )
        np.testing.assert_allclose(
            recoil["wire"] @ (0, 0.18, 0, 1),
            recoil["head"] @ (*wall_people._CUP, 1),
            atol=1e-6,
        )

    def test_operator_and_standby_mechanics_keep_their_grips(self):
        cue = Cue(0.2, -0.4, 1, 1, 0.8, 3)
        for approach in (-1, 1):
            for distance in (15, 145):
                board = Board(7, 2, "1L", "50M", 5, approach * distance, 8)
                motion, _ = _motion(board, np.eye(4), approach, 20)
                rest, tray = operator_pose(0, approach, motion)
                braced, same = operator_pose(0, approach, motion, attention=cue)
                self.assertFalse(np.allclose(rest["head"], braced["head"]))
                np.testing.assert_array_equal(tray, same)
                for part in ("left_hand", "right_hand", "left_shoe", "right_shoe"):
                    np.testing.assert_array_equal(rest[part], braced[part])
        for carrier in (False, True):
            for age in (1.3, 3.9, 7):
                rest = wall_standby._motion(age, carrier)
                braced = wall_standby._motion(age, carrier, cue)
                self.assertFalse(np.allclose(rest["head"], braced["head"]))
                for part in (
                    "left_hand",
                    "right_hand",
                    "slick" if carrier else "wrench",
                ):
                    np.testing.assert_array_equal(rest[part], braced[part])

    def test_attention_is_visible_only_and_pose_is_reused_across_passes(self):
        def mesh(_, *, dynamic=False):
            return tuple(Mock() for _ in range(3 if dynamic else 2))

        track = Track(CIRCUIT)
        road, normal, _ = cross_sections(track)
        path = road, normal, Terrain(track)
        gpu = SimpleNamespace(_mesh=mesh)
        wall = WallTeams(gpu, 6, *path)
        boardwall = PitBoards(gpu, *path, 2, False)
        board = Board(7, 1, "--", "30M", 3, 0, 0)
        rows = tuple(Reading(n, n - 6, 1, None, "RACE", 20) for n in range(7, 13))
        signals = Signals(20, False, (board,), wall=rows)
        attention = Mock()
        attention.watch.return_value = Cue(1, -0.1, 1)
        matrix = Mock()
        culled = np.tile((0, 0, 0, -1), (6, 1))
        seen = np.zeros((6, 4))

        wall_frame = wall.frame(signals, 0, attention=attention)
        board_frame = boardwall.frame(signals, False, 0, attention=attention)
        wall.draw(matrix, culled, wall_frame, 0)
        boardwall.draw(matrix, culled, board_frame, 0)
        attention.watch.assert_not_called()
        with (
            patch.object(wall_people, "pose", wraps=wall_people.pose) as solve_wall,
            patch("downforce.pit_boards.pose", wraps=operator_pose) as solve_board,
        ):
            wall.draw(matrix, seen, wall_frame, 0)
            boardwall.draw(matrix, seen, board_frame, 0)
            watched = {
                c.args[0]: c.kwargs["number"] for c in attention.watch.call_args_list
            }
            self.assertEqual(len(watched), 13)
            self.assertEqual(watched["wall/7/1"], 7)
            self.assertEqual(watched["wall/7/2"], 8)
            self.assertIsNone(watched["wall/7/3"])
            self.assertEqual(watched["board/0"], 7)
            wall.draw(matrix, seen, wall_frame, 1)
            boardwall.draw(matrix, seen, board_frame, 1)
            self.assertEqual(solve_wall.call_count, 12)
            self.assertEqual(solve_board.call_count, 1)
            person = board_frame[7].person
            before = person.transforms.copy()
            neutral = boardwall.frame(signals, False, 0)
            boardwall.draw(matrix, seen, neutral, 0)
            self.assertNotEqual(before[1], person.transforms[1])
            boardwall.draw(matrix, seen, board_frame, 0)
            self.assertEqual(before, person.transforms)
