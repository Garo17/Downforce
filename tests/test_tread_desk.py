"""Check the tyre panel in the game, through live controls and final reports."""

import unittest

import pygame as pg

from downforce.stint import WET, Stint
from downforce.strategy import Stop
from downforce.tread_desk import COLD, GOLD, HOT, MINT, colour, diagnosis, window, worst
from tests import test_weekend


class TreadReadings(unittest.TestCase):
    def test_windows_diagnosis_and_labels(self):
        soft = Stint(1, 4)
        self.assertEqual(window(soft), (82, 98))
        self.assertEqual(window(Stint(WET, 4)), (57, 80))
        self.assertEqual(
            [colour(t, *window(soft)) for t in (55, 82, 98, 102, 115)],
            [COLD, MINT, MINT, GOLD, HOT],
        )
        self.assertIn("little running", diagnosis(soft))
        soft.age = 1
        for row, expected in [
            ([92.0, 82.0, 93.0], "more pressure"),
            ([86.0, 99.0, 91.0], "lower pressure"),
            ([99.0, 91.0, 82.0], "negative camber"),
        ]:
            soft.tread.temps = row * 4
            self.assertIn(expected, diagnosis(soft))
        soft.tread.wear[8] = 0.96
        self.assertEqual(worst(soft), "RL OUTER   96.0%")
        self.assertIn("20%", diagnosis(soft))


class TyreDeskTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_live_and_post_practice_access(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("practice")
        self.click("laps-1")
        self.click("set-0-1-0")
        self.click("set-1-1-2")
        self.click("launch")
        self.click("tread-open")
        self.assertEqual(d.tread, 0)
        self.click("tread-compare")
        self.assertEqual(d.tread, 2)
        self.click("rate-16")
        a.update(2.8, {})
        self.assertEqual(d.phase, "timed")
        for s in d.tyre_run.stints:
            self.assertEqual(len(s.tread.temps), 12)
            self.assertGreater(s.tread.peak, s.wear)
        self.click("rubber-1")
        self.assertEqual(d.tread, 1)
        a.key(pg.K_7)
        self.assertEqual(d.tread, 0)
        a.update(6, {})
        self.assertEqual(d.phase, "times")
        self.assertIsNone(d.tread)
        self.click("tread-open")
        self.assertEqual(d.tread, 2)
        self.click("tread-1")
        self.click("tread-close")
        self.click("qualify")
        self.click("launch")
        a.key(pg.K_y)
        self.assertEqual(d.tread, 0)
        a.key(pg.K_ESCAPE)
        self.assertFalse(d.menu)
        self.assertIsNone(d.tread)

    def test_live_controls_remain_available(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("lights")
        a.update(4, {})
        self.click("rubber-0")
        self.click("pace-0-2")
        self.assertEqual(d.gp.pace[0], 2)
        self.click("freeze")
        prior = d.gp.stints[0].tread.to_dict()
        self.click("tread-compare")
        a.update(0.25, {})
        self.assertEqual(prior, d.gp.stints[0].tread.to_dict())
        self.click("box-1")
        a.key(pg.K_ESCAPE)
        self.assertEqual(d.tread, 2)
        self.click("freeze")
        a.update(0.25, {})
        self.assertNotEqual(prior, d.gp.stints[0].tread.to_dict())
        self.click("watch-3")
        self.assertIsNone(d.tread)
        a.key(pg.K_y)
        self.assertEqual(d.tread, 2)
        a.key(pg.K_ESCAPE)
        self.assertFalse(d.menu)
        self.assertIsNone(d.tread)

    def test_planner_tracks_the_worst_strip_through_a_refuel_only_call(self):
        a, d = self.app, self.d
        a.want_3d = False
        self.click("sky-dry")
        self.click("less")
        self.click("less")
        self.assertEqual(d.laps, 3)
        self.click("lights")
        a.update(4, {})
        s = d.gp.stints[0]
        s.wear = 0.30
        s.tread.wear[5] = 0.88
        self.click("box-0")
        sheet = d.editor
        sheet.rows[0] = [sheet.rows[0][0], Stop(1, None, 15)]
        self.assertTrue(any("most worn" in risk for risk in sheet.preview()[2]))
        s.wear = 0.20
        self.assertFalse(any("most worn" in risk for risk in sheet.preview()[2]))
        self.click("discard")
