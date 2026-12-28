"""Career timed sessions reopen on the saved physics tick."""

import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.championship import CALENDAR, Season
from downforce.draw import H, W, font
from downforce.driver_learning import DriverLearning
from downforce.grand_prix import POINTS
from downforce.paddock.entries import Register
from downforce.season_weekend import checkpoint, open_round

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


def round_trip(data):
    return json.loads(json.dumps(data, allow_nan=False))


class TimedCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        pg.display.set_mode((W, H))

    def season(self):
        season = Season(1967, 5, "rain")
        season.register = Register(
            list(CALENDAR), list(POINTS), 2, ["Works", "Rivals", "Orbit"],
            [[52, 78, 114], [78, 52, 114], [78, 114, 52]],
        )
        learned = DriverLearning()
        learned.visits[0][0] = 3
        learned.scores[0][0] = 10.0
        season.grid_options = {
            "training": [None, learned.to_dict(), None, None, None, None],
            "world_setup": {"mass": 12, "grip": 5, "support": [True, False] * 3},
        }
        return season

    def timed(self, qualifying):
        season = self.season()
        d = open_round(season, ASSETS)
        d.action("qualify" if qualifying else "practice")
        d.action("session-rain")
        d.weekend.picks[0] = "W02"
        if qualifying:
            d.action("release-1-2")
        else:
            d.action("drive-0")
        d.weekend.start()
        return season, d

    def assert_same_run(self, run, twin):
        self.assertEqual(twin.elapsed, run.elapsed)
        self.assertEqual(twin.pack.ticks, run.pack.ticks)
        self.assertEqual(twin.status, run.status)
        self.assertEqual(twin.order, run.order)
        self.assertEqual(twin.active, run.active)
        self.assertEqual(twin._queue, run._queue)
        self.assertEqual(twin.times, run.times)
        self.assertEqual(twin.sectors, run.sectors)
        for a, b in zip(run.timers, twin.timers, strict=True):
            self.assertEqual((a.elapsed, a.next_gate, a.invalid, a.laps),
                             (b.elapsed, b.next_gate, b.invalid, b.laps))
        for a, b in zip(run.cars, twin.cars, strict=True):
            self.assertEqual((b.x, b.y, b.vx, b.vy, b.gear), (a.x, a.y, a.vx, a.vy, a.gear))
            self.assertEqual(a.clutch.to_dict(), b.clutch.to_dict())
            self.assertEqual(a.engine_trim, b.engine_trim)
            self.assertEqual(a.engine_mode, b.engine_mode)
        self.assertEqual(twin.allocation.to_dict(stints=twin.stints), run.allocation.to_dict(stints=run.stints))
        self.assertEqual(twin.engines.to_dict(), run.engines.to_dict())
        for a, b in zip(run.training, twin.training, strict=True):
            self.assertEqual(a.to_dict(), b.to_dict())
        np.testing.assert_array_equal(twin.weather.grid, run.weather.grid)
        np.testing.assert_array_equal(twin.surface.grid, run.surface.grid)
        self.assertEqual(twin.climate.to_dict(), run.climate.to_dict())

    def test_manual_practice_with_changes_on_the_saved_tick(self):
        season, d = self.timed(False)
        run = d.weekend.run
        d.action("upshift")
        for tick in range(360):
            if tick == 90:
                d.action("combustion")
                d.action("comb-mixture-0-up")
                d.action("comb-ignition-0-down")
                d.action("combustion-close")
            if tick == 180:
                d.action("internals")
                d.action("internal-mode-0-2")
                d.action("internals-close")
            run.step((1.0, 0, 0.1 if tick < 120 else -0.1))
        d.action("clutch")
        d.action("shift-0-2")
        d.action("bite-0-up")
        d.action("menu")
        d.action("upshift")
        self.assertEqual(run.cars[0].engine_trim, (1, -1))
        self.assertEqual(run.cars[0].engine_mode, 2)
        self.assertEqual(run.cars[0].clutch.bite, 55)
        self.assertEqual(len(run.journal.inputs), 2)
        before = run.allocation.to_dict(stints=run.stints)
        season.checkpoint = round_trip(checkpoint(d))
        self.assertEqual(run.allocation.to_dict(stints=run.stints), before)
        self.assertFalse(run._banked)
        self.assertTrue(season.gear_setup_locked)
        twin = open_round(season, ASSETS)
        self.assertEqual(twin.phase, "timed")
        self.assertTrue(twin.paused)
        self.assertEqual(round_trip(checkpoint(twin)), season.checkpoint)
        self.assert_same_run(run, twin.weekend.run)
        for _ in range(360):
            run.step((0.8, 0, -0.12))
            twin.weekend.run.step((0.8, 0, -0.12))
        self.assert_same_run(run, twin.weekend.run)
        d.action("end-practice")
        twin.action("end-practice")
        self.assertEqual(twin.weekend.attempt, 1)
        self.assertEqual(round_trip(checkpoint(twin)), round_trip(checkpoint(d)))

    def test_qualifying_keeps_release_strategy_and_ai_learning(self):
        season, d = self.timed(True)
        run = d.weekend.run
        d.action("pace-0-0")
        d.action("rate-4")
        d.action("map")
        for _ in range(360):
            run.step()
        d.action("pace-1-2")
        season.checkpoint = round_trip(checkpoint(d))
        twin = open_round(season, ASSETS)
        self.assertTrue(twin.paused)
        self.assertTrue(twin.overview)
        self.assertEqual(twin.rate, 4)
        self.assertEqual(twin.weekend.run.release, (0, 2))
        self.assertEqual(twin.weekend.run.pace[:2], [0, 2])
        self.assertGreater(run.training[0].windows, 0)
        self.assert_same_run(run, twin.weekend.run)
        for _ in range(360):
            run.step()
            twin.weekend.run.step()
        self.assert_same_run(run, twin.weekend.run)

    def test_corrupt_streams_and_unexpected_campaign_state_are_rejected(self):
        season, d = self.timed(False)
        for _ in range(12):
            d.weekend.run.step((1, 0, 0))
        data = round_trip(checkpoint(d))
        for edit in (
            lambda s: s["timed"].update(version=True),
            lambda s: s["timed"].update(ticks=10**18),
            lambda s: s["timed"].update(inputs=[[12, 0, 0, "nan"]]),
            lambda s: s["timed"].update(inputs=[[1, 1, 0, 0]]),
            lambda s: s["timed"].update(orders=[[3, "shift", 1, 1]]),
            lambda s: s["timed"].update(orders=[[3, "exec", 0, 0]]),
            lambda s: s["timed"].update(state="a" * 64),
            lambda s: s["training"][0].update(context=False),
        ):
            season.checkpoint = deepcopy(data)
            edit(season.checkpoint)
            with self.assertRaisesRegex(ValueError, "Cannot resume this weekend"):
                open_round(season, ASSETS)
        season.register = None
        season.checkpoint = data
        with self.assertRaisesRegex(ValueError, "Cannot resume this weekend"):
            open_round(season, ASSETS)
