"""Matched dry tests replay the vehicle and driver, without using a saved weekend."""

import unittest
from pathlib import Path

from downforce.aerodynamics import Wing
from downforce.engineering import Design
from downforce.grand_prix import FIELD
from downforce.wing_trials import Trial

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class WingTrialTests(unittest.TestCase):
    def test_controls_match_and_progress_finishes_after_both_flying_laps(self):
        t = Trial(ASSETS, "Goldstone", Design(2, 1), FIELD[0], Wing())
        self.assertEqual(t.progress, 0)
        self.assertFalse(t.done)
        # Zero budget advances a single short batch. One control run uses a
        # different wall-clock slicing pattern from its identical repeat.
        while not t.bare:
            previous = t.progress
            self.assertFalse(t.run_slice(0))
            self.assertGreaterEqual(t.progress, previous)
        self.assertIsNone(t.fitted)
        self.assertTrue(t.run_slice(30))
        self.assertEqual(t.progress, 1.0)
        self.assertEqual(t.bare, t.fitted)
        self.assertIsInstance(t.bare.trace, tuple)
        self.assertEqual(len(t.bare.trace), 120)
        self.assertTrue(all(0 < v <= t.bare.top for v in t.bare.trace))
        self.assertAlmostEqual(t.bare.trace[0], t.bare.trace[-1], delta=3)
        self.assertAlmostEqual(t.fitted.lap, sum(t.fitted.sectors))
        self.assertTrue(all(v > 0 for v in t.bare.sectors))
        self.assertGreater(t.bare.top, t.bare.corner)
        self.assertGreater(t.bare.corner, 0)
        self.assertTrue(t.run_slice())

    def test_drag_can_cost_more_than_the_cornering_gain(self):
        def measure(wing):
            t = Trial(ASSETS, "Mozarelli", Design(), FIELD[0], wing)
            self.assertTrue(t.run_slice(30))
            return t

        balanced = measure(Wing(2, 2, 2, 100))
        steep = measure(Wing(2, 3, 3, 75))
        self.assertEqual(balanced.bare, steep.bare)
        self.assertNotEqual(balanced.bare.trace, balanced.fitted.trace)
        self.assertEqual(len(balanced.bare.trace), len(balanced.fitted.trace))
        self.assertLess(balanced.fitted.lap, balanced.bare.lap)
        self.assertGreater(balanced.fitted.corner, balanced.bare.corner)
        self.assertLess(steep.fitted.top, balanced.fitted.top)
        self.assertGreater(steep.fitted.lap, steep.bare.lap)

    def test_aborted_test_and_unknown_venue(self):
        t = Trial(ASSETS, "Goldstone", Design(), FIELD[0], Wing(1, 0, 1))
        t.run_slice(0)
        previous = t.progress
        t.cancel()
        self.assertTrue(t.run_slice())
        self.assertTrue(t.cancelled)
        self.assertEqual(t.progress, previous)
        self.assertIsNone(t.fitted)
        with self.assertRaises(ValueError):
            Trial(ASSETS, "Unknown circuit", Design(), FIELD[0], Wing())
