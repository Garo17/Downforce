"""Finite stock from an automatic run card to a locked pit order."""

import unittest
from pathlib import Path

from downforce.allocation import Allocation
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.set_plan import project, timed_choice, validate
from downforce.stint import WET
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


class TyreOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def test_explicit_pit_booking_takes_priority_over_auto_grid(self):
        stock = Allocation()
        rows = [Stop(0, 1, 8), Stop(2, None, 8), Stop(4, 1, 6, set_id="S01")]
        before = stock.to_dict()
        a, b, c = project(stock, 0, rows, 10)
        self.assertEqual((a.code, b, c.code), ("S02", None, "S01"))
        self.assertEqual(before, stock.to_dict())
        gp = GrandPrix(self.practice, 10, 1967, [rows, [Stop(0, 1, 15)]], allocation=stock)
        self.assertEqual(gp.allocation.fitted[:2], ["S02", "S01"])
        self.assertEqual(before, stock.to_dict())
        gp.race.timers[0].laps = 2
        gp.pits.crossing(0)
        old = gp.stints[0].tread
        visit = gp.pits.visits[0]
        gp.race.elapsed = visit.arrived + ENTRY + visit.service + 0.1
        gp.pits.tick()
        self.assertIs(gp.stints[0].tread, old)
        self.assertEqual(gp.allocation.fitted[0], "S02")

    def test_duplicate_damaged_and_already_fitted_sets_leave_pit_plan_unchanged(self):
        gp = GrandPrix(self.practice, 10, 1967)
        gp.allocation.sets[0]["S03"].pressure.flat("RR")
        valid = [Stop(2, 1, 10, set_id="S01")]
        gp.pits.schedule(0, valid)
        for invalid in (
            [Stop(2, 1, 10, set_id="S03")],
            [Stop(2, 1, 10, set_id="S99")],
            [Stop(2, 2, 10, set_id=gp.allocation.fitted[0])],
            [Stop(2, None, 10, set_id="S01")],
            [*valid, Stop(4, 1, 8, set_id="S01")],
        ):
            with self.assertRaises(ValueError):
                gp.pits.schedule(0, invalid)
            self.assertEqual(gp.pits.plans[0], valid)

    def test_rivals_keep_one_wet_set_and_use_other_dry_stock(self):
        a = Allocation()
        for code in ("W01", "W02", "S01", "S02", "S03"):
            a.sets[2][code].tread.wear[0] = 1
        self.assertIsNone(timed_choice(a, 2, WET, "practice", None, 4))
        self.assertEqual(timed_choice(a, 2, 1, "practice", None, 4).compound, 0)
        gp = GrandPrix(self.practice, 3, 1967, weather="rain", allocation=a)
        self.assertEqual(gp.allocation.fitted[2], "W03")

    def test_no_phantom_set_after_a_shortage(self):
        a = Allocation()
        for code in ("SS01", "SS02", "SS03"):
            a.sets[0][code].reserve = "race"
        with self.assertRaisesRegex(ValueError, "Tyre Store"):
            TimedRun(self.practice, 1967, True, allocation=a)
        self.assertFalse(any(a.fitted))
        with self.assertRaises(ValueError):
            validate(a, 0, [Stop(i, 2, 4) for i in range(4)], 5)
        self.assertEqual(len(a.sets[0]), 13)

    def test_aborted_practice_returns_only_distance_travelled(self):
        a = Allocation()
        run = TimedRun(self.practice, 1967, allocation=a, picks=["S03", "S01"])
        for _ in range(90):
            run.step()
        run.finish()
        run.finish_sets()
        self.assertEqual(run.allocation.sets[0]["S03"].history, ["practice"])
        self.assertGreater(run.allocation.sets[0]["S03"].km, 0)
        self.assertEqual(run.allocation.sets[1]["S01"].history, [])
        self.assertFalse(any(run.allocation.fitted))
        self.assertEqual(a.sets[0]["S03"].age, 0)
