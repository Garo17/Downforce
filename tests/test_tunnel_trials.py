"""Tunnel validation uses matched flying laps through the live driver and car."""

import unittest
from pathlib import Path

from downforce.aerodynamics import Wing
from downforce.engineering import Design
from downforce.grand_prix import FIELD
from downforce.ground_effect import Floor
from downforce.wing_trials import Trial

ASSETS = Path(__file__).resolve().parents[1] / "circuits"


class TunnelTrialTests(unittest.TestCase):
    def test_identical_wings_match_on_the_same_active_floor(self):
        wing = Wing(2, 1, 1)
        floor = Floor(1979, True)
        t = Trial(ASSETS, "Goldstone", Design(), FIELD[0], wing, reference=wing, floor=floor)
        self.assertIs(t.reference, wing)
        self.assertIs(t.floor, floor)
        self.assertTrue(t.run_slice(30))
        self.assertEqual(t.bare, t.fitted)
        self.assertEqual(t.progress, 1.0)

        stock = Trial(ASSETS, "Goldstone", Design(), FIELD[0], wing, reference=wing)
        self.assertTrue(stock.run_slice(30))
        self.assertEqual(stock.bare, stock.fitted)
        self.assertNotEqual(t.bare.trace, stock.bare.trace)
        self.assertNotEqual(t.bare.lap, stock.bare.lap)

    def test_different_wings_match_their_individual_runs(self):
        reference = Wing(2, 2, 2)
        candidate = Wing(2, 1, 1)
        design = Design(1, 2)
        entry = FIELD[0]
        t = Trial(ASSETS, "Goldstone", design, entry, candidate, reference=reference)
        self.assertEqual(t.status, "A reference  /  Out lap")
        while t.bare is None:
            self.assertFalse(t.run_slice(0))
        self.assertTrue(t.status.startswith("B candidate"))
        self.assertIsNone(t.fitted)
        self.assertTrue(t.run_slice(30))
        self.assertEqual(t.status, "Complete")
        self.assertNotEqual(t.bare, t.fitted)

        reference_only = Trial(ASSETS, "Goldstone", design, entry, reference)
        candidate_only = Trial(ASSETS, "Goldstone", design, entry, candidate)
        self.assertIsNone(reference_only.reference)
        self.assertIsNone(reference_only.floor)
        self.assertEqual(reference_only.status, "Bare car  /  Out lap")
        self.assertTrue(reference_only.run_slice(30))
        self.assertTrue(candidate_only.run_slice(30))
        self.assertEqual(reference_only.bare, candidate_only.bare)
        self.assertEqual(t.bare, reference_only.fitted)
        self.assertEqual(t.fitted, candidate_only.fitted)

    def test_cancel_after_the_reference_lap(self):
        reference, candidate = Wing(2, 1, 1), Wing(2, 2, 2)
        t = Trial(ASSETS, "Goldstone", Design(), FIELD[0], candidate, reference=reference)
        while t.bare is None:
            self.assertFalse(t.run_slice(0))
        reference_lap, progress = t.bare, t.progress
        t.cancel()
        self.assertTrue(t.run_slice())
        self.assertTrue(t.done)
        self.assertEqual(t.status, "Cancelled")
        self.assertEqual(t.progress, progress)
        self.assertIs(t.bare, reference_lap)
        self.assertIsNone(t.fitted)
