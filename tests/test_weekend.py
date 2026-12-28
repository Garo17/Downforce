"""From the GP button to the actual race grid, including session transitions."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.draw import font
from downforce.grand_prix import familiarity, starting_order
from downforce.pack import grid
from downforce.practice import Practice
from downforce.track import Track


class WeekendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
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
        a = self.app = App(self.window, Path(home.name))
        a.practice = self.practice
        a.current = a.practice.road.track
        with patch("downforce.pit_wall.random.randrange", return_value=1967):
            a.key(pg.K_RETURN)
        self.d = a.desk
        self.w = a.desk.weekend

    def click(self, name):
        a = self.app
        box = next(pg.Rect(r) for cmd, r, *_ in a.buttons() if cmd == name)
        x, y = box.center
        a.mouse = box.center
        a.draw()
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(round(0.75 * x), round(0.75 * y))))
        self.assertFalse(a.ttl, a.notice)
        a.mouse = (-1, -1)

    def test_weekend_to_race_keeps_physical_grid_and_plans(self):
        a, d, w = self.app, self.d, self.w
        self.click("sky-dry")
        self.click("more")
        self.click("strategy")
        self.click("tyre-1")
        self.click("commit")
        plans = [row.copy() for row in d.plans]
        a.key(pg.K_RETURN)
        self.click("laps-1")
        self.click("set-0-0-0")
        self.click("set-0-1-2")
        self.click("launch")
        self.assertEqual(w.run.stints[0].setup, 2)
        self.assertEqual(w.run.stints[0].compound, 0)
        self.click("rate-16")
        a.update(8, {})
        self.assertEqual(d.phase, "times")
        self.assertEqual(w.learned, [1] * 6)
        self.assertEqual(w.best_setup[0], (0, 2))
        self.click("qualify")
        self.click("use-0")
        self.assertEqual(w.settings[0], [0, 2, 2])
        self.click("launch")
        self.assertIsNone(w.run.human)
        a.key(pg.K_e)
        a.key(pg.K_s)
        self.assertEqual(w.run.pace[:2], [2, 1])
        self.click("rate-16")
        a.update(4, {})
        self.click("map")
        a.draw()
        self.click("watch-3")
        self.assertFalse(d.overview)
        self.assertEqual(d.focus, 3)
        a.update(10, {})
        self.assertEqual(d.phase, "times")
        self.assertTrue(all(len(t) == 3 for t in w.run.times))
        self.assertEqual(w.learned, [1] * 6)
        order = sorted(range(6), key=w.grid.best.__getitem__)
        self.assertNotEqual(order, starting_order(d.seed))
        self.click("to-grid")
        self.assertEqual(d.phase, "entry")
        self.assertNotIn("shuffle", [b[0] for b in d.buttons()])
        a.key(pg.K_s)
        self.assertEqual(d.seed, 1967)
        self.click("qual-times")
        a.key(pg.K_ESCAPE)
        self.assertEqual(d.plans, plans)
        a.key(pg.K_RETURN)
        gp = d.gp
        self.assertEqual(gp.start, order)
        self.assertEqual(gp.familiarity, [familiarity(1)] * 6)
        self.assertEqual(gp.stints[0].compound, 1)
        for car, slot in zip(order, grid(d.track), strict=True):
            self.assertEqual((gp.cars[car].x, gp.cars[car].y), (slot.x, slot.y))
        self.click("menu")
        self.click("restart")
        self.assertEqual(d.gp.start, order)
        self.assertEqual(d.gp.stints[0].age, 0)
        self.assertFalse(a.best.times)

    def test_manual_practice_pause_and_early_return(self):
        a, d, w = self.app, self.d, self.w
        self.click("practice")
        self.click("drive-1")
        self.click("laps-10")
        self.click("session-rain")
        self.click("launch")
        self.assertEqual(w.run.human, 1)
        self.assertEqual(d.focus, 1)
        self.assertTrue(d.cam.up)
        self.assertEqual(w.run.stints[1].compound, 3)
        a.update(1.7, defaultdict(bool, {pg.K_w: True}))
        self.assertGreater(w.run.cars[1].speed, 0)
        a.key(pg.K_e)
        self.assertEqual(w.run.cars[1].gear, 2)
        self.assertEqual(w.run.pack.drivers[1].ticks, 0)
        self.assertEqual(d.forecast.mode, "showers")
        self.assertTrue(w.run.weather.water > 0)
        a.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        age = w.run.elapsed
        a.update(2, {})
        self.assertEqual(age, w.run.elapsed)
        self.assertTrue(d.paused)
        self.click("freeze")
        self.click("end-practice")
        self.assertEqual(w.learned, [0] * 6)
        self.click("next-times")
        self.assertEqual(d.page, 1)
        a.key(pg.K_LEFT)
        self.assertEqual(d.page, 0)
        self.click("another")
        self.click("drive-team")
        self.click("session-dry")
        self.assertEqual(w.settings[1][0], 2)
        self.click("back-entry")
        a.key(pg.K_q)
        self.assertTrue(w.is_q)
        self.assertFalse(any(cmd.startswith("drive-") for cmd, *_ in a.buttons()))
        self.assertFalse(a.best.times)

    def test_waiting_launch_can_be_cancelled_or_completed(self):
        d, a = self.d, self.app
        with patch.object(a.practice.done, "is_set", return_value=False):
            self.click("practice")
            self.click("launch")
            self.assertEqual(d.waiting, "launch")
            a.key(pg.K_ESCAPE)
            self.assertFalse(d.waiting)
            self.click("qualify")
            self.click("launch")
        a.update(1, {})
        self.assertEqual(d.phase, "timed")
        self.assertTrue(self.w.run.qualifying)
        self.assertFalse(d.waiting)
        self.click("menu")
        self.click("garage")
        self.assertEqual(a.state, "garage")

    def test_quick_race_uses_draw_and_same_grid_after_qualifying(self):
        a, d = self.app, self.d
        a.key(pg.K_r)
        self.assertEqual(d.gp.start, starting_order(1967))
        self.assertEqual(d.gp.familiarity, [1.0] * 6)
        self.assertEqual(d.phase, "live")
        self.assertIsNone(self.w.grid)
