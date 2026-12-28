"""The 3D edge paint should stay put as the camera moves down a straight."""

import math
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame as pg

from downforce.renderer3d import CircuitRenderer, _road_mask
from downforce.scene3d import Pose
from downforce.scenery import Camera
from downforce.track import ROAD, Track
from downforce.vehicle import Car


class RoadEdgeTests(unittest.TestCase):
    def test_diagonal_has_a_steady_edge_and_paint_inset(self):
        y, x = np.mgrid[:100, :600] + 0.5
        cells = (y > 20 + x / 10).astype("u1")
        mask = _road_mask(SimpleNamespace(cells=cells))
        np.testing.assert_array_equal(mask.T, _road_mask(SimpleNamespace(cells=cells.T)))
        # Locate both contours between cell centres, including across tile seams.
        columns = np.arange(24, 576)
        for level, inset in ((0.50, 0), (0.68, 0.47)):
            edge = [np.interp(level * 255, mask[:, i], y[:, i]) for i in columns]
            np.testing.assert_allclose(edge, 20 + x[0, columns] / 10 + inset, atol=0.05)

    def test_smoothing_preserves_a_narrow_lane_and_gap(self):
        cells = np.zeros((32, 100), dtype="u1")
        cells[:, 10:15] = cells[:, 35:90] = ROAD
        cells[:, 60:65] = 0
        mask = _road_mask(SimpleNamespace(cells=cells))
        np.testing.assert_array_equal(mask >= 128, cells == ROAD)
        self.assertTrue((mask[:, 12] == 255).all())
        self.assertTrue((mask[:, 62] == 0).all())

    @unittest.skipUnless(os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required")
    def test_chase_paint_follows_projected_straight_at_a_distance(self):
        if not pg.font.get_init():
            pg.font.init()
            self.addCleanup(pg.font.quit)
        # A skewed rectangle gives a known straight which crosses the texture
        # grid at a shallow angle. The near straight runs from y=16+x/8 to 32+x/8.
        image = pg.Surface((640, 336))
        image.fill((64, 128, 64))
        x, y = np.mgrid[:640, :336] + 0.5
        y -= x / 8
        ring = (x > 20) & (x < 620) & (y > 32) & (y < 224)
        ring &= (x < 52) | (x > 588) | (y < 64) | (y > 192)
        pg.surfarray.pixels2d(image)[ring] = image.map_rgb((255, 255, 255))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Diagonal.png"
            pg.image.save(image, path)
            track = Track(path)
            track.set_start(25, 24 + 25 / 8)
            renderer = CircuitRenderer(track, grid_size=1)
            self.addCleanup(renderer.close)
            dst = pg.Surface((914, 434))
            cam = Camera(track, dst.get_size())
            for cx in (55, 56, 57, 58):
                pose = Pose.sample(0, Car(cx, 24 + cx / 8, math.atan(1 / 8)))
                view = renderer.draw(dst, cam, (pose,), 0, 1, 0, 0)
                red = pg.surfarray.array3d(dst)[:, :, 0]
                for side in (-1, 1):
                    # The paint centre is about 23 cm inside the road.
                    offset = 24 + side * (8 - 0.23 * math.hypot(1, 1 / 8))
                    far, near = [view.screen((u, offset + u / 8)) for u in (cx + 125, cx + 50)]
                    for row in range(math.ceil(far.y), math.floor(near.y)):
                        t = (row + 0.5 - far.y) / (near.y - far.y)
                        expected = far.x + t * (near.x - far.x)
                        left = int(expected) - 18
                        peak = left + red[left : left + 37, row].argmax() + 0.5
                        self.assertAlmostEqual(peak, expected, delta=1.5)
