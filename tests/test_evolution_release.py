"""Qualifying departure order, timing and the crew's release controls."""

import unittest

import pygame as pg

from downforce.grand_prix import starting_order
from downforce.timed_runs import TimedRun
from tests import test_weekend


class ReleaseTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def test_clicks_and_keys_book_each_car_and_start_the_camera_on_track(self):
        self.click("qualify")
        self.assertEqual(self.w.release, [0, 0])
        self.app.key(pg.K_j)
        self.assertEqual(self.w.release, [1, 0])
        self.click("release-0-2")
        self.app.key(pg.K_k)
        self.assertEqual(self.w.release, [2, 1])
        self.click("session-rain")
        self.click("launch")
        r = self.w.run
        self.app.draw()
        self.assertEqual(r.release, (2, 1))
        rivals = [i for i in starting_order(r.seed) if i >= 2]
        self.assertEqual(r.active, {rivals[0]})
        self.assertEqual(self.d.focus, rivals[0])
        self.assertEqual(list(r._queue), [rivals[1], 1, *rivals[2:], 0])

    def test_no_qualifying_controls_or_delay_during_practice(self):
        self.click("qualify")
        self.click("release-1-2")
        self.click("back-entry")
        self.click("practice")
        self.assertFalse(any(c.startswith("release-") for c, *_ in self.app.buttons()))
        self.click("drive-1")
        self.click("launch")
        self.assertEqual(self.w.run.active, {1})
        self.assertEqual(self.w.run.release, (0, 0))

    def test_split_release_leaves_tyres_and_clocks_untouched_until_departure(self):
        r = TimedRun(self.practice, 1967, True, release=(2, 0))
        self.assertEqual(r.active, {1})
        fuel = r.stints[0].fuel
        green = r.surface.summary()
        for _ in range(120 * 250):
            if r.status[0] != "WAIT":
                break
            self.assertEqual(r.stints[0].fuel, fuel)
            r.step()
        self.assertEqual(r.status[0], "OUT")
        self.assertGreaterEqual(r.elapsed, r.late_at)
        self.assertNotEqual(r.surface.summary(), green)
        self.assertEqual(r.times[0], [])
        self.assertEqual(r.timers[0].elapsed, 0)
        for _ in range(120 * 250):
            if r.done:
                break
            r.step()
        self.assertTrue(r.done)
        self.assertEqual(r.status, ["DONE"] * 6)
        self.assertEqual([len(attempts) for attempts in r.times], [3] * 6)

    def test_an_empty_track_advances_a_late_release_without_deadlock(self):
        r = TimedRun(self.practice, 1967, True, release=(2, 2))
        self.assertAlmostEqual(r.release_wait(0), r.late_at)
        self.assertAlmostEqual(r.release_wait(1), r.late_at + r._interval)
        for i in range(2, 6):
            r.stints[i].fuel = 0
        for _ in range(5):
            r.step()
        self.assertLess(r.elapsed, r.late_at)
        self.assertEqual(r.active, {0})
        self.assertEqual(r.status, ["OUT", "WAIT", "STOP", "STOP", "STOP", "STOP"])

    def test_invalid_slot_rejected(self):
        for choice in ((2,), (0, 3), (-1, 2), (True, False), (0, 1, 2)):
            with self.assertRaises(ValueError):
                TimedRun(self.practice, 1967, True, release=choice)
