"""Gearboxes follow each team car, its practice laps and its signed results."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.brake_setup import BrakeSetup
from downforce.career import Career
from downforce.championship import Season
from downforce.delegation import Delegation
from downforce.draw import H, W, font
from downforce.gear_setup import GearSetup, factory, setup_entry
from downforce.ground_effect import FloorGrid
from downforce.race_save import restore, snapshot
from downforce.season_book import SeasonBook
from downforce.season_weekend import checkpoint, open_round
from downforce.suspension import factory as suspension
from downforce.timed_runs import timing_order
from downforce.turbo_era import EraGrid
from tests.test_championship import race
from tests.test_era_career import ASSETS, lock, winter

PAIR = factory(4), GearSetup(final=347, power=45, coast=25, preload=60)
SIX = factory(6), PAIR[1]
PADDLES = replace(SIX[0], paddles=True), PAIR[0]


class GearEntries(unittest.TestCase):
    def test_sign_off_checks_both_sessions_and_preserves_each_round(self):
        season = Season(101)
        self.assertNotIn("gear_setup", season.to_dict())
        season.set_gear_setup(PAIR)
        self.assertEqual(season.race_options(), {"gear_setup": PAIR})
        gp, grid = race(season)
        gp.gear_setup, grid.gear_setup = PAIR, PAIR[::-1]
        self.assertRaises(ValueError, season.record, gp, grid)
        gp.gear_setup, grid.gear_setup = None, PAIR
        self.assertRaises(ValueError, season.record, gp, grid)
        self.assertFalse(season.records)
        gp.gear_setup = PAIR
        season.record(gp, grid)
        season.set_gear_setup(None)
        season.record(*race(season))
        saved = season.to_dict()
        self.assertNotIn("gear_setup", saved["records"][1])
        loaded = Season._decode(json.dumps(saved))
        self.assertNotIn("gear_setup", loaded.race_options())
        self.assertEqual([r.gear_setup for r in loaded.records], [PAIR, None])
        saved["records"][0]["gear_setup"] = setup_entry(SIX)
        self.assertRaises(ValueError, Season._decode, json.dumps(saved))

    def test_practice_can_change_setups_until_the_grid_is_locked(self):
        season = Season(102)
        season.checkpoint = {"attempt": 1}
        season.set_gear_setup(PAIR)
        loaded = Season._decode(json.dumps(season.to_dict()))
        self.assertEqual(loaded.checkpoint["gear_setup"], setup_entry(PAIR))
        loaded.set_gear_setup(None)
        self.assertEqual(loaded.checkpoint, {"attempt": 1})
        for key in ("grid", "race", "legacy_ground", "legacy_formula"):
            loaded.checkpoint = {key: True}
            self.assertTrue(loaded.gear_setup_locked)
            self.assertRaises(ValueError, loaded.set_gear_setup, PAIR)
            self.assertIsNone(loaded.gear_setup)

    def test_unavailable_malformed_and_inconsistent_pairs_are_rejected(self):
        season = Season(103)
        for bad in (list(PAIR), PAIR[:1], (PAIR[0], None), SIX, PADDLES):
            self.assertRaises(ValueError, season.set_gear_setup, bad)
        season.set_gear_setup(PAIR)
        first, second = setup_entry(PAIR)
        for bad in (
            None,
            [first],
            [None, second],
            setup_entry(SIX),
            [{**first, "paddles": 0}, second],
            [first, {**second, "ratios": [380, 380, 210, 100]}],
            [first, {**second, "power": 42}],
            [{**first, "final": 330.0}, second],
            [{**first, "extra": 1}, second],
        ):
            self.assertRaises(ValueError, Season.from_dict, {**season.to_dict(), "gear_setup": bad})
        for cp in (
            {},
            {"gear_setup": [second, first]},
            {"gear_setup": None},
            {"gear_setup": [first, second], "legacy_formula": True},
        ):
            self.assertRaises(ValueError, Season.from_dict, {**season.to_dict(), "checkpoint": cp})
        season.set_gear_setup(None)
        season.checkpoint = {"gear_setup": [first, second]}
        self.assertRaises(ValueError, season.to_dict)

    def test_winter_and_archives_use_the_year_of_that_season(self):
        career = winter(1988)
        career.set_gear_setup(SIX)
        self.assertRaises(ValueError, career.set_gear_setup, PADDLES)
        lock(career)
        while not career.season.complete:
            gp, grid = race(career.season)
            gp.gear_setup = grid.gear_setup = SIX
            career.record(gp, grid)
        self.assertRaises(ValueError, career.set_gear_setup, None)
        career.advance()
        self.assertEqual(career.gear_setup, SIX)
        career.set_gear_setup(PADDLES)
        loaded = Career._decode(json.dumps(career.to_dict()))
        self.assertEqual(loaded.gear_setup, PADDLES)
        archive = loaded.history[-1].season
        self.assertEqual(archive.gear_setup, SIX)
        self.assertTrue(all(r.gear_setup == SIX for r in archive.records))
        damaged = loaded.to_dict()
        damaged["history"][-1]["season"]["records"][0]["gear_setup"] = setup_entry(PADDLES)
        self.assertRaises(ValueError, Career._decode, json.dumps(damaged))


class GearWeekends(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_new_season_proposal_uses_selected_year_and_resets(self):
        with tempfile.TemporaryDirectory() as folder:
            book = SeasonBook(Path(folder), ASSETS)
            book.proposed = EraGrid(1989, False)
            book.proposed_gear_setup = PADDLES
            book.action("start-season")
            self.assertEqual(Season.load(book.path).gear_setup, PADDLES)
            book.action("new-season")
            self.assertIsNone(book.proposed_gear_setup)
            self.assertEqual(book.season.gear_setup, PADDLES)

    def test_personal_bests_preserve_fitted_gears_by_weather_and_car(self):
        season = Season(104)
        desk = open_round(season, ASSETS)
        w = desk.weekend
        for weather, pair, times in (
            ("dry", None, [32, 34]),
            ("dry", PAIR, [33, 31]),
            ("rain", PAIR[::-1], [39, None]),
        ):
            desk.gear_setup = pair
            season.set_gear_setup(pair)
            w.weather = weather
            w.briefing(False)
            w.start()
            w.run.best = times + [None] * 4
            w.run.times = [[t] if t else [] for t in w.run.best]
            w.run.order = timing_order(w.run.times, w.run.seed)
            w.run.finish()
            w._classify()
        season.checkpoint = checkpoint(desk)
        season.set_gear_setup(None)
        loaded = Season._decode(json.dumps(season.to_dict()))
        reopened = open_round(loaded, ASSETS)
        self.assertEqual(reopened.weekend.best_gears["dry"], [GearSetup(), PAIR[1]])
        self.assertEqual(reopened.weekend.best_gears["rain"], [PAIR[1], None])
        best = loaded.checkpoint["best_gears"]
        for bad in ([None, None], setup_entry(PAIR), [SIX[0].to_dict(), None], [False, None]):
            best["rain"] = bad
            self.assertRaisesRegex(ValueError, "Cannot resume", open_round, loaded, ASSETS)
        del loaded.checkpoint["best_gears"]
        legacy = open_round(loaded, ASSETS)
        self.assertEqual(legacy.weekend.best_gears["rain"], [GearSetup(), None])

    def test_live_race_keeps_sixth_gear_wear_and_other_registered_parts(self):
        season = Season(105, 3, "dry")
        season.set_formula(EraGrid(1989, False), FloorGrid(1989, False))
        season.set_gear_setup(PADDLES)
        season.set_brake_setup((BrakeSetup(55), BrakeSetup(63)))
        season.set_suspension((suspension(), None))
        desk = open_round(season, ASSETS)
        desk.weekend.grid = SimpleNamespace(
            times=[[31 + i, 32 + i, 33 + i] for i in range(6)],
            status=["DONE"] * 6,
            reasons=[""] * 6,
            order=list(range(6)),
        )
        desk.start()
        for _ in range(1080):
            desk.gp.step()
        car, health = desk.gp.cars[0], desk.gp.health[0]
        car.gear = health.last_shift = 6
        car.gear_wear = health.damage["Clutch"] = 0.25
        health.apply(car)
        season.checkpoint = checkpoint(desk)
        loaded = Season._decode(json.dumps(season.to_dict(), allow_nan=False))
        self.assertRaises(ValueError, loaded.set_gear_setup, None)
        twin = open_round(loaded, ASSETS)
        for run in (twin.weekend.grid, twin.gp):
            self.assertEqual(run.gear_setup, PADDLES)
            self.assertEqual(tuple(car.gear_setup for car in run.cars[:2]), PADDLES)
            self.assertEqual(run.brake_setup, season.brake_setup)
            self.assertEqual(run.suspension, season.suspension)
        before = snapshot(desk.gp)
        self.assertEqual(snapshot(twin.gp), before)
        self.assertEqual((twin.gp.cars[0].gear, twin.gp.cars[0].gear_wear), (6, 0.25))
        # Numeric flags compare equal to booleans in the event key.
        bad = deepcopy(before)
        gear_index = bad["event"].index(setup_entry(PADDLES))
        bad["event"][gear_index][0]["paddles"] = 1
        self.assertRaises(ValueError, restore, twin.gp, bad)
        # Car 08 has four gears. The rivals have five.
        for field, index, key, value in (
            ("cars", 1, "gear", 5),
            ("health", 1, "last_shift", 5),
            ("cars", 2, "gear", 6),
        ):
            bad = deepcopy(before)
            bad[field][index][key] = value
            self.assertRaises(ValueError, restore, twin.gp, bad)
        for wear in ([0.0] * 5, [1.01] * 6, [True] * 6):
            self.assertRaises(ValueError, restore, twin.gp, {**before, "gear_wear": wear})
        bad = before.copy()
        del bad["gear_wear"]
        self.assertRaises(ValueError, restore, twin.gp, bad)
        self.assertEqual(snapshot(twin.gp), before)
        for _ in range(120):
            twin.gp.step()
            desk.gp.step()
        self.assertEqual(snapshot(twin.gp), snapshot(desk.gp))

    def test_delegated_races_use_the_registered_pair(self):
        career = winter(1967)
        career.set_gear_setup(PAIR)
        lock(career)
        job = Delegation(career, ASSETS)
        self.assertTrue(job.practice.done.wait(30))
        # Each zero-budget slice still simulates 40 ticks. Bound the
        # qualifying session and race by simulated time on slow hosts.
        self.assertTrue(any(job.run_slice(0) for _ in range(3600)))
        for run in (job.qualifying, job.gp):
            self.assertEqual(tuple(car.gear_setup for car in run.cars[:2]), PAIR)
        self.assertEqual(career.record(job.gp, job.qualifying).gear_setup, PAIR)
