"""Track Designer walls share the collision raster with the 3D renderer."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from downforce.goldstone import _borders, _closed_rails
from downforce.track import BARRIER, ROAD, RUNOFF, Track
from downforce.track_design import InvalidTrack, build_track
from downforce.vehicle import Car


def layout(*points, **options):
    return {
        "corners": [{"x": x, "y": y} for x, y in points],
        "width_m": 12,
        "radius_m": 15,
        **options,
    }


class DesignWallTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Loop.json"
        self.loop = layout((0, 0), (240, 0), (240, 160), (0, 160))

    def load(self, **options):
        self.path.write_text(json.dumps({**self.loop, **options}), encoding="utf-8")
        return Track(self.path)

    def test_walls_preserve_road_and_timing(self):
        plain = self.load()
        walled = self.load(wall_gap_m=2.5)
        self.assertFalse((plain.cells == BARRIER).any())
        np.testing.assert_array_equal(plain.cells == ROAD, walled.cells == ROAD)
        self.assertEqual(plain.route, walled.route)
        self.assertEqual(plain.length, walled.length)
        self.assertEqual(plain.gates, walled.gates)
        x, y = walled.route[0]
        for side in (-1, 1):
            self.assertEqual(walled.surface_at(x, y + side * 7), RUNOFF)
            self.assertEqual(walled.surface_at(x, y + side * 9.25), BARRIER)
            self.assertEqual(walled.surface_at(x, y + side * 11), RUNOFF)
            self.assertFalse(Car(x, y + side * 8.5, 0).clear_of_barriers(walled))
        for rail, *_ in _borders(walled):
            self.assertTrue(np.isfinite(rail).all())

    def test_zero_gap_and_wide_verge(self):
        close = self.load(wall_gap_m=0)
        x, y = close.route[0]
        self.assertEqual(close.surface_at(x, y + 7), BARRIER)
        wide = self.load(wall_gap_m=3.25)
        self.assertEqual(wide.surface_at(x, y + 7), RUNOFF)
        self.assertTrue(_closed_rails(wide, list(_borders(wide))))

    def test_invalid_wall_settings(self):
        for gap in (-1, 31, None, False, "2"):
            with (
                self.subTest(gap=gap),
                self.assertRaisesRegex(InvalidTrack, "wall_gap_m"),
            ):
                build_track(dict(self.loop, wall_gap_m=gap))
        with self.assertRaisesRegex(InvalidTrack, "inside wall"):
            build_track(dict(self.loop, wall_gap_m=7.5))
        eight = layout(
            (0, 0),
            (500, 500),
            (0, 500),
            (500, 0),
            bridges=[{"over": 0, "under": 2}],
            wall_gap_m=2.5,
        )
        with self.assertRaisesRegex(InvalidTrack, "without bridges"):
            build_track(eight)

    def test_parallel_roads_can_fit_while_the_walls_overlap(self):
        # The two straights across the middle are 18 m apart.
        loop = layout(
            (0, 0),
            (100, 0),
            (100, 41),
            (200, 41),
            (200, 0),
            (300, 0),
            (300, 100),
            (200, 100),
            (200, 59),
            (100, 59),
            (100, 100),
            (0, 100),
        )
        build_track(loop)
        with self.assertRaisesRegex(InvalidTrack, "Wall boundaries overlap"):
            build_track(dict(loop, wall_gap_m=2.5))
