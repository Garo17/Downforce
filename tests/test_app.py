"""Exercise desktop event paths using SDL's dummy backends and disposable records."""

import math
import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame as pg

from downforce.app import App, circuit_id
from downforce.draw import H, W, font
from downforce.drive import DT
from downforce.vehicle import Car


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers = patch.dict(
            os.environ,
            {
                "SDL_VIDEODRIVER": "dummy",
                "SDL_AUDIODRIVER": "dummy",
            },
        )
        drivers.start()
        cls.addClassCleanup(drivers.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        # A letterboxed window also exercises physical-to-logical mouse mapping.
        cls.window = pg.display.set_mode((800, 600))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.png = self.home / "Test loop.png"
        self.image = pg.Surface((300, 200))
        self.image.fill((45, 145, 60))
        pg.draw.rect(self.image, "black", self.image.get_rect(), 2)
        pg.draw.rect(self.image, "white", (20, 20, 260, 160), 20)
        pg.image.save(self.image, self.png)
        self.app = App(self.window, self.home)

    def keys(self, *keys):
        for key in keys:
            self.app.event(pg.event.Event(pg.KEYDOWN, key=key))

    def drop(self):
        self.app.event(pg.event.Event(pg.DROPFILE, file=str(self.png)))
        self.assertEqual(self.app.state, "edit", self.app.notice)

    def click_road(self, pos):
        x, y = self.app.editor.point(pos)
        vp = self.app.viewport()
        mouse = round(vp.left + x * vp.w / W), round(vp.top + y * vp.h / H)
        self.app.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=mouse))
        self.assertFalse(self.app.editor.error)

    def test_cancel_then_commit_start_and_direction(self):
        original = self.app.ident
        self.app.event(pg.event.Event(pg.DROPFILE, file=str(self.png.with_suffix(".txt"))))
        self.assertEqual(self.app.state, "garage")
        self.assertTrue(self.app.notice)
        self.drop()
        self.app.draw()
        self.keys(pg.K_ESCAPE)
        self.assertEqual(self.app.ident, original)
        self.assertNotIn(self.png, self.app.tracks)
        self.drop()
        self.keys(pg.K_RETURN)
        saved = self.app.ident
        self.keys(pg.K_t)
        self.click_road((90, 15))
        self.keys(pg.K_d, pg.K_ESCAPE)
        self.assertEqual(self.app.ident, saved)
        self.assertFalse(self.app.current.reverse)
        self.keys(pg.K_t)
        self.click_road((90, 15))
        self.keys(pg.K_d, pg.K_RETURN)
        self.assertEqual(self.app.state, "garage")
        self.assertTrue(self.app.current.reverse)
        self.assertAlmostEqual(self.app.current.route[0][0], 90, delta=1)
        self.assertNotEqual(self.app.ident, saved)
        self.assertEqual(self.app.ident, circuit_id(self.app.current))

    def test_fresh_import_forgets_previous_manual_trace(self):
        self.drop()
        self.app.action("manual")
        for point in [(70, 15), (135, 15), (135, 85), (15, 85), (15, 15)]:
            self.click_road(point)
        self.keys(pg.K_RETURN, pg.K_RETURN)
        self.assertEqual(self.app.state, "garage", self.app.notice)
        self.keys(pg.K_t, pg.K_d, pg.K_RETURN)
        manual = self.app.ident
        self.keys(pg.K_RIGHT, pg.K_LEFT)
        self.assertEqual(self.app.ident, manual)
        self.drop()
        self.keys(pg.K_RETURN)
        automatic = self.app.ident
        self.assertNotEqual(automatic, manual)
        self.keys(pg.K_RIGHT, pg.K_LEFT)
        self.assertEqual(self.app.ident, automatic)

    def test_surface_layer_has_separate_records(self):
        self.drop()
        self.keys(pg.K_RETURN)
        original = self.app.ident
        self.app.store_best(22.5)
        layer = self.png.with_suffix(".surface.png")
        self.image.fill((140, 140, 140))
        pg.image.save(self.image, layer)
        self.drop()
        self.keys(pg.K_RETURN)
        self.assertEqual(self.app.state, "garage", self.app.notice)
        self.assertNotEqual(original, self.app.ident)
        self.assertNotIn(self.app.ident, self.app.best.times)
        self.assertEqual(self.app.best.times[original], 22.5)

    def test_pause_resume_and_camera_do_not_change_the_run(self):
        self.drop()
        self.keys(pg.K_RETURN, pg.K_SPACE)
        self.assertEqual(self.app.state, "drive", self.app.notice)
        session = self.app.session
        gas = defaultdict(bool, {pg.K_UP: True})
        for _ in range(12):
            self.app.update(0.1, gas)
        self.assertTrue(session.timer.active)

        def snapshot():
            return session.car.x, session.car.y, session.car.heading, session.timer.elapsed

        before = snapshot()
        heading, zoom = session.cam.up, session.cam.zoom
        self.keys(pg.K_c, pg.K_EQUALS)
        self.assertNotEqual(session.cam.up, heading)
        self.assertGreater(session.cam.zoom, zoom)
        self.app.draw()
        self.keys(pg.K_TAB)
        self.assertTrue(session.cam.overview)
        self.app.draw()
        self.keys(pg.K_TAB)
        self.assertFalse(session.cam.overview)
        self.app.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        self.assertEqual(self.app.state, "pause")
        self.app.update(0.2, gas)
        self.app.draw()
        self.app.present()
        self.assertEqual(before, snapshot())
        self.keys(pg.K_ESCAPE)
        self.app.update(0.1, gas)
        self.assertGreater(session.timer.elapsed, before[-1])
        self.keys(pg.K_p, pg.K_r)
        self.assertEqual(self.app.state, "drive")
        self.assertFalse(session.timer.active)
        self.assertEqual(snapshot()[:3], self.app.current.spawn)
        self.keys(pg.K_ESCAPE, pg.K_g)
        self.assertEqual(self.app.state, "garage")

    def test_valid_time_survives_contact_and_reload_but_not_reversal(self):
        self.drop()
        self.keys(pg.K_RETURN, pg.K_SPACE)
        session = self.app.session
        coasting = defaultdict(bool)

        def cross(gate):
            # Place the car just before each gate and use the real update and
            # record callback. test_driving covers continuous full laps.
            x, y = gate.center
            dx, dy = gate.forward
            session.car = Car(x - dx * 0.05, y - dy * 0.05, math.atan2(dy, dx))
            session.car.vx, session.car.vy = dx * 12, dy * 12
            self.app.update(DT, coasting)

        gates = session.track.gates
        cross(gates[0])
        self.assertTrue(session.timer.active)
        # The car is in runoff, heading into the one-metre border wall.
        session.car = Car(3.45, 50, math.pi)
        session.car.vx = -20
        self.app.update(DT, coasting)
        self.assertTrue(session.car.contact)
        self.assertFalse(session.timer.invalid)
        for gate in gates[1:]:
            cross(gate)
        cross(gates[0])
        best = session.timer.best
        self.assertEqual(session.timer.laps, 1)
        self.assertGreater(best, 0)
        self.app.store_best(best + 1)
        self.app = App(self.window, self.home)
        self.drop()
        self.keys(pg.K_RETURN, pg.K_SPACE)
        self.assertEqual(self.app.session.timer.best, best)
        self.keys(pg.K_ESCAPE, pg.K_g, pg.K_t, pg.K_d, pg.K_RETURN, pg.K_SPACE)
        self.assertIsNone(self.app.session.timer.best)

    def test_practice_grid_pause_classification_and_rematch(self):
        # Use the same digital control sequence as the single-car driving test.
        from tests.test_driving import controls

        app = self.app
        self.keys(pg.K_h, pg.K_LEFT, pg.K_UP)
        self.assertEqual((app.state, app.pace, app.distance), ("setup", 0, 3))
        app.draw()
        self.keys(pg.K_DOWN, pg.K_RETURN)
        self.assertTrue(app.practice.done.wait(30))
        app.update(0, defaultdict(bool))
        self.assertTrue(app.practice.best.clean)
        self.assertEqual(app.state, "drive", app.notice)
        se = app.session
        app.muted = True
        both = [(c.x, c.y) for c in se.race.cars]
        gas = defaultdict(bool, {pg.K_w: True})
        app.update(1.2, gas)
        self.keys(pg.K_ESCAPE)
        countdown = se.countdown
        app.update(1.4, gas)
        self.assertEqual(se.countdown, countdown)
        self.keys(pg.K_ESCAPE)
        app.update(1, gas)
        self.assertEqual(both, [(c.x, c.y) for c in se.race.cars])
        app.draw()
        self.keys(pg.K_r)
        self.assertEqual(se.countdown, 360)
        app.update(3, gas)
        for i in range(2):
            if i:
                app.action("setup")
                self.keys(pg.K_RIGHT, pg.K_RIGHT, pg.K_RETURN)
                se = app.session
                app.update(3, gas)
            inputs = controls(se.track, se.car)
            for _ in range(120 * 60):
                throttle, brake, steer = next(inputs)
                app.update(
                    DT,
                    defaultdict(
                        bool, {pg.K_w: throttle, pg.K_s: brake, pg.K_a: steer < 0, pg.K_d: steer > 0}
                    ),
                )
                if app.state == "result":
                    break
            self.assertEqual(app.state, "result")
            self.assertEqual(se.race.winner, i)
            self.assertEqual(se.contacts, 0)
            self.assertGreater(se.race.finish[0], se.race_bests[0])
            self.assertEqual(app.best.times[app.ident], se.timer.best)
            if i:
                self.assertIsNone(se.rival)
                self.assertLess(se.race.finish[1], se.race.finish[0])
            app.draw()
        self.keys(pg.K_r)
        self.assertEqual(app.state, "drive")
        self.assertEqual(se.countdown, 360)
        self.assertEqual(se.race.finish, [None, None])
        self.assertIsNotNone(se.rival)
        self.assertEqual(se.timer.best, app.best.times[app.ident])
        self.keys(pg.K_ESCAPE, pg.K_g, pg.K_SPACE)
        self.assertIsNone(app.session.rival)

    def test_changing_circuit_cancels_practice(self):
        self.keys(pg.K_RETURN)
        practice = self.app.practice
        self.keys(pg.K_ESCAPE, pg.K_RIGHT)
        self.assertEqual(self.app.state, "garage")
        self.assertTrue(practice.cancel.is_set())
        self.assertTrue(practice.done.wait(5))
        self.assertIsNone(self.app.practice)
