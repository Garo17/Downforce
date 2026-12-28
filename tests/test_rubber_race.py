"""Tyre incidents on track, at the pit box and in championship checkpoints."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.rubber import Rubber
from downforce.strategy import ENTRY, Stop
from downforce.timed_runs import TimedRun
from downforce.track import Track
from downforce.vehicle import Impact


class TyreIncidents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        cls.practice.run()

    def race(self, mode="normal"):
        return GrandPrix(self.practice, 10, 1967, reliability=mode)

    def test_grain_can_clear_and_return_but_alerts_do_not_repeat_per_tick(self):
        gp = self.race()
        gp.auto_pause = True
        s = gp.stints[0]
        r = s.rubber
        r.grain[2] = r.blister[7] = r.spots[1] = 0.25
        r.risk[3] = 0.80
        gp.pits.warnings()
        self.assertTrue(gp.alert)
        text = " ".join(row[1] for row in gp.board)
        for issue in (
            "FL outer graining",
            "RL middle blistering",
            "FR flat spot",
            "RR puncture risk",
        ):
            self.assertIn(issue, text)
        gp.alert = False
        gp.pits.warnings()
        self.assertFalse(gp.alert)
        self.assertEqual(gp.pits.rubber_warning, [15, 0])
        r.grain[2] = 0.05
        gp.pits.warnings()
        self.assertEqual(gp.pits.rubber_warning, [14, 0])
        r.grain[2] = 0.25
        gp.pits.warnings()
        self.assertTrue(gp.alert)

    def test_casing_failure_and_impact_share_the_flat_distance_limit(self):
        gp = self.race()
        gp.countdown = 0
        gp.stints[0].rubber.risk[2] = 1
        gp.step()
        self.assertEqual((gp.cars[0].puncture, gp.health[0].puncture), ("RL", "RL"))
        gp.reliability.impact(1, Impact(13, "front", "right"))
        self.assertEqual(gp.stints[1].rubber.risk, [0, 1, 0, 0])
        for _ in range(24):
            gp.step()
        self.assertEqual(
            sum("puncture" in text for _, i, text in gp.reliability.log if i == 0), 1
        )
        self.assertGreater(gp.health[0].flat_distance, 0)
        gp.health[0].flat_distance = 1.4
        self.assertEqual(gp.reliability.check(0), "Tyre failure")

    def test_off_disables_casing_failure_and_warnings(self):
        gp = self.race("off")
        gp.countdown = 0
        gp.stints[0].rubber.risk[0] = 1
        gp.step()
        gp.pits.warnings()
        self.assertIsNone(gp.cars[0].puncture)
        self.assertEqual(gp.pits.rubber_warning[0], 0)
        self.assertFalse(gp.pits.tyre_stop(0))

    def test_only_new_tyres_clear_damage_flats_and_crew_alerts(self):
        gp = self.race()
        for i in (0, 1):
            gp.reliability.flat(i, "RR")
            r = gp.stints[i].rubber
            r.grain[0], r.blister[4], r.spots[2] = 0.3, 0.4, 0.5
            gp.stints[i].apply(gp.cars[i])
        gp.pits.warnings()
        for i, compound in enumerate((None, 1)):
            gp.pits.schedule(i, [Stop(1, compound, 20)])
            gp.race.timers[i].laps = 1
            gp.pits.crossing(i)
        twin = self.race()
        restore(twin, snapshot(gp))
        for visit in twin.pits.visits[:2]:
            twin.race.elapsed = visit.arrived + ENTRY + visit.wait + visit.service + 0.1
            twin.pits.tick()
            self.assertTrue(visit.fitted)
        self.assertEqual(twin.stints[0].rubber, gp.stints[0].rubber)
        self.assertEqual(twin.cars[0].puncture, "RR")
        self.assertEqual(twin.stints[1].rubber, Rubber())
        self.assertIsNone(twin.cars[1].puncture)
        self.assertEqual(twin.pits.rubber_warning, [7, 0])

    def test_rivals_manage_grain_and_replace_severely_damaged_tyres(self):
        gp = self.race()
        gp.stints[2].rubber.grain[1] = 0.50
        gp._orders()
        self.assertEqual(gp.pace[2], 0)
        self.assertFalse(gp.pits.tyre_stop(2))
        gp.stints[0].rubber.risk[3] = 0.9
        gp.stints[2].rubber.spots[2] = 0.75
        gp.stints[3].rubber.blister[2] = 0.75
        gp.stints[4].rubber.risk[0] = 0.8
        gp.reliability.flat(5, "RL")
        gp.pits.plans[5] = [Stop(2, None, 10)]
        for i in (0, 2, 3, 4, 5):
            gp.race.timers[i].laps = 2
            gp.pits.crossing(i)
            if i:
                self.assertIsNotNone(gp.pits.visits[i].stop.compound)
        self.assertIsNone(gp.pits.visits[0])

    def test_timed_puncture_stops_only_this_run_and_keeps_earlier_laps(self):
        for qualifying, mode in ((True, "normal"), (False, "normal"), (False, "off")):
            run = TimedRun(self.practice, 1967, qualifying=qualifying, reliability=mode)
            run.stints[0].rubber.risk[1] = 1
            run.times[0] = [32.0]
            run.step()
            self.assertEqual(run.times[0], [32.0])
            self.assertEqual(0 in run.active, mode == "off")
            if mode != "off":
                self.assertEqual(
                    (run.status[0], run.reasons[0]), ("STOP", "FR puncture")
                )
                self.assertEqual(run.cars[0].puncture, "FR")
                run.step()
                self.assertIn(1, run.active)

    def test_checkpoint_includes_warnings_lock_duration_and_tyre_motion(self):
        gp = self.race()
        for _ in range(630):
            gp.step()
        for i, s in enumerate(gp.stints):
            r = s.rubber
            r.grain[i], r.blister[i + 2], r.spots[0], r.lock[1] = 0.3, 0.25, 0.55, 0.12
            r.risk[3] = 0.85
            s.apply_tread(gp.cars[i])
        gp.pits.warnings()
        saved = snapshot(gp)
        twin = self.race()
        restore(twin, json.loads(json.dumps(saved, allow_nan=False)))
        self.assertEqual(twin.pits.rubber_warning, gp.pits.rubber_warning)
        self.assertEqual(twin.cars[0].spots, gp.cars[0].spots)
        for _ in range(241):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_v17_and_earlier_migrate_without_curing_a_puncture(self):
        gp = self.race()
        gp.reliability.flat(0, "FL")
        saved = snapshot(gp)
        del saved["pits"]["rubber_warning"]
        for row in saved["stints"]:
            del row["rubber"]
        for version in (17, 16):
            if version == 16:
                for row in saved["stints"]:
                    del row["tread"]
                    row.update(temp=88, wear=0.3)
            twin = self.race()
            restore(twin, saved)
            self.assertEqual(twin.stints[0].rubber.risk[0], 1)
            self.assertEqual(twin.cars[0].puncture, "FL")
            self.assertEqual(twin.stints[1].rubber, Rubber())
            self.assertEqual(twin.pits.rubber_warning, [0, 0])

    def test_reject_invalid_or_mixed_checkpoint_without_mutation(self):
        gp = self.race()
        before = snapshot(gp)
        for mutate in (
            lambda save: save["stints"][2].pop("rubber"),
            lambda save: save["pits"].pop("rubber_warning"),
            lambda save: save["pits"]["rubber_warning"].__setitem__(0, 16),
            lambda save: save["stints"][0]["rubber"]["grain"].pop(),
            lambda save: save["stints"][0]["rubber"]["risk"].__setitem__(0, True),
            lambda save: save["stints"][0]["rubber"]["spots"].__setitem__(
                0, float("nan")
            ),
            lambda save: save["stints"][0]["rubber"]["blister"].__setitem__(0, 1.01),
            lambda save: save["stints"][0]["rubber"]["lock"].__setitem__(0, -0.1),
            lambda save: save["health"][0].update(puncture="FL"),
        ):
            raw = deepcopy(before)
            mutate(raw)
            self.assertRaises(ValueError, restore, gp, raw)
            self.assertEqual(snapshot(gp), before)
