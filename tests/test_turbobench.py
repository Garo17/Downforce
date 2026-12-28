"""Operate the turbo stand through its real controls and inspect the mixer telemetry."""

import os
import unittest
from collections import defaultdict
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import turbobench
from downforce.draw import H, W, font
from downforce.dyno import Dyno
from downforce.engine_specs import ENGINES, SPECS, V12
from downforce.sound import Motor
from downforce.turbo_audio import LARGE, LAYERS, RACE, SMALL
from downforce.vehicle import Car


class TurboStandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.start()
        cls.addClassCleanup(env.stop)
        pg.init()
        cls.addClassCleanup(pg.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.window = pg.display.set_mode((W, H))

    def setUp(self):
        self.motor = Motor()
        self.motor.output = Mock()
        self.motor.output.get_queue.return_value = None
        self.motor.output.get_busy.return_value = False
        self.lab = Dyno(self.motor)
        self.keys = defaultdict(bool)

    def click(self, x, y):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.lab.event(pg.event.Event(kind, pos=(x, y), button=1))

    def draw(self):
        self.lab.draw(self.window, (-1, -1), False)

    def test_new_stand_keeps_the_engine_tab_and_other_shortcuts(self):
        lab = self.lab
        self.assertIsNone(lab.spec.turbo)
        self.click(1040, 296)
        self.assertTrue(lab.turbo_view)
        self.assertEqual(lab.spec, turbobench.DEFAULT)
        self.assertIsNone(self.motor.team_engine)
        self.click(955, 250)
        self.assertEqual(lab.position, "cockpit")
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "chase")
        self.click(1140, 250)
        self.assertTrue(lab.turbo_only)
        self.click(859, 582)
        self.assertFalse(lab.turbo_view or lab.turbo_only)
        self.assertEqual(lab.spec.turbo, RACE)
        lab.key(pg.K_c)
        self.assertTrue(lab.comparing)
        lab.key(pg.K_u)
        lab.key(pg.K_c)
        self.assertIsNone(lab.elapsed)
        self.assertFalse(lab.comparing)
        self.assertEqual(lab.spec.turbo, LARGE)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "chassis")
        self.assertFalse(lab.turbo_view)
        self.draw()

    def test_eight_layouts_keep_independent_induction_and_tuning(self):
        lab = self.lab
        lab.key(pg.K_u)
        for i, spec in enumerate(SPECS):
            with self.subTest(spec=spec.code):
                lab.key(pg.K_1 + i)
                lab.key((pg.K_0, pg.K_z, pg.K_x, pg.K_c)[i % 4])
                lab.update(0.04, self.keys, False)
                self.assertEqual(self.motor.voices[lab.car].engine.spec, lab.spec)
                self.assertEqual(lab.spec.code, spec.code)
                self.draw()
        for i in range(8):
            lab.key(pg.K_1 + i)
            self.assertEqual(lab.spec.turbo, (None, SMALL, RACE, LARGE)[i % 4])
        lab.key(pg.K_1)
        lab.key(pg.K_t)
        lab.key(pg.K_i)
        self.assertFalse(lab.tuning or lab.turbo_only)
        lab.key(pg.K_u)
        lab.key(pg.K_u)
        self.assertIsNone(lab.spec.turbo)

    def test_fitted_turbo_is_a_snapshot_and_resets_do_not_cross_panels(self):
        lab = self.lab
        lab.key(pg.K_3)
        lab.key(pg.K_t)
        self.click(793, 382)
        self.assertEqual(lab.spec.litres, 1.5)
        lab.key(pg.K_u)
        self.click(1160, 202)
        self.assertEqual(lab.spec.turbo, LARGE)
        self.click(997, 299)
        self.click(1211, 390)
        self.click(793, 465)
        self.draw()
        self.assertEqual((lab.spec.turbo.boost, lab.spec.turbo.lag), (3.0, 0.10))
        self.click(1100, 585)
        fitted = self.motor.team_engine
        self.assertEqual(fitted, lab.spec)
        lab.key(pg.K_r)
        self.assertEqual(lab.spec.turbo, LARGE)
        self.assertEqual(lab.spec.litres, 1.5)
        lab.key(pg.K_u)
        lab.key(pg.K_t)
        self.click(1211, 382)
        self.assertEqual(lab.spec.turbo, LARGE)
        lab.key(pg.K_r)
        self.assertEqual(lab.spec.turbo, LARGE)
        self.assertEqual(lab.spec.litres, ENGINES["V6"].litres)
        self.assertEqual(self.motor.team_engine, fitted)
        lab = Dyno(self.motor)
        lab.key(pg.K_u)
        self.assertEqual(lab.spec, fitted)
        lab.key(pg.K_f)
        self.assertIsNone(self.motor.team_engine)
        self.assertEqual(Dyno(self.motor).spec, V12)

    def test_sweep_records_real_gate_and_lift_on_the_pressure_trace(self):
        lab = self.lab
        lab.key(pg.K_u)
        self.click(1000, 646)
        self.assertEqual(lab.elapsed, 0)
        # Run every block through the normal engine and the four turbo stems.
        readings = []
        for i in range(600):
            lab.update(0.04, self.keys, False)
            readings.append(self.motor.turbo)
            self.assertEqual(lab.history.points[-1][1:], (lab.gas, self.motor.turbo.boost))
            if i % 60 == 0:
                self.draw()
        self.assertIsNone(lab.elapsed)
        self.assertLessEqual(len(lab.history.points), 101)
        self.assertGreater(max(s.gate for s in readings[150:224]), 0.2)
        self.assertGreater(max(s.flutter for s in readings[225:240]), 0.4)
        self.assertLess(readings[302].boost, readings[360].boost)
        self.assertLess(readings[-1].boost, 0.01)
        self.assertEqual(lab.car.rpm, lab.spec.idle)

    def test_manual_isolation_faders_and_no_device(self):
        lab = self.lab
        lab.key(pg.K_u)
        lab.key(pg.K_i)
        lab.key(pg.K_SPACE)
        lab.update(0.04, self.keys, False)
        lab.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        lab.update(1, self.keys, False)
        self.assertEqual(lab.elapsed, 0.04)
        lab.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
        self.keys[pg.K_w] = True
        for _ in range(25):
            lab.update(0.04, self.keys, False)
        self.assertIsNone(lab.elapsed)
        self.assertEqual(lab.car.rpm, lab.spec.redline)
        self.assertGreater(self.motor.turbo.boost, 0.1)
        self.assertTrue(self.motor.last_block.any())
        for i in range(4):
            self.click(793, 370 + i * 56)
        self.assertEqual([self.motor.levels[k] for k in LAYERS], [0] * 4)
        for _ in range(2):
            lab.update(0.04, self.keys, False)
        self.assertFalse(self.motor.last_block.any())
        self.assertEqual(self.motor.levels["exhaust"], 1)
        lab.key(pg.K_r)
        self.assertEqual([self.motor.levels[k] for k in LAYERS], [1] * 4)
        self.keys[pg.K_w] = False
        lab.update(0.04, self.keys, False)
        self.assertGreater(self.motor.turbo.flutter, 0)
        lab.key(pg.K_0)
        self.assertFalse(lab.turbo_only)
        with patch.object(self.motor, "output", None):
            lab.update(0.04, self.keys, False)
            self.draw()

    def test_load_sequence_seeks_across_both_upshifts(self):
        car = Car(0, 0, 0)
        for spec in SPECS:
            for t in np.arange(0, turbobench.DURATION, 0.04):
                pedal = turbobench.demo(car, t, spec)
                self.assertTrue(0 <= pedal <= 1)
                self.assertTrue(spec.idle <= car.rpm <= spec.redline)
            for t, gear in ((16.88, 3), (15.0, 2)):
                turbobench.demo(car, t, spec)
                self.assertEqual(car.gear, gear)
                self.assertGreater(car._shift_time, 0)
                speed = car.speed
                turbobench.demo(car, t - 0.001, spec)
                self.assertAlmostEqual(car.speed, speed, delta=0.05)
                self.assertEqual(car.gear, gear - 1)
            self.assertEqual(turbobench.demo(car, 9.12, spec), 0)
            self.assertEqual(turbobench.demo(car, 31.0, spec), 0)
            self.assertEqual(car.rpm, spec.idle)
