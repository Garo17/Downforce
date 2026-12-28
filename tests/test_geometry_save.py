"""Alignment follows each driver's suspension across sessions and archived years."""

import json
import os
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.career import Career
from downforce.championship import Season
from downforce.delegation import Delegation
from downforce.draw import H, W, font
from downforce.geometry import Geometry
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.suspension import factory
from tests.test_era_career import ASSETS, lock, winter
from tests.test_suspension_save import finish_with_settings

DRY = Geometry(-210, -140, 575, -10, 20)
WET = Geometry(-130, -100, 450, 5, 15)


def entry(spec, floor=None):
    return replace(factory(floor), geometry=spec)


class AlignmentEntries(unittest.TestCase):
    def test_old_axles_and_malformed_setups(self):
        season = Season(23)
        season.set_suspension((entry(DRY), factory()))
        raw = season.to_dict()
        self.assertNotIn("geometry", raw["suspension"][1])
        self.assertEqual(Season.from_dict(raw).suspension, season.suspension)
        values = raw["suspension"][0]["geometry"]
        for incorrect in (
            None,
            {},
            {**values, "caster": 1225},
            {**values, "rear_camber": -501},
            {**values, "front_toe": 9},
            {**values, "rear_toe": False},
            {**values, "front_camber": -200.0},
            {**values, "rear_caster": 100},
        ):
            with self.subTest(incorrect=incorrect):
                raw["suspension"][0]["geometry"] = incorrect
                self.assertRaises(ValueError, Season.from_dict, raw)

    def test_scrutineering_raises_the_platform_without_changing_the_angles(self):
        c = winter(1980)
        c.set_ground(True)
        c.set_suspension(tuple(entry(spec, floor) for spec, floor in zip((DRY, WET), c.ground.floors)))
        start = c.suspension
        lock(c)
        finish_with_settings(c)
        c.advance()
        loaded = Career._decode(json.dumps(c.to_dict()))
        self.assertEqual(loaded.year, 1981)
        self.assertEqual(tuple(tune.geometry for tune in loaded.suspension), (DRY, WET))
        self.assertEqual(loaded.suspension[1].front.height, 60)
        self.assertEqual(loaded.history[-1].season.records[0].suspension, start)


class GeometryContinuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_dry_and_wet_practice_results_remember_different_angles(self):
        s = Season(51)
        d = open_round(s, ASSETS)
        w = d.weekend
        for weather, spec in (("dry", DRY), ("rain", WET)):
            d.suspension = (entry(spec), None)
            s.set_suspension(d.suspension)
            w.briefing(False)
            w.weather = weather
            w.start()
            self.assertEqual(w.run.cars[0].suspension.setup.geometry, spec)
            w.run.best = [31.75 + i for i in range(6)]
            w.run.times = [[t] for t in w.run.best]
            w.run.order = list(range(6))
            w.run.finish()
            w._classify()
        s.checkpoint = checkpoint(d)
        s = Season._decode(json.dumps(s.to_dict()))
        again = open_round(s, ASSETS)
        self.assertEqual(again.weekend.best_suspensions["dry"], [entry(DRY), None])
        self.assertEqual(again.weekend.best_suspensions["rain"], [entry(WET), None])
        s.checkpoint["best_suspensions"]["dry"][0]["geometry"]["front_toe"] = 150
        self.assertRaises(ValueError, open_round, s, ASSETS)

    def test_in_motion_race_restores_alignment_temperature_and_remaining_life(self):
        c = winter(1982)
        c.set_turbo(True)
        c.set_ground(True)
        c.set_suspension(tuple(entry(spec, floor) for spec, floor in zip((DRY, WET), c.ground.floors)))
        lock(c)
        d = open_round(c.season, ASSETS)
        d.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        d.start()
        for _ in range(1350):
            d.gp.step()
        c.season.checkpoint = checkpoint(d)
        copy = Career._decode(json.dumps(c.to_dict(), allow_nan=False))
        race = open_round(copy.season, ASSETS).gp
        self.assertEqual([car.alignment for car in race.cars], [car.alignment for car in d.gp.cars])
        for _ in range(240):
            race.step()
            d.gp.step()
        saved = snapshot(d.gp)
        self.assertEqual(saved, snapshot(race))
        self.assertGreater(race.stints[0].wear, 0)
        self.assertEqual(race.stints[1].life, d.gp.stints[1].life)
        self.assertEqual(race.stints[0].temp, d.gp.stints[0].temp)
        saved["event"][-3][1]["geometry"]["caster"] += 25
        self.assertRaises(ValueError, restore, race, saved)
        self.assertEqual(snapshot(race), snapshot(d.gp))

    def test_delegated_round_preserves_mixed_aligned_and_stock_entries(self):
        c = winter(1967)
        c.set_suspension((None, entry(DRY)))
        lock(c)
        run = Delegation(c, ASSETS)
        self.assertTrue(run.practice.done.wait(30))
        # Each zero-budget slice still simulates 40 ticks. Bound the
        # qualifying session and race by simulated time on slow hosts.
        self.assertTrue(any(run.run_slice(0) for _ in range(3600)))
        for session in (run.qualifying, run.gp):
            self.assertEqual(session.cars[1].suspension.setup.geometry, DRY)
            self.assertTrue(all(car.alignment is None for i, car in enumerate(session.cars) if i != 1))
        self.assertEqual(c.record(run.gp, run.qualifying).suspension, c.suspension)
