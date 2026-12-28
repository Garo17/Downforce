"""A suspended turbo weekend keeps its settings, rotor state and running costs."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.boost import LARGE, RACE, SMALL
from downforce.career import Career
from downforce.career_book import CareerBook
from downforce.championship import Season
from downforce.delegation import Delegation
from downforce.draw import H, W, font
from downforce.engine_specs import ENGINES, SPECS, tune
from downforce.grand_prix import GrandPrix
from downforce.practice import Practice
from downforce.race_save import read_turbo_setup, restore, snapshot, turbo_setup
from downforce.season_weekend import checkpoint, open_round
from downforce.stint import BOOST_LIMIT, COOLING_LIMIT
from downforce.track import Track
from tests.test_era_career import lock, winter

ASSETS = Path(__file__).resolve().parents[1] / "circuits"
TEAM = replace(
    tune(ENGINES["V6"], 1.5, 12400, 0.84),
    turbo=replace(LARGE, boost=2.05, lag=0.58),
)


class BoostSaveTests(unittest.TestCase):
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

    def race(self, engine=TEAM):
        return GrandPrix(self.practice, 3, 1967, team_engine=engine)

    def test_layout_and_tuning_round_trip_without_importing_engine_geometry(self):
        for spec in SPECS:
            for unit in (SMALL, RACE, LARGE):
                for length in (0.7, 0.92, 1.0, 1.3):
                    engine = replace(tune(spec, 2.3, 13400, length), turbo=unit)
                    raw = json.loads(json.dumps(turbo_setup(engine)))
                    self.assertEqual(read_turbo_setup(raw), engine)
        for edit in (
            {"layout": "Unknown"},
            {"headers": []},
            {"unit": "Unknown"},
            {"litres": False},
            {"boost": True},
            {"redline": -1},
            {"lag": 0},
            {"length": float("nan")},
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                read_turbo_setup({**turbo_setup(TEAM), **edit})

    def test_rolling_checkpoint_preserves_mixture_cooling_and_both_rotors(self):
        gp = self.race()
        gp.pits.mix(0, 0)
        gp.temperature[1] = 115
        for _ in range(610):
            gp.step()
        self.assertTrue(gp.cooling[1])
        self.assertGreater(gp.cars[0].turbo.stress, 0)
        self.assertGreater(gp.cars[1].turbo.stress, 0)
        saved = json.loads(json.dumps(snapshot(gp), allow_nan=False))
        self.assertNotEqual(*saved["turbos"])
        twin = self.race()
        restore(twin, saved)
        self.assertEqual(snapshot(twin), saved)
        self.assertEqual(twin.cars[0].boost_limit, BOOST_LIMIT[0])
        self.assertEqual(twin.cars[1].cooling_limit, COOLING_LIMIT)
        for _ in range(400):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))

    def test_bad_rotor_or_wrong_fitting_is_rejected_before_restore(self):
        gp = self.race()
        gp.step()
        saved = snapshot(gp)
        self.assertRaises(ValueError, restore, self.race(None), saved)
        self.assertRaises(ValueError, restore, self.race(replace(TEAM, turbo=SMALL)), saved)
        dest = self.race()
        before = snapshot(dest)
        for edit in (
            lambda data: data["turbos"].pop(),
            lambda data: data["turbos"][1].update(pressure=1.01),
            lambda data: data["turbos"][0].update(speed=-1),
            lambda data: data["turbos"][0].update(gate=False),
            lambda data: data["turbos"][0].update(stress=3.01),
            lambda data: data["turbos"][1].update(pedal=float("nan")),
            lambda data: data["turbos"][1].update(spec="other"),
        ):
            broken = deepcopy(saved)
            edit(broken)
            self.assertRaises(ValueError, restore, dest, broken)
            self.assertEqual(snapshot(dest), before)

    def test_legacy_weekend_can_change_sound_but_cannot_get_a_turbo_on_resume(self):
        season = Season(1967, 1, "dry", "off")
        ordinary = open_round(season, ASSETS)
        season.checkpoint = checkpoint(ordinary)
        self.assertNotIn("turbo", season.checkpoint)
        audio = open_round(season, ASSETS, team_engine=ENGINES["I4"])
        self.assertEqual(audio.team_engine, ENGINES["I4"])
        reopened = open_round(season, ASSETS, team_engine=TEAM)
        self.assertIsNone(reopened.team_engine)
        reopened.start()
        self.assertNotIn("turbos", snapshot(reopened.gp))
        self.assertTrue(all(c.turbo is None for c in reopened.gp.cars))
        season.checkpoint["turbo"] = {"unit": "invalid"}
        with self.assertRaisesRegex(ValueError, "Cannot resume"):
            open_round(season, ASSETS)

    def test_delegated_grid_and_saved_career_keep_the_engine_despite_a_garage_change(self):
        career = winter(1977)
        career.set_turbo(True)
        lock(career)
        legal = career.era.engines[0]
        self.assertNotEqual(legal, TEAM)
        job = Delegation(career, ASSETS, team_engine=TEAM)
        self.assertTrue(job.practice.done.wait(30))
        # Each zero-budget slice still simulates 40 ticks. Bound the
        # qualifying session and race by simulated time on slow hosts.
        self.assertTrue(any(job.run_slice(0) for _ in range(3600)))
        self.assertEqual(job.qualifying.team_engine, legal)
        self.assertEqual(job.gp.team_engine, legal)
        with tempfile.TemporaryDirectory() as home:
            book = CareerBook(Path(home), ASSETS)
            book.career, book.season = career, career.season
            desk = book.enter(team_engine=TEAM)
            desk.weekend.grid = job.qualifying
            desk.start()
            for _ in range(560):
                desk.gp.step()
            book.save_weekend(desk)
            book.career = Career.load(book.path)
            book.season = book.career.season
            reopened = book.enter(team_engine=replace(TEAM, turbo=SMALL))
            self.assertTrue(reopened.paused)
            self.assertEqual(reopened.team_engine, legal)
            self.assertEqual(reopened.weekend.grid.team_engine, legal)
            self.assertEqual(snapshot(reopened.gp), snapshot(desk.gp))
