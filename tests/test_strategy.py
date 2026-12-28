"""Grand Prix strategy tests, including a live six-car double stack."""

import unittest
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.neural import DT
from downforce.practice import Practice
from downforce.stint import CAPACITY
from downforce.strategy import ENTRY, EXIT, MAX_STOPS, Stop, plan, service_time
from downforce.track import Track

CIRCUITS = Path(__file__).resolve().parents[1] / "circuits"


class PitStrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(CIRCUITS / "Goldstone.png"))
        cls.practice.run()

    def test_original_fifty_lap_stints_fit_the_tank(self):
        for kind, expected in enumerate(
            (
                [(0, 0), (25, 0)],
                [(0, 1), (20, 1), (40, 2)],
                [(0, 2), (10, 2), (20, 2), (30, 2), (40, 2)],
            )
        ):
            rows = plan(50, kind)
            self.assertEqual([(row.lap, row.compound) for row in rows], expected)
            for j, row in enumerate(rows):
                end = rows[j + 1].lap if j + 1 < len(rows) else 50
                self.assertGreaterEqual(row.fuel, end - row.lap)
                self.assertLessEqual(row.fuel, CAPACITY)

    def test_independent_cancellable_calls_and_validation(self):
        gp = GrandPrix(self.practice, 10, 1967)
        pits = gp.pits
        request = [Stop(2, 0, 11), Stop(5, 2, 7)]
        pits.schedule(0, request)
        request[0].lap = 3
        self.assertEqual(pits.target(0), 2)
        self.assertEqual(pits.target(1), 10)
        self.assertGreater(pits.need(0), 2)  # Includes the run to the line.
        for invalid in (
            [Stop(0, 0, 1)],
            [Stop(10, 0, 1)],
            [Stop(1, 1, -1)],
            [Stop(1, 1, CAPACITY + 1)],
            [Stop(3, 1, 1), Stop(2, 0, 1)],
            [Stop(1, 0, 2), Stop(1, 1, 2)],
            [Stop(i + 1, 1, 1) for i in range(MAX_STOPS + 1)],
        ):
            with self.assertRaises(ValueError):
                pits.schedule(0, invalid)
            self.assertEqual(pits.target(0), 2)
        pits.schedule(0, [])
        self.assertEqual(pits.target(0), 10)
        pits.mix(0, 0)
        pits.mix(1, 2)
        self.assertLess(gp.stints[0].burn, gp.stints[1].burn)
        self.assertLess(gp.cars[0].POWER, gp.cars[1].POWER)
        pits.mix(2, 2)
        pits.schedule(2, [Stop(1, 1, 1)])
        self.assertEqual(gp.stints[2].mixture, 1)
        self.assertFalse(pits.plans[2])

    def test_double_stack_tyres_only_then_fuel_only(self):
        # The two drivers are on different plans, both due at lap one. Arrival
        # order comes from the actual timed crossing, independent of car index.
        plans = [[Stop(0, 0, 6), Stop(1, 2, 0, 0)], [Stop(0, 1, 4, 2), Stop(1, None, 26)]]
        gp = GrandPrix(self.practice, 3, 1967, plans=plans)
        pits, race = gp.pits, gp.race
        calls = {}
        positions = {}
        phases = [set(), set()]
        for _ in range(120 * 85):
            gp.step()
            for i, visit in enumerate(pits.visits[:2]):
                if visit is None:
                    continue
                phases[i].add(visit.phase)
                if i not in calls:
                    calls[i] = visit
                    positions[i] = race.distance[i]
                    self.assertEqual(race.timers[i].laps, 1)
                    pits.schedule(i, [])  # Crossing has locked this call.
                self.assertIs(pits.visits[i], calls[i])
                self.assertEqual(race.distance[i], positions[i])
                if not visit.fitted:
                    self.assertEqual(gp.stints[i].fuel, visit.old_fuel)
                    self.assertEqual(gp.stints[i].wear, visit.wear)
                elif i == 0:
                    self.assertEqual(gp.stints[0].wear, 0)
                    self.assertEqual(gp.stints[0].fuel, visit.old_fuel)
                else:
                    self.assertEqual(gp.stints[1].wear, visit.wear)
                    self.assertEqual(gp.stints[1].fuel, 26)
            if all(pits.history[:2]) and all(t.next_gate > 1 for t in race.timers[:2]):
                break
        self.assertEqual(len(calls), 2)
        first, second = sorted(calls, key=lambda i: calls[i].arrived)
        self.assertEqual(calls[first].wait, 0)
        self.assertGreater(calls[second].wait, 0)
        self.assertIn("queue", phases[second])
        self.assertAlmostEqual(
            calls[first].arrived + calls[first].service, calls[second].arrived + calls[second].wait
        )
        for i in (0, 1):
            self.assertTrue({"in", "service", "out"} <= phases[i])
            self.assertIn(i, race.active)
            self.assertEqual(len(pits.history[i]), 1)
            receipt = pits.history[i][0]
            self.assertEqual(receipt.lap, 1)
            self.assertEqual(receipt.compound, plans[i][1].compound)
            cost = ENTRY + EXIT + receipt.wait + service_time(receipt.compound, receipt.added)
            self.assertGreaterEqual(receipt.loss + 1e-8, cost)
            self.assertGreater(race.timers[i].elapsed, receipt.loss)
            self.assertGreater(race.distance[i], positions[i] + 10)
            self.assertFalse(race.timers[i].invalid)
        self.assertEqual(pits.history[0][0].added, 0)
        self.assertAlmostEqual(pits.history[1][0].added, 26 - calls[1].old_fuel)
        self.assertEqual((gp.stints[0].compound, gp.stints[0].setup), (2, 0))
        self.assertEqual((gp.stints[1].compound, gp.stints[1].setup), (1, 2))
        self.assertEqual(gp.contacts, 0)

    def test_blocked_merge_waits_for_a_gap_and_counts_the_delay(self):
        gp = GrandPrix(self.practice, 3, 1967)
        pits, race = gp.pits, gp.race
        pits.schedule(0, [Stop(1, 1, 4)])
        race.timers[0].laps = 1
        pits.crossing(0)
        visit = pits.visits[0]
        race.elapsed = ENTRY + visit.service + EXIT + DT
        # Place a rival at the merge point, with the rest clear of the lane.
        for j in range(1, 6):
            gp.cars[j].x, gp.cars[j].y = gp.track.route[100 + j * 10]
        gp.cars[2].x, gp.cars[2].y = gp.cars[0].x, gp.cars[0].y
        pits.tick()
        self.assertEqual(visit.phase, "merge")
        self.assertFalse(pits.history[0])
        gp.cars[2].x, gp.cars[2].y = gp.track.route[120]
        race.elapsed += 2
        pits.tick()
        self.assertIsNone(pits.visits[0])
        self.assertAlmostEqual(pits.history[0][0].loss, ENTRY + visit.service + EXIT + DT + 2)

    def test_empty_tank_retires_only_the_affected_car(self):
        gp = GrandPrix(self.practice, 3, 1967, plans=[[Stop(0, 0, 0)], [Stop(0, 1, 6)]])
        for _ in range(361):
            gp.step()
        self.assertEqual(gp.race.retired, {0})
        self.assertEqual(gp.reasons[0], "Out of fuel")
        self.assertEqual(gp.points(0), 0)
        self.assertIn(1, gp.race.active)
        self.assertFalse(gp.race.done)

    def test_rival_protects_its_fuel_without_overriding_player(self):
        gp = GrandPrix(self.practice, 10, 1967)
        for i in (0, 2):
            gp.race.timers[i].laps = 4
            gp.stints[i].fuel = 0.55
            gp.pits.crossing(i)
        self.assertIsNone(gp.pits.visits[0])
        self.assertFalse(gp.pits.plans[0])
        self.assertGreater(gp.pits.visits[2].added, 5)
        gp.auto_pause = True
        gp.pits.warnings()
        self.assertTrue(gp.alert)
        self.assertEqual(gp.pits.fuel_warning[0], 2)
