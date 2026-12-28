"""Two independent brake settings follow the entered team and its practice times."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pygame as pg

from downforce.brake_setup import BrakeSetup, setup_entry
from downforce.career import Career
from downforce.championship import Season
from downforce.delegation import Delegation
from downforce.draw import H, W, font
from downforce.race_save import restore, snapshot
from downforce.season_book import SeasonBook
from downforce.season_weekend import checkpoint, open_round
from downforce.suspension import factory
from downforce.timed_runs import timing_order
from tests.test_championship import race
from tests.test_era_career import ASSETS, lock, winter

PAIR = BrakeSetup(63, 110, 5, 3), BrakeSetup(56, 90, 2, 4)


class BrakeEntries(unittest.TestCase):
    def test_registered_pair_is_checked_before_sign_off_and_archived_per_round(self):
        season = Season(40)
        self.assertNotIn("brake_setup", season.to_dict())
        season.set_brake_setup(PAIR)
        self.assertEqual(season.race_options(), {"brake_setup": PAIR})
        gp, grid = race(season)
        gp.brake_setup = PAIR
        grid.brake_setup = PAIR[::-1]
        self.assertRaises(ValueError, season.record, gp, grid)
        grid.brake_setup, gp.brake_setup = PAIR, None
        self.assertRaises(ValueError, season.record, gp, grid)
        self.assertFalse(season.records)
        gp.brake_setup = PAIR
        season.record(gp, grid)
        season.set_brake_setup(None)
        season.record(*race(season))
        saved = season.to_dict()
        self.assertNotIn("brake_setup", saved["records"][1])
        loaded = Season._decode(json.dumps(saved))
        self.assertNotIn("brake_setup", loaded.race_options())
        self.assertEqual([r.brake_setup for r in loaded.records], [PAIR, None])

    def test_practice_changes_update_checkpoint_and_lock_with_the_grid(self):
        season = Season(41)
        season.checkpoint = {"attempt": 1}
        season.set_brake_setup(PAIR)
        loaded = Season._decode(json.dumps(season.to_dict()))
        self.assertEqual(loaded.checkpoint["brake_setup"], setup_entry(PAIR))
        loaded.set_brake_setup(None)
        self.assertEqual(loaded.checkpoint, {"attempt": 1})
        for key in ("grid", "race", "legacy_ground", "legacy_formula"):
            loaded.checkpoint = {key: True}
            self.assertTrue(loaded.brake_setup_locked)
            self.assertRaises(ValueError, loaded.set_brake_setup, PAIR)
            self.assertIsNone(loaded.brake_setup)

    def test_bad_entries_and_checkpoint_disagreements_are_rejected(self):
        season = Season(42)
        for bad in (list(PAIR), PAIR[:1], (PAIR[0], None)):
            self.assertRaises(ValueError, season.set_brake_setup, bad)
        season.set_brake_setup(PAIR)
        first, second = setup_entry(PAIR)
        for bad in (
            None, [first], [None, second], [first, {**second, "bias": 56.0}],
            [{**first, "rear": True}, second], [first, {**second, "pressure": 93}],
            [first, {**second, "extra": 1}],
        ):
            self.assertRaises(ValueError, Season.from_dict, {**season.to_dict(), "brake_setup": bad})
        for cp in (
            {}, {"brake_setup": [second, first]}, {"brake_setup": None},
            {"legacy_formula": True, "brake_setup": [first, second]},
        ):
            self.assertRaises(ValueError, Season.from_dict, {**season.to_dict(), "checkpoint": cp})
        season.set_brake_setup(None)
        season.checkpoint = {"brake_setup": [first, second]}
        self.assertRaises(ValueError, season.to_dict)

    def test_career_retains_settings_through_winter_and_preserves_year_history(self):
        career = winter(1967)
        career.set_brake_setup(PAIR)
        lock(career)
        while not career.season.complete:
            gp, grid = race(career.season)
            gp.brake_setup = grid.brake_setup = career.brake_setup
            career.record(gp, grid)
        self.assertRaises(ValueError, career.set_brake_setup, None)
        career.advance()
        self.assertEqual(career.brake_setup, PAIR)
        career.set_brake_setup(PAIR[::-1])
        loaded = Career._decode(json.dumps(career.to_dict()))
        self.assertEqual(loaded.brake_setup, PAIR[::-1])
        archive = loaded.history[-1].season
        self.assertEqual(archive.brake_setup, PAIR)
        self.assertTrue(all(record.brake_setup == PAIR for record in archive.records))
        damaged = loaded.to_dict()
        damaged["history"][-1]["season"]["records"][0]["brake_setup"][1]["front"] = 0
        self.assertRaises(ValueError, Career._decode, json.dumps(damaged))


class BrakeWeekends(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_new_season_proposal_is_saved_and_cleared_for_the_next_campaign(self):
        with tempfile.TemporaryDirectory() as folder:
            book = SeasonBook(Path(folder), ASSETS)
            book.proposed_brake_setup = PAIR
            book.action("start-season")
            self.assertEqual(Season.load(book.path).brake_setup, PAIR)
            book.action("new-season")
            self.assertIsNone(book.proposed_brake_setup)
            self.assertEqual(book.season.brake_setup, PAIR)

    def test_weather_recall_tracks_each_best_lap_including_standard_brakes(self):
        season = Season(43)
        desk = open_round(season, ASSETS)
        w = desk.weekend
        for weather, pair, times in (
            ("dry", None, [32, 34]),
            ("dry", PAIR, [33, 31]),
            ("rain", PAIR[::-1], [39, None]),
        ):
            desk.brake_setup = pair
            season.set_brake_setup(pair)
            w.weather = weather
            w.briefing(False)
            w.start()
            w.run.best = times + [None] * 4
            w.run.times = [[t] if t else [] for t in w.run.best]
            w.run.order = timing_order(w.run.times, w.run.seed)
            w.run.finish()
            w._classify()
        season.checkpoint = checkpoint(desk)
        season.set_brake_setup(None)
        loaded = Season._decode(json.dumps(season.to_dict()))
        reopened = open_round(loaded, ASSETS)
        self.assertEqual(reopened.weekend.best_brakes["dry"], [BrakeSetup(), PAIR[1]])
        self.assertEqual(reopened.weekend.best_brakes["rain"], [PAIR[1], None])
        best = loaded.checkpoint["best_brakes"]
        best["rain"][1] = PAIR[0].to_dict()
        self.assertRaisesRegex(ValueError, "Cannot resume", open_round, loaded, ASSETS)
        best["rain"][1] = None
        best["dry"][0]["pressure"] = 100.0
        self.assertRaisesRegex(ValueError, "Cannot resume", open_round, loaded, ASSETS)
        del loaded.checkpoint["best_brakes"]
        legacy = open_round(loaded, ASSETS)
        self.assertEqual(legacy.weekend.best_brakes["rain"], [BrakeSetup(), None])

    def test_live_turbo_race_matches_after_resume_and_rejects_wrong_setup(self):
        career = winter(1981)
        career.set_ground(True)
        career.set_turbo(True)
        career.set_suspension(tuple(factory(f) for f in career.ground.floors[:2]))
        career.set_brake_setup(PAIR)
        lock(career)
        desk = open_round(career.season, ASSETS)
        desk.weekend.grid = SimpleNamespace(
            times=[[31 + i, 32 + i, 33 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        for _ in range(1080):
            desk.gp.step()
        career.season.checkpoint = checkpoint(desk)
        loaded = Career._decode(json.dumps(career.to_dict(), allow_nan=False))
        self.assertRaises(ValueError, loaded.set_brake_setup, None)
        other = open_round(loaded.season, ASSETS)
        for run in (other.weekend.grid, other.gp):
            self.assertEqual(run.brake_setup, PAIR)
            self.assertEqual([car.brakes.setup for car in run.cars], list(PAIR) + [BrakeSetup()] * 4)
        for _ in range(120):
            other.gp.step()
            desk.gp.step()
        before = snapshot(desk.gp)
        self.assertEqual(snapshot(other.gp), before)
        invalid = snapshot(desk.gp)
        invalid["event"][-4][0]["bias"] = float(PAIR[0].bias)
        self.assertRaises(ValueError, restore, other.gp, invalid)
        self.assertEqual(snapshot(other.gp), before)
        invalid = snapshot(desk.gp)
        del invalid["brakes"]
        self.assertRaises(ValueError, restore, other.gp, invalid)

    def test_delegated_races_apply_and_record_both_car_settings(self):
        career = winter(1967)
        career.set_brake_setup(PAIR)
        lock(career)
        job = Delegation(career, ASSETS)
        self.assertTrue(job.practice.done.wait(30))
        # Each zero-budget slice still simulates 40 ticks. Bound the
        # qualifying session and race by simulated time on slow hosts.
        self.assertTrue(any(job.run_slice(0) for _ in range(3600)))
        for run in (job.qualifying, job.gp):
            self.assertEqual(tuple(car.brakes.setup for car in run.cars[:2]), PAIR)
        self.assertEqual(career.record(job.gp, job.qualifying).brake_setup, PAIR)
