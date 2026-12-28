"""The axle settings and transient platform state follow cars 07 and 08."""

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
from downforce.ground_effect import FloorGrid
from downforce.race_save import restore, snapshot
from downforce.season_weekend import checkpoint, open_round
from downforce.suspension import factory
from downforce.turbo_era import EraGrid
from tests.test_championship import race
from tests.test_era_career import ASSETS, lock, winter


def pair():
    first = factory()
    return first, replace(first, rear=replace(first.rear, height=72, bar=40, rebound=4800))


def finish_with_settings(c):
    while not c.season.complete:
        gp, grid = race(c.season)
        gp.suspension = grid.suspension = c.suspension
        c.record(gp, grid)


class SuspensionEntries(unittest.TestCase):
    def test_optional_mixed_entry_archive_and_reset(self):
        s = Season(77)
        self.assertNotIn("suspension", s.to_dict())
        mixed = None, pair()[1]
        s.set_suspension(mixed)
        self.assertEqual(s.race_options(), {"suspension": mixed})
        gp, grid = race(s)
        gp.suspension = mixed
        grid.suspension = pair()
        self.assertRaises(ValueError, s.record, gp, grid)
        self.assertFalse(s.records)
        grid.suspension = mixed
        s.record(gp, grid)
        s.set_suspension(None)
        s = Season._decode(json.dumps(s.to_dict()))
        self.assertIsNone(s.suspension)
        self.assertNotIn("suspension", s.race_options())
        self.assertEqual(s.records[0].suspension, mixed)
        s.record(*race(s))
        self.assertNotIn("suspension", s.to_dict()["records"][1])

    def test_tune_after_practice_lock_after_qualifying(self):
        s = Season(78)
        s.checkpoint = {"attempt": 2}
        self.assertFalse(s.suspension_locked)
        s.set_suspension(pair())
        s = Season._decode(json.dumps(s.to_dict()))
        self.assertEqual(s.suspension, pair())
        s.set_suspension(None)
        self.assertEqual(s.checkpoint, {"attempt": 2})
        for key in ("grid", "race", "legacy_formula", "legacy_ground"):
            s.checkpoint = {key: True}
            self.assertTrue(s.suspension_locked)
            self.assertRaises(ValueError, s.set_suspension, pair())

    def test_career_retains_custom_tuning_and_obeys_1981_height(self):
        c = winter(1980)
        c.set_suspension(pair())
        c.set_ground(True)
        lock(c)
        finish_with_settings(c)
        self.assertRaises(ValueError, c.set_suspension, None)
        c.advance()
        self.assertRaises(ValueError, c.set_suspension, pair())
        raised = c.suspension
        self.assertEqual([setup.front.height for setup in raised], [60, 60])
        self.assertEqual([setup.rear.height for setup in raised], [60, 72])
        self.assertEqual(raised[1].rear, pair()[1].rear)
        for year in (1981, 1982):
            self.assertEqual(c.year, year)
            lock(c)
            self.assertEqual(c.season.race_options()["suspension"], raised)
            finish_with_settings(c)
            c.advance()
        c = Career._decode(json.dumps(c.to_dict()))
        self.assertFalse(c.ground.tunnels)
        self.assertEqual(c.suspension, raised)
        self.assertEqual(c.history[-3].season.suspension, pair())
        self.assertEqual(c.history[-2].season.records[0].suspension, raised)
        bad = c.to_dict()
        bad["history"][-2]["season"]["records"][0]["suspension"][1]["front"]["height"] = 58
        self.assertRaises(ValueError, Career._decode, json.dumps(bad))

    def test_championship_rejects_illegal_setup_and_tampered_checkpoint(self):
        s = Season(81)
        s.set_formula(EraGrid(1981, True), FloorGrid(1981, True))
        self.assertRaises(ValueError, s.set_suspension, pair())
        s.set_suspension((factory(s.ground.floors[0]), None))
        raw = s.to_dict()
        raw["checkpoint"] = {"era": raw["formula"], "ground": raw["ground"]}
        self.assertRaises(ValueError, Season.from_dict, raw)
        raw["checkpoint"]["suspension"] = [None, raw["suspension"][0]]
        self.assertRaises(ValueError, Season.from_dict, raw)
        for bad in (None, [], [None, None], [None, {}], 7):
            self.assertRaises(ValueError, Season.from_dict, {**s.to_dict(), "suspension": bad})
        raw = s.to_dict()
        raw["suspension"][0]["front"]["bump"] = True
        self.assertRaises(ValueError, Season.from_dict, raw)


class SuspensionContinuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def test_turbo_tunnel_weekend_and_dynamic_ride_restore(self):
        c = winter(1981)
        c.set_ground(True, (0, 2))
        c.set_turbo(True)
        lock(c)
        desk = open_round(c.season, ASSETS)
        c.season.checkpoint = checkpoint(desk)
        setups = tuple(factory(f) for f in c.ground.floors[:2])
        c.set_suspension(setups)
        desk = open_round(c.season, ASSETS)
        desk.weekend.grid = SimpleNamespace(
            times=[[31.0 + i, 32.0 + i, 33.0 + i] for i in range(6)],
            status=["DONE"] * 6, reasons=[""] * 6, order=list(range(6)),
        )
        desk.start()
        gp = desk.gp
        for _ in range(1080):
            gp.step()
        c.season.checkpoint = checkpoint(desk)
        self.assertTrue(c.season.suspension_locked)
        self.assertRaises(ValueError, c.set_suspension, None)
        loaded = Career._decode(json.dumps(c.to_dict(), allow_nan=False))
        twin = open_round(loaded.season, ASSETS)
        self.assertEqual(twin.weekend.grid.suspension, setups)
        before = snapshot(twin.gp)
        self.assertEqual(before, snapshot(gp))
        self.assertTrue(any(before["suspension"][0]["motion"]))
        for car in twin.gp.cars[:2]:
            self.assertEqual(car.floor_reading, car.floor_at(car.speed, twin.track))
        for _ in range(120):
            gp.step()
            twin.gp.step()
        self.assertEqual(snapshot(gp), snapshot(twin.gp))
        stable = snapshot(twin.gp)
        before["suspension"][1]["motion"][0] = float("nan")
        self.assertRaises(ValueError, restore, twin.gp, before)
        self.assertEqual(snapshot(twin.gp), stable)
        bad = snapshot(gp)
        bad["event"][-3][0]["front"]["height"] = 60.0
        self.assertRaises(ValueError, restore, twin.gp, bad)
        del bad["suspension"]
        self.assertRaises(ValueError, restore, twin.gp, bad)

    def test_delegation_keeps_the_stock_car_untouched(self):
        c = winter(1967)
        c.set_suspension((None, pair()[1]))
        lock(c)
        run = Delegation(c, ASSETS)
        self.assertTrue(run.practice.done.wait(30))
        # Each zero-budget slice still simulates 40 ticks. Bound the
        # qualifying session and race by simulated time on slow hosts.
        self.assertTrue(any(run.run_slice(0) for _ in range(3600)))
        for session in (run.qualifying, run.gp):
            self.assertEqual(session.suspension, c.suspension)
            self.assertIsNone(session.cars[0].suspension)
            self.assertEqual(session.cars[1].suspension.setup, c.suspension[1])
        record = c.record(run.gp, run.qualifying)
        self.assertEqual(record.suspension, c.suspension)
