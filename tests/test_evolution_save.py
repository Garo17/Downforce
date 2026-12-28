"""The race, the grid and the next weekend each own their road deposits."""

import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.delegation import Delegation
from downforce.draw import H, W, font
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.race_save import restore, snapshot
from downforce.season_weekend import _restore, checkpoint
from downforce.track import Track

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def round_trip(data):
    return json.loads(json.dumps(data, allow_nan=False))


def advance(run, ticks):
    for _ in range(ticks):
        run.step()


class SurfaceCheckpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))
        cls.practice = Practice(Track(ASSETS / "Goldstone.png"))
        cls.practice.run()

    def desk(self, mode="dry"):
        desk = PitWall(self.practice, 3, 1967, mode=mode)
        desk.prepare_camera = lambda *args: None
        return desk

    def grid(self, desk):
        w = desk.weekend
        w.briefing(True)
        w.start()
        run = w.run
        advance(run, 480)
        # Lock a known timing order after a short run on the actual road.
        run.times = [[32.0 + i] * 3 for i in range(6)]
        run.best = [lap[0] for lap in run.times]
        run.order = list(range(6))
        run.status = ["DONE"] * 6
        run.active.clear()
        run._queue.clear()
        w._classify()

    def test_interrupted_practice_keeps_only_the_laps_driven(self):
        desk = self.desk()
        w = desk.weekend
        green = w.surface.to_dict()
        w.briefing(False)
        w.start()
        advance(w.run, 480)
        driven = w.run.surface.to_dict()
        self.assertNotEqual(green, driven)
        saved = round_trip(checkpoint(desk))
        self.assertEqual(saved["surface"], driven)
        self.assertEqual(w.surface.to_dict(), green)
        self.assertEqual(self.desk().weekend.surface.to_dict(), green)
        twin = self.desk()
        _restore(twin, saved)
        self.assertEqual(twin.weekend.surface.to_dict(), driven)
        self.assertEqual(twin.weekend.attempt, 0)
        self.assertIsNone(twin.weekend.grid)
        w.action("end-practice")
        self.assertEqual(w.surface.to_dict(), driven)
        w.briefing(True)
        w.start()
        self.assertEqual(w.run.surface.to_dict(), driven)
        self.assertIsNot(w.run.surface, w.surface)

    def test_wet_race_resume_keeps_dry_grid_and_four_corner_pickup(self):
        desk = self.desk("rain")
        self.grid(desk)
        grid = desk.weekend.surface.to_dict()
        desk.start()
        self.assertEqual(desk.gp.surface.to_dict(), grid)
        self.assertIsNot(desk.gp.surface, desk.weekend.surface)
        gp = desk.gp
        gp.countdown = 0
        advance(gp, 487)
        gp.cars[1].pickup = (0.75, 0.45, 0.25, 0.0)
        saved = round_trip(checkpoint(desk))
        self.assertEqual(saved["surface"], grid)
        self.assertNotEqual(saved["race"]["surface"], grid)
        # A mixed save must not silently restart on a green or a later road.
        no_grid_map, no_live_map = deepcopy(saved), deepcopy(saved)
        del no_grid_map["surface"], no_live_map["race"]["surface"], no_live_map["race"]["pickup"]
        for partially_saved in (no_grid_map, no_live_map):
            with self.assertRaises(ValueError):
                _restore(self.desk("rain"), partially_saved)
        twin = self.desk("rain")
        _restore(twin, saved)
        self.assertEqual(twin.weekend.grid.surface.to_dict(), grid)
        self.assertEqual(twin.gp.cars[1].pickup, gp.cars[1].pickup)
        self.assertEqual(snapshot(twin.gp), snapshot(gp))
        advance(gp, 137)
        advance(twin.gp, 137)
        self.assertEqual(snapshot(twin.gp), snapshot(gp))
        twin.start()
        self.assertEqual(twin.gp.surface.to_dict(), grid)
        self.assertFalse(any(any(car.pickup) for car in twin.gp.cars))

    def test_legacy_weekend_resumes_with_clean_road_and_tyres(self):
        desk = self.desk()
        green = desk.weekend.surface.to_dict()
        self.grid(desk)
        desk.start()
        desk.gp.countdown = 0
        advance(desk.gp, 120)
        saved = round_trip(checkpoint(desk))
        del saved["surface"], saved["race"]["surface"], saved["race"]["pickup"]
        twin = self.desk()
        _restore(twin, saved)
        self.assertEqual(twin.weekend.surface.to_dict(), green)
        self.assertEqual(twin.gp.surface.to_dict(), green)
        self.assertFalse(any(any(car.pickup) for car in twin.gp.cars))
        self.assertEqual(twin.gp.race.elapsed, desk.gp.race.elapsed)
        self.assertEqual(twin.gp.stints[0].tread, desk.gp.stints[0].tread)

    def test_incomplete_or_invalid_deposits_do_not_modify_a_race(self):
        desk = self.desk()
        desk.start()
        dest = desk.gp
        before = snapshot(dest)
        dest.countdown = 0
        advance(dest, 240)
        after = snapshot(dest)
        for edit in (
            lambda s: s.pop("surface"),
            lambda s: s.pop("pickup"),
            lambda s: s.update(surface={}),
            lambda s: s["surface"].update(size=[1, 1]),
            lambda s: s["surface"].update(layers=s["surface"]["layers"][:-8]),
            lambda s: s["pickup"].pop(),
            lambda s: s["pickup"][1].pop(),
            lambda s: s["pickup"][1].__setitem__(0, True),
            lambda s: s["pickup"][4].__setitem__(2, 1.01),
        ):
            bad = deepcopy(before)
            edit(bad)
            with self.assertRaises(ValueError):
                restore(dest, bad)
            self.assertEqual(snapshot(dest), after)

    def test_delegated_race_starts_on_the_qualifying_surface(self):
        career = Career(1967, laps=3, weather="dry")
        for seat in (0, 1):
            career.sign(seat, seat, 84, 3, 3)
        career.register()
        job = Delegation(career, ASSETS)
        self.assertTrue(job.practice.done.wait(30))
        job.run_slice(0)
        q = job.qualifying
        green = q.surface.to_dict()
        advance(q, 480)
        q.active.clear()
        q._queue.clear()
        job.run_slice(0)
        self.assertNotEqual(q.surface.to_dict(), green)
        self.assertEqual(job.gp.surface.to_dict(), q.surface.to_dict())
        self.assertIsNot(job.gp.surface, q.surface)
