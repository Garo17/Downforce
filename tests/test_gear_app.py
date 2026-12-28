"""Exercise gearbox edits through the garage, weekend, season and career UI."""

import unittest
from dataclasses import replace

import pygame as pg

from downforce.career import Career
from downforce.championship import CALENDAR, Season
from downforce.gear_desk import PLOT
from downforce.gear_setup import GearSetup, factory, preset
from downforce.timed_runs import timing_order
from tests import test_brake_setup_app
from tests.test_era_career import winter


class GearEntry(unittest.TestCase):
    # Share the offline garage fixture, with a fresh save folder per test.
    setUpClass = classmethod(test_brake_setup_app.BrakeEntry.setUpClass.__func__)
    setUp = test_brake_setup_app.BrakeEntry.setUp
    click = test_brake_setup_app.BrakeEntry.click

    def press(self, *keys):
        for key in keys:
            self.app.event(pg.event.Event(pg.KEYDOWN, key=key))
            self.assertFalse(self.app.ttl, self.app.notice)

    def test_garage_records_follow_car_seven_through_reset_and_duel(self):
        a = self.app
        initial = a.ident
        a.store_best(79.5)
        self.click("gear-setup")
        self.click("step-1-up")
        self.click("gear-back")
        self.assertIsNone(a.gear_setup)
        self.press(pg.K_F3, pg.K_8, pg.K_g, pg.K_RETURN)
        self.assertEqual(a.gear_setup, (GearSetup(), factory(4)))
        self.assertEqual(a.ident, initial)
        self.press(pg.K_F3)
        point = (round(a.gear_desk._points()[0]), PLOT.top)
        end = (point[0] - 12, point[1])
        a.event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=point))
        a.event(pg.event.Event(pg.MOUSEMOTION, pos=end))
        a.event(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=end))
        self.click("gear-fit")
        first, second = a.gear_setup
        self.assertGreater(first.ratios[0], GearSetup().ratios[0])
        self.assertEqual(second, factory(4))
        self.assertNotEqual(a.ident, initial)
        a.store_best(74.5)
        self.assertEqual(a.best.times[initial], 79.5)
        self.assertEqual(a.best.times[a.ident], 74.5)
        self.click("drive")
        self.assertEqual(a.session.car.gear_setup, first)
        a.action("reset")
        self.assertEqual(a.session.car.gear_setup, first)
        a.action("garage")
        self.click("setup")
        a.action("race")
        self.assertEqual(a.session.car.gear_setup, first)
        self.assertIsNone(a.session.rival.gear_setup)
        a.action("garage")
        self.press(pg.K_F3, pg.K_r, pg.K_RETURN)
        self.assertEqual(a.ident, initial)
        self.assertEqual(a.gear_setup, (GearSetup(), second))

    def test_weekend_practice_recall_and_racing_grid(self):
        a = self.app
        self.click("gp")
        self.press(pg.K_F3)
        self.click("step-0-down")
        self.press(pg.K_8, pg.K_g, pg.K_RETURN)
        pair = a.desk.gear_setup
        self.assertEqual(pair, a.gear_setup)
        self.click("practice")
        self.click("session-dry")
        self.click("gear-setup")
        self.assertNotIn("best", [cmd for cmd, *_ in a.buttons()])
        self.press(pg.K_ESCAPE)
        self.click("launch")
        w = a.desk.weekend
        self.assertEqual(a.desk.phase, "timed")
        self.assertEqual([c.gear_setup for c in w.run.cars], [*pair, *([None] * 4)])
        self.assertNotIn("gear-setup", [cmd for cmd, *_ in a.buttons()])
        self.press(pg.K_F3)
        self.assertEqual(a.state, "gp")
        # Supply one completed lap and retire the other car before its first.
        w.run.times[0].append(73.0)
        w.run.best[0] = 73.0
        w.run.order = timing_order(w.run.times, w.run.seed)
        self.press(pg.K_RETURN)
        self.click("another")
        self.press(pg.K_F3, pg.K_r)
        self.click("best")
        self.assertEqual(a.gear_desk.current, pair[0])
        self.press(pg.K_8)
        self.assertNotIn("best", [cmd for cmd, *_ in a.buttons()])
        self.press(pg.K_RETURN)
        self.click("session-rain")
        self.press(pg.K_F3)
        self.assertNotIn("best", [cmd for cmd, *_ in a.buttons()])
        self.press(pg.K_ESCAPE, pg.K_ESCAPE)
        a.action("lights")
        self.assertEqual([c.gear_setup for c in a.desk.gp.cars], [*pair, *([None] * 4)])
        self.assertIsNone(a.brake_setup)

    def test_historical_championship_calendar_and_timed_setup_are_independent(self):
        a = self.app
        self.press(pg.K_F3, pg.K_RIGHT, pg.K_RETURN)
        garage = a.gear_setup
        self.click("era")
        self.click("year-1989")
        self.click("gear-setup")
        self.click("count-6")
        self.click("paddles")
        self.press(pg.K_c, pg.K_RETURN)
        six = replace(factory(6), paddles=True)
        self.assertEqual(a.era_desk.gear_setup, (six, six))
        self.click("era-season")
        self.click("gear-setup")
        self.assertEqual(a.gear_desk.year, 1989)
        self.assertEqual(a.gear_desk.track.path.stem, CALENDAR[0])
        self.press(pg.K_r, pg.K_ESCAPE)
        self.assertEqual(a.book.proposed_gear_setup, (six, six))
        self.click("start-season")
        self.assertEqual(Season.load(a.book.path).gear_setup, (six, six))
        self.click("gear-setup")
        self.press(pg.K_8, pg.K_r, pg.K_RETURN)
        pair = (six, GearSetup())
        self.assertEqual(Season.load(a.book.path).gear_setup, pair)
        self.press(pg.K_RETURN)
        self.assertEqual(a.desk.gear_setup, pair)
        self.press(pg.K_RETURN)
        self.click("gear-setup")
        self.press(pg.K_8, pg.K_1, pg.K_RETURN)
        self.assertEqual(a.desk.phase, "briefing")
        pair = (six, preset(a.desk.track))
        self.assertEqual(Season.load(a.book.path).gear_setup, pair)
        self.click("launch")
        run = a.desk.weekend.run
        self.assertEqual(run.gear_setup, pair)
        self.assertEqual(max(run.cars[0].REDLINE_SPEED), 6)
        self.assertLess(run.cars[0].SHIFT_TIME, run.cars[1].SHIFT_TIME)
        self.assertEqual(a.gear_setup, garage)

    def test_career_office_and_engineering_preview_require_separate_apply(self):
        a = self.app
        a.state, a.book = "season", a.career
        c = a.career.career = winter(1977)
        a.career.show("office")
        self.click("gear-setup")
        self.assertEqual(a.gear_desk.year, c.year)
        self.assertNotIn("paddles", [cmd for cmd, *_ in a.buttons()])
        self.press(pg.K_g, pg.K_RETURN)
        self.assertEqual(Career.load(a.book.path).gear_setup, (factory(6), GearSetup()))
        self.press(pg.K_f)
        self.click("gear-setup")
        self.press(pg.K_c, pg.K_RETURN)
        self.assertEqual(c.gear_setup, (factory(6), GearSetup()))
        self.assertTrue(a.era_desk.changed)
        self.click("era-fit")
        self.assertEqual(Career.load(a.book.path).gear_setup, (factory(6), factory(6)))
        self.assertIsNone(a.gear_setup)
