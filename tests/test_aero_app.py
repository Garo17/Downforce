"""Exercise the wing drawing office from garage, career and live pit wall."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.aerodynamics import Wing
from downforce.app import App
from downforce.career import Career
from downforce.championship import CALENDAR
from downforce.draw import H, W, font
from downforce.grand_prix import FIELD
from downforce.technology import BARE
from tests.test_championship import race


class AeroAppTests(unittest.TestCase):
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
        self.path = self.home / "career.json"

    def launch(self):
        self.app = App(self.window, self.home)
        return self.app

    def key(self, key):
        a = self.app
        a.event(pg.event.Event(pg.KEYDOWN, key=key, unicode="", mod=0))
        self.assertEqual(a.ttl, 0, a.notice)
        a.draw()

    def click(self, *commands):
        a = self.app
        for cmd in commands:
            buttons = {name: pg.Rect(rect) for name, rect, *_ in a.buttons()}
            self.assertIn(cmd, buttons, f"Missing {cmd} in {a.state}")
            a.mouse = buttons[cmd].center
            a.draw()
            a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=a.mouse))
            self.assertEqual(a.ttl, 0, a.notice)
        a.draw()

    def check_race(self, wings):
        a = self.app
        self.assertEqual(a.state, "gp")
        self.assertEqual(a.desk.phase, "live")
        self.assertEqual(a.desk.gp.wings, wings)
        self.assertEqual(tuple(car.wing for car in a.desk.gp.cars), wings)

    def test_compare_then_race_and_return_to_wingless_grand_prix(self):
        a = self.launch()
        garage_track = a.current
        self.key(pg.K_w)
        self.assertEqual(a.state, "aero")
        self.click("spec-1")
        self.assertNotIn("front-2", [cmd for cmd, *_ in a.buttons()])
        self.click("spec-2", "front-1", "rear-3", "car-1")
        self.assertEqual(a.aero.driver, FIELD[1])
        self.assertFalse(a.aero.wing.fitted)
        self.click("front-2", "rear-2", "speed-250", "circuit-6")
        self.assertEqual(a.aero.speed, 250)
        self.assertEqual(a.aero.track, CALENDAR[6])
        grid = a.aero.grid
        self.assertEqual(grid[:2], (Wing(2, 1, 3), Wing(2, 2, 2)))
        self.click("test")
        self.assertEqual(a.aero.page, "running")
        trial = a.aero.trial
        self.assertEqual(trial.driver, FIELD[1])
        self.assertEqual(trial.wing, grid[1])
        self.assertEqual(trial.track_name, CALENDAR[6])
        for _ in range(3000):
            a.update(0.02, {})
            self.assertEqual(a.ttl, 0, a.notice)
            if trial.done:
                break
        self.assertEqual(a.aero.page, "report")
        self.assertNotEqual(trial.bare.lap, trial.fitted.lap)
        a.draw()

        self.click("back-setup", "aero-race")
        self.assertTrue(a.practice.done.wait(20))
        self.assertEqual(a.practice.road.track.path.stem, CALENDAR[6])
        self.assertEqual(a.desk.exhibition, (1968, grid))
        self.key(pg.K_r)
        self.check_race(grid)
        self.click("menu", "garage")
        self.assertEqual(a.state, "garage")
        self.assertIs(a.current, garage_track)
        self.key(pg.K_RETURN)
        self.assertTrue(a.practice.done.wait(20))
        self.assertIs(a.practice.road.track, garage_track)
        self.key(pg.K_r)
        self.check_race(BARE)
        self.assertFalse(self.path.exists())

    def test_approve_wings_trim_both_entries_and_restore_mid_race(self):
        c = Career(1967, "Venture", 2, laps=1, weather="dry", reliability="off")
        for seat in (0, 1):
            c.sign(seat, seat, 30, 0, 3)
        c.register()
        for _ in CALENDAR:
            c.record(*race(c.season))
        c.save(self.path)

        a = self.launch()
        self.key(pg.K_k)
        self.click("close-year", "advance")
        c = a.book.career
        self.assertEqual(c.year, 1968)
        self.key(pg.K_w)
        self.assertEqual(a.aero.page, "research")
        funds = c.funds
        price = c.aero.price(c, "aero-rig")
        self.click("rig", "fund")
        self.assertEqual(c.funds, funds - price)
        self.assertEqual(c.aero.stage, 1)
        self.assertEqual(Career.load(self.path).aero.wings, c.aero.wings)
        self.click("research", "basic", "fund")
        self.assertEqual(c.aero.stage, 2)
        self.click("front-3", "rear-3", "copy", "car-1", "rear-1", "front-1", "fit")
        self.assertEqual(a.state, "season")
        self.assertEqual([(w.front, w.rear) for w in c.aero.wings[:2]], [(3, 3), (1, 1)])
        self.assertEqual(Career.load(self.path).aero.wings, c.aero.wings)
        self.click("register", "lock", "enter-round", "aero", "rear-2", "fit")
        wings = c.aero.wings
        self.assertEqual((wings[0].rear, wings[1].rear), (2, 1))
        self.key(pg.K_f)
        a.update(20, {})
        self.assertEqual(a.desk.phase, "times", a.notice)
        self.assertEqual(a.desk.weekend.grid.wings, wings)
        self.click("to-grid", "lights")
        self.check_race(wings)
        a.update(12, {})
        elapsed = a.desk.gp.steps
        self.assertGreater(elapsed, 0)
        a.event(pg.event.Event(pg.QUIT))
        self.assertFalse(a.running)

        a = self.launch()
        self.key(pg.K_k)
        self.assertEqual(a.book.career.aero.wings, wings)
        self.key(pg.K_w)
        self.assertFalse(a.aero.editable)
        self.assertNotIn("fit", [cmd for cmd, *_ in a.buttons()])
        self.key(pg.K_ESCAPE)
        self.click("calendar", "enter-round")
        self.check_race(wings)
        self.assertTrue(a.desk.paused)
        self.assertEqual(a.desk.gp.steps, elapsed)
        self.assertEqual(a.desk.weekend.grid.wings, wings)
