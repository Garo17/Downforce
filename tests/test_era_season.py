"""A single historical championship keeps one engine formula throughout."""

import json
import tempfile
import unittest
from pathlib import Path

from downforce.career import Career
from downforce.championship import CALENDAR, Season
from downforce.technology import standard
from downforce.turbo_era import EraGrid
from tests.test_championship import race


class HistoricalSeasonTests(unittest.TestCase):
    def test_registration_is_optional_and_locked(self):
        s = Season(44)
        self.assertIsNone(s.formula)
        self.assertNotIn("formula", s.to_dict())
        self.assertEqual(s.race_options(), {})
        for bad in (None, 1988, EraGrid(1976, False), EraGrid(1990, False)):
            with self.assertRaises(ValueError):
                s.set_formula(bad)
        s.checkpoint = {}
        with self.assertRaises(ValueError):
            s.set_formula(EraGrid(1977, True))
        s.checkpoint = None
        s.record(*race(s))
        with self.assertRaises(ValueError):
            s.set_formula(EraGrid(1977, True))

    def test_twelve_rounds_reopen_with_the_same_formula(self):
        s = Season(70, 3, "dry")
        entry = EraGrid(1988, True)
        s.set_formula(entry)
        with self.assertRaises(ValueError):
            s.set_formula(EraGrid(1988, False))
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "season.json"
            for _ in CALENDAR:
                s.checkpoint = {"era": {"year": 1988, "turbo": True}}
                s.save(path)
                s = Season.load(path)
                self.assertEqual(s.formula, entry)
                self.assertEqual(s.race_options(), {"era": entry, "wings": (standard(3),) * 6})
                gp, grid = race(s)
                gp.era = grid.era = entry
                s.record(gp, grid)
            s.save(path)
            self.assertTrue(Season.load(path).complete)
            self.assertEqual(s.standings()[0].points, 90)

    def test_mismatched_grid_and_checkpoint_cannot_override_ban(self):
        s = Season(22)
        s.set_formula(EraGrid(1989, False))
        gp, qualifying = race(s)
        gp.era = qualifying.era = s.formula
        for run in (gp, qualifying):
            run.era = EraGrid(1988, True)
            with self.assertRaises(ValueError):
                s.record(gp, qualifying)
            run.era = s.formula
        self.assertEqual(s.records, [])
        for cp in (
            {"legacy_formula": True},
            {"era": {"year": 1988, "turbo": True}},
            {"era": {"year": 1989, "turbo": 0}},
        ):
            with self.assertRaises(ValueError):
                Season.from_dict({**s.to_dict(), "checkpoint": cp})
        s.checkpoint = {"legacy_formula": True}
        self.assertEqual(s.race_options()["era"], s.formula)

    def test_reject_invalid_formula_and_injection_into_career(self):
        for invalid in (
            None,
            {"year": 1989, "turbo": True},
            {"year": 1986, "turbo": False},
            {"year": 1975, "turbo": False},
            {"year": 1980, "turbo": False, "other": 1},
        ):
            with self.assertRaises(ValueError):
                Season.from_dict({**Season(0).to_dict(), "formula": invalid})
        raw = Career(55).to_dict()
        raw["season"]["formula"] = {"year": 1988, "turbo": True}
        with self.assertRaises(ValueError):
            Career._decode(json.dumps(raw))
