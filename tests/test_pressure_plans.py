"""Per-corner cold settings through session and race planning."""

import unittest

import pygame as pg

from downforce import pressure_trim
from downforce.grand_prix import GrandPrix
from downforce.pressure import MAX_PSI, MIN_PSI, cold_psi
from downforce.strategy import Stop
from downforce.timed_runs import TimedRun
from tests import test_weekend


class TrimTests(unittest.TestCase):
    def test_presets_are_reversible_and_controls_stop_at_each_limit(self):
        for preset in range(3):
            for k in range(4):
                settings = pressure_trim.adjust(preset, k, "up")
                self.assertEqual(settings[k], cold_psi(preset)[k] + 0.5)
                self.assertEqual(pressure_trim.adjust(settings, k, "down"), preset)
        for value, direction in ((MIN_PSI, "down"), (MAX_PSI, "up")):
            setup = (value, 18, 17, 17)
            self.assertEqual(pressure_trim.adjust(setup, 0, direction), setup)


class PressurePlanTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_run_cards_keyboard_mouse_weather_and_best_lap(self):
        app, w = self.app, self.w
        app.want_3d = False
        self.click("practice")
        self.click("laps-1")
        self.click("psi-0-0-down")
        app.key(pg.K_RIGHT)
        app.key(pg.K_EQUALS)
        app.key(pg.K_8)
        app.key(pg.K_RIGHT)
        app.key(pg.K_MINUS)
        custom = (17.5, 18.5, 17, 17)
        self.assertEqual(w.settings[0][1], custom)
        self.assertEqual(w.settings[1][1], (18, 18, 16.5, 17))
        self.click("session-rain")
        self.assertEqual(w.settings[0][1], 1)
        self.click("session-dry")
        self.click("launch")
        self.assertEqual(w.run.stints[0].pressure.cold, custom)
        self.click("rate-16")
        app.update(8, {})
        self.assertEqual(w.best_setup[0], (1, custom))
        self.click("qualify")
        self.click("use-0")
        self.assertEqual(w.settings[0], [1, custom, 2])
        self.click("set-1-1-0")
        self.click("launch")
        self.assertEqual(w.run.stints[0].pressure.cold, custom)
        self.assertEqual(w.run.stints[1].pressure.cold, cold_psi(0))
        app.draw()

    def test_grid_drafts_and_live_calls_are_isolated(self):
        app, d = self.app, self.d
        app.want_3d = False
        self.click("sky-dry")
        self.click("strategy")
        self.click("psi-0-3-up")
        self.click("discard")
        self.assertEqual(d.plans[0][0].setup, 1)
        self.click("strategy")
        app.key(pg.K_LEFT)
        app.key(pg.K_KP_PLUS)
        self.click("add")
        self.click("pressure-0")
        self.click("psi-0-2-up")
        self.click("commit")
        grid = (18, 18, 17, 17.5)
        self.assertEqual(d.plans[0][0].setup, grid)
        self.assertEqual(d.plans[1][0].setup, 1)
        self.click("lights")
        self.assertEqual(d.gp.stints[0].pressure.cold, grid)
        self.assertEqual(d.gp.pits.plans[0][0].setup, (16, 16, 15.5, 15))
        app.key(pg.K_b)
        self.click("pick-0")
        self.assertIsNone(d.key(pg.K_PLUS))
        self.assertFalse(any(cmd.startswith("psi-") for cmd, *_ in d.buttons()))
        self.click("pick-1")
        self.click("tyre-4")
        self.assertIsNone(d.key(pg.K_MINUS))
        self.assertFalse(any(cmd.startswith("psi-") for cmd, *_ in d.buttons()))
        self.click("tyre-1")
        self.click("psi-0-1-down")
        self.click("commit")
        self.assertEqual(d.gp.pits.plans[0][0].setup, (16, 15.5, 15.5, 15))
        self.assertEqual(d.gp.stints[0].pressure.cold, grid)

    def test_bad_custom_values_cannot_enter_sessions_or_future_stops(self):
        gp = GrandPrix(self.practice, 5, 1967)
        for invalid in ((18, 18, 17), (18, 18, 17, 16.75), (18, 25, 17, 17)):
            with self.assertRaises(ValueError):
                TimedRun(self.practice, 1967, setups=[(1, invalid, 1), (1, 1, 1)])
            stop = Stop(1, 1, 5, invalid)
            with self.assertRaises(ValueError):
                gp.pits.schedule(0, [stop])
            with self.assertRaises(ValueError):
                GrandPrix(self.practice, 5, 1967, plans=[[Stop(0, 1, 6), stop], [Stop(0, 1, 6)]])
