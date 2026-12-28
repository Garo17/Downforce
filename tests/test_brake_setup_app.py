"""Follow a brake proposal from the drawing board through the session entry points."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.brake_setup import BrakeSetup
from downforce.brakes import material_for
from downforce.career import Career
from downforce.championship import Season
from downforce.draw import H, W, font
from downforce.practice import Practice
from downforce.track import Track
from tests.test_era_career import winter


class BrakeEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        a = self.app = App(self.window, Path(home.name))
        a.muted = True
        a.want_3d = False
        a.practice = self.practice
        a.current = self.practice.road.track
        a.action("garage")

    def click(self, command):
        a = self.app
        box = next(pg.Rect(r) for cmd, r, *_ in a.buttons() if cmd == command)
        a.mouse = box.center
        a.draw()
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=box.center))
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=box.center))
        self.assertFalse(a.ttl, a.notice)

    def test_garage_cancel_fit_resets_duel_and_records(self):
        a = self.app
        initial = a.ident
        self.click("brake-setup")
        a.key(pg.K_2)
        self.click("brake-back")
        self.assertIsNone(a.brake_setup)
        self.assertEqual(a.ident, initial)
        a.key(pg.K_F2)
        self.click("step-0-down")
        self.click("pick-1")
        a.key(pg.K_3)
        pair = a.brake_desk.pair
        self.click("brake-fit")
        self.assertNotEqual(initial, a.ident)
        a.action("drive")
        self.assertEqual(a.session.car.brakes.setup.bias, 59)
        a.action("reset")
        self.assertEqual(a.session.car.brakes.setup, pair[0])
        a.action("garage")
        a.action("setup")
        a.action("race")
        self.assertEqual(a.session.car.brakes.setup, pair[0])
        self.assertEqual(a.session.rival.brakes.setup, BrakeSetup())
        a.action("garage")
        a.action("gp")
        self.assertEqual(a.desk.brake_setup, pair)
        a.action("lights")
        self.assertEqual([c.brakes.setup for c in a.desk.gp.cars], [*pair, *([BrakeSetup()] * 4)])
        a.key(pg.K_F2)
        self.assertEqual(a.desk.menu, "brakes")
        self.assertEqual(a.state, "gp")

    def test_historical_weekend_and_season_have_distinct_proposals(self):
        a = self.app
        a.key(pg.K_y)
        a.action("year-1986")
        self.click("brake-setup")
        self.assertEqual(a.brake_desk.material, "Carbon")
        a.key(pg.K_2)
        a.key(pg.K_c)
        a.key(pg.K_RETURN)
        pair = a.era_desk.brake_setup
        a.key(pg.K_c)
        self.assertEqual(a.book.proposed_brake_setup, pair)
        self.click("brake-setup")
        a.key(pg.K_1)
        a.key(pg.K_ESCAPE)
        self.assertEqual(a.book.proposed_brake_setup, pair)
        a.key(pg.K_RETURN)
        self.assertEqual(Season.load(a.book.path).brake_setup, pair)
        self.click("brake-setup")
        a.key(pg.K_8)
        a.key(pg.K_r)
        a.key(pg.K_RETURN)
        self.assertEqual(Season.load(a.book.path).brake_setup, (pair[0], BrakeSetup()))
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.brake_setup, (pair[0], BrakeSetup()))
        a.key(pg.K_RETURN)
        self.click("brake-setup")
        a.key(pg.K_8)
        a.key(pg.K_3)
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.phase, "briefing")
        saved = Season.load(a.book.path)
        self.assertEqual(saved.brake_setup, a.desk.brake_setup)
        a.action("launch")
        self.assertEqual(a.desk.weekend.run.brake_setup, saved.brake_setup)
        self.assertIsNone(a.brake_setup)

    def test_career_edit_and_engineering_preview(self):
        a = self.app
        a.state, a.book = "season", a.career
        c = a.career.career = winter(1981)
        a.career.show("office")
        self.click("brake-setup")
        self.assertEqual(a.brake_desk.material, material_for(c.year, c.designs[0].reliability))
        a.key(pg.K_1)
        a.key(pg.K_RETURN)
        first = c.brake_setup
        self.assertEqual(Career.load(a.book.path).brake_setup, first)
        a.key(pg.K_f)
        self.click("brake-setup")
        a.key(pg.K_c)
        a.key(pg.K_RETURN)
        self.assertEqual(c.brake_setup, first)
        self.assertTrue(a.era_desk.changed)
        a.key(pg.K_RETURN)
        self.assertEqual(Career.load(a.book.path).brake_setup, (first[0], first[0]))
        self.assertIsNone(a.brake_setup)
