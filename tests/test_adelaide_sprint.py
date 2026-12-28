"""Exercise the spectator sprint through the desktop controls."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_1989 import ENGINE, AttackDriver, Car1989
from downforce.app import App
from downforce.draw import H, W, font
from downforce.drive import AdelaideSprint


class SprintTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy"))
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = App(pg.display.set_mode((W, H)), self.home)
        self.addCleanup(self.app.motor.silence)

    def test_two_ai_cars_race_to_the_flag(self):
        app = self.app
        self.assertNotIn("adelaide-sprint", [row[0] for row in app.buttons()])
        app._load(CIRCUIT)
        self.assertIn("adelaide-sprint", [row[0] for row in app.buttons()])
        # Compare the same rematch each time we test the finishing order.
        with patch("downforce.drive.randbits", return_value=1989):
            app.key(pg.K_7)
        s = app.session
        self.assertIsInstance(s, AdelaideSprint)
        self.assertNotEqual(s.pilot.variation_seed, s.driver.variation_seed)
        self.assertIsInstance(s.car, Car1989)
        self.assertIsInstance(s.rival, Car1989)
        self.assertEqual(s.view_mode, 3)
        self.assertEqual(s.race.leader, 1)
        self.assertEqual(s.countdown, 360)
        pressed = defaultdict(bool, {pg.K_s: True, pg.K_LEFT: True})
        with patch.object(app.motor, "update") as update:
            app.update(0.125, pressed)
            self.assertEqual(s.rival.engine_spec.code, "V12")
            self.assertEqual(
                update.call_args.kwargs["engines"], {s.car: ENGINE, s.rival: s.rival.engine_spec}
            )
        self.assertEqual((s.pilot.ticks, s.driver.ticks), (0, 0))
        app.key(pg.K_m)
        for _ in range(2000):
            app.update(0.125, pressed)
            if app.state == "result":
                break
        self.assertEqual(app.state, "result")
        self.assertEqual(s.contacts, 0)
        self.assertEqual(s.race.winner, 0)
        self.assertNotIn(None, s.race.finish)
        self.assertNotIn(None, s.race_bests)
        self.assertEqual([timer.laps for timer in s.race.timers], [2, 2])
        self.assertEqual(s.pilot.ticks, s.driver.ticks)
        s.classic = True
        app.draw()
        app.key(pg.K_r)
        self.assertEqual((s.countdown, s.pilot.ticks, s.driver.ticks), (360, 0, 0))
        self.assertEqual(s.race.finish, [None, None])
        app.key(pg.K_ESCAPE)
        app.key(pg.K_g)
        self.assertEqual(app.state, "garage")
        self.assertFalse((self.home / "records.json").exists())
        app.key(pg.K_6)
        self.assertIsInstance(app.session.pilot, AttackDriver)
        self.assertIsNone(app.session.rival)
