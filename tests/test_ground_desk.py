"""Exercise the shared historic entry through the actual manager screens."""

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
from downforce.track import Track
from downforce.turbo_era import EraGrid
from tests.test_era_career import winter


class FloorDeskTests(unittest.TestCase):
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
        self.app = a = App(self.window, Path(home.name))
        a.muted = True
        a.want_3d = False
        a.practice = self.practice
        a.current = self.practice.road.track

    def click(self, cmd):
        a = self.app
        box = next(pg.Rect(r) for name, r, *_ in a.buttons() if name == cmd)
        a.mouse = box.center
        a.draw()
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=box.center))
        self.assertFalse(a.ttl, a.notice)

    def test_years_tab_switch_rivals_and_the_flat_bottom_rule(self):
        a = self.app
        self.click("ground")
        panel = a.era_desk
        self.assertEqual(sum(f.active for f in panel.ground.floors), 4)
        self.click("plain")
        self.assertEqual(sum(f.active for f in panel.ground.floors), 2)
        a.key(pg.K_7)
        self.assertEqual(panel.ground, FloorGrid(1977, False))
        a.key(pg.K_v)
        self.click("year-1981")
        self.click("ride-0-0")
        a.key(pg.K_8)
        self.assertEqual([f.height_mm for f in panel.ground.floors[:2]], [60, 82])
        a.key(pg.K_y)
        a.key(pg.K_n)
        self.click("floors")
        self.assertEqual(panel.grid, EraGrid(1981, False))
        self.assertEqual(panel.ground, FloorGrid(1981, True, (0, 2)))
        for _ in range(10):
            a.key(pg.K_EQUALS)
        self.assertEqual(panel.speed, 300)
        self.click("inspect")
        self.assertEqual(a.inspection.floors, panel.ground.floors[:2])
        self.assertEqual(a.inspection.speed, 300)
        a.key(pg.K_u)
        self.assertTrue(a.inspection.under)
        a.key(pg.K_ESCAPE)
        self.assertEqual(a.state, "era")
        self.click("year-1983")
        a.key(pg.K_v)
        a.key(pg.K_7)
        self.assertFalse(any(f.active for f in panel.ground.floors))
        a.key(pg.K_3)
        a.update(6, {})
        self.assertEqual(a.desk.gp.ground, FloorGrid(1983, False))
        self.assertFalse(any(c.floor_reading.load for c in a.desk.gp.cars))
        self.assertTrue(all(w.fitted for w in a.desk.gp.wings))
        a.action("garage")

    def test_race_weekend_keeps_hardware_in_car_number_order(self):
        a = self.app
        a.key(pg.K_f)
        a.action("year-1982")
        a.action("ride-1-2")
        entry = FloorGrid(1982, True, (1, 2))
        a.key(pg.K_RETURN)
        a.action("sky-dry")
        for cmd in ("practice", "qualify"):
            a.action(cmd)
            a.action("laps-1")
            a.action("launch")
            run = a.desk.weekend.run
            self.assertEqual(run.ground, entry)
            self.assertEqual(tuple(c.floor for c in run.cars), entry.floors)
            a.update(5, {})
            a.draw()
            a.action("rate-16")
            a.update(16, {})
            self.assertEqual(a.desk.phase, "times")
        a.action("to-grid")
        a.key(pg.K_RETURN)
        a.update(8, {})
        a.draw()
        gp = a.desk.gp
        self.assertEqual(tuple(c.floor for c in gp.cars), entry.floors)
        self.assertTrue(all(c.floor_reading.load > 0 and c.turbo for c in gp.cars))
        a.action("gp")
        self.assertEqual(a.desk.ground, entry)
        a.action("garage")

    def test_championship_registers_separate_heights(self):
        a = self.app
        a.key(pg.K_y)
        a.key(pg.K_n)
        a.key(pg.K_f)
        a.key(pg.K_7)
        a.key(pg.K_c)
        a.draw()
        a.key(pg.K_RETURN)
        entry = FloorGrid(1977, True, (2, 1))
        season = Season.load(a.book.path)
        self.assertEqual(season.ground, entry)
        self.assertEqual(season.formula, EraGrid(1977, False))
        a.key(pg.K_RETURN)
        self.assertEqual(a.desk.race_options()["ground"], entry)
        a.desk.disable_3d()

    def test_office_preview_cancel_confirmation_and_weekend_lock(self):
        a = self.app
        a.state, a.book = "season", a.career
        c = a.career.career = winter(1979)
        a.career.show("office")
        self.click("ground")
        a.key(pg.K_v)
        a.key(pg.K_ESCAPE)
        self.assertFalse(c.ground.tunnels)
        a.key(pg.K_f)
        a.key(pg.K_v)
        a.key(pg.K_8)
        a.key(pg.K_y)
        a.key(pg.K_t)
        a.key(pg.K_RETURN)
        saved = Career.load(a.career.path)
        self.assertTrue(saved.turbo)
        self.assertEqual(saved.ground, FloorGrid(1979, True, (1, 2)))
        c.season.checkpoint = {"round": 1}
        a.key(pg.K_f)
        a.key(pg.K_b)
        a.key(pg.K_7)
        a.key(pg.K_RETURN)
        a.draw()
        self.assertTrue(a.era_desk.locked)
        self.assertEqual(a.era_desk.ground, saved.ground)
