"""Race classification at the grid, checkpoints and finish line."""

import unittest
from pathlib import Path

from downforce.race import Race
from downforce.track import Track
from downforce.vehicle import Car


def offset(gate, metres, across=0):
    x, y = gate.center
    dx, dy = gate.forward
    return x + dx * metres - dy * across, y + dy * metres + dx * across


class RaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(
            Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png"
        )

    def setUp(self):
        self.line = self.track.gates[0]
        self.player = Car(*offset(self.line, -7, -1.7), 0)
        self.rival = Car(*offset(self.line, -3, 1.7), 0)
        self.race = Race(self.track, 1, self.player, self.rival)

    def move(self, player=None, rival=None, dt=1.0):
        old = [(car.x, car.y) for car in (self.player, self.rival)]
        if player is not None:
            self.player.x, self.player.y = player
        if rival is not None:
            self.rival.x, self.rival.y = rival
        return self.race.step(*old, dt)

    def cross(self, who, gate_id, reverse=False):
        gate = self.track.gates[gate_id]
        car = (self.player, self.rival)[who]
        delta = -1 if reverse else 1
        car.x, car.y = offset(gate, -delta)
        end = [None, None]
        end[who] = offset(gate, delta)
        return self.move(*end)[who]

    def checkpoints(self, who):
        for gate_id in range(1, len(self.track.gates)):
            self.cross(who, gate_id)

    def test_grid_and_independent_starts(self):
        self.assertEqual(self.race.leader, 1)
        self.assertAlmostEqual(self.race.gap, -4, delta=0.01)
        self.assertEqual(self.move(offset(self.line, 1, -1.7)), ("start", None))
        self.assertEqual(self.race.leader, 0)
        self.assertAlmostEqual(self.race.gap, 4, delta=0.01)
        self.assertEqual(self.race.elapsed, 1)
        self.assertAlmostEqual(self.race.timers[0].elapsed, 0.125)
        self.assertFalse(self.race.timers[1].active)
        self.assertEqual(self.move(rival=offset(self.line, 2, 1.7)), (None, "start"))
        self.assertAlmostEqual(self.race.gap, -1, delta=0.01)
        self.assertEqual(self.race.leader, 1)
        self.assertIsNone(self.race.winner)

    def test_continuous_reversed_circuit_has_no_gap_jump_at_gates(self):
        track = Track(self.track.path.with_name("Mizuki.png"))
        track.set_start(*track.route[0], reverse=True)
        self.player = Car(*track.spawn)
        self.rival = Car(*track.spawn)
        self.race = Race(track, 1, self.player, self.rival)
        route = track.route
        self.assertEqual(self.move(route[0], route[0]), ("start", "start"))
        # Keep the rival exactly one centreline sample behind until the flag.
        for previous, current in zip(route, route[1:] + route[:1]):
            self.move(current, previous, dt=0.05)
            self.assertAlmostEqual(self.race.gap, 1.0, delta=0.1)
            self.assertEqual(self.race.leader, 0)
        self.move(rival=route[0], dt=0.05)
        self.assertEqual(self.race.winner, 0)
        self.assertAlmostEqual(self.race.finish[1] - self.race.finish[0], 0.05)

    def test_projection_is_limited_to_earned_sector(self):
        self.cross(0, 0)
        self.cross(1, 0)
        # A nearby road across the infield cannot jump the car half a lap.
        self.player.x, self.player.y = self.track.route[len(self.track.route) // 2]
        self.move()
        self.assertLess(self.race.gap, self.track.length / len(self.track.gates) + 1)
        self.cross(1, 1)
        self.assertEqual(self.race.leader, 1)

    def test_two_laps_and_lapping_a_rival(self):
        self.race = Race(self.track, 2, self.player, self.rival)
        self.cross(1, 0)
        self.cross(0, 0)
        self.checkpoints(0)
        self.assertEqual(self.cross(0, 0), "best")
        self.assertAlmostEqual(self.race.gap, self.track.length)
        self.assertIsNone(self.race.winner)
        self.checkpoints(0)
        self.assertEqual(self.cross(0, 0), "lap")
        self.assertEqual(self.race.winner, 0)
        self.assertEqual(self.race.timers[0].laps, 2)
        self.assertIsNone(self.race.finish[1])

    def test_missed_gate_and_wrong_direction_require_a_new_attempt(self):
        self.cross(0, 0)
        self.cross(1, 0)
        self.cross(1, 1)
        self.assertEqual(self.cross(0, 2), "invalid")
        self.assertLess(self.race.gap, 0)
        self.assertEqual(self.cross(0, 0), "start")
        self.checkpoints(0)
        self.assertEqual(self.cross(0, 0, reverse=True), "invalid")
        self.assertEqual(self.race.finish, [None, None])
        self.assertIsNone(self.race.winner)
        self.assertEqual(self.cross(0, 0), "start")
        self.checkpoints(0)
        self.assertEqual(self.cross(0, 0), "best")
        self.assertEqual(self.race.winner, 0)
        self.assertEqual(self.race.timers[0].laps, 1)

    def test_same_step_photo_finish_uses_crossing_fraction(self):
        for who in (0, 1):
            self.cross(who, 0)
            self.checkpoints(who)
        before = self.race.elapsed
        self.player.x, self.player.y = offset(self.line, -0.75, -1.7)
        self.rival.x, self.rival.y = offset(self.line, -0.25, 1.7)
        events = self.move(
            offset(self.line, 0.25, -1.7), offset(self.line, 0.75, 1.7), dt=0.1
        )
        self.assertEqual(events, ("best", "best"))
        self.assertAlmostEqual(self.race.finish[0], before + 0.075)
        self.assertAlmostEqual(self.race.finish[1], before + 0.025)
        self.assertEqual(self.race.winner, 1)
        self.assertEqual(self.race.leader, 1)
        self.assertEqual(self.move(dt=5), (None, None))
        self.assertAlmostEqual(self.race.elapsed, before + 0.075)

    def test_rival_can_finish_first_while_player_continues(self):
        self.cross(1, 0)
        self.checkpoints(1)
        self.cross(1, 0)
        finish = self.race.finish[1]
        self.assertEqual(self.race.winner, 1)
        self.assertIsNone(self.race.finish[0])
        self.assertIsNone(self.cross(1, 0, reverse=True))
        self.assertFalse(self.race.timers[1].invalid)
        self.cross(0, 0)
        self.checkpoints(0)
        self.assertLess(self.race.gap, 0)
        self.cross(0, 0)
        self.assertEqual(self.race.finish[1], finish)
        self.assertGreater(self.race.finish[0], finish)
        self.assertEqual(self.race.winner, 1)
        self.assertEqual(self.race.leader, 1)
