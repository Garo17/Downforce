"""Retirements on the full Adelaide grid, independent of rescue and graphics."""

import tempfile
import unittest
from math import cos, sin
from pathlib import Path
from unittest.mock import patch

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import (
    CRASH_SPEED,
    ENGINE_SPEED,
    SIZE,
    STRANDED_TICKS,
    GridRace,
)
from downforce.track import Track
from downforce.vehicle import Impact
from tools.benchmark_adelaide_grid import CRASH_LIMIT, CrashRecord, record_crashes


class GridRetirementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_actual_rear_end_impacts_distinguish_contact_and_engine_failure(self):
        for closing, reasons in (
            (CRASH_SPEED - 1, (None, None)),
            (ENGINE_SPEED - 1, ("Accident", "Accident")),
            (ENGINE_SPEED + 1, ("Engine failure", "Accident")),
        ):
            with self.subTest(closing=closing):
                race = GridRace(self.track)
                a, b = race.order[:2]
                front, rear = race.cars[a], race.cars[b]
                dx, dy = cos(front.heading), sin(front.heading)
                rear.x, rear.y = front.x - 4 * dx, front.y - 4 * dy
                rear.heading = front.heading
                rear.vx, rear.vy = closing * dx, closing * dy
                before = race.active
                race.step()
                self.assertEqual(race.contacts, 1)
                self.assertEqual((race.reasons[a], race.reasons[b]), reasons)
                self.assertEqual(set(before) - set(race.active), race.retired)
                self.assertEqual(race.retired, {a, b} if reasons[0] else set())
                self.assertEqual(race.crashes, race.retired)
                for car in (front, rear):
                    if reasons[0]:
                        self.assertEqual((car.rpm, car.vx, car.vy, car.yaw_rate), (0, 0, 0, 0))
                    else:
                        self.assertGreater(car.rpm, 0)
                self.assertFalse(race.finished)

    def test_a_hard_crash_interrupts_a_pit_return(self):
        race = GridRace(self.track)
        i = race.order[0]
        car = race.cars[i]
        race.pit_returns.add(i)
        race.pit_line.move(car, -260, 11)

        def crash():
            car.impact = Impact(CRASH_SPEED, "side", "left")

        with patch.object(race, "_collisions", side_effect=crash):
            race.step()
        self.assertEqual(race.reasons[i], "Accident")
        self.assertNotIn(i, race.pit_returns)
        self.assertEqual(car.rpm, 0)

    def test_half_percent_is_measured_separately_for_each_racer_across_races(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        race = GridRace(self.track, laps=200)
        leader, stalled, *rest = race.order
        race.retire(stalled, "Stranded")
        race.crashes.add(leader)
        race.retire(leader, "Accident")
        for i in rest:
            race.timers[i].laps = 200
        race.timers[leader].laps = 198
        first = record_crashes(race, folder)
        self.assertIn(
            "88 inputs 128 units pedals 96 steering 80",
            next(folder.glob("Crash rates*.csv")).name,
        )
        self.assertEqual(first[stalled + 7], CrashRecord(1, 0))
        self.assertEqual(first[leader + 7], CrashRecord(199, 1))
        self.assertTrue(first[leader + 7].over_limit)
        self.assertEqual(sum(r.over_limit for r in first.values()), 1)

        race = GridRace(self.track, laps=1)
        for timer in race.timers:
            timer.laps = 1
        second = record_crashes(race, folder)
        entry = second[leader + 7]
        self.assertEqual(entry, CrashRecord(200, 1))
        self.assertEqual(entry.rate, 0.005)
        self.assertEqual(entry.rate, CRASH_LIMIT)
        self.assertFalse(entry.over_limit)
        reference = GridRace(self.track, personal=False, observation_ms=0)
        self.assertEqual(record_crashes(reference, folder)[leader + 7], CrashRecord())

    def test_retired_entries_do_not_move_collide_or_generate_passes(self):
        race = GridRace(self.track)
        i, j = race.order[:2]
        race.retire(i, "Accident")
        race.retire(i, "Engine failure")
        self.assertEqual(race.reasons[i], "Accident")
        self.assertEqual(race.order[-1], i)
        self.assertEqual(len(race.active), SIZE - 1)
        self.assertEqual(len(race.cars), SIZE)
        c = race.cars[i]
        c.x, c.y = race.cars[j].x, race.cars[j].y
        marker = race.progress[i]
        with patch.object(c, "step", side_effect=AssertionError):
            for _ in range(360):
                race.step()
        self.assertIs(race.cars[i], c)
        self.assertEqual(race.progress[i], marker)
        self.assertGreater(race.progress[j], marker + 4.6)
        self.assertEqual(race.pilots[i].ticks, 0)
        self.assertEqual(race.timers[i].elapsed, 0)
        self.assertFalse(race.contacts or race.passes)

    def test_retiring_either_member_releases_a_duel_and_last_car_has_a_clear_road(self):
        for retire_leader in (True, False):
            race = GridRace(self.track)
            leader, attacker, *others = race.order
            for i in others:
                race.retire(i, "Stranded")
            race.progress[leader], race.progress[attacker] = 555, 545
            for i, speed in ((leader, 48), (attacker, 52)):
                race.cars[i].heading, race.cars[i].vx = 0, speed
            race._traffic()
            self.assertEqual(race.duels, {attacker: leader})
            race.retire(leader if retire_leader else attacker, "Accident")
            self.assertFalse(race.duels)
            self.assertIsNone(race.pilots[attacker].mode)
            self.assertTrue(all(p.lane == 0 for p in race.pilots))
            lone = race.pilots[race.active[0]]
            lone.check = lone.queue = 1
            with patch.object(lone, "observe_traffic", side_effect=AssertionError):
                race._traffic()
            self.assertEqual((lone.check, lone.queue), (0, 0))

    def test_restarting_resets_grace_and_final_stall_ends_without_winner(self):
        race = GridRace(self.track)
        i, *others = race.order
        car = race.cars[i]
        for j in others:
            race.retire(j, "Accident")
        with patch.object(car, "step", return_value=None):
            for _ in range(STRANDED_TICKS - 4):
                race.step()
            self.assertNotIn(i, race.retired)
            car.x += 6 * cos(car.heading)
            car.y += 6 * sin(car.heading)
            for _ in range(STRANDED_TICKS - 1):
                race.step()
            self.assertFalse(race.finished)
            race.step()
        self.assertEqual(race.reasons[i], "Stranded")
        self.assertTrue(race.finished)
        self.assertIsNone(race.winner)
        self.assertFalse(race.active)
        self.assertEqual(race.order[0], i)
        self.assertTrue(all(time is None for time in race.finish))
        ticks = race.ticks
        race.step()
        self.assertEqual(race.ticks, ticks)

    def test_flag_and_retirement_each_can_end_a_mixed_race(self):
        for retire_first in (True, False):
            race = GridRace(self.track, laps=1)
            i, j, *others = race.order
            for k in others:
                race.retire(k, "Accident")
            if retire_first:
                race.retire(j, "Stranded")
            race.timers[i].laps = 1
            race.step()
            self.assertEqual(race.finished, retire_first)
            race.retire(i, "Stranded")
            self.assertNotIn(i, race.retired)
            race.retire(j, "Stranded")
            self.assertTrue(race.finished)
            self.assertEqual(race.winner, i)
            self.assertIsNotNone(race.finish[i])
            self.assertIsNone(race.finish[j])
            self.assertEqual(race.order[:2], [i, j])
