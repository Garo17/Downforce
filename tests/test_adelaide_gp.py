"""The spectator controls must leave every DF-89 under AI control."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import Mock, patch

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_gp import AdelaideGP
from downforce.app import App
from downforce.draw import H, W, font
from downforce.drive import DT
from downforce.engine_specs import dashboard_revs
from downforce.grid_walk import CRANK, DELAY, DURATION, RECRANK


class GridSessionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        )
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = App(pg.display.set_mode((W, H)), self.home)
        self.addCleanup(self.app.motor.silence)

    def _grid_walk(self):
        self.enterContext(patch.dict(os.environ, DOWNFORCE_SOFTWARE="0"))
        self.enterContext(patch("downforce.adelaide_gp.available", return_value=True))
        self.app._load(CIRCUIT)
        self.app.key(pg.K_8)
        session = self.app.session
        session.render3d = Mock(terrain=None, mirror=None)
        session.render3d.draw.return_value.angle = 0
        return session

    def test_grid_walk_holds_the_entire_light_sequence(self):
        s = self._grid_walk()
        self.assertEqual(s.cam.grid_time, 0.0)
        self.assertLess(s.engine_switches()[s.car].age, 0)
        with patch("downforce.cockpit.instruments") as dash, patch.object(s, "_tower") as tower:
            self.app.draw()
            self.assertIsNone(s.cam.signals)
            dash.assert_not_called()
            tower.assert_not_called()
            s.tick(DURATION - DT, 0, 0, 0)
            self.assertIsNotNone(s.cam.grid_time)
            self.assertEqual((s.countdown, s.race.ticks, s.elapsed), (360, 0, 0))
            s.tick(DT, 0, 0, 0)
            self.assertIsNone(s.cam.grid_time)
            # The crew started every engine on camera. Do not crank twice.
            self.assertEqual(s.engine_switches(), {})
            self.app.draw()
            self.assertEqual(s.cam.signals.lights, "red")
            dash.assert_called_once()
            tower.assert_called_once()
        for _ in range(360):
            s.tick(DT, 0, 0, 0)
        self.assertEqual((s.countdown, s.race.ticks), (0, 0))
        s.tick(DT, 0, 0, 0)
        self.assertEqual(s.race.ticks, 1)

    def test_grid_walk_skip_restart_and_graphics_fallback(self):
        s = self._grid_walk()
        self.app.key(pg.K_SPACE)
        self.assertIsNone(s.cam.grid_time)
        self.assertEqual(s.engine_switches()[s.car].age, 0)
        self.assertEqual((s.view_mode, s.focus, s.countdown), (3, 0, 360))
        self.app.key(pg.K_r)
        self.assertEqual(s.cam.grid_time, 0.0)
        self.app.key(pg.K_ESCAPE)
        self.app.update(0.5, defaultdict(bool))
        self.assertEqual(s.cam.grid_time, 0.0)
        self.app.key(pg.K_ESCAPE)
        self.app.key(pg.K_v)
        self.assertIsNone(s.cam.grid_time)
        self.assertEqual(s.view_mode, 4)
        with patch.dict(os.environ, DOWNFORCE_SOFTWARE="1"):
            s.reset()
            self.assertIsNone(s.cam.grid_time)
        with patch("downforce.adelaide_gp.available", return_value=False):
            s.reset()
            self.assertIsNone(s.cam.grid_time)
        s.reset()
        s.render3d.draw.side_effect = RuntimeError("GPU offline")
        self.app.draw()
        self.assertIsNone(s.cam.grid_time)
        self.assertEqual(s.view_error, "GPU offline")
        s.tick(DT, 0, 0, 0)
        self.assertEqual(s.countdown, 359)

    def test_helicopter_cuts_from_walk_and_changes_driver_without_ticking(self):
        session = self._grid_walk()
        self.app.key(pg.K_F3)
        self.assertIsNone(session.cam.grid_time)
        self.assertTrue(session.cam.alongside)
        self.app.key(pg.K_F3)
        self.assertFalse(session.cam.alongside)
        self.app.key(pg.K_RIGHTBRACKET)
        self.assertNotEqual(session.focus, 0)
        self.assertEqual((session.view_mode, session.countdown, session.race.ticks), (5, 360, 0))
        self.app.key(pg.K_v)
        self.assertEqual(session.view_mode, 1)

    def test_starter_audio_continues_after_a_mid_crank_skip(self):
        s = self._grid_walk()
        s.tick(CRANK + 0.63, 0, 0, 0)
        cues = s.engine_switches()
        self.assertEqual(len(cues), 26)
        self.assertAlmostEqual(cues[s.car].age, 0.63)
        self.assertAlmostEqual(cues[s.cars[1]].age, 0.63 - 0.085)
        self.app.key(pg.K_RETURN)
        self.assertEqual(cues, s.engine_switches())
        s.tick(3, 0, 0, 0)
        self.assertEqual((s.countdown, s.race.ticks), (0, 0))

    def test_delayed_start_does_not_move_or_retire_any_car(self):
        s = self._grid_walk()
        parked = [(c.x, c.y) for c in s.cars]
        self.app.key(pg.K_F4)
        self.app.key(pg.K_F7)
        s.tick(DURATION + 2, 0, 0, 0)
        self.assertTrue(s.cam.start_delay)
        self.assertFalse(s.stall_drill)
        self.assertTrue(s.engine_switches()[s.car].off)
        self.assertEqual(len(s.engine_switches()), 1)
        self.app.draw()
        self.assertIsNone(s.cam.signals)
        s.tick(RECRANK + 0.5, 0, 0, 0)
        self.assertFalse(s.engine_switches()[s.car].off)
        self.assertAlmostEqual(s.engine_switches()[s.car].age, 0.5)
        s.tick(DELAY - RECRANK - 0.5, 0, 0, 0)
        self.assertFalse(s.cam.start_delay)
        self.assertIsNone(s.cam.grid_time)
        self.assertEqual((s.countdown, s.race.ticks, s.elapsed), (360, 0, 0))
        self.assertEqual([(c.x, c.y) for c in s.cars], parked)
        self.assertEqual(s.engine_switches(), {})
        self.assertTrue(s.drill)
        s.tick(3 + DT, 0, 0, 0)
        self.assertEqual(s.race.ticks, 1)
        self.assertEqual(len(s.race.active), 26)
        self.assertFalse(s.rescue.calls or s.race.retired)
        self.app.key(pg.K_F4)
        self.assertFalse(s.stall_drill)

    def test_stalled_driver_signals_during_the_cached_grid_walk(self):
        s = self._grid_walk()
        self.app.draw()
        parked = s._parked_poses
        self.app.key(pg.K_F4)
        s.tick(DURATION + 3.5, 0, 0, 0)
        self.app.draw()
        poses = s.render3d.draw.call_args.args[2]
        self.assertEqual([(p.number, p.gesture.kind) for p in poses if p.gesture], [(7, "stall")])
        self.assertIs(s._parked_poses, parked)
        self.assertTrue(all(p.gesture is None for p in parked))
        s.tick(1.5, 0, 0, 0)
        self.app.draw()
        self.assertTrue(all(p.gesture is None for p in s.render3d.draw.call_args.args[2]))

    def test_only_the_winner_celebrates_on_the_cooldown_lap(self):
        s = self._grid_walk()
        self.app.key(pg.K_SPACE)
        s.countdown = 0
        s.elapsed = s.race.elapsed = 100.7
        winner = s.race.order[0]
        s.race.winner = winner
        s.race.finish[winner] = 100.0
        self.app.draw()
        poses = s.render3d.draw.call_args.args[2]
        self.assertEqual([(p.number, p.gesture.kind) for p in poses if p.gesture], [(winner + 7, "victory")])
        s.elapsed = s.race.elapsed = 103.0
        self.app.draw()
        self.assertTrue(all(p.gesture is None for p in s.render3d.draw.call_args.args[2]))

    def test_stall_cancel_skip_late_selection_and_reset(self):
        s = self._grid_walk()
        self.app.key(pg.K_F4)
        self.app.key(pg.K_F4)
        self.app.key(pg.K_SPACE)
        s.tick(3 - DT, 0, 0, 0)
        self.assertEqual(s.countdown, 1)
        self.app.key(pg.K_F4)
        s.tick(DT + 0.3, 0, 0, 0)
        self.assertTrue(s.cam.start_delay)
        self.assertAlmostEqual(s.cam.grid_time, 0.3)
        self.app.key(pg.K_SPACE)
        self.assertFalse(s.cam.start_delay)
        self.assertEqual(s.countdown, 360)
        s.tick(3.5, 0, 0, 0)
        self.assertEqual(s.race.ticks, 60)
        self.app.key(pg.K_r)
        self.app.key(pg.K_F4)
        s.tick(DURATION + 2.4, 0, 0, 0)
        self.app.key(pg.K_r)
        self.assertFalse(s.cam.start_delay or s.stall_drill)
        self.assertEqual((s.cam.grid_time, s.countdown), (0, 360))

    def test_follow_race_and_restart(self):
        self.enterContext(patch("downforce.adelaide_gp.randbits", side_effect=(1989, 1995)))
        app = self.app
        self.assertNotIn("adelaide-grid", [b[0] for b in app.buttons()])
        app._load(CIRCUIT)
        self.assertIn("adelaide-grid", [b[0] for b in app.buttons()])
        app.key(pg.K_8)
        s = app.session
        self.assertIsInstance(s, AdelaideGP)
        self.assertEqual((s.view_mode, s.focus, s.countdown), (3, 0, 360))
        self.assertEqual(len(s.race.cars), 26)
        seeds = {pilot.variation_seed for pilot in s.race.pilots}
        self.assertEqual(len(seeds), 26)
        order = list(s.race.order)
        initial = order.index(0)
        app.key(pg.K_LEFTBRACKET)
        self.assertEqual(s.focus, order[initial - 1])
        self.assertIs(s.pilot, s.race.pilots[s.focus])
        self.assertIs(s.timer, s.race.timers[s.focus])
        app.key(pg.K_RIGHT)
        self.assertIs(s.car, s.race.cars[0])
        app.key(pg.K_v)
        self.assertEqual(s.view_mode, 4)
        with patch.object(app.motor, "update") as update:
            app.update(0.1, defaultdict(bool))
            mix = update.call_args.kwargs
            self.assertEqual(len(mix["traffic"]), 3)
            self.assertEqual(len(mix["engines"]), 4)
            self.assertGreater(len(set(mix["engines"].values())), 1)
            for car, engine in mix["engines"].items():
                self.assertEqual(engine, car.engine_spec)
            s.follow(2)
            app.update(0, defaultdict(bool))
            mix = update.call_args.kwargs
            self.assertEqual(mix["engines"][s.car].code, "V12")
            self.assertEqual(s._gauge_rpm(), dashboard_revs(s.car, mix["ignitions"][s.car])[0])
            s.follow(0)
        self.assertEqual(s.race.elapsed, 0)
        app.key(pg.K_x)
        app.draw()
        s.tick(4, 0, 1, 1)
        self.assertGreater(s.race.elapsed, 1)
        app.key(pg.K_TAB)
        app.draw()
        app.key(pg.K_TAB)
        app.key(pg.K_ESCAPE)
        self.assertEqual(app.state, "pause")
        app.key(pg.K_r)
        self.assertEqual((s.countdown, s.race.elapsed), (360, 0))
        self.assertEqual(list(s.race.order), order)
        self.assertTrue(seeds.isdisjoint(pilot.variation_seed for pilot in s.race.pilots))
        app.key(pg.K_ESCAPE)
        app.key(pg.K_g)
        self.assertEqual(app.state, "garage")
        self.assertFalse((self.home / "records.json").exists())
