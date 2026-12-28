"""The manager can inspect evolving grip and call either car without losing race time."""

import unittest

import pygame as pg

from tests import test_weekend


class SurfaceDesk(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_dry_grip_report_freezes_the_field_and_switches_to_weather(self):
        self.click("sky-dry")
        self.click("lights")
        self.app.update(5, {})
        gp = self.d.gp
        self.assertTrue(gp.surface.pixels())
        state = gp.steps, gp.surface.to_dict()
        self.click("surface")
        self.assertEqual(self.d.menu, "surface")
        self.app.draw()
        self.app.update(12, {})
        self.app.key(pg.K_t)
        self.assertEqual(self.d.menu, "forecast")
        self.click("surface")
        self.app.key(pg.K_g)
        self.assertFalse(self.d.menu)
        self.assertEqual(state, (gp.steps, gp.surface.to_dict()))
        self.app.update(0.1, {})
        self.assertGreater(gp.steps, state[0])

    def test_grip_report_in_rain_opens_either_strategy_without_ticking(self):
        self.click("sky-rain")
        self.click("lights")
        self.app.update(5, {})
        gp = self.d.gp
        before = gp.steps
        for key in (pg.K_b, pg.K_n):
            self.app.key(pg.K_g)
            self.assertEqual(self.d.menu, "surface")
            self.app.draw()
            self.app.key(key)
            self.assertEqual(self.d.menu, "strategy")
            self.app.key(pg.K_ESCAPE)
        self.assertEqual(before, gp.steps)
