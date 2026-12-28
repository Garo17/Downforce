"""Manual driving through the standalone Grand Prix programme."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.championship import Season
from downforce.draw import font
from downforce.neural import DT
from downforce.pit_wall import PitWall
from downforce.practice import Practice
from downforce.track import Track


class StandaloneDriveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {
            "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy", "DOWNFORCE_SOFTWARE": "1",
        })
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((960, 576))
        cls.practice = Practice(Track(Path(__file__).resolve().parents[1] / "circuits/Goldstone.png"))
        cls.practice.run()

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.app = App(self.window, Path(home.name))
        self.app.practice = self.practice
        self.app.current = self.practice.road.track
        self.app.gp_weather = "dry"
        self.app.gp_reliability = "off"
        with patch("downforce.pit_wall.random.randrange", return_value=1967):
            self.app.key(pg.K_RETURN)
        self.wall = self.app.desk

    def click(self, command):
        box = next(pg.Rect(r) for cmd, r, *_ in self.app.buttons() if cmd == command)
        self.app.mouse = box.center
        self.app.draw()
        pos = tuple(round(0.75 * v) for v in box.center)
        self.app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pos))
        self.assertFalse(self.app.ttl, self.app.notice)

    def test_car_selection_and_manual_pedals_at_green(self):
        for i, select, throttle, steer in ((0, pg.K_2, pg.K_w, pg.K_a), (1, pg.K_3, pg.K_UP, pg.K_LEFT)):
            with self.subTest(car=7 + i):
                self.wall.entry_sheet()
                self.app.key(select)
                self.click("lights")
                gp, a, d = self.wall.gp, self.app, self.wall
                self.assertEqual((gp.human, d.focus, d.view_mode), (i, i, 1))
                self.assertTrue(d.cam.up)
                self.assertEqual(len(gp.race.active), 6)
                self.assertFalse(any(cmd.startswith(("rate-", "watch-")) for cmd, *_ in d.buttons()))
                car = gp.cars[i]
                started = car.x, car.y
                a.key(pg.K_e)
                a.update(3, defaultdict(bool, {throttle: True, steer: True}))
                self.assertEqual((car.x, car.y, car.gear), (*started, 1))
                self.assertEqual(gp.countdown, 0)
                self.assertFalse(gp.launch.rows[i].jump)
                a.update(DT, {})
                self.assertEqual(gp.pack.drivers[i].gas, 0)
                self.assertAlmostEqual(car.speed, 0.0)
                a.update(0.5, defaultdict(bool, {throttle: True, steer: True}))
                self.assertGreater(car.speed, 0)
                self.assertLess(car.steering, 0)
                self.assertEqual(gp.pack.drivers[i].ticks, 0)
                self.assertGreater(gp.pack.drivers[1 - i].ticks, 0)
                a.key(pg.K_e)
                self.assertEqual(car.gear, 2)
                a.key(pg.K_6)
                d.action("rate-8")
                self.assertEqual((d.focus, d.rate), (i, 1))
                a.key(pg.K_TAB)
                self.assertTrue(d.overview)
                a.draw()
                a.key(pg.K_c)
                self.assertFalse(d.overview)
                self.assertFalse(d.cam.up)
                a.key(pg.K_SPACE)
                stamp = gp.race.elapsed
                a.update(1, defaultdict(bool, {throttle: True}))
                a.key(pg.K_q)
                self.assertEqual(gp.race.elapsed, stamp)
                self.assertEqual(car.gear, 2)
                a.key(pg.K_SPACE)
                a.key(pg.K_q)
                self.assertEqual(car.gear, 1)
                speed = car.speed
                brake = pg.K_s if i == 0 else pg.K_DOWN
                a.update(0.25, defaultdict(bool, {brake: True}))
                self.assertLess(car.speed, speed)
                self.assertEqual(gp.pack.drivers[i].brake, 1)

    def test_player_pit_call_and_automatic_service(self):
        a, d = self.app, self.wall
        self.click("race-driver-1")
        a.key(pg.K_F5)
        commands = {cmd for cmd, *_ in d.buttons()}
        self.assertIn("grid-rpm-0-up", commands)
        self.assertNotIn("grid-rpm-1-up", commands)
        self.assertIn("grid-bite-1-up", commands)
        a.key(pg.K_ESCAPE)
        a.key(pg.K_r)
        gp = d.gp
        self.assertEqual(gp.human, 1)
        a.update(3, {})
        a.key(pg.K_F5)
        a.draw()
        a.key(pg.K_ESCAPE)
        a.key(pg.K_n)
        self.assertEqual(d.editor.i, 1)
        self.click("now")
        self.click("tyre-0")
        self.click("commit")
        gp.pits.crossing(1, 1)
        self.assertTrue(gp.pits.visits[1])
        a.key(pg.K_e)
        self.assertEqual(gp.cars[1].gear, 1)
        a.update(17, {})
        self.assertIsNone(gp.pits.visits[1])
        self.assertEqual(gp.pits.history[1][0].compound, 0)
        a.key(pg.K_e)
        self.assertEqual(gp.cars[1].gear, 2)

    def test_championship_and_career_races_keep_both_ai_drivers(self):
        for career_year in (None, 1967):
            with self.subTest(career_year=career_year):
                season = Season(1967, career_year=career_year)
                wall = PitWall(self.practice, 3, 1967, "dry", season=season)
                self.assertFalse(any(cmd.startswith("race-driver-") for cmd, *_ in wall.buttons()))
                wall.action("race-driver-1")
                self.assertIsNone(wall.race_driver)
                wall.race_driver = 1
                wall.start()
                self.assertIsNone(wall.gp.human)
                self.assertEqual(wall.key(pg.K_q), "pace-0-0")


if __name__ == "__main__":
    unittest.main()
