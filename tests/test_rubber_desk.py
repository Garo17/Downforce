"""Condition inspection, pit calls and final-set reports."""

import unittest

import pygame as pg

from downforce import rubber_desk
from tests import test_weekend


class ConditionTests(unittest.TestCase):
    setUpClass = classmethod(test_weekend.WeekendTests.setUpClass.__func__)
    setUp = test_weekend.WeekendTests.setUp
    click = test_weekend.WeekendTests.click

    def start(self, mode="normal"):
        self.app.want_3d = False
        self.click("sky-dry")
        self.click(f"reliability-{mode}")
        self.click("lights")
        self.app.update(4, {})
        self.click("freeze")
        return self.d.gp

    def test_each_defect_is_identified_on_the_correct_wheel(self):
        gp = self.start()
        s = gp.stints[0]
        s.rubber.grain[2] = 0.31
        s.rubber.blister[3] = 0.29
        s.rubber.spots[2] = 0.76
        s.rubber.risk[3] = 0.83
        self.assertEqual(
            [rubber_desk.issue(gp, 0, k)[1] for k in range(4)],
            ["GRAINING", "BLISTERING", "FLAT SPOT", "CASING"],
        )
        self.click("tread-condition")
        self.app.key(pg.K_7)
        self.assertTrue(self.d.condition)
        self.assertEqual(self.d.tread, 0)
        self.click("tread-compare")
        self.assertEqual(self.d.tread, 2)
        self.click("rubber-1")
        self.assertEqual(self.d.tread, 1)
        self.assertTrue(self.d.condition)
        self.click("tread-condition")
        self.assertFalse(self.d.condition)
        self.app.key(pg.K_u)
        gp.reliability.flat(0, "FL")
        self.assertIn("FL puncture", rubber_desk.advice(gp, 0))
        self.click("tread-0")
        self.click("box-0")
        self.assertIn("Puncture", self.d.editor.preview()[2][0])
        self.click("discard")
        self.assertTrue(self.d.condition)
        self.app.key(pg.K_ESCAPE)
        self.assertIsNone(self.d.tread)
        self.assertTrue(self.d.paused)
        self.click("tread-open")
        self.assertFalse(self.d.condition)

    def test_disabled_failures_and_severe_spot(self):
        gp = self.start("off")
        rubber = gp.stints[0].rubber
        rubber.risk[1] = 1
        self.assertFalse(rubber_desk.failures(gp))
        self.assertNotIn("casing", rubber_desk.advice(gp, 0))
        rubber.spots[1] = 0.8
        self.click("box-0")
        self.assertIn("flat spot", self.d.editor.preview()[2][0])
        self.click("discard")

    def test_practice_controls_and_report(self):
        self.app.want_3d = False
        self.click("practice")
        self.click("laps-1")
        self.click("launch")
        self.app.key(pg.K_u)
        self.assertTrue(self.d.condition)
        self.click("tread-compare")
        self.click("rate-16")
        self.app.update(9, {})
        self.assertEqual(self.d.phase, "times")
        self.app.key(pg.K_u)
        self.assertTrue(self.d.condition)
        self.assertEqual(self.d.tread, 2)
        self.click("tread-1")
        self.click("tread-condition")
        self.assertFalse(self.d.condition)
        self.click("tread-close")
        self.assertIsNone(self.d.tread)
        self.click("qualify")
        self.assertEqual(self.d.phase, "briefing")
