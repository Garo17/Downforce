"""Route pedal camera shortcuts through the cockpit controls with no GPU."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.app import App
from downforce.draw import H, W, font
from downforce.drive import TestSession as Solo
from downforce.engine_specs import DF89, V12
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.turbo_era import EraGrid


class PedalCameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)

    def setUp(self):
        self.enterContext(patch.dict(os.environ, DOWNFORCE_SOFTWARE="0"))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = App(pg.Surface((W, H)), folder)
        self.enterContext(patch.object(self.app, "present_loading"))

    def press(self, *keys):
        for key in keys:
            self.app.event(pg.event.Event(pg.KEYDOWN, key=key))

    def mode(self, owner):
        return getattr(owner.cam, "pedal_camera", 0)

    def test_solo_cockpit_cycles_and_respects_other_cameras(self):
        run = self.app.session = Solo(
            self.app.current, None, lambda _: None, team_engine=DF89
        )
        self.app.state = "drive"
        self.press(pg.K_0)
        self.assertEqual(self.mode(run), 0)
        self.press(pg.K_v, pg.K_0)
        self.assertEqual((run.view_mode, self.mode(run)), (3, 1))
        self.press(pg.K_KP_0, pg.K_TAB, pg.K_0)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_TAB, pg.K_x, pg.K_0)
        self.assertTrue(run.classic)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_x)
        with patch.dict(os.environ, DOWNFORCE_SOFTWARE="1"):
            self.press(pg.K_0)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_0)
        self.assertEqual((run.view_mode, self.mode(run)), (3, 2))
        self.app.event(pg.event.Event(pg.KEYDOWN, key=pg.K_0, repeat=True))
        self.assertEqual(self.mode(run), 2)
        self.press(pg.K_0)
        self.assertEqual(self.mode(run), 0)
        run.car.fit_engine(V12)
        self.press(pg.K_0)
        self.assertEqual(self.mode(run), 0)
        self.press(pg.K_v)
        self.assertEqual(run.view_mode, 4)

    def test_adelaide_attacks_open_pedal_camera_from_the_cockpit(self):
        self.app._load(CIRCUIT)
        self.press(pg.K_6, pg.K_0)
        run = self.app.session
        self.assertEqual((run.view_mode, self.mode(run)), (3, 1))
        self.press(pg.K_j, pg.K_0)
        self.assertTrue(run.cam.driver_closeup)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_j, pg.K_0)
        self.assertEqual(self.mode(run), 2)

    def test_adelaide_grid_walk_and_spectator_feeds_keep_their_own_controls(self):
        self.app._load(CIRCUIT)
        with patch("downforce.adelaide_gp.available", return_value=True):
            self.press(pg.K_8, pg.K_0)
        run = self.app.session
        self.assertIsNotNone(run.cam.grid_time)
        self.assertEqual(self.mode(run), 0)
        self.press(pg.K_SPACE, pg.K_0)
        self.assertEqual(self.mode(run), 1)
        run.countdown = 0
        self.press(pg.K_F1, pg.K_0)
        self.assertIsNotNone(run.cam.wall_number)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_F5, pg.K_0)
        self.assertTrue(run.cam.control_feed)
        self.assertEqual(self.mode(run), 1)
        self.press(pg.K_F5, pg.K_0)
        self.assertEqual(self.mode(run), 2)

    def test_pit_wall_routes_shortcut_in_practice_qualifying_and_race(self):
        practice = Practice(self.app.current)
        practice.done.set()
        runs = ((pg.K_RETURN, "timed"), (pg.K_q, "timed"), (pg.K_r, "live"))
        for entry, phase in runs:
            with self.subTest(entry=pg.key.name(entry)):
                desk = self.app.desk = PitWall(
                    practice, mode="dry", seed=7, era=EraGrid(1989, False)
                )
                self.app.state = "gp"
                self.press(entry)
                if phase == "timed":
                    self.press(pg.K_RETURN)
                    self.assertEqual(desk.weekend.run.qualifying, entry == pg.K_q)
                self.assertEqual(desk.phase, phase)
                desk.view_mode = 3
                self.press(pg.K_0)
                self.assertEqual(self.mode(desk), 0)
                desk.render3d = Mock()
                self.press(pg.K_0)
                self.assertEqual(self.mode(desk), 1)
                self.press(pg.K_TAB, pg.K_0)
                self.assertTrue(desk.overview)
                self.assertEqual(self.mode(desk), 1)
                self.press(pg.K_TAB)
                self.press(pg.K_ESCAPE, pg.K_0)
                self.assertTrue(desk.menu)
                self.assertEqual(self.mode(desk), 1)
                self.press(pg.K_ESCAPE, pg.K_0)
                self.assertEqual(self.mode(desk), 2)
                self.press(pg.K_0)
                self.assertEqual((desk.view_mode, self.mode(desk)), (3, 0))

    def test_1988_pit_wall_cockpit_keeps_existing_controls(self):
        practice = Practice(self.app.current)
        practice.done.set()
        desk = self.app.desk = PitWall(
            practice, mode="dry", seed=7, era=EraGrid(1988, True)
        )
        self.app.state = "gp"
        self.press(pg.K_r)
        desk.view_mode = 3
        desk.render3d = Mock()
        self.press(pg.K_0)
        self.assertEqual((desk.view_mode, self.mode(desk)), (3, 0))
        self.press(pg.K_2)
        self.assertEqual(desk.focus, 1)


if __name__ == "__main__":
    unittest.main()
