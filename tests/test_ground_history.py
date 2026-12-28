"""Period floors follow the registered entry, even across suspended races."""

import json
import os
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.championship import Season
from downforce.draw import H, W, font
from downforce.ground_effect import FloorGrid
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.turbo_era import EraGrid
from tests.test_career import finish
from tests.test_championship import race
from tests.test_era_career import ASSETS, lock, winter


class FloorHistoryTests(unittest.TestCase):
    def test_debut_independent_trims_winter_carry_and_flat_bottoms(self):
        c = winter(1976)
        with self.assertRaises(ValueError):
            c.set_ground(True)
        lock(c)
        self.assertNotIn("ground", c.season.race_options())
        finish(c)
        c.advance()
        self.assertEqual(c.ground, FloorGrid(1977, False))
        c.set_ground(True, (0, 2))
        c.set_turbo(True)
        for year in range(1977, 1983):
            self.assertEqual(c.ground, FloorGrid(year, True, (0, 2)))
            lock(c)
            self.assertEqual(c.season.race_options()["ground"], c.ground)
            finish(c)
            with self.assertRaises(ValueError):
                c.set_ground(False)
            c.advance()
        self.assertEqual(c.ground, FloorGrid(1983, False))
        self.assertTrue(c.turbo)
        self.assertTrue(any("Flat bottoms" in line for line in c.journal))
        with self.assertRaises(ValueError):
            c.set_ground(True)
        lock(c)
        self.assertFalse(any(f.active for f in c.season.race_options()["ground"].floors))
        finish(c)
        c.advance()
        c = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(c.history[-2].ground_rounds, (FloorGrid(1982, True, (0, 2)),) * 12)
        self.assertEqual(c.history[-1].ground_rounds, (FloorGrid(1983, False),) * 12)
        self.assertNotIn("ground", c.to_dict())

    def test_per_round_registration_and_invalid_history(self):
        c = winter(1977)
        lock(c)
        c.record(*race(c.season))
        gp, grid = race(c.season)
        gp.ground = grid.ground = c.ground
        c.set_ground(True, (1, 2))
        for run in (gp, grid):
            with self.assertRaises(ValueError):
                c.record(gp, grid)
            run.ground = c.ground
        c.record(gp, grid)
        c = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(c.ground_rounds, [FloorGrid(1977, False), c.ground])
        for bad in ({"year": 1978}, {"tunnels": 1}, {"ride": [True, 2]}, {"ride": [1, 3]}):
            raw = c.to_dict()
            raw["ground"].update(bad)
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))
        finish(c)
        c.advance()
        for invalid in (None, FloorGrid(1979, True).to_dict()):
            raw = c.to_dict()
            raw["history"][-1]["ground_rounds"][1] = invalid
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(raw))

    def test_registered_championship_cannot_switch_floors(self):
        season = Season(40)
        era = EraGrid(1980, True)
        floor = FloorGrid(1980, True, (2, 0))
        with self.assertRaises(ValueError):
            season.set_formula(era, FloorGrid(1981, False))
        season.set_formula(era, floor)
        season.checkpoint = {"era": {"year": 1980, "turbo": True}, "ground": floor.to_dict()}
        season = Season._decode(json.dumps(season.to_dict()))
        self.assertEqual(season.ground, floor)
        self.assertEqual(season.race_options()["ground"], floor)
        gp, grid = race(season)
        gp.era = grid.era = era
        gp.ground = floor
        grid.ground = FloorGrid(1980, True)
        with self.assertRaises(ValueError):
            season.record(gp, grid)
        raw = season.to_dict()
        raw["checkpoint"]["ground"] = grid.ground.to_dict()
        with self.assertRaises(ValueError):
            Season.from_dict(raw)
        season.checkpoint = None
        grid.ground = floor
        season.record(gp, grid)
        self.assertEqual(Season._decode(json.dumps(season.to_dict())).ground, floor)


class FloorWeekendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def suspend(self, c):
        desk = open_round(c.season, ASSETS)
        desk.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        for _ in range(750):
            desk.gp.step()
        c.season.checkpoint = checkpoint(desk)
        return desk.gp

    def test_turbo_race_restores_matching_setup_and_rejects_tampering(self):
        c = winter(1981)
        c.set_ground(True, (0, 2))
        c.set_turbo(True)
        lock(c)
        gp = self.suspend(c)
        with self.assertRaises(ValueError):
            c.set_ground(False)
        loaded = Career._decode(json.dumps(c.to_dict()))
        desk = open_round(loaded.season, ASSETS)
        self.assertEqual(desk.weekend.grid.ground, c.ground)
        self.assertEqual(desk.gp.floors, c.ground.floors)
        self.assertTrue(any(car.floor_reading.load > 0 for car in desk.gp.cars))
        for car in desk.gp.cars:
            self.assertEqual(car.floor_reading, car.floor_at(car.speed, desk.gp.track))
        before = snapshot(desk.gp)
        for ride in ([1, 2], [False, 2]):
            bad = deepcopy(before)
            bad["event"][-2]["ride"] = ride
            with self.assertRaises(ValueError):
                restore(desk.gp, bad)
            self.assertEqual(snapshot(desk.gp), before)
        for _ in range(200):
            gp.step()
            desk.gp.step()
        self.assertEqual(snapshot(gp), snapshot(desk.gp))
        del c.season.checkpoint["ground"]
        with self.assertRaises(ValueError):
            open_round(c.season, ASSETS)

    def test_suspended_pre_floor_weekends_keep_their_original_grid(self):
        for version in (2, 3):
            c = winter(1977)
            lock(c)
            c.season.grid_options.pop("ground")
            if version == 2:
                c.season.grid_options.pop("era")
            gp = self.suspend(c)
            raw = c.to_dict()
            del raw["ground"], raw["ground_rounds"]
            raw["version"] = version
            if version == 2:
                del raw["turbo"], raw["turbo_rounds"]
                for row in raw["history"]:
                    del row["turbo_rounds"]
            loaded = Career._decode(json.dumps(raw))
            desk = open_round(loaded.season, ASSETS)
            self.assertIsNone(desk.gp.ground)
            self.assertEqual(snapshot(desk.gp), snapshot(gp))
            loaded.season.checkpoint = checkpoint(desk)
            loaded = Career._decode(json.dumps(loaded.to_dict()))
            self.assertNotIn("ground", loaded.season.race_options())
            loaded.record(*race(loaded.season))
            self.assertEqual(loaded.ground_rounds, [None])
            self.assertEqual(loaded.season.race_options()["ground"], FloorGrid(1977, False))
            self.assertEqual(loaded.season.race_options()["era"], EraGrid(1977, False))
