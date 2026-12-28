"""The software camera projects live neck motion over the cockpit."""

import unittest

import numpy as np
import pygame as pg

from downforce.adelaide_gp import _plan
from downforce.car_art import draw_car
from downforce.draw import font
from downforce.driver_head import HeadPose


class ClassicHeadTests(unittest.TestCase):
    def test_head_motion_stays_local_to_the_cockpit(self):
        center = 220
        ppm = 80

        def frame(head=None, roll=0.0):
            surface = pg.Surface((440, 440), pg.SRCALPHA)
            draw_car(surface, (center, center), ppm, 0, roll=roll, head=head)
            return pg.surfarray.array3d(surface)

        neutral = frame()
        np.testing.assert_array_equal(frame(HeadPose()), neutral)
        for head in (HeadPose(yaw=0.4), HeadPose(pitch=0.15), HeadPose(roll=0.17)):
            with self.subTest(head=head):
                changed = np.argwhere(np.any(frame(head) != neutral, axis=2))
                self.assertGreater(len(changed), 10)
                self.assertTrue(np.all(np.abs(changed - center) < 0.3 * ppm))

        visor = (0x40, 0x62, 0x69)

        def visor_center(img):
            return np.argwhere(np.all(img == visor, axis=2)).mean(axis=0)

        x, y = visor_center(neutral)
        self.assertGreater(visor_center(frame(HeadPose(yaw=0.4)))[1], y)
        self.assertGreater(visor_center(frame(HeadPose(pitch=0.15)))[0], x)
        self.assertLess(visor_center(frame(HeadPose(roll=0.17)))[1], y)
        self.assertFalse(np.array_equal(frame(roll=0.25), frame(HeadPose(heave=0.014), roll=0.25)))
        np.testing.assert_array_equal(frame(), neutral)

    def test_adelaide_plan_does_not_move_the_chassis(self):
        pg.font.init()
        self.addCleanup(pg.font.quit)
        self.addCleanup(font.cache_clear)

        neutral = pg.surfarray.array3d(_plan(12))
        turned = pg.surfarray.array3d(_plan(12, HeadPose(yaw=-0.5, pitch=0.16, roll=0.17)))
        changed = np.argwhere(np.any(neutral != turned, axis=2))
        self.assertGreater(len(changed), 10)
        self.assertTrue(np.all(np.abs(changed - (101, 48)) <= 14))
        np.testing.assert_array_equal(pg.surfarray.array3d(_plan(12)), neutral)
