"""Contact patches and the garage sound lab's page, playback and fader controls."""

import os
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pygame as pg

from downforce import roadbench
from downforce.draw import H, W, font
from downforce.dyno import _CONTROLS, Dyno
from downforce.sound import Motor
from downforce.vehicle import Car


class RoadBenchTests(unittest.TestCase):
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

    def test_all_presets_and_near_side_ridge(self):
        car = Car(0, 0, 0)

        def at(i, t=1.65):
            return roadbench.demo(car, i * roadbench.SPAN + t)

        at(0)
        self.assertGreater(car.wheels[0].load, car.wheels[1].load)
        self.assertGreater(car.wheels[2].lateral, 1.3)
        at(1)
        self.assertLess(car.wheels[0].longitudinal, -1.1)
        self.assertEqual(car.wheels[0].brake, 1)
        at(2)
        self.assertGreater(car.wheels[2].longitudinal, 1.05)
        at(3, 0.49)
        self.assertGreater(car.wheels[0].bump, car.wheels[2].bump)
        self.assertEqual(car.wheels[1].bump, 0)
        at(3, 0.49 + (car.FRONT + car.REAR) / car.vx)
        self.assertGreater(car.wheels[2].bump, car.wheels[0].bump)
        at(4, 0.9)
        self.assertEqual([w.grass for w in car.wheels], [False, True, False, True])
        wet = at(5)
        self.assertTrue(wet.wet and wet.aquaplaning)
        at(6)
        self.assertTrue(car.wheels[3].flat)
        damage = at(7)
        self.assertFalse(any(w.flat for w in car.wheels))
        self.assertGreater(min(damage.brakes, damage.front), 0.3)

    def test_tabs_mouse_loop_position_and_independent_mix(self):
        lab = self.lab
        self.motor.levels["intake"] = 0.25

        def click(x, y):
            for event in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
                lab.event(pg.event.Event(event, pos=(x, y), button=1))

        click(*_CONTROLS["chassis"][0].center)
        self.assertEqual(lab.tab, "chassis")
        click(460, 653)
        lab.update(roadbench.SPAN + 1, {}, False)
        self.assertEqual(lab.preset, 6)
        self.assertEqual(lab.car.puncture, "RR")
        self.assertTrue(np.any(self.motor.last_block))
        lab.draw(self.window, (-1, -1), False)
        lab.key(pg.K_v)
        self.assertEqual(lab.position, "cockpit")
        for y, key in ((383, "tyres"), (463, "brakes"), (543, "suspension")):
            click(793, y)
            self.assertEqual(self.motor.levels[key], 0)
        lab.key(pg.K_r)
        self.assertEqual(self.motor.levels["tyres"], 1.0)
        self.assertEqual(self.motor.levels["intake"], 0.25)
        lab.key(pg.K_TAB)
        self.assertEqual(lab.tab, "drivetrain")
        self.assertIsNone(self.motor.last_block)
        self.assertIsNone(lab.elapsed)

    def test_sweep_finishes_without_an_engine_or_repeating(self):
        lab = self.lab
        lab.key(pg.K_TAB)
        for key in ("tyres", "brakes", "suspension"):
            self.motor.levels[key] = 0
        lab.key(pg.K_SPACE)
        for _ in roadbench.PRESETS:
            lab.update(1.5, {}, False)
            self.assertFalse(np.any(self.motor.last_block))
            lab.update(1.5, {}, False)
        self.assertIsNone(lab.elapsed)
        self.assertIsNone(self.motor.last_block)
        lab.draw(self.window, (-1, -1), False)

    def test_keyboard_and_focus_stop_the_stand(self):
        lab = self.lab
        lab.key(pg.K_TAB)
        lab.key(pg.K_8)
        lab.key(pg.K_RIGHT)
        self.assertEqual(lab.preset, 0)
        lab.update(0.5, {}, False)
        lab.event(pg.event.Event(pg.WINDOWFOCUSLOST))
        lab.update(1.0, {}, False)
        self.assertEqual(lab.elapsed, 0.5)
        self.assertIsNone(self.motor.last_block)
        lab.event(pg.event.Event(pg.WINDOWFOCUSGAINED))
        lab.key(pg.K_LEFT)
        self.assertEqual(lab.preset, 7)
        lab.update(0.04, {}, True)
        self.assertIsNone(self.motor.last_block)
        lab.key(pg.K_SPACE)
        self.assertIsNone(lab.elapsed)
