"""Race checkpoints, pit work and crew decisions for twelve tread regions."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track


class TreadContinuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        cls.practice.run()

    def race(self):
        return GrandPrix(self.practice, 10, 1967, reliability="off")

    def test_all_six_sets_and_local_grip_resume_between_ticks(self):
        gp = self.race()
        for _ in range(1013):
            gp.step()
        saved = snapshot(gp)
        twin = self.race()
        restore(twin, json.loads(json.dumps(saved, allow_nan=False)))
        for i, stint in enumerate(twin.stints):
            self.assertEqual(stint.tread, gp.stints[i].tread)
            self.assertEqual(twin.cars[i].tread_grip, gp.cars[i].tread_grip)
            self.assertGreater(len(set(stint.tread.wear)), 1)
            self.assertGreater(len(set(stint.tread.temps)), 1)
        for _ in range(121):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(twin), snapshot(gp))
        self.assertNotEqual(saved["stints"][0]["tread"], gp.stints[0].tread.to_dict())

    def test_legacy_averages_seed_each_strip_of_the_correct_car(self):
        gp = self.race()
        saved = snapshot(gp)
        for i, row in enumerate(saved["stints"]):
            del row["tread"]
            row.update(temp=80 + i, wear=i / 8)
        restore(gp, saved)
        for i, stint in enumerate(gp.stints):
            self.assertEqual(stint.tread.temps, [80 + i] * 12)
            self.assertEqual(stint.tread.wear, [i / 8] * 12)
        saved["stints"][5]["temp"] = -1
        self.assertRaises(ValueError, restore, gp, saved)

    def test_invalid_or_mixed_formats_leave_destination_unchanged(self):
        gp = self.race()
        initial = snapshot(gp)
        for edit in (
            lambda row: row["tread"]["temps"].pop(),
            lambda row: row["tread"]["temps"].__setitem__(4, float("nan")),
            lambda row: row["tread"]["wear"].__setitem__(7, True),
            lambda row: row["tread"]["wear"].__setitem__(11, 1.01),
            lambda row: row["tread"].update(heat=[]),
            lambda row: row.pop("tread"),
            lambda row: row.update(water=2, _lift_loss=4),
            lambda row: row.update(temp=55, wear=0),
            lambda row: (row.pop("tread"), row.update(temp=60, wear=0)),
        ):
            with self.subTest(edit=edit):
                saved = deepcopy(initial)
                saved["stints"][0]["tread"]["temps"][0] = 110
                edit(saved["stints"][-1])
                self.assertRaises(ValueError, restore, gp, saved)
                self.assertEqual(snapshot(gp), initial)

    def test_service_after_checkpoint_keeps_or_replaces_the_complete_set(self):
        gp = self.race()
        for i, compound in enumerate((None, 2)):
            st = gp.stints[i]
            st.tread.temps[6] = 104
            st.tread.wear[3] = 0.71
            st.apply(gp.cars[i])
            gp.pits.schedule(i, [Stop(1, compound, 20)])
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        twin = self.race()
        restore(twin, snapshot(gp))
        for i, visit in enumerate(twin.pits.visits[:2]):
            twin.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service + 0.1
            twin.pits.tick()
            self.assertTrue(visit.fitted)
        self.assertEqual(twin.stints[0].tread, gp.stints[0].tread)
        self.assertEqual(twin.stints[1].tread.temps, [58] * 12)
        self.assertEqual(twin.stints[1].tread.wear, [0] * 12)

    def test_isolated_shoulder_triggers_radio_and_rival_stop_only(self):
        gp = self.race()
        gp.auto_pause = True
        gp.stints[0].tread.wear[5] = 0.86
        gp.pits.warnings()
        self.assertTrue(gp.alert)
        self.assertEqual(gp.pits.wear_warning[:2], [1, 0])
        self.assertIn("FR outer", gp.board[0][1])
        gp.alert = False
        gp.pits.warnings()
        self.assertFalse(gp.alert)
        for i in (0, 2):
            gp.stints[i].tread.wear[5] = 1.0
            gp.race.timers[i].laps = 4
            gp.pits.crossing(i)
        gp.pits.warnings()
        self.assertEqual(gp.pits.wear_warning[0], 2)
        self.assertIsNone(gp.pits.visits[0])
        self.assertIsNotNone(gp.pits.visits[2])

    def test_practice_and_qualifying_start_with_independent_fresh_sets(self):
        for qualifying in (False, True):
            run = TimedRun(self.practice, 1967, qualifying=qualifying)
            self.assertEqual(run.stints[0].tread.wear, [0] * 12)
            for _ in range(180):
                run.step()
            self.assertGreater(run.stints[0].tread.peak, 0)
            self.assertEqual(run.stints[1].tread.wear, [0] * 12)
