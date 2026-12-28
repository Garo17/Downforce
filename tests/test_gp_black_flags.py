"""Individual race-control orders in the six-car Grand Prix."""

import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from downforce.adelaide_lane import BOXES, DECISION
from downforce.championship import Season
from downforce.grand_prix import GrandPrix
from downforce.officiating import STRIKE_LIMIT
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, EXIT, Stop
from downforce.track import Track

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


class BlackFlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.goldstone = Practice(Track(CIRCUITS / "Goldstone.png"))
        cls.adelaide = Practice(Track(CIRCUITS / "Adelaide_1995.json"))

    def race(self, laps=5, *, human=None, adelaide=False):
        practice = self.adelaide if adelaide else self.goldstone
        return GrandPrix(practice, laps, 1968, reliability="off", order=range(6), human=human)

    def cross_line(self, gp, *cars, lap_time=20.0, incomplete=False):
        """Drive a marked car through the final gate of an attempted lap."""
        gate = gp.track.gates[0]
        x, y = gate.center
        dx, dy = gate.forward
        for rank, i in enumerate(cars):
            car, timer = gp.cars[i], gp.race.timers[i]
            metres = 0.25 + 0.25 * rank
            car.x, car.y = x - dx * metres, y - dy * metres
            timer.active, timer.next_gate, timer.elapsed = True, int(incomplete), lap_time
            count = len(gp.track.gates)
            for j in range(timer.next_gate or count):
                gp.race._stamps[i][timer.laps * count + j] = gp.race.elapsed - lap_time + j

        def move(*args, **kwargs):
            for i in cars:
                car = gp.cars[i]
                car.x += dx
                car.y += dy
            return ()

        with patch.object(gp.pack, "step", move):
            gp.step()

    def drive_straight(self, gp, metres_per_tick, ticks, *, collisions=()):
        """Supply controlled physics on Goldstone's home straight."""
        car = gp.cars[0]
        driver = gp.pack.drivers[0]

        def move(running, *args, **kwargs):
            if 0 in running:
                car.x += metres_per_tick
                car.vx, car.vy = 120 * metres_per_tick, 0
                driver.locate(car)
            return collisions

        with patch.object(gp.pack, "step", move):
            for _ in range(ticks):
                gp.step()

    def test_sustained_wrong_way_travel_issues_an_order_after_resuming(self):
        gp = self.race(1, human=0)
        gp.countdown = 0
        gp.auto_pause = True
        self.drive_straight(gp, -0.4, 80)

        self.assertEqual(gp.officiating.strikes[0], 1)
        self.assertFalse(gp.black_flags)
        self.assertFalse(gp.alert)
        self.assertEqual(sum("Wrong-way driving" in row[1] for row in gp.board), 1)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restored = self.race(1, human=0)
        restore(restored, saved)
        self.assertEqual(snapshot(restored), saved)

        for run in (gp, restored):
            self.drive_straight(run, -0.4, 35)
            self.assertIn(0, run.black_flags)
            self.assertTrue(run.alert)
            self.assertFalse(run.black_flag(0))
            self.assertIn("Black flag. Return to the pits.", run.board[0][1])
            self.assertIn("Sustained wrong-way driving", run.board[1][1])
            self.cross_line(run, 0, 1)
            self.assertEqual(run.race.winner, 1)
            self.assertIsNone(run.race.finish[0])
            self.assertEqual(run.reasons[0], "Disqualified")
        self.assertEqual(snapshot(gp), snapshot(restored))

    def test_each_missed_checkpoint_attempt_is_one_strike_and_legacy_save_starts_clear(self):
        gp = self.race(human=0)
        gp.countdown = 0
        self.cross_line(gp, 0, incomplete=True)
        self.drive_straight(gp, 0, 5)
        self.assertEqual(gp.officiating.strikes[0], 1)
        self.assertNotIn(0, gp.black_flags)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))

        resumed = self.race(human=0)
        restore(resumed, saved)
        legacy = self.race(human=0)
        restore(legacy, {key: value for key, value in saved.items() if key != "officiating"})
        self.assertEqual(legacy.officiating.strikes[0], 0)
        for expected in range(2, STRIKE_LIMIT + 1):
            self.cross_line(resumed, 0, incomplete=True)
            self.assertEqual(resumed.officiating.strikes[0], expected)
            self.assertEqual(0 in resumed.black_flags, expected == STRIKE_LIMIT)
        self.assertTrue(any(i == 0 and "Black flag. Missed checkpoint" in reason
                            for _, i, reason in resumed.reliability.log))
        self.assertEqual(resumed.black_flags[0].missed_entries, 0)
        self.cross_line(resumed, 0, incomplete=True)
        self.assertEqual(resumed.black_flags[0].missed_entries, 1)

    def test_recovery_forward_motion_separates_wrong_way_incidents(self):
        gp = self.race(human=0)
        gp.countdown = 0
        for expected in range(1, STRIKE_LIMIT + 1):
            self.drive_straight(gp, -0.4, 40)
            self.assertEqual(gp.officiating.strikes[0], expected)
            self.assertEqual(0 in gp.black_flags, expected == STRIKE_LIMIT)
            self.drive_straight(gp, 0.4, 15)

    def test_slow_manoeuvring_and_contact_displacement_do_not_count_as_wrong_way_driving(self):
        gp = self.race(human=0)
        gp.countdown = 0
        self.drive_straight(gp, -0.06, 260)
        self.drive_straight(gp, -0.4, 40, collisions=((0, 1),))
        self.assertEqual(gp.officiating.wrong_way[0], 0)
        self.assertEqual(gp.officiating.strikes[0], 0)
        self.assertFalse(gp.black_flags)

    def test_guided_pit_movement_is_exempt_including_the_merge_tick(self):
        gp = self.race(human=0)
        gp.countdown = 0
        gp.pits._arrive(0, Stop(1, None, 0))

        def merge():
            gp.cars[0].x -= 1
            gp.pits.visits[0] = None

        with patch.object(gp.pits, "tick", merge):
            self.drive_straight(gp, 0, 1)
        self.assertEqual(gp.officiating.wrong_way[0], 0)
        self.assertFalse(gp.black_flags)

    def test_checkpoint_rejects_inconsistent_officiating_without_mutation(self):
        gp = self.race(human=0)
        gp.countdown = 0
        self.drive_straight(gp, -0.4, 40)
        saved = snapshot(gp)
        saved["officiating"][0][2] = False

        target = self.race(human=0)
        before = snapshot(target)
        with self.assertRaises(ValueError):
            restore(target, saved)
        self.assertEqual(snapshot(target), before)

    def test_human_ignores_three_pit_opportunities(self):
        gp = self.race(human=0)
        self.assertFalse(gp.black_flag(0))
        gp.countdown = 0
        gp.auto_pause = True
        self.assertFalse(gp.black_flag(True))
        self.assertTrue(gp.black_flag(0))
        self.assertFalse(gp.black_flag(0))
        self.assertTrue(gp.alert)
        self.assertIn("07  Black flag", gp.board[0][1])

        for misses in (1, 2):
            self.cross_line(gp, 0)
            self.assertEqual(gp.black_flags[0].missed_entries, misses)
            self.assertIn(0, gp.race.active)
        self.cross_line(gp, 0)

        self.assertEqual(gp.reasons[0], "Disqualified")
        self.assertEqual(gp.race.retired, {0})
        self.assertEqual(gp.black_flags, {})
        self.assertEqual(gp.black_flag_returns, set())
        self.assertEqual(gp.points(0), 0)
        self.assertIn("07  Disqualified", gp.board[0][1])
        self.assertFalse(gp.black_flag(0))

    def test_black_flagged_would_be_winner_is_excluded_even_in_a_photo_finish(self):
        gp = self.race(1)
        gp.countdown = 0
        gp.fastest = (0, 16.0)
        gp.race.timers[0].best = 16.0
        self.assertTrue(gp.black_flag(0))
        self.cross_line(gp, 0, 2, 1)

        self.assertEqual(gp.reasons[0], "Disqualified")
        self.assertIsNone(gp.race.finish[0])
        self.assertEqual(gp.race.winner, 2)
        self.assertEqual(gp.race.order[:2], [2, 1])
        self.assertEqual([gp.points(i) for i in (0, 1, 2)], [0, 6, 9])
        self.assertIn(gp.fastest[0], (1, 2))
        self.assertNotIn(0, gp.race.active)

        gp.race.retire(3)
        gp.race.retire(4)
        gp.race.retire(5)
        season = Season(1968, laps=1, weather="dry", reliability="off")
        result = season.record(gp)
        self.assertEqual(result.order[-1], 0)
        self.assertEqual(result.reasons[0], "Disqualified")
        self.assertEqual(result.points[0], 0)
        self.assertEqual(result.winner, 2)
        self.assertTrue(any(i == 0 and reason == "Disqualified" for _, i, reason in gp.reliability.log))

    def test_manual_pit_request_is_saved_and_served_at_the_next_line(self):
        gp = self.race(human=0)
        gp.countdown = 0
        gp.black_flag(0)
        self.cross_line(gp, 0)
        self.assertTrue(gp.acknowledge_black_flag(0))
        self.assertFalse(gp.acknowledge_black_flag(0))
        restored = self.race(human=0)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restore(restored, saved)
        self.assertEqual(snapshot(restored), saved)

        for run in (gp, restored):
            self.cross_line(run, 0)
            self.assertTrue(run.pits.visits[0].black_flag)
            self.assertIn(0, run.race.active)
            with patch.object(run.pack, "step", return_value=()):
                for _ in range(600):
                    run.step()
                    if 0 in run.race.retired:
                        break
            self.assertEqual(run.black_flag_returns, {0})
            self.assertEqual(run.reasons[0], "Disqualified")
            self.assertIsNone(run.pits.visits[0])
            self.assertFalse(run.pits.history[0])
        self.assertEqual(snapshot(gp), snapshot(restored))

    def test_ai_pulls_into_the_adelaide_pit_box_and_resumes_mid_entry(self):
        gp = self.race(1, adelaide=True)
        gp.countdown = 0
        for i in range(1, 6):
            gp.race.retire(i)
        car = gp.cars[0]
        for station in range(len(gp.track.route) + DECISION - 2):
            old = [(c.x, c.y) for c in gp.cars]
            car.x, car.y = gp.track.route[station]
            gp.race.step(old)
        dx, dy = gp.track.gates[0].forward
        car.heading = math.atan2(dy, dx)
        car.vx, car.vy = 18 * dx, 18 * dy
        gp.pack.drivers[0].index = station
        self.assertTrue(gp.black_flag(0))

        for _ in range(120):
            gp.step()
            if gp.pits.visits[0]:
                break
        self.assertIsNotNone(gp.pits.visits[0])
        self.assertIn(0, gp.race.active)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        resumed = self.race(1, adelaide=True)
        restore(resumed, saved)
        self.assertEqual(snapshot(resumed), saved)
        for _ in range(120 * 15):
            gp.step()
            resumed.step()
            if gp.race.done:
                break

        self.assertTrue(gp.race.done)
        self.assertEqual(gp.black_flag_returns, {0})
        self.assertEqual(gp.reasons[0], "Disqualified")
        self.assertIsNone(gp.race.winner)
        self.assertEqual(gp.race.timers[0].laps, 0)
        station, lateral = gp.pits.route.project(car)
        self.assertAlmostEqual(station, BOXES[0], places=3)
        self.assertAlmostEqual(lateral, 15.5)
        self.assertEqual(car.speed, 0)
        self.assertEqual(snapshot(resumed), snapshot(gp))

    def test_checkpoint_rejects_an_expired_order_without_mutation(self):
        gp = self.race()
        gp.countdown = 0
        gp.black_flag(0)
        saved = snapshot(gp)
        saved["black_flags"]["pending"][0][1] = 3

        dest = self.race()
        before = snapshot(dest)
        with self.assertRaises(ValueError):
            restore(dest, saved)
        self.assertEqual(snapshot(dest), before)

    def test_flag_applies_to_next_pit_entry_when_driver_is_already_leaving(self):
        gp = self.race()
        gp.countdown = 0
        gp.pits._arrive(0, Stop(1, None, 0))
        stop = gp.pits.visits[0]
        gp.race.elapsed = ENTRY + stop.service + 1
        gp.pits.tick()
        self.assertEqual(stop.phase, "out")
        gp.black_flag(0)
        gp.pits.tick()
        self.assertIn(0, gp.race.active)
        self.assertEqual(stop.phase, "out")

        gp.race.elapsed = ENTRY + stop.service + EXIT + 1
        with patch.object(gp.pits, "_safe", return_value=True):
            gp.pits.tick()
        self.assertIsNone(gp.pits.visits[0])
        self.assertIn(0, gp.black_flags)
        self.cross_line(gp, 0)
        self.assertTrue(gp.pits.visits[0].black_flag)

    def test_time_limit_disqualifies_pending_driver_and_sorts_them_last(self):
        gp = self.race(human=0)
        gp.countdown = 0
        gp.black_flag(0)
        gp.race.distance[0] = 100
        gp.race._deadline = gp.race.elapsed
        with patch.object(gp.pack, "step", return_value=()):
            gp.step()

        self.assertTrue(gp.race.done)
        self.assertEqual(gp.race.disqualified, {0})
        self.assertEqual(gp.reasons, ["Disqualified", *(["Time limit"] * 5)])
        self.assertEqual(gp.race.order[-1], 0)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        restored = self.race(human=0)
        restore(restored, saved)
        self.assertEqual(restored.race.disqualified, {0})
        self.assertEqual(restored.race.order, gp.race.order)
