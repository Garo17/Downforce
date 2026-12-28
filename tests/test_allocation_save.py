"""The same physical tyres follow each driver through a saved weekend."""

import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.allocation import Allocation
from downforce.draw import H, W, font
from downforce.grand_prix import GrandPrix
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import _restore, checkpoint
from downforce.stint import Stint
from downforce.strategy import ENTRY, Stop
from downforce.track import Track

TRIM = (18.5, 17.5, 17.0, 16.5)


def round_trip(data):
    return json.loads(json.dumps(data, allow_nan=False))


def old_race(gp):
    """Drop only fields that did not exist in v0.14.19."""
    saved = snapshot(gp)
    del saved["allocation"]
    for row in saved["stints"]:
        del row["set_id"]
    for plan in saved["pits"]["plans"]:
        for stop in plan:
            del stop["set_id"]
    for visit in saved["pits"]["visits"]:
        if visit:
            del visit["stop"]["set_id"]
    return round_trip(saved)


class TyreCheckpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def race(self, stock=None):
        plans = [
            [Stop(0, 1, 12, TRIM, set_id="S02"), Stop(4, 2, 9, set_id="SS03")],
            [Stop(0, 0, 12, set_id="H03")],
        ]
        return GrandPrix(self.practice, 10, 1967, plans, allocation=stock)

    def desk(self):
        desk = PitWall(self.practice, 10, 1967, mode="dry")
        # Saving does not depend on a camera or a graphics context.
        desk.prepare_camera = lambda *args: None
        return desk

    def test_restart_with_used_tyre_retains_heat_history_and_future_calls(self):
        rack = Allocation()
        soft = Stint(1, 4)
        rack.fit(0, soft, "S02", "practice")
        soft.age, soft.km, soft.heated = 1.5, 1.5 * self.practice.road.track.length / 1000, True
        soft.tread.wear[3] = 0.12
        soft.rubber.blister[2] = 0.24
        rack.store(0, soft, "practice")
        gp = self.race(rack)
        gp.countdown = 0
        for _ in range(180):
            gp.step()
        gp.stints[0].heated = True
        data = round_trip(snapshot(gp))
        twin = self.race()
        restore(twin, data)
        self.assertEqual(snapshot(twin), data)
        self.assertEqual(twin.pits.plans[0][0].set_id, "SS03")
        self.assertEqual(twin.allocation.sets[0]["S02"].history, ["practice", "race"])
        self.assertEqual(twin.stints[0].cycles, 1)
        self.assertTrue(twin.stints[0].heated)
        self.assertEqual(twin.stints[0].km, gp.stints[0].km)
        self.assertEqual(twin.stints[0].setup, TRIM)
        self.assertEqual(twin.cars[0].tread_grip, gp.cars[0].tread_grip)
        for _ in range(90):
            twin.step()
            gp.step()
        self.assertEqual(snapshot(twin), snapshot(gp))
        self.assertNotEqual(snapshot(twin), data)

    def test_both_sides_of_a_pit_change_resume_without_using_an_extra_set(self):
        gp = self.race()
        gp.race.timers[0].laps = 4
        gp.pits.crossing(0)
        twin = self.race()
        restore(twin, round_trip(snapshot(gp)))
        visit = twin.pits.visits[0]
        self.assertEqual(visit.stop.set_id, "SS03")
        self.assertEqual(twin.allocation.fitted[0], "S02")
        twin.race.elapsed = visit.arrived + ENTRY + visit.service + 0.1
        twin.pits.tick()
        self.assertTrue(visit.fitted)
        self.assertEqual(twin.allocation.fitted[0], "SS03")
        restore(gp, round_trip(snapshot(twin)))
        gp.pits.tick()
        self.assertEqual(gp.stints[0].set_id, "SS03")
        self.assertEqual(gp.allocation.sets[0]["SS03"].history, ["race"])

    def test_v19_existing_flat_and_pending_stop_are_adopted(self):
        gp = self.race()
        gp.reliability.flat(0, "FR")
        gp.stints[0].age = 2.5
        gp.stints[0].tread.wear[8] = 0.48
        gp.race.timers[0].laps = 4
        gp.pits.crossing(0)
        twin = self.race()
        restore(twin, old_race(gp))
        self.assertEqual(twin.stints[0].set_id, "S01")
        self.assertAlmostEqual(twin.stints[0].km, 2.5 * gp.track.length / 1000)
        self.assertEqual(twin.stints[0].pressure.psi[1], 0)
        self.assertEqual(twin.stints[0].tread.wear[8], 0.48)
        self.assertEqual(twin.pits.visits[0].stop.set_id, "SS01")
        restore(gp, round_trip(snapshot(twin)))
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_old_plan_books_only_the_available_sets_and_preserves_pit_work(self):
        desk = self.desk()
        saved = checkpoint(desk)
        del saved["set_choices"], saved["allocation"]
        for plan in saved["strategy"]:
            for stop in plan:
                del stop["set_id"]
        row = saved["strategy"][0][0]
        saved["strategy"][0] = [dict(row, compound=2, lap=lap) for lap in (0, 2, 4, 6, 8)]
        _restore(desk, saved)
        self.assertEqual([s.compound for s in desk.plans[0]], [2, 2, 2, 1, 1])
        desk.start()
        gp = desk.gp
        gp.race.timers[0].laps = 2
        gp.pits.crossing(0)
        visit = gp.pits.visits[0]
        gp.race.elapsed = visit.arrived + ENTRY + visit.service + 0.1
        gp.pits.tick()
        self.assertTrue(visit.fitted)
        gp.pits.plans[0] = [Stop(lap, 2, 7, TRIM, ("Brakes",)) for lap in (4, 6, 8)]
        raw = old_race(gp)
        # Rebuild with the same race engineers, strategist and pit crew. Only
        # the tyre records are being migrated in this fixture.
        desk.start()
        twin = desk.gp
        restore(twin, raw)
        mounted = twin.stints[0].set_id
        self.assertEqual(twin.pits.visits[0].stop.set_id, mounted)
        self.assertEqual([s.compound for s in twin.pits.plans[0]], [2, 2, 1])
        self.assertEqual(twin.pits.plans[0][-1], Stop(8, 1, 7, TRIM, ("Brakes",)))
        twin.pits.tick()
        self.assertEqual(twin.allocation.sets[0][mounted].history, ["race"])

    def test_corrupt_or_mismatched_sets_are_rejected_before_mutation(self):
        gp = self.race()
        before = snapshot(gp)
        for edit in (
            lambda s: s.pop("allocation"),
            lambda s: s["allocation"]["sets"][5].pop("W03"),
            lambda s: s["stints"][0].update(set_id="S04"),
            lambda s: s["allocation"]["sets"][0]["S02"].update(age=0.3),
            lambda s: s["allocation"]["sets"][1]["H03"].update(cycles=True),
            lambda s: s["allocation"]["sets"][1]["H03"]["tread"]["wear"].__setitem__(0, 0.5),
            lambda s: s["pits"]["plans"][0][0].update(set_id="S01"),
            lambda s: s["pits"]["plans"][0][0].update(compound=None),
        ):
            bad = deepcopy(before)
            edit(bad)
            with self.assertRaises(ValueError):
                restore(gp, bad)
            self.assertEqual(snapshot(gp), before)

    def test_weekend_choices_reservations_and_pre_allocation_migration(self):
        desk = self.desk()
        w = desk.weekend
        w.picks[0] = "S03"
        w.set_choices["rain", True][1] = "W03"
        w.allocation.sets[1]["W03"].reserve = "qualifying"
        desk.plans[0] = [Stop(0, 0, 15, set_id="H03"), Stop(4, 2, 9, set_id="SS02")]
        saved = round_trip(checkpoint(desk))
        twin = self.desk()
        _restore(twin, deepcopy(saved))
        self.assertEqual(twin.weekend.set_choices, w.set_choices)
        self.assertEqual(twin.weekend.allocation.to_dict(), w.allocation.to_dict())
        self.assertEqual(twin.plans, desk.plans)
        for edit in (
            lambda s: s.pop("set_choices"),
            lambda s: s["set_choices"][0].__setitem__(0, "W02"),
            lambda s: s["strategy"][0][0].update(set_id="H04"),
        ):
            bad = deepcopy(saved)
            edit(bad)
            with self.assertRaises(ValueError):
                _restore(self.desk(), bad)
        del saved["set_choices"], saved["allocation"]
        for plan in saved["strategy"]:
            for stop in plan:
                del stop["set_id"]
        old = self.desk()
        _restore(old, saved)
        self.assertEqual(old.weekend.allocation.to_dict(), Allocation().to_dict())
        self.assertIsNone(old.plans[0][0].set_id)

    def test_qualifying_report_and_pre_grid_inventory_survive_a_suspended_race(self):
        desk = self.desk()
        w = desk.weekend
        w.briefing(True)
        w.picks[0] = "SS02"
        w.start()
        for _ in range(120):
            w.run.step()
        aborted = checkpoint(desk)
        desk = self.desk()
        _restore(desk, aborted)
        w = desk.weekend
        self.assertIsNone(w.grid)
        self.assertEqual(w.allocation.sets[0]["SS02"].history, ["qualifying"])
        w.briefing(True)
        w.picks[0] = "SS03"
        w.start()
        run = w.run
        for _ in range(240):
            run.step()
        run.times = [[32.0 + i] * 3 for i in range(6)]
        run.best = [lap[0] for lap in run.times]
        run.order = list(range(6))
        run.status = ["DONE"] * 6
        run.active.clear()
        run._queue.clear()
        w._classify()
        report = run.stints[0]
        self.assertGreater(report.km, 0)
        desk.start()
        saved = round_trip(checkpoint(desk))
        twin = self.desk()
        _restore(twin, saved)
        self.assertEqual(snapshot(twin.gp), snapshot(desk.gp))
        self.assertEqual(twin.weekend.allocation.to_dict(), w.allocation.to_dict())
        copy = twin.weekend.grid.stints[0]
        self.assertEqual(copy.set_id, "SS03")
        self.assertEqual(copy.km, report.km)
        self.assertEqual(copy.tread, report.tread)
        self.assertEqual(copy.pressure, report.pressure)
        self.assertTrue(twin.weekend.grid._banked)
        twin.start()
        self.assertEqual(snapshot(twin.gp), snapshot(desk.gp))

    def test_partial_practice_spends_only_rubber_that_has_rolled(self):
        desk = self.desk()
        w = desk.weekend
        w.briefing(False)
        w.start()
        run = w.run
        for _ in range(120):
            run.step()
        code = run.stints[0].set_id
        self.assertEqual(run.active, {0})
        run.stints[0].heated = True
        before = run.allocation.to_dict()
        saved = round_trip(checkpoint(desk))
        self.assertEqual(saved, round_trip(checkpoint(desk)))
        self.assertEqual(run.allocation.to_dict(), before)
        self.assertFalse(run._banked)
        self.assertFalse(w.allocation.sets[0][code].history)
        twin = self.desk()
        _restore(twin, saved)
        other = twin.weekend
        item = other.allocation.sets[0][code]
        self.assertEqual(item.history, ["practice"])
        self.assertEqual(item.km, run.stints[0].km)
        self.assertEqual(item.cycles, 1)
        self.assertFalse(any(tyre.history for row in other.allocation.sets[1:] for tyre in row.values()))
        self.assertEqual(other.learned, [0] * 6)
        self.assertEqual(other.attempt, 0)
