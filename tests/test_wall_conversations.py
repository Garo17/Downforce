"""Pit wall exchanges keep race duties, footwear and tools in place."""

import unittest
from itertools import product
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from downforce import wall_people, wall_teams
from downforce.constructors_1989 import TEAMS
from downforce.staff_attention import Cue
from downforce.staff_conversation import Gesture
from downforce.wall_data import Reading


class WallConversationTests(unittest.TestCase):
    def test_station_pairs_neighbours_and_yields_to_either_workers_duty(self):
        def mesh(_, *, dynamic=False):
            return tuple(Mock() for _ in range(3 if dynamic else 2))

        station = wall_teams._Station(
            SimpleNamespace(_mesh=mesh), TEAMS[0], 7, np.eye(4)
        )
        pair = tuple(Reading(n, n - 6, 1, None, "RACE", 20) for n in (7, 8))
        attention = Mock()
        attention.watch.return_value = Cue()
        matrix = Mock()
        watch = ("watch", 0, 0)
        radio = ("radio", 1, 0)
        cues = (watch, radio, watch, watch)
        speaker = Gesture(yaw=-0.85, weight=1, speech=0.8)
        listener = Gesture(yaw=1.22, weight=1)

        with (
            patch.object(
                wall_teams, "exchange", return_value=(speaker, listener)
            ) as say,
            patch.object(wall_people, "pose", wraps=wall_people.pose) as solve,
        ):
            station.draw(matrix, 0, 24, pair, (watch,) * 4, None)
            say.assert_not_called()
            solve.reset_mock()
            station.draw(matrix, 0, 24, pair, cues, attention)
            say.assert_called_once()
            args, kwargs = say.call_args
            self.assertEqual(args[:3], ("wall/7/2-3", 24, attention))
            np.testing.assert_array_equal(args[3], station.staff[2][0])
            np.testing.assert_array_equal(args[4], station.staff[3][0])
            self.assertEqual(
                kwargs, {"numbers": (8, None), "point_hands": (True, False)}
            )
            self.assertEqual(
                [call.kwargs["gesture"] for call in solve.call_args_list],
                [Gesture(), Gesture(), speaker, listener],
            )
            station.draw(matrix, 1, 24, pair, cues, attention)
            self.assertEqual(solve.call_count, 4)
            say.return_value = (Gesture(), Gesture())
            station.draw(matrix, 1, 24, pair, cues, attention)
            self.assertEqual(solve.call_count, 8)

    def test_pointing_and_listening_turn_towards_the_intended_bearing(self):
        now = 20.1
        gesture = Gesture(yaw=0.65, pitch=-0.15, weight=1, point=1, hand=-1)
        rest = wall_people.pose(1, now, "watch", 0, 0)
        speaker = wall_people.pose(1, now, "watch", 0, 0, gesture=gesture)
        self.assertLess(speaker["head"][0, 1], -0.5)
        self.assertLess(speaker["left_hand"][0, 1], -0.5)
        self.assertGreater(speaker["left_hand"][2, 3], 1.55)
        self.assertGreater(speaker["torso"][1, 0], rest["torso"][1, 0] + 0.12)
        np.testing.assert_array_equal(rest["right_hand"], speaker["right_hand"])
        listener = wall_people.pose(
            0, now, "watch", 0, 0, gesture=Gesture(yaw=-1.22, weight=1)
        )
        self.assertGreater(listener["head"][0, 1], 0.85)
        for pose in (speaker, listener):
            for side in ("left_", "right_"):
                np.testing.assert_array_equal(rest[side + "shoe"], pose[side + "shoe"])
            np.testing.assert_allclose(
                pose["wire"] @ (0, 0.18, 0, 1),
                pose["head"] @ (*wall_people._CUP, 1),
                atol=1e-6,
            )

    def test_timekeeper_can_turn_with_stopwatch_and_pen_contacts_held(self):
        now = 45.2
        rest = wall_people.pose(3, now, "watch", 0, 0)
        reply = wall_people.pose(
            3, now, "watch", 0, 0, gesture=Gesture(yaw=1.22, weight=1, speech=0.8)
        )
        self.assertLess(reply["head"][0, 1], -0.85)
        for part in ("left_hand", "right_hand", "needle"):
            np.testing.assert_array_equal(rest[part], reply[part])

    def test_duties_and_emergencies_take_priority_over_an_exchange(self):
        gesture = Gesture(yaw=0.8, weight=1, speech=1, point=1)
        for action in ("radio", "approach", "box", "out", "pass", "win", "watch"):
            cue = Cue(weight=1, alert=1) if action == "watch" else None
            rest = wall_people.pose(1, 8, action, 1.2, -0.6, attention=cue)
            during = wall_people.pose(
                1, 8, action, 1.2, -0.6, attention=cue, gesture=gesture
            )
            for part in rest:
                np.testing.assert_array_equal(rest[part], during[part])

    def test_point_sweep_stays_clear_of_the_desk_and_adjacent_monitor(self):
        parts = ("left_hand", "right_hand", "left_forearm", "right_forearm")
        for index in (1, 2):
            kit = wall_people.rig(TEAMS[0], index)
            for side, yaw, amount in product((-1, 1), (-1, 0, 1), (0.3, 0.6, 1)):
                gesture = Gesture(
                    yaw=yaw, pitch=-0.26, weight=1, point=amount, hand=side
                )
                pose = wall_people.pose(index, 20.1, "watch", 0, 0, gesture=gesture)
                prefix = "left_" if side < 0 else "right_"
                self.assertGreater(side * pose[prefix + "forearm"][0, 3], 0.08)
                for part in parts:
                    model = pose[part]
                    x, y, z = (kit[part][:, :3] @ model[:3, :3].T + model[:3, 3]).T
                    self.assertAlmostEqual(np.linalg.det(model), 1, places=5)
                    self.assertLess(max(abs(x)), 0.625)
                    self.assertFalse(((y > 0.04) & (z < 1)).any())
                    self.assertFalse(
                        ((abs(x) < 0.345) & (y > 0.255) & (z < 1.47) & (z > 1.14)).any()
                    )
