"""Classic tyre smoke follows the camera and blends into the track."""

import unittest
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.lockup_art import draw_smoke


class LockupArtTests(unittest.TestCase):
    def setUp(self):
        self.cam = SimpleNamespace(ppm=24)
        self.cam.screen = lambda p: pg.Vector2(60, 60) + pg.Vector2(p) * self.cam.ppm

    def frame(self, **changes):
        target = pg.Surface((120, 120), pg.SRCALPHA)
        puff = {
            "x": 0,
            "y": 0,
            "lift": 0,
            "radius": 1.1,
            "alpha": 0.45,
            "seed": 3,
            "age": 0.35,
        }
        puff.update(changes)
        draw_smoke(target, self.cam, (SimpleNamespace(**puff),))
        return target

    def test_smoke_is_feathered_and_repeatable(self):
        smoke = pg.surfarray.array_alpha(self.frame())
        self.assertGreater(smoke.max(), 80)
        self.assertLessEqual(smoke.max(), 115)
        self.assertGreater(np.unique(smoke).size, 20)
        np.testing.assert_array_equal(smoke, pg.surfarray.array_alpha(self.frame()))
        self.assertFalse(
            np.array_equal(smoke, pg.surfarray.array_alpha(self.frame(seed=4)))
        )
        self.assertLess(
            pg.surfarray.array_alpha(self.frame(alpha=0.16)).max(), smoke.max()
        )
        np.testing.assert_array_equal(smoke, pg.surfarray.array_alpha(self.frame()))

    def test_projection_moves_smoke_and_lifts_it_above_the_road(self):
        ground = self.frame().get_bounding_rect()
        self.assertEqual(
            self.frame(x=0.5, y=0.5).get_bounding_rect(), ground.move(12, 12)
        )
        self.assertEqual(self.frame(lift=0.5).get_bounding_rect(), ground.move(0, -12))
        self.assertFalse(self.frame(x=10).get_bounding_rect())
        self.assertEqual(self.frame(x=3).get_bounding_rect().right, 120)

    def test_overview_attenuates_subpixel_smoke(self):
        self.cam.ppm = 0.5
        overview = pg.surfarray.array_alpha(self.frame(radius=0.5))
        self.assertLessEqual(overview.max(), 7)


if __name__ == "__main__":
    unittest.main()
