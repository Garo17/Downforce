"""Seekable crew demonstrations and the garage's mixer controls."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import graphics, pitbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.strategy import service_time, tyre_seconds
from downforce.vehicle import Car


class PitSignals(unittest.TestCase):
    def setUp(self):
        self.car = Car(0, 0, 0)

    def sample(self, name, offset):
        t = pitbench.PRESETS.index(name) * pitbench.SPAN + offset
        return pitbench.demo(self.car, t)[1]

    def test_wheel_and_filler_follow_a_single_service_clock(self):
        off = self.sample("WHEELS OFF", 1.5)
        on = self.sample("WHEELS ON", 1.5)
        fill = self.sample("FUEL", 1.5)
        self.assertEqual([s.tyre for s in (off, on, fill)], [0.25, 0.75, 1])
        self.assertEqual([s.fuel for s in (off, on, fill)], [0, 0, 0.5])
        self.assertEqual(off.key, on.key)
        self.assertEqual(on.key, fill.key)
        for state in (off, on, fill):
            seconds = service_time(1, state.added)
            change = tyre_seconds(1, True)
            self.assertEqual(state.phase, "service")
            self.assertAlmostEqual(state.service_age, seconds * state.progress)
            self.assertAlmostEqual(
                state.service_age, change * state.tyre + (seconds - change) * state.fuel
            )
        self.assertEqual(off, self.sample("WHEELS OFF", 1.5))

    def test_entry_queue_repair_exit_and_workshop(self):
        self.assertEqual(self.sample("ENTRY", 1.5).phase, "in")
        queue = self.sample("QUEUE", 1.5)
        self.assertEqual(queue.phase, "queue")
        self.assertEqual(queue.wait, 3)
        self.assertIsNone(queue.tyre)
        repair = self.sample("REPAIR", 1.25)
        self.assertEqual(repair.repair, "Front")
        self.assertAlmostEqual(repair.repair_age, 1.25)
        self.assertIsNone(repair.tyre)
        self.assertIsNone(repair.fuel)
        self.assertEqual(self.sample("RELEASE", 1.5).phase, "out")
        self.assertEqual(self.sample("GARAGE", 1.5).phase, "garage")
        self.assertEqual(self.car.speed, 0)


class PitStand(unittest.TestCase):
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

    def click(self, x, y):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            self.lab.event(pg.event.Event(kind, pos=(x, y), button=1))

    def test_pit_preview_uses_the_selected_crew_in_every_preset(self):
        for i, name in enumerate(pitbench.PRESETS):
            with self.subTest(preset=name):
                t = (i + 0.5) * pitbench.SPAN
                _, state = pitbench.demo(self.lab.car, t)
                frames = set()
                for choice in graphics.PIT_CREWS:
                    with patch.object(graphics, "pit_crew", choice):
                        pitbench._diagram(self.window, state, t)
                    frames.add(pg.image.tobytes(self.window.subsurface(pitbench._GRID), "RGB"))
                self.assertEqual(len(frames), len(graphics.PIT_CREWS))

    def test_active_audio_and_animation_across_all_presets(self):
        lab = self.lab
        for _ in range(6):
            lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "pits")
        self.assertEqual(lab.position, "chase")
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_SPACE)
        for name in pitbench.PRESETS:
            with self.subTest(name=name):
                peak = 0
                for n in range(75):
                    lab.update(0.04, {}, False)
                    if self.motor.last_block is not None:
                        peak = max(peak, np.abs(self.motor.last_block).max())
                    if n in (18, 43):
                        lab.draw(self.window, (-1, -1), False)
                self.assertGreater(peak, 100)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "crowd")

    def test_garage_fader_loop_seek_mute_and_reset(self):
        lab = self.lab
        self.motor.levels["rain"] = 0.3
        self.click(*_CONTROLS["pits"][0].center)
        self.assertEqual(lab.tab, "pits")
        self.assertEqual(tuple(lab.faders), ("lane", "wheels", "service", "garage"))
        for i in range(4):
            self.click(793, 361 + 62 * i)
        self.assertTrue(all(self.motor.levels[k] == 0 for k in lab.faders))
        self.click(652, 649)
        self.assertEqual(lab.preset, 7)
        lab.update(0.25, {}, False)
        self.assertFalse(self.motor.last_block.any())
        self.click(1211, 547)
        self.assertEqual(self.motor.levels["garage"], 1.5)
        lab.update(pitbench.SPAN + 0.3, {}, False)
        self.assertTrue(self.motor.last_block.any())
        self.assertAlmostEqual(lab.elapsed, 21.55)
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        lab.key(pg.K_RIGHT)
        lab.update(0.45, {}, True)
        self.assertEqual(lab.condition.phase, "in")
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_r)
        self.assertTrue(all(self.motor.levels[k] == 1 for k in lab.faders))
        self.assertEqual(self.motor.levels["rain"], 0.3)
        lab.key(pg.K_4)
        lab.update(0.3, {}, False)
        self.assertAlmostEqual(lab.condition.tyre, 0.55)
