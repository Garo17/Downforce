"""A shutter-time photograph is reviewed and saved without advancing the race."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_press import SIZE, Photo
from downforce.app import App
from downforce.draw import H, W, font, text
from downforce.press_gallery import PressGallery
from downforce.track import Track


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(
            patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        )
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))
        cls.track = Track(CIRCUIT)

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / "Photos"
        self.renderer = Mock()
        self.renderer.photos.return_value = (
            Photo(206, 7, 4.1, True),
            Photo(650, 11, 14.823, False),
        )
        self.print = pg.Surface(SIZE)
        self.print.fill((15, 36, 39))
        self.print.set_at((0, 0), (254, 178, 17))
        self.renderer.photo.return_value = self.print

    def test_open_latest_wrap_and_export_original_pixels_without_overwriting(self):
        gallery = PressGallery(self.renderer, self.track, self.folder)
        self.renderer.photo.assert_called_once_with(1)
        self.assertFalse(gallery.key(pg.K_RIGHT))
        self.assertEqual(gallery.index, 0)
        gallery.draw(self.window, (-1, -1))
        gallery.key(pg.K_LEFT)
        self.assertEqual(gallery.index, 1)
        self.assertFalse(self.folder.exists())
        for _ in range(2):
            gallery.key(pg.K_s)
            self.assertIn("Saved", gallery.message)
        files = list(self.folder.glob("*.png"))
        self.assertEqual(len(files), 2)
        for path in files:
            saved = pg.image.load(path)
            self.assertEqual(saved.get_size(), SIZE)
            self.assertEqual(
                pg.image.tobytes(saved, "RGB"), pg.image.tobytes(self.print, "RGB")
            )
        self.assertTrue(gallery.key(pg.K_ESCAPE))
        self.assertTrue(gallery.key(pg.K_F8))

    def test_mixed_roll_captions_and_exports_each_subject(self):
        passing = self.renderer.photos.return_value[0]
        spill = Photo(passing.station, None, passing.elapsed, False, "oil")
        self.renderer.photos.return_value = (passing, spill)
        incident_print = self.print.copy()
        incident_print.set_at((0, 0), (20, 80, 160))
        prints = (self.print, incident_print)
        self.renderer.photo.side_effect = prints.__getitem__
        gallery = PressGallery(self.renderer, self.track, self.folder)

        with patch("downforce.press_gallery.text", wraps=text) as caption:
            gallery.draw(self.window, (-1, -1))
            labels = [call.args[1] for call in caption.call_args_list]
            self.assertIn("INCIDENT", labels)
            self.assertIn("OIL SPILL", labels)
            self.assertNotIn("CAR", labels)
            gallery.key(pg.K_RIGHT)
            self.assertEqual(gallery.index, 0)
            caption.reset_mock()
            gallery.draw(self.window, (-1, -1))
            labels = [call.args[1] for call in caption.call_args_list]
            self.assertIn("CAR", labels)
            self.assertIn("07", labels)

        gallery.key(pg.K_s)
        gallery.key(pg.K_LEFT)
        self.assertEqual(gallery.index, 1)
        gallery.key(pg.K_s)
        incident_print.set_at((0, 0), (168, 56, 140))
        gallery.key(pg.K_s)
        expected = {
            "Adelaide-07-0004100-0206m.png": (254, 178, 17),
            "Adelaide-Incident-Oil-Spill-0004100-0206m.png": (20, 80, 160),
            "Adelaide-Incident-Oil-Spill-0004100-0206m-2.png": (168, 56, 140),
        }
        self.assertEqual({path.name for path in self.folder.iterdir()}, expected.keys())
        for name, pixel in expected.items():
            saved = pg.image.load(self.folder / name)
            self.assertEqual(saved.get_size(), SIZE)
            self.assertEqual(saved.get_at((0, 0))[:3], pixel)

    def test_contest_captions_and_exports_include_both_cars(self):
        passing = self.renderer.photos.return_value[0]
        overtake = passing._replace(contest="overtake", rival=31)
        battle = passing._replace(contest="battle", rival=31, long_lens=False)
        self.renderer.photos.return_value = (passing, overtake, battle)
        battle_print = self.print.copy()
        battle_print.set_at((0, 0), (20, 80, 160))
        prints = (self.print, self.print, battle_print)
        self.renderer.photo.side_effect = prints.__getitem__
        gallery = PressGallery(self.renderer, self.track, self.folder)

        for index, title, lens, subject in (
            (2, "CLOSE BATTLE", "Short zoom", "Close-Battle-07-31"),
            (1, "OVERTAKE", "Long telephoto", "Overtake-07-31"),
        ):
            with self.subTest(contest=title):
                self.assertEqual(gallery.index, index)
                with patch("downforce.press_gallery.text", wraps=text) as caption:
                    gallery.draw(self.window, (-1, -1))
                labels = [call.args[1] for call in caption.call_args_list]
                self.assertIn(title, labels)
                self.assertIn("07 / 31", labels)
                self.assertIn("00:04.100", labels)
                self.assertIn(lens, labels)
                self.assertIn("PHOTO POST   206 m", labels)
                for suffix in ("", "-2"):
                    gallery.key(pg.K_s)
                    path = self.folder / f"Adelaide-{subject}-0004100-0206m{suffix}.png"
                    saved = pg.image.load(path)
                    self.assertEqual(saved.get_size(), SIZE)
                    self.assertEqual(saved.get_at((0, 0)), prints[index].get_at((0, 0)))
            gallery.key(pg.K_LEFT)
        self.assertEqual(gallery.index, 0)
        gallery.key(pg.K_LEFT)
        self.assertEqual(gallery.index, 2)

    def test_empty_roll_and_renderer_failure_remain_closable(self):
        self.renderer.photos.return_value = ()
        for failure in (None, RuntimeError("renderer stopped")):
            self.renderer.photos.side_effect = failure
            gallery = PressGallery(self.renderer, self.track, self.folder)
            self.assertEqual(bool(gallery.error), bool(failure))
            gallery.draw(self.window, (-1, -1))
            gallery.key(pg.K_LEFT)
            gallery.key(pg.K_s)
            self.renderer.photo.assert_not_called()
            self.assertFalse(self.folder.exists())
            self.assertTrue(gallery.key(pg.K_ESCAPE))

    def test_frame_and_export_errors_cannot_save_a_stale_image(self):
        gallery = PressGallery(self.renderer, self.track, self.folder)
        self.renderer.photo.side_effect = RuntimeError("Failed")
        gallery.key(pg.K_LEFT)
        self.assertIsNone(gallery.image)
        self.assertTrue(gallery.error)
        gallery.key(pg.K_s)
        self.assertFalse(self.folder.exists())
        self.renderer.photo.side_effect = None
        gallery.key(pg.K_RIGHT)
        self.assertFalse(gallery.error)
        self.folder.touch()
        gallery.key(pg.K_s)
        self.assertTrue(gallery.error)
        self.assertFalse(gallery.message)

    def test_gallery_is_modal_in_driving_gp_pause_and_results(self):
        app = App(self.window, self.home)
        self.addCleanup(app.motor.silence)
        source = SimpleNamespace(
            track=self.track,
            render3d=self.renderer,
            tick=Mock(),
            update=Mock(),
            draw=Mock(),
        )
        for state in ("drive", "pause", "result", "gp"):
            app.state = state
            app.session = source if state != "gp" else None
            app.desk = source if state == "gp" else None
            app.key(pg.K_F8)
            self.assertIsNotNone(app.gallery)
            self.assertEqual(app.buttons(), [])
            with patch.object(app, "action") as action:
                app.event(pg.event.Event(pg.MOUSEWHEEL, y=1))
                self.assertEqual(app.gallery.index, 0)
                app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(478, 582)))
                app.event(pg.event.Event(pg.KEYDOWN, key=pg.K_r))
                app.update(0.1, {})
                app.draw()
                action.assert_not_called()
                source.draw.assert_not_called()
                source.tick.assert_not_called()
                source.update.assert_not_called()
            app.dirty_clock = False
            app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(1190, 734)))
            self.assertIsNone(app.gallery)
            self.assertEqual(app.state, state)
            self.assertTrue(app.dirty_clock)

    def test_no_new_renderer_requested_in_software_mode(self):
        app = App(self.window, self.home)
        self.addCleanup(app.motor.silence)
        app.state = "drive"
        app.session = SimpleNamespace(track=self.track, render3d=None)
        app.key(pg.K_F8)
        self.assertIsNone(app.gallery)
        self.assertIn("3D", app.notice)
