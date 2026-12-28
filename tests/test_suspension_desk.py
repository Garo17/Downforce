"""Verify the setup sheet through actual button, keyboard, session and save paths."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.career import Career
from downforce.championship import Season
from downforce.draw import H, W, font
from downforce.ground_effect import FloorGrid
from downforce.practice import Practice
from downforce.suspension import FIELDS, LIMITS, factory
from downforce.suspension_desk import SuspensionDesk, response
from downforce.track import Track
from tests.test_era_career import winter


class SettingsTests(unittest.TestCase):
    def test_full_range_of_all_ten_controls_and_1981_limit(self):
        page = SuspensionDesk("garage", None, FloorGrid(1967, False))
        for k, field in enumerate(FIELDS):
            low, high, step = LIMITS[field]
            for j in range(2):
                page.select(f"step-{k}-{j}-up")
                for _ in range(100):
                    page.select(page.key(pg.K_LEFT))
                self.assertEqual(page.value(k, j), low)
                page.select(page.key(pg.K_RIGHT))
                self.assertEqual(page.value(k, j), low + step)
                for _ in range(100):
                    page.select(page.key(pg.K_RIGHT))
                self.assertEqual(page.value(k, j), high)
        self.assertIsNone(page.pair[1])
        page.select("stock")
        self.assertIsNone(page.pair)
        page = SuspensionDesk("era", None, FloorGrid(1981, True))
        for j in (0, 1):
            for _ in range(30):
                page.select(f"step-4-{j}-down")
            self.assertEqual(page.value(4, j), 60)
        page.select("preset-0")
        soft = response(page.current)
        page.select("preset-2")
        self.assertNotEqual(response(page.current), soft)


class SuspensionAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))
        cls.practice = Practice(
            Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png")
        )
        cls.practice.run()

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.app = a = App(self.window, Path(home.name))
        a.muted = True
        a.want_3d = False
        a.practice = self.practice
        a.current = self.practice.road.track

    def click(self, cmd):
        a = self.app
        rect = next(pg.Rect(r) for name, r, *_ in a.buttons() if name == cmd)
        a.mouse = rect.center
        a.draw()
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))
        self.assertFalse(a.ttl, a.notice)

    def test_edit_drag_copy_cancel_inspect_and_drive(self):
        a = self.app
        old_id = a.ident
        self.click("suspension")
        a.key(pg.K_1)
        self.click("suspension-back")
        self.assertIsNone(a.suspension)
        a.key(pg.K_s)
        p = a.suspension_desk
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(849, 249)))
        a.event(
            pg.event.Event(
                pg.MOUSEMOTION, pos=(953, 249), rel=(104, 0), buttons=(1, 0, 0)
            )
        )
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(953, 249)))
        self.assertEqual(p.current.front.spring, 160)
        a.key(pg.K_c)
        self.click("pick-1")
        self.click("step-1-1-down")
        self.assertEqual(p.current.rear.bump, factory().rear.bump - 100)
        self.assertNotEqual(p.pair[0], p.pair[1])
        self.click("inspect")
        self.assertEqual(a.inspection.suspension, p.pair)
        self.assertEqual(a.inspection.selection, 1)
        a.key(pg.K_ESCAPE)
        a.key(pg.K_RETURN)
        self.assertNotEqual(a.ident, old_id)
        self.assertEqual(a.suspension, p.pair)
        a.key(pg.K_SPACE)
        self.assertEqual(a.session.car.suspension.setup, p.pair[0])
        a.session.reset()
        self.assertEqual(a.session.car.suspension.setup, p.pair[0])
        a.action("garage")
        a.action("setup")
        a.action("race")
        self.assertEqual(a.session.car.suspension.setup, p.pair[0])
        self.assertIsNone(a.session.rival.suspension)
        a.action("garage")
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.suspension, p.pair)
        a.action("garage")

    def test_year_clamps_ride_and_floor_presets_keep_custom_rates(self):
        a = self.app
        a.key(pg.K_f)
        a.key(pg.K_s)
        a.key(pg.K_3)
        a.key(pg.K_RETURN)
        hard = a.era_desk.suspension[0]
        a.action("year-1981")
        self.assertEqual(a.era_desk.suspension[0].front.height, 60)
        a.action("ride-0-2")
        a.draw()
        selected = a.era_desk.suspension[0]
        self.assertEqual(selected.rear.height, 82)
        self.assertEqual(selected.front.spring, hard.front.spring)
        a.key(pg.K_3)
        a.update(7, {})
        a.draw()
        self.assertEqual(a.desk.gp.cars[0].suspension.setup, selected)
        self.assertTrue(all(c.suspension is None for c in a.desk.gp.cars[1:]))
        a.action("garage")

    def test_practice_recall_survives_save_and_grid_locks_the_setup(self):
        a = self.app
        a.key(pg.K_c)
        self.click("suspension")
        a.key(pg.K_2)
        a.key(pg.K_RETURN)
        pair = a.book.proposed_suspension
        a.action("length-1")
        a.key(pg.K_RETURN)
        self.assertEqual(Season.load(a.book.path).suspension, pair)
        a.key(pg.K_RETURN)
        a.key(pg.K_RETURN)
        a.action("laps-1")
        a.action("launch")
        self.assertEqual(a.desk.weekend.run.suspension, pair)
        a.action("rate-16")
        a.update(12, {})
        self.assertEqual(a.desk.phase, "times")
        self.assertIsNotNone(a.desk.weekend.best[0])
        a.action("another")
        self.click("suspension")
        a.key(pg.K_1)
        a.key(pg.K_RETURN)
        self.assertNotEqual(a.desk.suspension, pair)
        a.action("back-entry")
        a.action("calendar")
        a.book.season = Season.load(a.book.path)
        a.book.show("calendar")
        a.key(pg.K_RETURN)
        self.click("suspension")
        self.click("best")
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.suspension, pair)
        a.key(pg.K_q)
        a.action("launch")
        a.action("rate-16")
        a.update(18, {})
        self.assertEqual(a.desk.phase, "times")
        a.action("to-grid")
        a.key(pg.K_s)
        self.assertEqual(a.state, "gp")
        a.key(pg.K_RETURN)
        a.update(5, {})
        self.assertEqual(a.desk.gp.suspension, pair)
        a.action("menu")
        a.action("garage")
        self.assertTrue(Season.load(a.book.path).suspension_locked)

    def test_career_preview_and_registration(self):
        a = self.app
        a.state, a.book = "season", a.career
        a.career.career = c = winter(1981)
        a.career.show("office")
        self.click("suspension")
        a.key(pg.K_1)
        a.key(pg.K_RETURN)
        self.assertEqual(Career.load(a.book.path).suspension, c.suspension)
        prior = c.suspension
        a.key(pg.K_f)
        a.key(pg.K_v)
        a.key(pg.K_s)
        a.key(pg.K_c)
        a.key(pg.K_RETURN)
        self.assertEqual(c.suspension, prior)
        a.key(pg.K_RETURN)
        saved = Career.load(a.book.path)
        self.assertEqual(saved.suspension, (prior[0], prior[0]))
        self.assertTrue(saved.ground.tunnels)
