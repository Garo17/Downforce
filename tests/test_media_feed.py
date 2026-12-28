"""Check the GP1 cameras, microphone cues and the handover to the results."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce.adelaide import CIRCUIT
from downforce.adelaide_grid import GridRace
from downforce.app import App
from downforce.draw import H, W, font
from downforce.media_booth import parts
from downforce.media_feed import (
    BOOTH_VIEW,
    CONTROL,
    PIT,
    PRESS,
    Broadcast,
    Feed,
    dialogue,
    order,
    phase,
)
from downforce.speech_timing import speech_seconds
from downforce.track import Track


class ProgrammeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_every_call_has_a_pronunciation_and_fits_its_time_slot(self):
        for channel, period, change in (
            (PIT, 8.4, 3.15),
            (BOOTH_VIEW, 8, 4),
            (CONTROL, 8, 4),
            (PRESS, 6, 2),
        ):
            for status in ("RACE", "RED FLAG", "SAFETY CAR", "YELLOW", "FINISH"):
                for n in range(7, 33):
                    leaders = (n, 7 + (n - 6) % 26, 7 + (n - 5) % 26)
                    for i in range(3):
                        for offset, duration in (
                            (0, change),
                            (change, period - change),
                        ):
                            feed = Feed(
                                channel,
                                period * i + offset + 0.01,
                                n,
                                leaders,
                                status,
                                0,
                            )
                            presenter, words = dialogue(feed)
                            self.assertLess(
                                speech_seconds(words, presenter.timing) + 0.06,
                                duration,
                                words,
                            )

    def test_latched_line_but_live_running_order_and_flags(self):
        race = GridRace(self.track)
        desk = Broadcast(BOOTH_VIEW, race, 0)
        opening = desk.line
        self.assertIn("leads the field", opening.text)
        first = desk.feed.leaders
        race.order[:2] = race.order[1::-1]
        for flag, expected in (
            ("yellow", "YELLOW"),
            ("safety", "SAFETY CAR"),
            ("red", "RED FLAG"),
        ):
            race.director.phase = flag
            desk.advance(0.25, race, 0)
            self.assertEqual(desk.feed.status, expected)
            self.assertIs(desk.line, opening)
            self.assertEqual(desk.feed.leaders[:2], first[1::-1])
        desk.advance(3.25, race, 0)
        self.assertNotEqual(desk.line.presenter, opening.presenter)
        self.assertIn("green flag", desk.line.text)
        race.winner = race.order[0]
        self.assertEqual(phase(race), "FINISH")

    def test_booth_keeps_two_presenters_and_moves_the_on_air_light(self):
        positions = []
        for t in (0.2, 4.2):
            meshes = {key: mat for key, _, mat in parts(t, (32, 12, 7), "RACE")}
            self.assertTrue(all(np.isfinite(mat).all() for mat in meshes.values()))
            self.assertIn((0, "head"), meshes)
            self.assertIn((1, "head"), meshes)
            positions.append(meshes["tally"][0, 3])
        self.assertNotEqual(*positions)

    def test_short_classification_omits_retirements_and_empty_seats(self):
        race = GridRace(self.track)
        a, b = race.order[:2]
        race.retire(a, "Accident")
        self.assertEqual(order(race, True), ())
        race.winner = b
        race.finish[b] = 260
        desk = Broadcast(PRESS, race, b)
        self.assertEqual(desk.feed.leaders, (b + 7,))
        self.assertTrue(desk.advance(2.1, race, b))
        self.assertIn(f"#{b + 7:02}", desk.line.presenter.name)
        self.assertEqual(desk.feed.shot, 1)
        desk.cut()
        desk.advance(0, race, b)
        self.assertEqual(desk.feed.shot, 4)
        self.assertFalse(desk.advance(4, race, b))


class TVControlsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                SDL_VIDEODRIVER="dummy",
                SDL_AUDIODRIVER="dummy",
                DOWNFORCE_SOFTWARE="0",
            )
        )
        pg.init()
        self.addCleanup(pg.quit)
        self.addCleanup(font.cache_clear)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = App(pg.display.set_mode((W, H)), home)
        self.addCleanup(self.app.motor.silence)
        self.app._load(CIRCUIT)
        self.app.key(pg.K_8)
        self.s = self.app.session
        self.addCleanup(self.s.close)
        self.app.key(pg.K_F10)
        self.assertIsNone(self.s.cam.media)
        self.app.key(pg.K_SPACE)
        self.s.tick(3, 0, 0, 0)
        self.keys = defaultdict(bool)

    def finish(self, count=3):
        race = self.s.race
        for i, entry in enumerate(race.order[:count]):
            race.finish[entry] = 285 + i
        race.winner = race.order[0] if count else None
        race.finished = True
        self.app.update(0.1, self.keys)
        self.assertEqual(self.app.state, "result")
        self.assertIsNone(self.s.cam.media)
        self.assertEqual(
            "conference" in [b[0] for b in self.app.buttons()], bool(count)
        )

    def test_cuts_pause_focus_and_other_spectator_cameras(self):
        app, s = self.app, self.s
        app.key(pg.K_F10)
        self.assertEqual(s.cam.media.channel, PIT)
        app.key(pg.K_RIGHTBRACKET)
        self.assertNotEqual(s.focus, 0)
        self.assertEqual(s.cam.media.feed.number, s.focus + 7)
        app.key(pg.K_2)
        desk = s.cam.media
        self.assertEqual(desk.channel, BOOTH_VIEW)
        app.key(pg.K_SPACE)
        self.assertEqual(desk.feed.shot, 1)
        app.key(pg.K_ESCAPE)
        app.update(1, self.keys)
        self.assertEqual((desk.clock, s.race.ticks), (0, 0))
        app.key(pg.K_ESCAPE)
        with patch.object(app.motor, "update") as audio:
            app.update(0.15, self.keys)
        self.assertTrue(audio.called)
        self.assertNotIn("commentary", audio.call_args.kwargs)
        self.assertGreater(s.race.ticks, 0)
        self.assertGreater(desk.feed.mouth, 0)
        desk.advance(4, s.race, s.focus)
        self.assertEqual(desk.feed.shot, 2)
        app.key(pg.K_3)
        self.assertEqual(s.cam.media.channel, CONTROL)
        app.key(pg.K_1)
        self.assertEqual(s.cam.media.channel, PIT)
        for key in (pg.K_F1, pg.K_F5, pg.K_F6, pg.K_v, pg.K_F10):
            app.key(key)
            self.assertIsNone(s.cam.media)
            app.key(pg.K_F10)
            self.assertIsNone(s.cam.wall_number)
            self.assertFalse(s.cam.control_feed)
            self.assertEqual(s.cam.media.channel, PIT)
        app.key(pg.K_r)
        self.assertIsNone(s.cam.media)

    def test_press_button_skip_and_replay_leave_results_frozen(self):
        app, s = self.app, self.s
        app.key(pg.K_F10)
        self.finish()
        race = s.race
        results = (race.ticks, tuple(race.finish), tuple(race.order))
        app.action("conference")
        self.assertEqual(app.buttons(), [])
        self.assertEqual(s.cam.media.channel, PRESS)
        self.assertEqual(s.cam.media.feed.leaders, tuple(i + 7 for i in race.order[:3]))
        with patch.object(app.motor, "update") as audio:
            app.update(2.25, self.keys)
        audio.assert_not_called()
        self.assertIn("great win", s.cam.media.line.text)
        self.assertEqual(s.cam.media.feed.shot, 1)
        app.key(pg.K_SPACE)
        self.assertEqual(s.cam.media.feed.shot, 2)
        app.key(pg.K_ESCAPE)
        self.assertIsNone(s.cam.media)
        app.key(pg.K_F10)
        self.assertEqual(s.cam.media.clock, 0)
        app.update(17.9, self.keys)
        self.assertEqual(s.cam.media.feed.shot, 3)
        app.update(0.2, self.keys)
        self.assertIsNone(s.cam.media)
        self.assertEqual(app.state, "result")
        self.assertEqual(results, (race.ticks, tuple(race.finish), tuple(race.order)))

    def test_only_classified_3d_results_offer_the_conference(self):
        self.finish(0)
        self.app.key(pg.K_F10)
        self.assertIsNone(self.s.cam.media)
        self.s.race.winner = 0
        self.s.race.finish[0] = 310
        self.s.cam.overview = True
        with patch.dict(os.environ, DOWNFORCE_SOFTWARE="1"):
            self.assertFalse(self.s.can_interview)
        self.app.key(pg.K_F10)
        self.assertFalse(self.s.cam.overview)
        self.assertEqual(self.s.cam.media.channel, PRESS)

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_live_cameras_and_captions_render_in_the_application(self):
        app, s = self.app, self.s
        for key, channel in (
            (pg.K_F10, PIT),
            (pg.K_2, BOOTH_VIEW),
            (pg.K_3, CONTROL),
            (pg.K_F10, PRESS),
        ):
            if channel == PRESS:
                self.finish()
                app.draw()
            app.key(key)
            app.update(0.33, self.keys)
            app.draw()
            self.assertFalse(s.view_error, s.view_error)
            self.assertEqual(s.view.media.channel, channel)
            self.assertEqual(app.canvas.get_at((105, 35))[:3], (255, 198, 57))
        app.key(pg.K_F10)
        app.draw()
        self.assertIsNone(s.cam.media)
