"""Drive the test stand through the same keyboard and pointer events as the garage."""

import os
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pygame as pg

from downforce import enginebench
from downforce.app import App
from downforce.draw import H, W, font
from downforce.dyno import DEMO_DURATION, demo
from downforce.engine_specs import ENGINES, SPECS, V12
from downforce.vehicle import Car


class DynoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((960, 640))

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.app = App(self.window, Path(home.name))
        self.addCleanup(self.app.motor.silence)
        self.keys = defaultdict(bool)

    def pointer(self, kind, x, y):
        vp = self.app.viewport()
        point = round(vp.x + x * vp.w / W), round(vp.y + y * vp.h / H)
        self.app.event(pg.event.Event(kind, pos=point, button=1))

    def test_script_includes_load_gear_changes_overrun_and_return_to_idle(self):
        car = Car(0, 0, 0)
        shifts = []
        for t in np.arange(0, DEMO_DURATION + 0.01, 0.01):
            gear, speed = car.gear, car.speed
            gas = demo(car, t)
            if car.gear != gear:
                shifts.append(car.gear)
                self.assertGreater(car._shift_time, 0)
                self.assertLess(abs(speed - car.speed), 0.2)
            if 2 < t < 3:
                self.assertEqual(gas, 1)
            if 7.2 < t < 8:
                self.assertEqual(gas, 0)
                self.assertGreater(car.rpm, 6500)
            self.assertTrue(car.IDLE_RPM <= car.rpm <= car.REDLINE_RPM)
        self.assertEqual(shifts, [2, 3, 2, 1])
        self.assertEqual(car.rpm, car.IDLE_RPM)

    def test_real_audio_free_rev_mute_and_exit(self):
        app = self.app
        app.key(pg.K_b)
        self.assertEqual(app.state, "dyno")
        app.key(pg.K_RIGHT)
        self.keys[pg.K_w] = True
        for _ in range(6):
            app.update(0.1, self.keys)
        self.assertEqual(app.dyno.car.rpm, Car.REDLINE_RPM)
        self.assertTrue(np.any(app.motor.last_block))
        app.draw()
        self.keys[pg.K_w] = False
        app.key(pg.K_m)
        app.update(0.1, self.keys)
        self.assertIsNone(app.motor.last_block)
        self.assertAlmostEqual(app.dyno.gas, 0.05)
        self.assertLess(app.dyno.car.rpm, Car.REDLINE_RPM)
        app.key(pg.K_m)
        app.update(0.1, self.keys)
        self.assertIsNotNone(app.motor.last_block)
        app.key(pg.K_ESCAPE)
        self.assertEqual(app.state, "garage")
        self.assertIsNone(app.motor.last_block)
        self.assertIsNone(app.motor.output.get_queue())

    def test_eight_engines_match_speed_then_pull_to_their_own_limits(self):
        car = Car(0, 0, 0)
        for i, expected in enumerate(SPECS):
            start = i * enginebench.SPAN
            with self.subTest(expected.code):
                pedal, spec = enginebench.demo(car, start + 1)
                self.assertEqual(spec, expected)
                self.assertEqual((car.rpm, pedal), (6_000, 0.72))
                enginebench.demo(car, start + 2.65)
                self.assertEqual(car.rpm, spec.redline)
                enginebench.demo(car, start + 2.76)
                self.assertGreater(car._shift_time, 0)
                self.assertEqual(car.gear, 2)
                for t in np.linspace(0, DEMO_DURATION, 121):
                    demo(car, t, spec)
                    self.assertTrue(spec.idle <= car.rpm <= spec.redline)
                self.assertEqual(car.rpm, spec.idle)
        enginebench.demo(car, enginebench.DURATION)
        self.assertEqual(car.rpm, SPECS[-1].idle)

    def test_compare_controls_and_manual_takeover(self):
        app = self.app
        app.key(pg.K_b)
        lab = app.dyno
        self.assertEqual(lab.spec, V12)
        app.key(pg.K_c)
        app.update(1, self.keys)
        self.assertTrue(np.any(app.motor.last_block))
        for i, spec in enumerate(SPECS):
            if i:
                app.update(enginebench.SPAN, self.keys)
            self.assertEqual((lab.spec, lab.car.rpm), (spec, 6_000))
            app.draw()
        app.update(enginebench.SPAN - 1, self.keys)
        self.assertFalse(lab.comparing)
        self.assertIsNone(lab.elapsed)
        self.pointer(pg.MOUSEBUTTONDOWN, 1100, 650)
        self.assertTrue(lab.comparing)
        self.pointer(pg.MOUSEBUTTONDOWN, 92, 580)
        self.assertFalse(lab.comparing)
        self.assertEqual(lab.spec, SPECS[0])
        app.key(pg.K_h)
        for i, spec in enumerate(SPECS):
            app.key(pg.K_1 + i)
            app.update(0.04, self.keys)
            self.assertEqual((lab.spec, lab.car.rpm), (spec, 6_000))
        app.key(pg.K_5)
        self.keys[pg.K_w] = True
        app.update(1, self.keys)
        self.assertFalse(lab.hold)
        self.assertEqual(lab.car.rpm, ENGINES["V10"].redline)
        self.assertEqual(Car.REDLINE_RPM, V12.redline)

    def test_tunes_are_per_layout_and_fitting_takes_a_snapshot(self):
        app = self.app
        app.key(pg.K_b)
        lab = app.dyno
        app.key(pg.K_4)
        app.key(pg.K_t)
        for x, y in ((1211, 383), (793, 463), (1211, 543)):
            self.pointer(pg.MOUSEBUTTONDOWN, x, y)
            self.pointer(pg.MOUSEBUTTONUP, x, y)
        app.draw()
        spec = lab.spec
        self.assertEqual((spec.code, spec.litres, spec.redline), ("V8", 4.5, 7000))
        np.testing.assert_allclose(spec.headers, np.array(ENGINES["V8"].headers) * 1.3)
        self.assertEqual(app.motor.levels["exhaust"], 1)
        app.key(pg.K_1)
        self.assertEqual(lab.spec, SPECS[0])
        app.key(pg.K_4)
        self.assertEqual(lab.spec, spec)
        app.key(pg.K_f)
        app.key(pg.K_r)
        self.assertEqual(lab.spec, ENGINES["V8"])
        self.assertEqual(app.motor.team_engine, spec)
        app.key(pg.K_ESCAPE)
        app.key(pg.K_b)
        self.assertEqual(app.dyno.spec, spec)
        app.key(pg.K_f)
        self.assertIsNone(app.motor.team_engine)
        app.key(pg.K_ESCAPE)
        app.key(pg.K_b)
        self.assertEqual(app.dyno.spec, V12)

    def test_mouse_levels_carry_across_sessions_and_reset(self):
        app = self.app
        box = next(pg.Rect(r) for cmd, r, *_ in app.buttons() if cmd == "dyno")
        self.pointer(pg.MOUSEBUTTONDOWN, *box.center)
        self.assertEqual(app.state, "dyno")
        self.pointer(pg.MOUSEBUTTONDOWN, 980, 386)
        self.pointer(pg.MOUSEMOTION, 1235, 380)
        self.pointer(pg.MOUSEBUTTONUP, 1235, 380)
        self.pointer(pg.MOUSEMOTION, 700, 380)
        self.assertEqual(app.motor.levels["exhaust"], 1.5)
        self.pointer(pg.MOUSEBUTTONDOWN, 1110, 235)
        self.assertEqual(app.dyno.position, "cockpit")
        app.key(pg.K_v)
        self.assertEqual(app.dyno.position, "chase")
        self.pointer(pg.MOUSEBUTTONDOWN, 118, 724)
        self.assertEqual(app.state, "garage")
        app.key(pg.K_b)
        self.assertEqual(app.motor.levels["exhaust"], 1.5)
        app.key(pg.K_r)
        self.assertEqual(app.motor.levels["exhaust"], 1.0)

    def test_sweep_pauses_on_focus_loss_and_accepts_manual_takeover(self):
        app = self.app
        app.key(pg.K_b)
        app.key(pg.K_SPACE)
        app.update(0.1, self.keys)
        app.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        app.update(0.2, self.keys)
        self.assertAlmostEqual(app.dyno.elapsed, 0.1)
        self.assertIsNone(app.motor.last_block)
        app.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
        app.update(0.2, self.keys)
        self.assertAlmostEqual(app.dyno.elapsed, 0.3)
        self.pointer(pg.MOUSEBUTTONDOWN, 390, 627)
        app.update(0.05, self.keys)
        self.assertIsNone(app.dyno.elapsed)
        self.assertAlmostEqual(app.dyno.gas, 0.5, delta=0.005)
        with patch.object(app.motor, "output", None):
            app.key(pg.K_SPACE)
            for _ in range(round(DEMO_DURATION * 60)):
                app.update(1 / 60, self.keys)
            self.assertIsNone(app.dyno.elapsed)
            app.draw()
