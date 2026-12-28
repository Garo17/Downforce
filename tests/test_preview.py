"""Goldstone preview routing, presentation and recovery, including a real GL opt-in."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App
from downforce.championship import CALENDAR
from downforce.draw import H, W, font
from downforce.race_save import snapshot
from downforce.scene3d import Projection
from downforce.terrain import Terrain
from tools.make_hill import build


class StandIn:
    def __init__(self, track):
        self.terrain = Terrain(track)
        self.closed = False
        self.fail = False
        self.views = []

    def draw(self, surface, cam, poses, focus, mode, wide, paint, conditions=None):
        if self.fail:
            raise RuntimeError("Device lost")
        size = surface.get_size()
        self.poses = poses
        self.conditions = conditions
        self.views.append((size, mode, focus, len(poses)))
        return Projection(cam, poses, focus, mode, wide, size, self.terrain)

    def close(self):
        self.closed = True


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = patch.dict(
            os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", DOWNFORCE_SOFTWARE="0"
        )
        settings.start()
        cls.addClassCleanup(settings.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.app = App(self.window, self.home)
        self.addCleanup(self.app.action, "quit")

    def start(self):
        app = self.app
        app.key(pg.K_3)
        self.assertTrue(app.practice.done.wait(45))
        app.update(0, {})
        app.draw()
        d = app.desk
        self.assertEqual(d.phase, "live")
        self.assertEqual((d.name, d.seed, d.laps, d.forecast.mode), ("GOLDSTONE", 1968, 3, "dry"))
        self.assertEqual(len(d.gp.cars), 6)
        return d

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_cameras_do_not_advance_race_and_home_releases_graphics(self):
        a = self.app
        before = (a.current, a.gp_laps, a.gp_weather)
        d = self.start()
        renderer = d.render3d
        self.assertTrue(d.gp.wings[0].fitted)
        self.assertFalse(d.gp.wings[1].fitted)
        state = snapshot(d.gp)
        for key in [pg.K_v, pg.K_z, pg.K_2, pg.K_v, pg.K_z, pg.K_x, pg.K_x, pg.K_TAB, pg.K_TAB]:
            a.key(key)
            a.draw()
        self.assertIn(((W, H), 1, 1, 6), renderer.views)
        self.assertIn(((914, 434), 2, 1, 6), renderer.views)
        for exterior in (True, False):
            a.key(pg.K_F3)
            a.draw()
            self.assertEqual(renderer.views[-1], ((914, 434), 5, 1, 6))
            self.assertEqual(d.cam.alongside, exterior)
        a.key(pg.K_v)
        self.assertEqual(d.view_mode, 0)
        self.assertEqual(state, snapshot(d.gp))
        a.action("garage")
        self.assertTrue(renderer.closed)
        self.assertEqual((a.current, a.gp_laps, a.gp_weather), before)
        self.assertFalse((self.home / "career.json").exists())

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_failure_during_expanded_frame_preserves_race_and_orders(self):
        a = self.app
        d = self.start()
        a.update(4, {})
        a.action("pace-0-2")
        a.key(pg.K_z)
        old = d.render3d
        old.fail = True
        state = snapshot(d.gp)
        a.draw()
        self.assertTrue(old.closed)
        self.assertIsNone(d.render3d)
        self.assertFalse(d.wide_view)
        self.assertIn("Device lost", d.view_error)
        self.assertEqual(snapshot(d.gp), state)
        a.update(1, {})
        self.assertGreater(d.gp.race.elapsed, 1.5)
        a.key(pg.K_x)
        a.draw()
        self.assertIsNotNone(d.render3d)

    def test_wings_route_and_forced_software(self):
        a = self.app
        a.key(pg.K_w)
        a.action("spec-3")
        a.action("rear-3")
        a.action("copy")
        settings = a.aero.grid
        with (
            patch.dict(os.environ, DOWNFORCE_SOFTWARE="1"),
            patch("downforce.renderer3d.CircuitRenderer") as gl,
        ):
            d = self.start()
            gl.assert_not_called()
            self.assertIn("Software", d.view_error)
            self.assertEqual(d.gp.wings, settings)
            self.assertEqual(d.exhibition[0], 1969)
            a.update(5, {})
            self.assertGreater(d.gp.race.elapsed, 1)

    def test_unavailable_context_keeps_software(self):
        with patch("downforce.renderer3d.CircuitRenderer", side_effect=ImportError("no GL")):
            d = self.start()
            self.assertIsNone(d.render3d)
            self.assertIn("no GL", d.view_error)
            self.app.action("map")
            self.app.draw()

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_guide_to_calendar_race_then_back(self):
        a = self.app
        a.key(pg.K_a)
        a.draw()
        self.assertEqual(tuple(a.tracks[i].stem for i in a.atlas.slots), CALENDAR)
        a.key(pg.K_DOWN)
        a.key(pg.K_RETURN)
        track = a.current
        self.assertEqual(track.path.stem, CALENDAR[4])
        a.key(pg.K_3)
        self.assertTrue(a.practice.done.wait(45))
        a.update(0, {})
        a.draw()
        self.assertIs(a.desk.track, track)
        self.assertIsInstance(a.desk.render3d, StandIn)
        a.action("garage")
        self.assertIs(a.current, track)
        a.key(pg.K_RETURN)
        self.assertFalse(a.desk.supports_3d)  # the programme is still on paper
        a.action("sky-dry")
        a.key(pg.K_r)
        a.draw()
        self.assertTrue(a.desk.supports_3d)

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_import_keeps_edited_start_direction_and_height_for_wings_and_race(self):
        a = self.app
        path = build(self.home)
        with self.assertRaisesRegex(ValueError, "base circuit"):
            a.import_png(path.with_suffix(".height.png"))
        a.event(pg.event.Event(pg.DROPFILE, file=str(path)))
        t = a.editor.track
        t.set_start(*t.route[24])
        a.key(pg.K_d)
        a.key(pg.K_RETURN)
        a.key(pg.K_w)
        self.assertTrue(a.aero.uses_selected)
        a.key(pg.K_t)
        self.assertIs(a.aero.trial._course[0].track, t)
        a.key(pg.K_ESCAPE)
        a.key(pg.K_3)
        self.assertTrue(a.practice.done.wait(45))
        a.update(0, {})
        d = a.desk
        self.assertIs(d.track, t)
        self.assertTrue(d.track.reverse)
        self.assertIsNone(d.render3d)  # Loading a route alone needs no graphics context.
        a.draw()
        self.assertFalse(d.render3d.terrain.flat)
        self.assertTrue(d.relief)
        for key in (pg.K_v, pg.K_z, pg.K_v, pg.K_TAB, pg.K_TAB, pg.K_x, pg.K_x):
            a.key(key)
            a.draw()
        self.assertIsInstance(d.render3d, StandIn)

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_wet_shortcut_uses_live_water_and_fitted_tyres(self):
        from downforce.stint import WET

        a = self.app
        a.key(pg.K_4)
        self.assertTrue(a.practice.done.wait(45))
        a.update(0, {})
        a.draw()
        d = a.desk
        self.assertEqual((d.laps, d.forecast.mode), (3, "rain"))
        renderer = d.render3d
        self.assertGreater(renderer.conditions.water, 0)
        self.assertTrue(renderer.conditions.film)
        self.assertEqual(len(renderer.poses), 6)
        for p in renderer.poses:
            self.assertEqual(p.wet, d.gp.stints[p.number - 7].compound == WET)

    @patch("downforce.renderer3d.CircuitRenderer", StandIn)
    def test_manual_practice_to_qualifying_and_grid_in_rain(self):
        a = self.app
        a.key(pg.K_RETURN)
        d = a.desk
        a.action("sky-rain")
        self.assertTrue(a.practice.done.wait(45))
        for command in ("practice", "session-rain", "drive-0", "laps-1", "launch"):
            a.action(command)
        a.draw()
        self.assertTrue(d.weekend.driving)
        renderer = d.render3d
        self.assertGreater(renderer.conditions.rain, 0)
        elapsed = d.weekend.run.elapsed
        for key in (pg.K_v, pg.K_z, pg.K_TAB, pg.K_TAB, pg.K_x):
            a.key(key)
            a.draw()
        self.assertFalse(a.want_3d)
        self.assertEqual(elapsed, d.weekend.run.elapsed)
        a.action("end-practice")
        a.action("qualify")
        a.action("launch")
        a.update(12, {})
        a.draw()
        self.assertTrue(d.classic)
        self.assertFalse(d.weekend.driving)
        a.key(pg.K_x)
        a.draw()
        self.assertIs(renderer, d.render3d)
        self.assertGreater(renderer.conditions.elapsed, 10)
        a.update(300, {})
        self.assertIsNotNone(d.weekend.grid)
        a.action("to-grid")
        a.action("lights")
        a.draw()
        self.assertIs(renderer, d.render3d)
        self.assertEqual(len(renderer.poses), 6)
        self.assertGreater(renderer.conditions.rain, 0)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Set DOWNFORCE_TEST_GL=1 on a GL machine"
    )
    def test_real_gl_and_renderer_process_loss(self):
        d = self.start()
        self.assertIsNotNone(d.render3d, d.view_error)
        frames = set()
        for key in (pg.K_v, pg.K_z, pg.K_v, pg.K_z, pg.K_v, pg.K_F3, pg.K_F3):
            self.app.key(key)
            self.app.draw()
            self.assertIsNotNone(d.render3d, d.view_error)
            frames.add(hash(pg.image.tobytes(self.app.canvas, "RGB")))
        self.assertEqual(len(frames), 7)
        state = snapshot(d.gp)
        process = d.render3d.process
        process.terminate()
        process.join(5)
        self.app.draw()
        self.assertIsNone(d.render3d)
        self.assertEqual(snapshot(d.gp), state)
        self.app.update(6, {})
        self.assertGreater(d.gp.steps, 0)
