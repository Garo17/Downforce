"""Historical registration, migrated weekends and archived engine choices."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.boost import RACE
from downforce.career import Career
from downforce.draw import H, W, font
from downforce.engine_specs import V12
from downforce.race_save import snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.turbo_era import EraGrid
from tests.test_career import finish
from tests.test_championship import race

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def lock(c):
    for seat in (0, 1):
        c.sign(seat, seat, 84, 3, 3)
    c.register()


def winter(year, *, seed=1967, laps=1):
    c = Career(seed, laps=laps, weather="dry", reliability="off")
    while c.year < year:
        lock(c)
        finish(c)
        c.advance()
    return c


class RegistrationTests(unittest.TestCase):
    def test_debut_mandate_atmospheric_return_and_ban(self):
        c = winter(1976)
        with self.assertRaises(ValueError):
            c.set_turbo(True)
        for year in range(1976, 1990):
            self.assertEqual(c.year, year)
            if year == 1977:
                self.assertFalse(c.turbo)
                c.set_turbo(True)
            if year == 1978:
                self.assertTrue(c.turbo)
                c.set_turbo(False)
            if year == 1986:
                self.assertTrue(c.turbo)
                with self.assertRaises(ValueError):
                    c.set_turbo(False)
            if year == 1987:
                c.set_turbo(False)
                self.assertEqual(c.era.engines[0].litres, 3.5)
            if year == 1988:
                c.set_turbo(True)
            if year == 1989:
                self.assertFalse(c.turbo)
                self.assertTrue(all(not e.turbo for e in c.era.engines))
                with self.assertRaises(ValueError):
                    c.set_turbo(True)
            lock(c)
            self.assertEqual(c.season.race_options()["era"], c.era)
            finish(c)
            with self.assertRaises(ValueError):
                c.set_turbo(True)
            if year < 1989:
                c.advance()
        loaded = Career._decode(json.dumps(c.to_dict()))
        for year in range(1976, 1989):
            entry = loaded.history[year - 1967]
            self.assertEqual(entry.turbo_rounds, (year in (1977, 1986, 1988),) * 12)
        self.assertEqual(loaded.era, EraGrid(1989, False))

    def test_engine_switches_are_recorded_and_weekend_lock_is_enforced(self):
        c = winter(1977)
        lock(c)
        c.record(*race(c.season))
        gp, grid = race(c.season)
        gp.era = grid.era = c.era
        c.set_turbo(True)
        with self.assertRaises(ValueError):
            c.record(gp, grid)
        c.season.checkpoint = {"era": {"year": 1977, "turbo": True}}
        with self.assertRaises(ValueError):
            c.set_turbo(False)
        c.season.checkpoint = None
        c.record(*race(c.season))
        c = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(c.turbo_rounds, [False, True])
        self.assertEqual(c.era, EraGrid(1977, True))
        finish(c)
        c.advance()
        self.assertEqual(c.history[-1].turbo_rounds, (False,) + (True,) * 11)

    def test_illegal_current_and_archived_engines_rejected(self):
        c = winter(1989)
        for row in (
            {"turbo": True},
            {"turbo": 0},
            {"turbo_rounds": [False]},
        ):
            with self.assertRaises(ValueError):
                Career._decode(json.dumps({**c.to_dict(), **row}))
        for year, illegal in ((1976, True), (1986, False), (1988, 1)):
            data = json.loads(json.dumps(c.to_dict()))
            data["history"][year - 1967]["turbo_rounds"][1] = illegal
            with self.assertRaises(ValueError):
                Career._decode(json.dumps(data))


class WeekendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def running(self, c):
        desk = open_round(c.season, ASSETS, team_engine=replace(V12, turbo=RACE))
        desk.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        for _ in range(610):
            desk.gp.step()
        c.season.checkpoint = checkpoint(desk)
        return desk

    def test_only_the_rival_turbos_are_saved_and_restored(self):
        c = winter(1988)
        c.set_turbo(False)
        lock(c)
        desk = self.running(c)
        saved = c.season.checkpoint
        self.assertEqual(saved["era"], {"year": 1988, "turbo": False})
        self.assertNotIn("turbo", saved)
        self.assertEqual(len(saved["race"]["turbos"]), 2)
        loaded = Career._decode(json.dumps(c.to_dict()))
        other = open_round(loaded.season, ASSETS, team_engine=replace(V12, turbo=RACE))
        self.assertEqual(other.weekend.grid.era, c.era)
        self.assertEqual(other.gp.team_engine, c.era.engines[0])
        self.assertIsNone(other.gp.cars[0].turbo)
        for _ in range(180):
            desk.gp.step()
            other.gp.step()
        self.assertEqual(snapshot(other.gp), snapshot(desk.gp))
        saved.pop("era")
        with self.assertRaisesRegex(ValueError, "Cannot resume"):
            open_round(c.season, ASSETS)

    def test_old_fitted_weekend_survives_then_the_ban_applies(self):
        c = winter(1989)
        lock(c)
        original_wings = c.history[-1].fitments
        c.season.grid_options.pop("era")
        desk = self.running(c)
        raw = c.to_dict()
        raw["version"] = 2
        del raw["turbo"], raw["turbo_rounds"]
        for old in raw["history"]:
            del old["turbo_rounds"]
        original = json.dumps(raw).encode()
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "career.json"
            path.write_bytes(original)
            c = Career.load(path)
            self.assertEqual(c.history[-1].turbo_rounds, (None,) * 12)
            self.assertEqual(c.history[-1].fitments, original_wings)
            reopened = open_round(c.season, ASSETS)
            self.assertEqual(snapshot(reopened.gp), snapshot(desk.gp))
            c.season.checkpoint = checkpoint(reopened)
            c.save(path)
            (copy,) = path.parent.glob("history/career-v2-*.json")
            self.assertEqual(copy.read_bytes(), original)
            c = Career.load(path)
        self.assertNotIn("era", c.season.race_options())
        c.record(*race(c.season))
        self.assertEqual(c.season.race_options()["era"], EraGrid(1989, False))
        c.record(*race(c.season))
        self.assertEqual(c.turbo_rounds, [None, False])
