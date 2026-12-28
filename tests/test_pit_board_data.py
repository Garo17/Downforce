"""The signal crew reads the race's classification, regardless of camera."""

import pickle
import unittest

from downforce.adelaide import CIRCUIT
from downforce.adelaide_duel import pair
from downforce.adelaide_grid import GridRace
from downforce.classification import Classification
from downforce.neural import Road
from downforce.pack import grid
from downforce.pit_board_data import Board, sample
from downforce.race import Race
from downforce.track import Track


class PitBoardDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_grid_uses_live_adjacent_places_and_keeps_numbers_after_a_pass(self):
        race = GridRace(self.track)
        initial = sample(race)
        self.assertEqual(tuple(b.number for b in initial), tuple(range(7, 33)))
        self.assertEqual(
            initial[0], Board(7, 14, "8M", "8M", 3, race.cars[0].x, race.cars[0].y)
        )
        self.assertEqual(initial[2].ahead, "--")
        self.assertEqual(initial[race.order[-1]].behind, "--")
        for _ in range(240):
            race.step()
        self.assertEqual(initial, pickle.loads(pickle.dumps(initial)))
        self.assertNotEqual(initial[0].x, race.cars[0].x)
        leader, second, third = race.order[:3]
        race.progress[second] = race.progress[leader] + 1.3
        race._classify()
        boards = sample(race)
        self.assertEqual(boards[second].position, 1)
        self.assertEqual(boards[second].ahead, "--")
        self.assertEqual(boards[leader].ahead, "1M")
        self.assertEqual(boards[leader].behind, boards[third].ahead)
        self.assertEqual(
            boards[third].ahead, f"{race.progress[leader] - race.progress[third]:.0f}M"
        )

    def test_duel_uses_07_and_09_on_both_sides_of_a_lead_change(self):
        car, rival = pair(Road(self.track))[:2]
        race = Race(self.track, 2, car, rival)
        self.assertEqual(
            sample(race),
            (
                Board(7, 2, "14M", "--", 2, car.x, car.y),
                Board(9, 1, "--", "14M", 2, rival.x, rival.y),
            ),
        )
        car.x, car.y = self.track.route[-1]
        race._classify()
        first, second = sample(race)
        self.assertEqual((first.number, first.position, second.position), (7, 1, 2))
        self.assertEqual(first.behind, second.ahead)
        self.assertEqual(first.behind, f"{race.gap:.0f}M")

    def test_each_board_counts_down_only_as_its_driver_crosses(self):
        race = Classification(self.track, 3, grid(self.track))
        for gate in (*self.track.gates, self.track.gates[0]):
            x, y = gate.center
            dx, dy = gate.forward
            old = [(c.x, c.y) for c in race.cars]
            old[0] = x - dx * 0.1, y - dy * 0.1
            race.cars[0].x, race.cars[0].y = x + dx * 0.1, y + dy * 0.1
            self.assertEqual(sample(race)[0].remaining, 3)
            race.step(old)
        self.assertEqual([b.remaining for b in sample(race)], [2, 3, 3, 3, 3, 3])

    def test_retirements_invalid_laps_and_lapped_finishers(self):
        race = Classification(self.track, 5, grid(self.track))
        race.retire(1)
        race.timers[0].laps = 3
        race.distance[0] = self.track.length * 3
        race.timers[2].laps = 1
        race.distance[2] = self.track.length * 2 - 20
        race.timers[3].invalid = True
        boards = sample(race)
        self.assertEqual([b.number for b in boards], [7, 9, 10, 11, 12])
        self.assertEqual([b.position for b in boards], [1, 2, 3, 4, 5])
        self.assertEqual((boards[0].remaining, boards[1].remaining), (2, 4))
        self.assertEqual((boards[0].behind, boards[1].ahead), ("1L", "1L"))
        self.assertEqual(
            (boards[1].behind, boards[2].ahead, boards[2].behind), ("--", "--", "--")
        )
        race.timers[0].laps, race.timers[2].laps = 5, 4
        race.distance[0], race.distance[2] = (
            self.track.length * 5,
            self.track.length * 4,
        )
        race.winner = 0
        race.finish[0], race.finish[2] = 420, 428
        final = sample(race)
        self.assertEqual(
            (final[0].remaining, final[1].remaining, final[1].ahead), (0, 0, "1L")
        )
        self.assertEqual(final[-1].remaining, 1)

    def test_cool_down_distance_does_not_inflate_a_gap(self):
        race = GridRace(self.track)
        a, b = race.order[:2]
        race.timers[a].laps = race.laps
        race.finish[a] = 250.0
        race.progress[a] = race.distance * race.laps + 340
        race.timers[b].laps = race.laps - 1
        race.progress[b] = race.distance * race.laps - 27
        boards = sample(race)
        self.assertEqual((boards[a].remaining, boards[b].remaining), (0, 1))
        self.assertEqual((boards[a].behind, boards[b].ahead), ("27M", "27M"))
        race.finish[b] = 250.5
        race.timers[b].laps += 1
        boards = sample(race)
        self.assertEqual((boards[a].behind, boards[b].ahead), ("--", "--"))
