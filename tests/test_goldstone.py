"""Circuit mesh checks independent of a window, graphics driver or GPU."""

import tempfile
import unittest
from copy import copy
from pathlib import Path

import numpy as np
import pygame as pg

from downforce.championship import CALENDAR
from downforce.goldstone import _borders, _cell, _closed_rails, scenery_mesh
from downforce.terrain import Terrain
from downforce.track import BARRIER, PX_PER_M, ROAD, Track


class GoldstoneSceneryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(Path(__file__).resolve().parents[1] / "circuits" / "Goldstone.png")
        cls.geometry = scenery_mesh(cls.track)

    def raster(self, xy):
        x, y = (xy * PX_PER_M).astype(int).T
        rows, cols = self.track.cells.shape
        inside = (x >= 0) & (x < cols) & (y >= 0) & (y < rows)
        return self.track.cells[y[inside], x[inside]]

    def test_gpu_buffer_has_complete_lit_triangles(self):
        vertices = self.geometry
        self.assertTrue(vertices.flags.c_contiguous)
        self.assertEqual(vertices.dtype, np.float32)
        self.assertEqual(vertices.shape[1], 10)
        self.assertEqual(len(vertices) % 3, 0)
        self.assertLess(len(vertices) // 3, 250000)
        self.assertTrue(np.isfinite(vertices).all())
        self.assertGreater(vertices[:, 2].max(), 10)
        self.assertGreaterEqual(vertices[:, 2].min(), 0)
        self.assertTrue(((vertices[:, 6:] >= 0) & (vertices[:, 6:] <= 1)).all())
        np.testing.assert_allclose(np.linalg.norm(vertices[:, 3:6], axis=1), 1, atol=1e-5)

    def test_guardrails_follow_both_painted_barriers(self):
        borders = list(_borders(self.track))
        self.assertEqual(len(borders), 2)
        for rail, outward, lip, bends in borders:
            self.assertTrue(bends.any())
            self.assertFalse((self.raster(lip[bends]) == ROAD).any())
            middle = 0.5 * (rail + np.roll(rail, 1, axis=0))
            self.assertGreater((self.raster(middle) == BARRIER).mean(), 0.99)
            self.assertGreater((self.raster(rail + outward * 0.1) == BARRIER).mean(), 0.99)

    def test_isolated_barrier_survives_amid_continuous_guardrails(self):
        track = copy(self.track)
        track.cells = self.track.cells.copy()
        track.cells[320:330, 500:510] = BARRIER
        edges = list(_borders(track))
        self.assertFalse(_closed_rails(track, edges))
        vertices = scenery_mesh(track)
        x, y, z = vertices[:, :3].T
        inside = (x >= 250) & (x <= 255) & (y >= 160) & (y <= 165)
        self.assertTrue((inside & np.isclose(z, 0.9)).any())

    def test_reversing_the_grid_preserves_the_landmarks_and_timing_gates(self):
        other = copy(self.track)
        other.set_start(*other.route[138], reverse=True)
        gates = tuple(other.gates)
        np.testing.assert_array_equal(scenery_mesh(other), self.geometry)
        self.assertTrue(other.reverse)
        self.assertEqual(tuple(other.gates), gates)

    def test_calendar_has_closed_rails_clear_road_and_unit_normals(self):
        for name in CALENDAR:
            with self.subTest(name=name):
                track = Track(self.track.path.with_name(name + ".png"))
                edges = list(_borders(track))
                self.assertTrue(_closed_rails(track, edges))
                self.assertTrue(any(bends.any() for _, _, _, bends in edges))
                for rail, *_ in edges:
                    self.assertGreater((_cell(track, rail) == BARRIER).mean(), 0.98)
                mesh = scenery_mesh(track)
                self.assertTrue(np.isfinite(mesh).all())
                self.assertLess(len(mesh) // 3, 270000)
                self.assertGreater(mesh[:, 2].max(), 9)
                np.testing.assert_allclose(np.linalg.norm(mesh[:, 3:6], axis=1), 1, atol=1e-5)
                for points in (mesh[:, :2], mesh[:, :2].reshape(-1, 3, 2).mean(axis=1)):
                    self.assertFalse((_cell(track, points) == ROAD).any())

    def test_scenery_leaves_the_road_clear(self):
        xy = self.geometry[:, :2].reshape(-1, 3, 2)
        for points in (xy.reshape(-1, 2), xy.mean(axis=1)):
            cells = self.raster(points)
            self.assertEqual(len(cells), len(points))
            self.assertFalse((cells == ROAD).any())

    def test_tall_scenery_stays_clear_in_the_oblique_view(self):
        # Project all tall features to ground level for eight camera directions.
        xyz = self.geometry[self.geometry[:, 2] > 1.5, :3]
        for angle in np.arange(8) * (np.pi / 4):
            direction = np.array((np.cos(angle), np.sin(angle)))
            projected = xyz[:, :2] + xyz[:, 2:3] * np.tan(0.94) * direction
            self.assertFalse((self.raster(projected) == ROAD).any())


class ImportedSceneryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "Hill GP.png"
        self.image = pg.Surface((324, 226))
        self.image.fill((60, 110, 20))
        pg.draw.rect(self.image, "white", (2, 8, 308, 207), 20)

    def test_manual_route_and_no_walls(self):
        self.image.fill("white")
        pg.image.save(self.image, self.path)
        track = Track(self.path)
        track.set_route([(15, 12), (135, 12), (135, 90), (15, 90)])
        track.set_start(82, 90, reverse=True)
        gates = list(track.gates)
        self.assertEqual(scenery_mesh(track).shape, (0, 10))
        self.assertEqual(track.gates, gates)
        self.assertTrue(track.reverse)

    def test_reversed_grid_near_canvas_edge(self):
        pg.image.save(self.image, self.path)
        track = Track(self.path)
        track.set_start(*track.route[90], reverse=True)
        gates = list(track.gates)
        geometry = scenery_mesh(track)
        np.testing.assert_array_equal(scenery_mesh(track), geometry)
        self.assertTrue(np.isfinite(geometry).all())
        self.assertFalse((_cell(track, geometry[:, :2]) == ROAD).any())
        self.assertEqual(track.gates, gates)
        self.assertTrue(track.reverse)

    def test_broken_walls_keep_their_opening_on_a_ramp(self):
        for x in (70, 140):
            pg.draw.rect(self.image, "black", (x, 32, 50, 4))
        pg.image.save(self.image, self.path)
        track = Track(self.path)
        track.layers["height"] = np.broadcast_to(
            np.arange(track.cells.shape[1], dtype=np.float32) * 0.06 + 2, track.cells.shape
        )
        land = Terrain(track)
        mesh = scenery_mesh(track, land)
        centres = mesh[:, :3].reshape(-1, 3, 3).mean(axis=1)
        centres = centres[mesh[::3, 5] > 0.9]
        caps = centres[(centres[:, 1] > 16) & (centres[:, 1] < 18)]
        caps = caps[(caps[:, 0] > 35) & (caps[:, 0] < 95)]
        self.assertGreater(len(caps), 10)
        self.assertFalse(((caps[:, 0] > 60) & (caps[:, 0] < 70)).any())
        np.testing.assert_allclose(caps[:, 2] - land.sample(caps[:, 0], caps[:, 1]), 0.90, atol=1e-4)

    def test_constant_height_lifts_scenery_without_changing_its_colours(self):
        pg.image.save(self.image, self.path)
        track = Track(self.path)
        initial = scenery_mesh(track)
        self.assertGreater(len(initial), 0)
        track.layers["height"] = np.full(track.cells.shape, 24, dtype=np.float32)
        adjusted = scenery_mesh(track)
        np.testing.assert_array_equal(adjusted[:, :2], initial[:, :2])
        np.testing.assert_array_equal(adjusted[:, 6:], initial[:, 6:])
        np.testing.assert_allclose(adjusted[:, 2], initial[:, 2] + 24, atol=1e-4)
