"""Season legality at the menu, engine bench and race director boundaries."""

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.boost import LARGE
from downforce.career import Career
from downforce.draw import H, W, font
from downforce.engine_specs import V12
from downforce.era_desk import EraDesk
from downforce.race_save import restore, snapshot
from downforce.turbo_era import EraGrid, rules
from tests.test_era_career import winter


class EraDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = App(self.window, Path(folder.name))
        self.app.muted = True
        self.app.want_3d = False

    def test_timeline_and_illegal_keyboard_choices(self):
        app = self.app
        app.key(pg.K_y)
        self.assertEqual(app.era_desk.grid, EraGrid(1977, True))
        for year in range(1977, 1990):
            self.assertEqual(app.era_desk.grid.year, year)
            app.key(pg.K_n)
            self.assertEqual(app.era_desk.grid.turbo, year == 1986)
            app.key(pg.K_t)
            self.assertEqual(app.era_desk.grid.turbo, year != 1989)
            app.draw()
            app.key(pg.K_RIGHT)
        self.assertEqual(app.era_desk.grid.year, 1977)
        app.key(pg.K_ESCAPE)
        self.assertEqual(app.state, "garage")
        self.assertIsNone(app.motor.team_engine)
        for pair in (
            (1976, True),
            (1986, False),
            (1989, True),
            (1999, True),
            (1988, 1),
        ):
            self.assertRaises(ValueError, EraGrid, *pair)
        self.assertEqual(rules(1987).boost_cap, 3.0)
        self.assertEqual(rules(1988).boost_cap, 1.5)
        self.assertIsNone(rules(1988).tank(False))

    def test_1988_grid_resume_and_1989_ban_cannot_be_overridden_by_lab(self):
        app = self.app
        lab = replace(V12, turbo=LARGE)
        app.motor.team_engine = lab
        app.key(pg.K_y)
        app.action("year-1988")
        app.key(pg.K_RETURN)
        self.assertEqual(app.desk.era, EraGrid(1988, True))
        self.assertTrue(app.practice.done.wait(40))
        app.key(pg.K_r)
        app.update(5, {})
        gp = app.desk.gp
        self.assertEqual([e.turbo.spec.boost for e in gp.cars if e.turbo], [1.5] * 4)
        saved = snapshot(gp)
        self.assertEqual(len(saved["turbos"]), 4)
        app.desk.start()
        twin = app.desk.gp
        restore(twin, saved)
        for _ in range(35):
            gp.step()
            twin.step()
        self.assertEqual(snapshot(gp), snapshot(twin))
        app.action("gp")
        self.assertEqual(app.desk.era, gp.era)
        app.action("garage")
        app.key(pg.K_y)
        app.action("year-1989")
        app.key(pg.K_3)
        if app.desk.waiting:
            self.assertTrue(app.practice.done.wait(40))
            app.update(0, {})
        self.assertTrue(all(c.turbo is None for c in app.desk.gp.cars))
        self.assertRaises(ValueError, restore, app.desk.gp, saved)
        app.action("garage")
        self.assertEqual(app.motor.team_engine, lab)
        app.key(pg.K_SPACE)
        self.assertEqual(app.session.car.turbo.spec, LARGE)
        app.action("garage")

    def test_twelve_round_season_reloads_with_the_selected_formula(self):
        app = self.app
        app.key(pg.K_y)
        app.action("year-1988")
        app.key(pg.K_n)
        app.key(pg.K_c)
        self.assertEqual(app.book.page, "setup")
        app.draw()
        app.action("length-1")
        app.action("climate-dry")
        app.key(pg.K_RETURN)
        self.assertEqual(app.book.page, "calendar")
        self.assertEqual(app.book.season.formula, EraGrid(1988, False))
        app.key(pg.K_RETURN)
        self.assertEqual(app.desk.era, EraGrid(1988, False))
        self.assertEqual(app.desk.race_options()["wings"][0].stage, 3)
        app.key(pg.K_f)
        app.update(20, {})
        app.key(pg.K_RETURN)
        app.key(pg.K_RETURN)
        app.update(6, {})
        self.assertEqual(app.desk.phase, "live")
        self.assertEqual(
            [bool(c.turbo) for c in app.desk.gp.cars],
            [False] * 2 + [True] * 2 + [False] * 2,
        )
        before = snapshot(app.desk.gp)
        self.assertNotIn("turbo", app.book.season.checkpoint)
        for cmd in ("menu", "garage", "garage"):
            app.action(cmd)
        app.championship.season = None
        app.key(pg.K_c)
        app.key(pg.K_RETURN)
        self.assertEqual(snapshot(app.desk.gp), before)
        app.action("freeze")
        app.action("rate-16")
        app.update(8, {})
        self.assertEqual(len(app.book.season.records), 1)
        self.assertEqual(app.book.season.formula, EraGrid(1988, False))
        app.desk.disable_3d()

    def test_office_preview_confirm_and_weekend_lock(self):
        app = self.app
        app.state, app.book = "season", app.career
        c = app.career.career = winter(1987)
        c.set_turbo(False)
        app.career.show("office")
        app.draw()
        app.key(pg.K_y)
        self.assertIsInstance(app.era_desk, EraDesk)
        app.key(pg.K_t)
        self.assertFalse(c.turbo)
        app.key(pg.K_ESCAPE)
        self.assertFalse(c.turbo)
        app.key(pg.K_y)
        app.key(pg.K_t)
        app.key(pg.K_RETURN)
        self.assertTrue(Career.load(app.career.path).turbo)
        c.season.checkpoint = {"round": 1}
        app.key(pg.K_y)
        app.key(pg.K_n)
        app.key(pg.K_RETURN)
        app.key(pg.K_3)
        self.assertEqual(app.state, "era")
        self.assertEqual(app.era_desk.grid, c.era)
        self.assertTrue(c.turbo)
        app.draw()
