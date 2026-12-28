"""Adelaide pit board operators, their printed cards and race-view binding."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce import pit_board_mesh
from downforce.adelaide import CIRCUIT, PIT_IN, PIT_OUT, cross_sections
from downforce.adelaide_ads import ART
from downforce.adelaide_event import Signals
from downforce.adelaide_grid import GridRace
from downforce.car_1989_mesh import GOLD, NAVY
from downforce.car_mesh import _PAINT
from downforce.classification import Classification
from downforce.pack import grid
from downforce.pit_board_data import Board
from downforce.pit_board_operator import pose
from downforce.pit_boards import PitBoards, _motion, station
from downforce.terrain import Terrain
from downforce.track import Track


def _letters(data):
    # Read the texture coordinates the GPU will actually sample.
    result = []
    for tile in data.reshape(-1, 6, 10):
        u, v, layer = tile[:, 6:9].mean(axis=0)
        sheet = -int(layer) - 1 - len(ART)
        result.append(pit_board_mesh._GLYPHS[sheet][int(v * 2) * 8 + int(u * 8)])
    return "".join(result)


class PitBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.terrain = Terrain(cls.track)
        cls.road, cls.normal, _ = cross_sections(cls.track)

    def wall(self, size=26, reverse=False):
        def mesh(data, *, dynamic=False):
            return (Mock(), Mock(), Mock()) if dynamic else (Mock(), Mock())

        gpu = SimpleNamespace(_mesh=mesh)
        return PitBoards(gpu, self.road, self.normal, self.terrain, size, reverse)

    def test_all_cars_have_separate_stations_clear_of_the_finish_official(self):
        for size in (2, 6, 26):
            wall = self.wall(size)
            spots = [station(n, size) for n in wall.numbers]
            self.assertEqual(len(spots), size)
            self.assertGreater(min(spots), PIT_IN)
            self.assertLess(max(spots), min(-2, PIT_OUT))
            self.assertGreater(min(np.diff(sorted(spots))), 3)
        self.assertEqual(self.wall(2).numbers, (7, 9))

    def test_hinge_follows_both_hands_and_message_faces_incoming_traffic(self):
        frame = pit_board_mesh.frame(NAVY, GOLD)
        for approach in (1, -1):
            for distance in range(-55, 110, 3):
                board = Board(7, 2, "1L", "1367M", 49, approach * distance, 8)
                motion, _ = _motion(board, np.eye(4), approach, 20)
                bones, model = pose(0, approach, motion)
                for side, name in ((-1, "left_hand"), (1, "right_hand")):
                    upper = side == -approach
                    if upper and motion.grasp < 1:
                        continue
                    hand = bones[name]
                    np.testing.assert_allclose(hand[:3, 2], model[:3, 2], atol=1e-6)
                    contact = hand[:3, 3] + 0.028 * hand[:3, 1]
                    z = pit_board_mesh.HAND_SPACING * (0.5 if upper else -0.5)
                    np.testing.assert_allclose(
                        contact, (model @ (0, 0, z, 1))[:3], atol=1e-6
                    )
                # The top of the guardrail is 70 cm above the step.
                xyz = frame[:, :3] @ model[:3, :3].T + model[:3, 3]
                self.assertGreater(xyz[:, 2].min(), 0.70)
            held, _ = _motion(replace(board, x=15 * approach), np.eye(4), approach, 20)
            _, model = pose(0, approach, held)
            tiles = pit_board_mesh.cards(7, 2, "1L", "1367M", 49, approach)
            # Reverse races use the opposite side of the same physical tray.
            outward = model[:3, :3] @ tiles[0, 3:6]
            self.assertGreater(approach * outward[0], 0.95)
            self.assertGreater(outward[1], 0)
            self.assertEqual(_letters(tiles), "07P02↑1L↓1367MLAPS49")
            self.assertTrue((tiles[:, 3] == approach).all())
            self.assertGreater(approach * (tiles[0, 1] - tiles[6, 1]), 0)

    def test_operator_works_on_lowered_trays_then_varies_the_hold(self):
        def sample(distance, elapsed=90, index=0):
            board = Board(7 + index, 2, "1L", "15M", 3, distance, 8)
            motion, _ = _motion(board, np.eye(4), 1, elapsed)
            return pose(index, 1, motion)

        rows = []
        for distance in (175, 141, 100):
            bones, model = sample(distance)
            self.assertGreater(model[2, 0], 0.9)  # Printed face points up.
            hand = np.linalg.inv(model) @ bones["left_hand"]
            self.assertGreater(hand[1, 3], 0.52)  # Past the extension bars.
            rows.append(hand[2, 3])
        np.testing.assert_allclose(rows, pit_board_mesh.ROWS[1:], atol=0.01)
        _, held = sample(15)
        np.testing.assert_array_equal(held, sample(15)[1])
        self.assertFalse(np.allclose(held, sample(15, elapsed=90.5)[1]))
        self.assertFalse(np.allclose(held, sample(15, index=1)[1]))
        self.assertGreater(held[2, 3] - model[2, 3], 0.18)
        self.assertGreater(sample(-52)[1][2, 0], 0.9)

    def test_finish_near_the_last_station_allows_the_board_to_come_down(self):
        board = Board(32, 4, "12M", "3M", 1, -14, 8)
        before, _ = _motion(board, np.eye(4), 1, 220)
        finished = replace(board, remaining=0, x=-16)
        after, _ = _motion(finished, np.eye(4), 1, 220.04, before)
        self.assertGreater(before.lift, after.lift)
        self.assertGreater(after.lift, 0)
        down, _ = _motion(replace(finished, x=-55), np.eye(4), 1, 221, after)
        self.assertEqual(down.lift, 0)
        self.assertEqual(down.grasp, 0)

    def test_correct_car_triggers_each_board_in_both_directions(self):
        board = Signals.sample(GridRace(self.track), 0).boards[0]
        for reverse in (False, True):
            wall = self.wall(reverse=reverse)
            post = wall.models[7]
            sign = wall.approach

            def reach(distance, lateral=8, elapsed=19, laps=1, *, post=post, sign=sign):
                x, y = (post @ (distance * sign, lateral, 0, 1))[:2]
                item = replace(board, x=x, y=y, remaining=laps)
                return _motion(item, post, sign, elapsed)[0].amount

            self.assertEqual(reach(105), 0)
            self.assertAlmostEqual(reach(85), 0.5, delta=0.001)
            self.assertEqual(reach(15), 1)
            self.assertAlmostEqual(reach(-9), 0.5, delta=0.001)
            self.assertEqual(reach(-22), 0)
            self.assertEqual(reach(15, lateral=-3), 0)  # in pit lane
            self.assertEqual(reach(15, elapsed=-1), 0)
            self.assertEqual(reach(15, laps=0), 0)

    def test_live_order_drives_the_cards_with_no_duplicate_upload_on_pause(self):
        race = GridRace(self.track)
        wall = self.wall()
        matrix = Mock()
        planes = np.zeros((6, 4))
        signals = Signals.sample(race, 360)
        state = wall.frame(signals, True, 0)
        self.assertEqual(len(state), 26)
        self.assertTrue(all(item.motion.amount == 0 for item in state.values()))
        wall.draw(matrix, planes, state, 1)
        person = state[7].person
        self.assertEqual(person.colours, (NAVY, GOLD))
        tiles = person.tiles[2]
        tiles.write.assert_not_called()
        for _ in range(2):
            wall.draw(matrix, planes, state, 0)
        tiles.write.assert_called_once()
        self.assertEqual(_letters(tiles.write.call_args.args[0]), "07P14↑8M↓8MLAPS3")
        race.progress[0] = race.progress[race.order[0]] + 15
        race._classify()
        race.timers[0].laps = 1
        race.elapsed = 90
        race.cars[0].x, race.cars[0].y = self.road[station(7, 26) - 15]
        updated = wall.frame(Signals.sample(race, 0), True, 0)
        wall.draw(matrix, planes, updated, 0)
        self.assertIs(updated[7].person, person)
        self.assertEqual(updated[7].motion.amount, 1)
        self.assertEqual(_letters(tiles.write.call_args.args[0]), "07P01↑--↓15MLAPS2")
        self.assertFalse(wall.frame(None, True, 0))

    def test_final_reading_survives_the_pass_culling_and_a_saved_view(self):
        wall = self.wall(2)
        matrix = Mock()
        planes = np.zeros((6, 4))

        def frame(elapsed, distance, position, ahead, behind, remaining):
            x, y = (wall.models[7] @ (distance * wall.approach, 8, 0, 1))[:2]
            board = Board(7, position, ahead, behind, remaining, x, y)
            return wall.frame(Signals(elapsed, False, (board,)), True, 0)

        working = frame(90, 145, 4, "50M", "2M", 3)
        self.assertEqual(frame(90.5, 110, 4, "45M", "6M", 3)[7].board, working[7].board)
        locked = frame(91, 99.5, 3, "24M", "38M", 3)
        self.assertEqual(locked[7].motion.lift, 0)
        person = locked[7].person
        tiles = person.tiles[2]
        culled = np.tile((0, 0, 0, -1), (6, 1))
        wall.draw(matrix, culled, locked, 0)
        tiles.write.assert_not_called()
        self.assertFalse(wall.frame(None, True, 0))

        def check_cards(state, expected):
            wall.draw(matrix, planes, state, 0)
            self.assertEqual(_letters(tiles.write.call_args.args[0]), expected)

        saved = "07P03↑24M↓38MLAPS3"
        for elapsed, distance, amount in ((92, 85, 0.5), (93, 15, 1), (94, -9, 0.5)):
            with self.subTest(distance=distance):
                state = frame(elapsed, distance, 2, "7M", "19M", 2)
                self.assertAlmostEqual(state[7].motion.amount, amount, delta=0.001)
                check_cards(state, saved)
        tiles.write.assert_called_once()

        frame(95, -25, 2, "7M", "19M", 2)
        frame(180, 145, 2, "10M", "19M", 2)
        # The next render sample skips the start of the lift.
        new = "07P01↑--↓5MLAPS2"
        check_cards(frame(181, 85, 1, "--", "5M", 2), new)
        held = frame(182, 15, 2, "9M", "12M", 1)
        check_cards(held, new)
        check_cards(locked, saved)
        check_cards(held, new)

        check_cards(frame(70, 15, 5, "20M", "4M", 3), "07P05↑20M↓4MLAPS3")

    def test_teammates_arriving_together_get_independent_boards(self):
        race = Classification(self.track, 5, grid(self.track))
        wall = self.wall(6)
        race.elapsed = 90
        for i, s in enumerate((-175, -182, -205, -215, -241, -249)):
            race.cars[i].x, race.cars[i].y = self.road[s]
            race.distance[i] = self.track.length + s
        race._sort()
        state = wall.frame(Signals.sample(race, 0), False, 2)
        self.assertEqual([n for n, item in state.items() if item.motion.amount], [7, 8])
        matrix = Mock()
        planes = np.zeros((6, 4))
        wall.draw(matrix, planes, state, 0)
        first, second = state[7].person, state[8].person
        self.assertEqual(first.colours[0], _PAINT[2])
        self.assertEqual(first.colours, second.colours)
        self.assertEqual(first.message, (7, 1, "--", "7M", 5))
        tiles = second.tiles[2]
        self.assertEqual(_letters(tiles.write.call_args.args[0]), "08P02↑7M↓23MLAPS5")
        race.retire(0)
        race.elapsed += 0.1
        signals = Signals.sample(race, 0)
        self.assertEqual(signals.boards[0].number, 8)
        self.assertEqual(signals.boards[0].position, 1)
        state = wall.frame(signals, False, 2)
        self.assertNotIn(7, state)
        self.assertIs(state[8].person, second)
        self.assertEqual(state[8].board.position, 2)
        wall.draw(matrix, planes, state, 0)
        tiles.write.assert_called_once()
