"""The player path through a championship, including fresh launches and the two titles."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.championship import CALENDAR, Season
from downforce.draw import H, W, font
from tests.test_championship import race


class SeasonAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.path = self.home / "season.json"

    def open(self):
        a = self.app = App(self.window, self.home)
        a.key(pg.K_c)
        self.assertEqual(a.state, "season", a.notice)
        return a

    def click(self, *buttons):
        a = self.app
        for cmd in buttons:
            rect = next(pg.Rect(r) for name, r, *_ in a.buttons() if name == cmd)
            a.mouse = rect.center
            a.draw()
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
            self.assertEqual(a.ttl, 0, a.notice)

    def qualify(self):
        a = self.app
        a.key(pg.K_RETURN)
        self.assertEqual(a.state, "gp", a.notice)
        a.key(pg.K_r)
        a.action("lights")
        self.assertEqual(a.desk.phase, "entry")
        a.key(pg.K_f)
        a.update(26, {})
        self.assertEqual(a.desk.phase, "times", a.notice)
        self.assertTrue(all(len(row) == 3 for row in a.desk.weekend.grid.times))
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.phase, "entry")

    def test_reopen_grid_save_in_race_and_score_once(self):
        a = self.open()
        with patch("downforce.season_book.random.randrange", return_value=1967):
            self.click("length-1", "climate-dry", "damage-off", "start-season")
        self.qualify()
        self.click("strategy", "tyre-1", "commit")
        times = a.desk.weekend.grid.times
        order = a.desk.weekend.grid.order
        a.event(pg.event.Event(pg.QUIT))
        self.assertFalse(a.running)
        a = self.open()
        self.click("enter-round")
        self.assertEqual(a.desk.weekend.grid.times, times)
        self.assertEqual(a.desk.plans[0][0].compound, 1)
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.gp.start, order)
        a.update(12, {})
        steps = a.desk.gp.steps
        self.assertGreater(steps, 0)
        self.click("menu", "garage")
        self.assertEqual(a.book.page, "calendar")
        a = self.open()
        self.click("enter-round")
        self.assertTrue(a.desk.paused)
        a.update(4, {})
        self.assertEqual(a.desk.gp.steps, steps)
        self.click("freeze", "rate-16")
        a.update(8, {})
        self.assertEqual(a.desk.phase, "result", a.notice)
        a.update(1, {})
        a.key(pg.K_r)
        self.assertEqual(a.desk.phase, "result")
        a.key(pg.K_RETURN)
        self.assertEqual(a.book.page, "drivers")
        a.key(pg.K_c)
        self.assertEqual(a.book.page, "teams")
        self.click("record-0")
        self.assertEqual(a.book.page, "record")
        a.key(pg.K_ESCAPE)
        self.click("enter-round")
        self.assertEqual(a.desk.track.path.stem, CALENDAR[1])
        self.assertIsNone(a.desk.weekend.grid)
        saved = Season.load(self.path)
        self.assertEqual(len(saved.records), 1)
        self.assertEqual(saved.records[0].grid, tuple(order))
        self.assertIsNone(saved.checkpoint)
        self.assertEqual(sum(r.points for r in saved.standings(True)), 25)

    def test_finale_ends_on_honours_and_archives_only_on_confirmation(self):
        s = Season(1967, 1, "dry", "off")
        for _ in range(11):
            s.record(*race(s))
        s.save(self.path)
        a = self.open()
        self.qualify()
        a.key(pg.K_RETURN)
        a.update(4, {})  # Starting lights always run at 1x.
        self.click("rate-16")
        a.update(12, {})
        self.assertEqual(a.desk.phase, "result", a.notice)
        self.click("honours")
        self.assertEqual(a.book.page, "honours")
        self.assertTrue(Season.load(self.path).complete)
        self.assertEqual(self.open().book.page, "honours")
        self.click("calendar", "new-season", "start-season")
        self.app.key(pg.K_ESCAPE)
        self.assertTrue(Season.load(self.path).complete)
        self.assertFalse((self.home / "history").exists())
        self.click("start-season", "confirm")
        self.assertFalse(Season.load(self.path).records)
        (archived,) = (self.home / "history").glob("*.json")
        old = Season.load(archived)
        self.assertEqual(tuple(r.track for r in old.records), CALENDAR)
        self.assertEqual(old.standings()[0].points, 90)
        self.assertGreater(old.standings(True)[0].points, 165)

    def test_single_races_do_not_change_a_season(self):
        s = Season(1967)
        s.record(*race(s))
        s.save(self.path)
        before = self.path.read_bytes()
        a = self.open()
        self.assertTrue(set(CALENDAR).issubset({p.stem for p in a.tracks}))
        a.key(pg.K_ESCAPE)
        a.key(pg.K_RETURN)
        self.addCleanup(a.practice.cancel.set)
        self.assertIsNone(a.desk.season)
        a.action("garage")
        a.key(pg.K_c)
        self.assertEqual(a.book.season.records, s.records)
        self.assertEqual(self.path.read_bytes(), before)

    def test_retry_save_restores_practice_and_reset_preserves_results(self):
        s = Season(1967, 3, "dry")
        s.record(*race(s))
        s.save(self.path)
        a = self.open()
        self.click("enter-round", "practice", "laps-1", "launch", "rate-16")
        with patch.object(Season, "save", side_effect=OSError("Disk full")):
            a.update(17, {})
            self.assertEqual(a.desk.phase, "times")
            a.key(pg.K_ESCAPE)
            a.key(pg.K_ESCAPE)
            self.assertTrue(a.book.dirty)
            self.assertEqual(a.book.page, "calendar")
            self.assertIsNone(Season.load(self.path).checkpoint)
            a.event(pg.event.Event(pg.QUIT))
            self.assertTrue(a.running)
            self.assertIn("save failed", a.notice)
        self.click("retry-save")
        self.assertFalse(a.book.dirty)
        a = self.open()
        self.click("enter-round")
        self.assertEqual(a.desk.weekend.learned, [1] * 6)
        self.assertTrue(all(a.desk.weekend.best))
        a.key(pg.K_ESCAPE)
        self.click("restart-round", "confirm")
        old = Season.load(self.path)
        self.assertEqual(old.records, s.records)
        self.assertIsNone(old.checkpoint)
