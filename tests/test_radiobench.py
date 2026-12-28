"""Tune the radio, loop calls and check both ends of the link."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import radiobench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.radio_clips import duration
from downforce.sound import Motor
from downforce.vehicle import Car


class RadioReadings(unittest.TestCase):
    def test_meter_follows_actual_signal_and_decays_between_words(self):
        meter = radiobench.Meter()
        pcm = np.full((1764, 2), 4900, dtype=np.int16)
        self.assertTrue(meter.read(pcm, 0))
        first = meter.level
        meter.read(pcm, 0.08)
        self.assertGreater(meter.level, first)
        self.assertFalse(meter.read(np.zeros_like(pcm), 0.5))
        self.assertTrue(0 < meter.level < first)
        self.assertFalse(meter.read(None, None))
        self.assertEqual(meter.level, 0)

    def test_calls_fit_the_slots_and_seeking_keeps_the_transmitter_key(self):
        car = Car(0, 0, 0)
        before = (car.speed, car.gear, car.rpm)
        calls = []
        for n, name in enumerate(radiobench.PRESETS):
            with self.subTest(name=name):
                t = n * radiobench.SPAN
                gas, call = radiobench.demo(car, t)
                self.assertEqual(gas, 0)
                self.assertEqual(call.serial, n + 1)
                self.assertEqual(radiobench.demo(car, t + 2.99)[1], call)
                self.assertLess(duration(call), radiobench.SPAN)
                calls.append(call)
        self.assertEqual([c.number for c in calls if c.speaker == "driver"], [7, 8, 7])
        self.assertEqual({c.speaker for c in calls}, {"driver", "engineer", "crew"})
        self.assertEqual(radiobench.demo(car, -1)[1], calls[0])
        self.assertEqual(radiobench.demo(car, radiobench.DURATION)[1], calls[-1])
        self.assertEqual(before, (car.speed, car.gear, car.rpm))


class RadioStand(unittest.TestCase):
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
        self.lab = Dyno(self.motor)
        for _ in range(8):
            self.lab.key(pg.K_TAB)
        self.assertEqual(self.lab.tab, "radio")

    def click(self, x, y):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.lab.event(pg.event.Event(kind, pos=(x, y), button=1))

    def test_keyboard_sweep_renders_one_call_per_chapter_then_returns_to_engine(self):
        lab = self.lab
        self.assertEqual(lab.position, "chase")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for index, name in enumerate(radiobench.PRESETS):
            with self.subTest(name=name):
                peak = 0
                for i in range(75):
                    lab.update(0 if not (i or index) else 0.04, {}, False)
                    if i == 15:
                        lab.draw(self.window, (-1, -1), False)
                        self.assertEqual(lab.condition.serial, index + 1)
                    peak = max(peak, np.abs(self.motor.last_block).max())
                self.assertGreater(peak, 100)
                self.assertFalse(self.motor.voices)
        lab.update(0.04, {}, False)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "acoustics")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "ignition")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "failures")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "tyres")
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "engine")

    def test_repeat_keeps_same_words_and_gets_fresh_serial(self):
        lab = self.lab
        lab.key(pg.K_6)
        first = lab.condition
        self.assertEqual((first.number, first.speaker), (7, "engineer"))
        lab.update(0.62, {}, False)
        self.assertEqual(lab.condition, first)
        lab.update(2.38, {}, False)
        second = lab.condition
        self.assertEqual(first.text, second.text)
        self.assertNotEqual(second.serial, first.serial)
        self.assertAlmostEqual(lab.elapsed, 15)
        lab.update(6.08, {}, False)
        self.assertNotEqual(second.serial, lab.condition.serial)
        self.assertAlmostEqual(lab.elapsed, 15.08)
        lab.key(pg.K_6)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)

    def test_mix_reset_headset_and_tab_click(self):
        lab = self.lab
        lab.key(pg.K_TAB)
        self.click(*_CONTROLS["radio"][0].center)
        self.assertEqual(lab.tab, "radio")
        self.assertEqual(tuple(lab.faders), ("engineer", "driver", "crew", "static"))
        self.motor.levels["crowd"] = 0.27
        for i in range(4):
            self.click(793, 361 + i * 62)
        self.assertTrue(all(self.motor.levels[k] == 0 for k in lab.faders))
        self.click(657, 648)
        self.assertEqual(lab.preset, 7)
        lab.update(0.04, {}, False)
        self.assertFalse(self.motor.last_block.any())
        lab.key(pg.K_RIGHT)
        self.assertEqual(lab.preset, 0)
        self.click(1211, 361)
        self.assertEqual(self.motor.levels["engineer"], 1.5)
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in lab.faders))
        self.assertEqual(self.motor.levels["crowd"], 0.27)

    def test_focus_and_mute_allow_a_complete_retransmission(self):
        lab = self.lab
        lab.key(pg.K_3)
        lab.update(2.65, {}, False)
        lab.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        lab.update(1.0, {}, False)
        self.assertIsNone(self.motor.last_block)
        self.assertAlmostEqual(lab.elapsed, 8.65)
        lab.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
        lab.update(0.04, {}, False)
        self.assertAlmostEqual(lab.elapsed, 6.04)
        lab.update(2.65, {}, False)
        self.motor.silence()
        lab.update(1.5, {}, True)
        self.assertIsNone(self.motor.last_block)
        lab.update(0.04, {}, False)
        self.assertAlmostEqual(lab.elapsed, 6.04)
        self.assertEqual(lab.condition.number, 8)
