"""A jam leaves the old wheels seated until a retry clears it or the crew releases."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from downforce import crew_board, mechanics, wheel_jam
from downforce.grand_prix import GrandPrix
from downforce.pit_data import pit_states
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import CAPACITY
from downforce.strategy import EXIT, Stop
from downforce.track import Track


class WheelJamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        track = Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"
        cls.practice = Practice(Track(track))

    def race(self, seed=12):
        return GrandPrix(self.practice, 5, seed, weather="dry", mechanics_setup=mechanics.trial().record())

    def enter(self, gp, car, stop):
        gp.pits.schedule(car, [stop])
        gp.race.timers[car].laps = 1
        gp.pits.crossing(car)
        return gp.pits.visits[car]

    def tick(self, gp, now):
        gp.race.elapsed = now
        gp.pits.tick()

    def arrange_jam(self, added=0, repairs=()):
        for seed in (12, *range(40)):
            gp = self.race(seed)
            gp.countdown = 0
            gp.race.elapsed = 120
            if added:
                gp.stints[0].fuel = 10
            first = self.enter(gp, 0, Stop(1, 2, added, repairs=repairs))
            if first.jam and first.jam.needs_backup:
                return gp, first, gp.crews[0].latest(0)
        self.fail("No seeded backup-gun stop")

    def test_retry_then_backup_pauses_at_secured_wheels_and_fits_the_ordered_set(self):
        gp, visit, report = self.arrange_jam()
        old = gp.allocation.fitted[0]
        planned = visit.stop.set_id
        trigger = report.start + report.trigger
        self.tick(gp, trigger + 0.3)
        first = pit_states(gp, 0)[0]
        self.assertEqual(first.jam.phase, "retry")
        self.assertAlmostEqual(first.tyre, wheel_jam.LOOSEN_FRACTION)
        failed = trigger + wheel_jam.RETRY + 0.01
        self.tick(gp, failed)
        self.assertTrue(gp.alert)
        self.assertTrue(visit.jam.pending)
        self.assertEqual(wheel_jam.reading(gp, 0).phase, "decision")
        self.assertEqual(gp.allocation.fitted[0], old)

        restored = self.race(gp.seed)
        restore(restored, snapshot(gp))
        desk = SimpleNamespace(phase="live", gp=restored, paused=True)
        self.assertTrue(crew_board.action(desk, "crew-jam-keep-0"))
        self.assertFalse(desk.paused)
        self.tick(restored, failed + 0.4)
        self.assertEqual(wheel_jam.reading(restored, 0).phase, "fetch")
        self.tick(restored, failed + wheel_jam.FETCH + 0.3)
        self.assertEqual(wheel_jam.reading(restored, 0).phase, "backup")
        self.assertEqual(restored.allocation.fitted[0], old)
        self.tick(restored, report.start + report.service + 0.01)
        self.assertEqual(restored.allocation.fitted[0], planned)

    def test_safe_release_retains_stock_finishes_other_work_and_advances_the_queue(self):
        gp, visit, report = self.arrange_jam(CAPACITY, ("Brakes",))
        second = self.enter(gp, 1, Stop(1, 2, 0))
        old, spare = gp.allocation.fitted[0], visit.stop.set_id
        before = gp.allocation.sets[0][spare].history[:]
        old_wait = second.wait
        failed = report.start + report.trigger + wheel_jam.RETRY + 0.01
        self.tick(gp, failed)
        desk = SimpleNamespace(phase="live", gp=gp, paused=True)
        self.assertIn("crew-jam-release-0", {r[0] for r in crew_board.buttons(desk)})
        self.assertTrue(crew_board.action(desk, "crew-jam-release-0"))
        self.assertEqual(visit.jam.decision, "release")
        self.assertLess(second.wait, old_wait)
        self.assertIsNone(pit_states(gp, 0)[0].tyre)
        self.assertEqual(wheel_jam.reading(gp, 0).phase, "release")
        gp.health[0].damage["Brakes"] = 0.5

        restored = self.race(gp.seed)
        restore(restored, snapshot(gp))
        end = report.start + report.service - visit.jam.skipped
        self.tick(restored, end + 0.01)
        self.assertEqual(restored.allocation.fitted[0], old)
        self.assertEqual(restored.allocation.sets[0][spare].history, before)
        self.assertEqual(restored.stints[0].fuel, CAPACITY)
        self.assertEqual(restored.health[0].damage["Brakes"], 0)
        self.assertEqual(restored.pits.visits[1].phase, "service")
        restore(self.race(gp.seed), snapshot(restored))  # Original set is still fitted in the exit lane.
        with patch.object(restored.pits, "_safe", return_value=True):
            self.tick(restored, end + EXIT + 0.1)
        receipt = restored.pits.history[0][-1]
        self.assertIsNone(receipt.compound)
        self.assertEqual(receipt.jam.decision, "release")
        restore(self.race(gp.seed), snapshot(restored))

    def test_release_checks_the_set_again_and_resuming_defaults_to_the_backup(self):
        gp, visit, report = self.arrange_jam()
        failed = report.start + report.trigger + wheel_jam.RETRY + 0.01
        self.tick(gp, failed)
        gp.health[0].puncture = "FL"
        self.assertFalse(gp.pits.resolve_wheel_jam(0, keep=False)[0])
        self.assertTrue(visit.jam.pending)
        desk = SimpleNamespace(phase="live", gp=gp, paused=True)
        self.assertNotIn("crew-jam-release-0", {r[0] for r in crew_board.buttons(desk)})
        self.tick(gp, failed + 0.02)
        self.assertEqual(visit.jam.decision, "keep")
        self.assertEqual(wheel_jam.reading(gp, 0).phase, "fetch")
