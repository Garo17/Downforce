"""GP timing, split displays, running order and chequered flag."""

import unittest
from pathlib import Path

from downforce.classification import DT, Classification
from downforce.track import Track
from downforce.vehicle import Car


class ClassificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(
            Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png"
        )

    def setUp(self):
        self.cars = [Car(*self.track.route[-5 - 4 * i], 0) for i in range(6)]
        self.race = Classification(self.track, 2, self.cars)

    def positions(self):
        return [(car.x, car.y) for car in self.cars]

    def wait(self, ticks):
        old = self.positions()
        for _ in range(ticks):
            self.race.step(old)

    def cross(self, gate, cars, fractions=None, reverse=False):
        """Move across a gate at specified fractions of the same simulation step."""
        line = self.track.gates[gate]
        dx, dy = line.forward
        x, y = line.center
        old = self.positions()
        for i in cars:
            t = fractions[i] if fractions else 0.5
            d = -0.25 if reverse else 0.25
            old[i] = x - dx * d * t, y - dy * d * t
            self.cars[i].x = x + dx * d * (1 - t)
            self.cars[i].y = y + dy * d * (1 - t)
        return self.race.step(old)

    def checkpoints(self, cars):
        for gate in range(1, len(self.track.gates)):
            self.cross(gate, cars)

    def test_grid_running_order_and_time_interval(self):
        race = self.race
        self.assertEqual(race.order, list(range(6)))
        self.assertEqual(race.gap(0), "LEADER")
        self.assertEqual(race.gap(1), "--")
        self.assertTrue(all(d < 0 for d in race.distance))
        self.assertEqual(self.cross(0, [3], {3: 1})[3], "start")
        self.assertEqual(race.order[0], 3)
        self.wait(118)
        self.cross(1, [3])
        self.cross(0, [0], {0: 1})
        self.assertEqual(race.gap(0), "+1.00")
        self.assertEqual(race.gap(3), "LEADER")

    def test_invalid_and_reverse_restore_previous_lap_sectors(self):
        race = self.race
        self.cross(0, [1])
        self.checkpoints([1])
        self.assertEqual(self.cross(0, [1])[1], "best")
        last = race.sectors[1].copy()
        self.assertTrue(all(split > 0 for split in last))
        self.assertAlmostEqual(sum(last), race.timers[1].last)

        self.wait(8)
        first = round(len(self.track.gates) / 3)
        for gate in range(1, first + 1):
            self.cross(gate, [1])
        self.assertGreater(race.sectors[1][0], last[0])
        self.assertEqual(race.sectors[1][1:], last[1:])
        self.assertEqual(self.cross(first + 2, [1])[1], "invalid")
        self.assertEqual(race.sectors[1], last)
        self.assertAlmostEqual(race.distance[1], self.track.length)
        self.cross(0, [1])
        self.checkpoints([1])
        self.assertEqual(self.cross(0, [1], reverse=True)[1], "invalid")
        self.assertIsNone(race.winner)
        self.assertEqual(race.sectors[1], last)
        self.assertEqual(race.timers[1].laps, 1)
        self.cross(0, [1])
        self.checkpoints([1])
        self.cross(0, [1])
        self.assertEqual(race.winner, 1)
        self.assertAlmostEqual(sum(race.sectors[1]), race.timers[1].last)

    def test_same_tick_flag_finishes_lapped_car_only_after_winner(self):
        race = self.race
        for i in (4, 5):
            race.retire(i)
        self.cross(0, race.active)
        self.checkpoints(race.active)
        self.cross(0, [0, 1])
        self.checkpoints([0, 1])
        before = race.elapsed
        # 2 gets through before the flag. 3 is waved through just after 1
        # wins, but ranks behind the later full-distance finisher 0.
        self.cross(0, [0, 1, 2, 3], [0.90, 0.40, 0.10, 0.55])
        self.assertEqual(race.winner, 1)
        self.assertAlmostEqual(race.finish[1], before + 0.40 * DT)
        self.assertAlmostEqual(race.finish[0], before + 0.90 * DT)
        self.assertAlmostEqual(race.finish[3], before + 0.55 * DT)
        self.assertIsNone(race.finish[2])
        self.assertEqual(list(race.active), [2])
        self.assertFalse(race.done)
        self.assertEqual(race.gap(3), "+1 LAP")
        self.checkpoints([2])
        self.cross(0, [2])
        self.assertTrue(race.done)
        self.assertEqual(race.order, [1, 0, 2, 3, 4, 5])
        self.assertAlmostEqual(race.elapsed, race.finish[2])
        self.assertEqual(race.gap(2), f"+{race.finish[2] - race.finish[1]:.2f}")
        final = race.elapsed
        self.assertEqual(self.cross(0, [1], reverse=True), [None] * 6)
        self.assertEqual(race.elapsed, final)
        self.assertFalse(race.timers[1].invalid)

    def test_invalid_car_cannot_claim_a_finish_without_a_valid_lap(self):
        race = self.race
        self.cross(0, [2, 5])
        for _ in range(2):
            self.checkpoints([5])
            self.cross(0, [5])
        self.assertEqual(race.gap(2), "+1 LAP")
        self.assertEqual(self.cross(2, [2])[2], "invalid")
        self.cross(0, [2])
        self.assertIn(2, race.active)
        self.assertIsNone(race.finish[2])
        self.checkpoints([2])
        self.cross(0, [2])
        self.assertNotIn(2, race.active)
        self.assertEqual(race.gap(2), "+1 LAP")
        race.retire(5)
        self.assertEqual(race.gap(5), "LEADER")

    def test_retirements_and_time_limit_freeze_outstanding_cars(self):
        race = self.race
        self.cross(0, [2])
        self.cross(1, [2])
        race.retire(2)
        race.retire(2)
        self.assertEqual(race.gap(2), "OUT")
        self.assertEqual(race.order[-1], 2)
        self.assertNotIn(2, race.active)
        old_distance = race.distance[2]
        self.assertIsNone(self.cross(2, [2])[2])
        self.assertEqual(race.distance[2], old_distance)
        for i in (0, 1, 3, 4):
            race.retire(i)
        self.wait(round((self.track.length / 6 + 61) / DT))
        self.assertTrue(race.done)
        self.assertEqual(race.retired, set(range(6)))
        self.assertIsNone(race.winner)
        self.assertEqual(race.finish, [None] * 6)

    def test_continuous_six_car_laps_with_staggered_finishes(self):
        t = self.track
        n = len(t.route)
        race = self.race
        for step in range(2 * n + 6):
            old = self.positions()
            for i in race.active:
                if step >= i:
                    self.cars[i].x, self.cars[i].y = t.route[(step - i) % n]
            race.step(old)
            self.assertEqual(race.order, list(range(6)))
        self.assertTrue(race.done)
        self.assertEqual(race.winner, 0)
        for i, timer in enumerate(race.timers):
            self.assertEqual(timer.laps, 2)
            self.assertAlmostEqual(timer.last, n * DT)
            self.assertAlmostEqual(sum(race.sectors[i]), timer.last)
            self.assertAlmostEqual(race.finish[i], (2 * n + i + 1) * DT)
            self.assertAlmostEqual(race.distance[i], 2 * t.length)
