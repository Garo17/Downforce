"""Physical staging, crossed calls and save/resume on the shared pit clock."""

import unittest
from pathlib import Path
from unittest.mock import patch

from downforce.grand_prix import GrandPrix
from downforce.mechanics import build
from downforce.pit_data import PitState
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.stint import WET
from downforce.strategy import ENTRY, EXIT, Stop
from downforce.track import Track
from downforce.tyre_staging import readings


class TyreStagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png"
        cls.practice = Practice(Track(path))

    def race(self):
        gp = GrandPrix(self.practice, 6, 1967, weather="dry", mechanics_setup=build(1967).record())
        gp.countdown = 0
        gp.race.elapsed = 120
        gp.race.distance[:2] = [gp.track.length - 75, gp.track.length - 60]
        for i in (0, 1):
            gp.pits.schedule(i, [])
        return gp

    def order(self, gp, car, compound):
        tyre = gp.allocation.choose(car, compound, "race")
        gp.pits.schedule(car, [Stop(1, compound, 0, set_id=tyre.code)])
        return tyre.code

    def stage(self, gp, rolls=(0.99, 0.99)):
        with patch("downforce.tyre_staging.Random") as rng:
            rng.return_value.random.side_effect = list(rolls) * 6
            rng.return_value.choice.side_effect = lambda options: options[0]
            gp.pits.tick()

    def arrive(self, gp, car):
        gp.race.timers[car].laps = 1
        gp.pits.crossing(car)
        return gp.pits.visits[car]

    def tick(self, gp, time):
        gp.race.elapsed = time
        gp.pits.tick()

    def test_double_stack_fetches_distinct_sets_and_keeps_second_at_box(self):
        gp = self.race()
        first_set = self.order(gp, 0, 2)
        second_set = self.order(gp, 1, WET)
        self.stage(gp)
        displayed = readings(gp.pits, 0, gp.race.elapsed)
        self.assertEqual([(r.car, r.slot, r.set_id, r.phase) for r in displayed],
                         [(0, 0, first_set, "fetch"), (1, 1, second_set, "fetch")])
        gp.race.elapsed += 4
        first = self.arrive(gp, 0)
        second = self.arrive(gp, 1)
        self.assertGreater(second.wait, 0)
        self.tick(gp, first.arrived + ENTRY + 0.5)
        self.assertEqual(first.phase, "service")
        self.assertEqual(second.phase, "queue")
        self.assertEqual([(r.car, r.set_id, r.phase) for r in readings(gp.pits, 0, gp.race.elapsed)],
                         [(1, second_set, "ready")])
        self.tick(gp, first.arrived + ENTRY + first.service + 0.01)
        self.assertEqual(gp.allocation.fitted[0], first_set)
        self.tick(gp, second.arrived + ENTRY + second.wait + second.tyre_wait + second.service + 0.1)
        self.assertEqual(gp.allocation.fitted[1], second_set)

    def test_wrong_set_is_returned_and_late_correct_set_pauses_service_across_reload(self):
        gp = self.race()
        correct = self.order(gp, 0, WET)
        old = gp.allocation.fitted[0]
        self.stage(gp, (0.99, 0.0))
        job = gp.pits.preparations[0]
        mistaken = job.moves[0].set_id
        self.assertNotEqual(mistaken, correct)
        self.assertEqual([m.phase for m in job.moves], ["fetch", "return", "fetch"])
        gp.race.elapsed += 1
        visit = self.arrive(gp, 0)
        self.assertGreater(visit.tyre_wait, 0)
        waiting = visit.arrived + ENTRY + 0.2
        self.tick(gp, waiting)
        self.assertEqual((visit.phase, visit.progress), ("service", 0.0))
        self.assertLess(PitState.sample(visit, 7).service_age, 0)
        self.assertEqual(gp.allocation.fitted[0], old)
        displayed = readings(gp.pits, 0, waiting)
        self.assertEqual((displayed[0].set_id, displayed[0].phase, displayed[0].wrong),
                         (mistaken, "return", "Wrong tyres"))
        restored = self.race()
        restore(restored, snapshot(gp))
        self.assertEqual(readings(restored.pits, 0, waiting), displayed)
        finish = visit.arrived + ENTRY + visit.tyre_wait + visit.service + 0.1
        self.tick(restored, finish)
        self.tick(gp, finish)
        self.assertEqual(restored.allocation.fitted[0], correct)
        self.assertEqual(snapshot(restored), snapshot(gp))
        self.assertNotIn("race", restored.allocation.sets[0][mistaken].history)

    def test_wrong_car_boxes_without_touching_other_drivers_order(self):
        gp = self.race()
        planned_set = self.order(gp, 0, WET)
        teammate_gear = gp.allocation.fitted[1]
        self.stage(gp, (0.0, 0.99))
        self.assertTrue(gp.pits.preparations[0].wrong_car)
        wrong = self.arrive(gp, 1)
        self.assertTrue(wrong.wrong_car)
        self.assertIsNone(wrong.stop.compound)
        self.assertEqual(wrong.added, 0)
        self.assertEqual(gp.pits.plans[0][0].set_id, planned_set)
        self.assertFalse(gp.pits.preparations[0].wrong_car)
        self.tick(gp, wrong.arrived + ENTRY + wrong.service + 0.1)
        self.assertEqual(gp.allocation.fitted[1], teammate_gear)
        self.assertEqual(self.arrive(gp, 0).stop.set_id, planned_set)

    def missed_wrong_set(self, gp):
        wanted = self.order(gp, 0, WET)
        self.stage(gp, (0.99, 0.0, 0.0))
        gp.race.elapsed += 4
        job = gp.pits.preparations[0]
        wrong = job.delivered_set_id
        self.assertNotEqual(wrong, wanted)
        ready = readings(gp.pits, 0, gp.race.elapsed)[0]
        self.assertEqual((ready.set_id, ready.wrong), (wrong, ""))
        visit = self.arrive(gp, 0)
        self.assertEqual(visit.stop.set_id, wrong)
        self.assertEqual(visit.intended_tyres, (WET, wanted))
        return visit, wanted, wrong

    def test_mistake_is_reported_after_release_and_stay_out_keeps_fitted_tyres(self):
        gp = self.race()
        visit, wanted, wrong = self.missed_wrong_set(gp)
        gp.auto_pause = True
        exit_at = visit.arrived + ENTRY + visit.tyre_wait + visit.service
        self.tick(gp, exit_at + 0.1)
        self.assertEqual(gp.allocation.fitted[0], wrong)
        self.assertNotEqual(gp.stints[0].compound, WET)
        self.assertIsNone(gp.pits.tyre_mismatches[0])
        self.assertFalse(gp.alert)

        resumed = self.race()
        restore(resumed, snapshot(gp))
        with patch.object(resumed.pits, "_safe", return_value=True):
            self.tick(resumed, exit_at + EXIT + 0.1)
        decision = resumed.pits.tyre_mismatches[0]
        self.assertEqual((decision.intended_set_id, decision.actual_set_id), (wanted, wrong))
        self.assertTrue(resumed.alert)
        self.assertNotIn("race", resumed.allocation.sets[0][wanted].history)

        saved = self.race()
        restore(saved, snapshot(resumed))
        self.assertEqual(saved.pits.tyre_mismatches[0], decision)
        self.assertIn("Staying out", saved.pits.resolve_tyres(0, box=False))
        self.assertIsNone(saved.pits.tyre_mismatches[0])
        self.assertEqual(saved.allocation.fitted[0], wrong)
        self.assertEqual(saved.pits.plans[0], [])
        self.assertEqual(saved.pits.history[0][-1].intended_tyres, (WET, wanted))

    def test_box_for_correct_set_merges_with_booked_repairs_and_keeps_later_stop(self):
        gp = self.race()
        visit, wanted, wrong = self.missed_wrong_set(gp)
        with patch.object(gp.pits, "_safe", return_value=True):
            self.tick(gp, visit.arrived + ENTRY + visit.service + visit.tyre_wait + EXIT + 0.1)
        later = Stop(4, 2, 0)
        gp.pits.schedule(0, [Stop(2, None, 25, repairs=("Brakes",)), later])
        self.assertIn("Box on lap 2", gp.pits.resolve_tyres(0, box=True))
        self.assertEqual(gp.pits.plans[0], [Stop(2, WET, 25, repairs=("Brakes",), set_id=wanted), later])
        self.assertEqual(gp.allocation.fitted[0], wrong)
        self.assertIsNone(gp.pits.tyre_mismatches[0])
        gp.race.timers[0].laps = 2
        with patch("downforce.tyre_staging.Random") as rng:
            rng.return_value.random.return_value = 0.99
            gp.pits.crossing(0)
        refit = gp.pits.visits[0]
        self.tick(gp, refit.arrived + ENTRY + refit.wait + refit.tyre_wait + refit.service + 0.1)
        self.assertEqual(gp.allocation.fitted[0], wanted)
        self.assertEqual(gp.stints[0].compound, WET)

    def test_no_recovery_stop_is_booked_after_pit_entry_closes(self):
        gp = self.race()
        visit, _, wrong = self.missed_wrong_set(gp)
        with patch.object(gp.pits, "_safe", return_value=True):
            self.tick(gp, visit.arrived + ENTRY + visit.service + visit.tyre_wait + EXIT + 0.1)
        gp.race.timers[0].laps = gp.laps - 1
        self.assertIn("closed", gp.pits.resolve_tyres(0, box=True))
        self.assertEqual(gp.pits.plans[0], [])
        self.assertEqual(gp.pits.tyre_mismatches[0].actual_set_id, wrong)

    def test_reserved_set_remains_available_if_the_plan_changes_before_entry(self):
        gp = self.race()
        wanted = self.order(gp, 0, WET)
        self.stage(gp, (0.99, 0.0, 0.0))
        wrong = gp.pits.preparations[0].moves[-1]
        ordered = Stop(1, WET, 0, set_id=wanted)
        later = Stop(4, wrong.compound, 0, set_id=wrong.set_id)
        gp.pits.schedule(0, [ordered, later])
        gp.race.elapsed += 4
        visit = self.arrive(gp, 0)
        self.assertIsNone(visit.intended_tyres)
        self.assertEqual(visit.stop.set_id, wanted)
        self.assertEqual(gp.pits.plans[0], [later])
        self.assertGreater(visit.tyre_wait, 0)

    def test_changed_order_returns_set_from_its_current_position(self):
        gp = self.race()
        original = self.order(gp, 0, 2)
        self.stage(gp)
        gp.race.elapsed += 2
        before = readings(gp.pits, 0, gp.race.elapsed)[0]
        replacement = self.order(gp, 0, WET)
        gp.pits.tick()
        after = readings(gp.pits, 0, gp.race.elapsed)[0]
        self.assertEqual((after.set_id, after.requested_set_id, after.phase),
                         (original, replacement, "return"))
        self.assertAlmostEqual(after.progress, 1 - before.progress)
        self.assertEqual(gp.pits.preparations[0].moves[-1].set_id, replacement)

    def test_old_checkpoint_does_not_restage_an_in_flight_stop(self):
        gp = self.race()
        self.order(gp, 0, WET)
        self.stage(gp)
        gp.race.elapsed += 4
        visit = self.arrive(gp, 0)
        self.tick(gp, visit.arrived + ENTRY + 0.2)
        self.assertEqual(visit.tyre_wait, 0)
        data = snapshot(gp)
        del data["pits"]["preparations"]
        del data["pits"]["visits"][0]["tyre_wait"], data["pits"]["visits"][0]["wrong_car"]
        resumed = self.race()
        restore(resumed, data)
        self.tick(resumed, gp.race.elapsed + 0.3)
        self.assertIsNone(resumed.pits.preparations[0])
        self.assertGreater(resumed.pits.visits[0].progress, visit.progress)
