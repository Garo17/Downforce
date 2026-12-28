"""Weekend timing against real gates, tyres and the six-car neural field."""

import unittest
from pathlib import Path

from downforce.contact_data import footprints
from downforce.grand_prix import familiarity, starting_order
from downforce.neural import DT
from downforce.practice import Practice
from downforce.stint import WET
from downforce.timed_runs import TimedRun, timing_order
from downforce.track import Track


class TimedRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        cls.practice = Practice(cls.track)
        cls.practice.run()

    def cross(self, run, gate, fraction=0.5, reverse=False):
        stamp = self.track.gates[gate]
        x, y = stamp.center
        dx, dy = stamp.forward
        d = -0.25 if reverse else 0.25
        old = x - d * fraction * dx, y - d * fraction * dy
        run.cars[0].x = x + d * (1 - fraction) * dx
        run.cars[0].y = y + d * (1 - fraction) * dy
        run._time(0, old)

    def lap(self, run, fraction=0.5):
        for gate in range(1, len(self.track.gates)):
            self.cross(run, gate)
        self.cross(run, 0, fraction)

    def test_out_lap_cannot_take_pole_and_fractions_survive_the_line(self):
        run = TimedRun(self.practice, 1967, qualifying=True, laps=10)
        self.assertEqual(run.laps, 3)
        self.cross(run, 0)
        self.assertEqual(run.status[0], "OUT")
        self.lap(run, 0.25)
        self.assertEqual(run.status[0], "FLY")
        self.assertEqual(run.times[0], [])
        self.assertIsNone(run.best[0])
        self.assertIsNone(run.timers[0].best)
        self.assertAlmostEqual(run.timers[0].elapsed, 0.75 * DT)
        run.timers[0].elapsed += 31.0
        self.lap(run, 0.75)
        expected = 31.0 + DT * (len(self.track.gates) + 0.5)
        self.assertAlmostEqual(run.best[0], expected)
        self.assertAlmostEqual(sum(run.sectors[0]), expected)
        self.assertEqual(run.order[0], 0)

    def test_missed_gate_or_reverse_uses_exactly_one_attempt(self):
        run = TimedRun(self.practice, 1967, qualifying=True)
        self.cross(run, 0)
        self.lap(run)
        self.cross(run, 2)
        self.assertTrue(run.timers[0].invalid)
        self.assertFalse(run.times[0])
        self.cross(run, 0)
        self.assertEqual(run.times[0], [None])
        self.lap(run)
        banked = run.best[0]
        self.assertIsNotNone(banked)
        self.cross(run, 0, reverse=True)
        self.cross(run, 0)
        self.assertEqual(run.times[0], [None, banked, None])
        self.assertEqual(run.best[0], banked)
        self.assertEqual(run.status[0], "DONE")
        self.assertNotIn(0, run.active)
        self.assertFalse(run.done)

    def test_all_three_missed_final_gates_leave_no_valid_time(self):
        run = TimedRun(self.practice, 42, qualifying=True)
        self.cross(run, 0)
        self.lap(run)
        run.finish()
        self.assertFalse(run.done)
        for _ in range(3):
            for gate in range(1, len(self.track.gates) - 1):
                self.cross(run, gate)
            self.cross(run, 0)
        self.assertEqual(run.times[0], [None, None, None])
        self.assertIsNone(run.best[0])
        self.assertEqual(run.status[0], "DONE")

    def test_rank_uses_full_precision_then_countback_then_seed(self):
        attempts = [
            [34.00004, None, 34.2],
            [34.00003, 35.1, None],
            [34.00003, 35.1, 35.3],
            [34.00003, 35.0, None],
            [None, None, None],
            [],
        ]
        untimed = [i for i in starting_order(1967) if i in (4, 5)]
        self.assertEqual(timing_order(attempts, 1967), [3, 2, 1, 0, *untimed])
        self.assertEqual(timing_order([[]] * 6, 42), starting_order(42))

    def test_early_practice_recall_keeps_completed_laps_only(self):
        run = TimedRun(self.practice, 1967, laps=5)
        self.cross(run, 0)
        self.lap(run)
        self.lap(run)
        self.cross(run, 1)
        run.finish()
        run.step()
        self.assertTrue(run.done)
        self.assertFalse(run.active)
        self.assertEqual(run.times, [[run.best[0]], [], [], [], [], []])
        self.assertIsNotNone(run.best[0])
        self.assertEqual(run.status, ["DONE"] * 6)

    def test_tyre_pressure_pace_and_practice_credit_have_physical_effects(self):
        settings = [(0, 2, 1), (2, 0, 2)]
        learned = [3, 0, 1, 1, 2, 0]
        run = TimedRun(self.practice, 1967, setups=settings, learned=learned)
        base = TimedRun(self.practice, 1967, setups=settings)
        run.step()
        base.step()
        self.assertEqual(run.pace[:2], [1, 2])
        self.assertGreater(run.cars[1].TYRE_GRIP, run.cars[0].TYRE_GRIP)
        self.assertAlmostEqual(run.pack.drivers[0].pace, base.pack.drivers[0].pace * familiarity(3))
        self.assertEqual(familiarity(3), familiarity(100))
        self.assertEqual(familiarity(0), 1.0)
        self.assertGreater(familiarity(3), familiarity(2))
        self.assertEqual(run.learned, learned)
        run.pace[0] = 0
        for _ in range(12):
            run.step()
        self.assertLess(run.pack.drivers[0].pace, base.pack.drivers[0].pace)

    def test_human_launch_keeps_manual_gears_and_stages_other_cars(self):
        for human in (0, 1):
            run = TimedRun(self.practice, 1967, laps=1, human=human)
            self.assertEqual(run.active, {human})
            for _ in range(120):
                run.step()
            self.assertAlmostEqual(run.cars[human].speed, 0)
            self.assertEqual(run.pack.drivers[human].ticks, 0)
            for _ in range(5 * 120):
                run.step((1.0, 0.0, 0.0))
            self.assertEqual(run.cars[human].gear, 1)
            self.assertIn(1 - human, run.active)
            self.assertGreater(run.pack.drivers[1 - human].ticks, 0)
            self.assertLess(run.stints[human].fuel, run.stints[5].fuel)
            self.assertEqual(run.pack.drivers[human].gas, 1.0)

    def test_empty_or_stalled_car_cannot_hold_up_the_field(self):
        run = TimedRun(self.practice, 1967, laps=1)
        run.stints[0].fuel = 0
        run.step()
        self.assertFalse(run.done)
        self.assertEqual(run.status[0], "STOP")
        self.assertEqual(run.reasons[0], "No fuel")
        run.step()
        self.assertEqual(run.active, {1})
        run._last_line[1] = -run._limit
        run.step()
        self.assertEqual(run.reasons[1], "Time limit")
        self.assertEqual(run.times[1], [])

    def test_configuration_validation(self):
        for kwargs in (
            {"qualifying": True, "human": 0},
            {"human": 2},
            {"laps": 2},
            {"learned": [3]},
            {"weather": "showers"},
            {"setups": [(4, 0, 1), (2, 1, 2)]},
            {"setups": [(0, 2, 3), (2, 1, 2)]},
        ):
            with self.assertRaises(ValueError):
                TimedRun(self.practice, 1967, **kwargs)

    def test_wet_and_slick_setup_choices_in_either_session(self):
        choices = [(WET, 1, 1), (2, 1, 1)]
        wet = TimedRun(self.practice, 1967, weather="rain", setups=choices)
        dry = TimedRun(self.practice, 1967, setups=choices)
        self.assertFalse(dry.weather.enabled)
        self.assertGreater(wet.cars[0].TYRE_GRIP, wet.cars[1].TYRE_GRIP)
        self.assertLess(dry.cars[0].TYRE_GRIP, dry.cars[1].TYRE_GRIP)
        self.assertEqual([s.compound for s in wet.stints], [WET, 2, WET, WET, WET, WET])
        patches = footprints(wet.cars[0])
        before = tuple(wet.weather.water_at(*xy) for xy in patches)
        self.assertEqual(wet.stints[0].film, before)
        self.assertAlmostEqual(wet.stints[0].water, sum(before) / 4)
        # Give the car time to move enough water to register in a float32
        # cell, before the next tyre sample at tick 12.
        for _ in range(8):
            wet.step()
        after = [wet.weather.water_at(*xy) for xy in footprints(wet.cars[0])]
        self.assertLess(sum(after) / 4, wet.stints[0].water)

    def test_wet_practice_and_three_flying_laps(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying=qualifying, laps=1, weather="rain")
            self.assertTrue(run.weather.wet)
            self.assertTrue(all(s.compound == WET for s in run.stints))
            for _ in range(120 * 260):
                run.step()
                if run.done:
                    break
            self.assertEqual(run.status, ["DONE"] * 6)
            self.assertLess(run.elapsed - run.weather.elapsed, 0.26)
            self.assertGreater(run.weather.rain, 0.5)
            for i, attempts in enumerate(run.times):
                self.assertEqual(len(attempts), 3 if qualifying else 1)
                self.assertTrue(all(t and t > 30 for t in attempts))
                self.assertGreater(run.stints[i].water, 0.3)
                self.assertEqual(run.best[i], min(attempts))

    def test_all_six_finish_independent_qualifying_runs(self):
        run = TimedRun(self.practice, 1967, qualifying=True, learned=[3] * 6)
        first = None
        for _ in range(120 * 195):
            run.step()
            if first is None and "DONE" in run.status:
                first = run.elapsed
                self.assertTrue(run.active)
            if run.done:
                break
        self.assertTrue(run.done)
        self.assertLess(first, run.elapsed)
        self.assertEqual(run.status, ["DONE"] * 6)
        self.assertEqual(run.contacts, 0)
        self.assertEqual(run.order, sorted(range(6), key=run.best.__getitem__))
        for i, attempts in enumerate(run.times):
            self.assertEqual(len(attempts), 3)
            self.assertTrue(all(t and t > 20 for t in attempts))
            self.assertEqual(run.best[i], min(attempts))
            self.assertAlmostEqual(sum(run.sectors[i]), attempts[-1])
            self.assertGreater(run.stints[i].age, 3.8)
            self.assertGreater(run.stints[i].wear, 0)
        elapsed = run.elapsed
        run.step()
        self.assertEqual(run.elapsed, elapsed)
