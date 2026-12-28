"""Alignment of the 3D paving with Adelaide's street and pit lane."""

import unittest

import numpy as np
import pygame as pg

from downforce import adelaide_paving as paving
from downforce.adelaide import CIRCUIT, cross_sections, half_widths, pit_apron
from downforce.adelaide_grid import grid
from downforce.adelaide_scenery import _gutters
from downforce.goldstone import _cell, _Mesh
from downforce.terrain import Terrain
from downforce.track import ROAD, Track
from downforce.trails import Trails


class PavingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)

    def test_vertex_mapping_reaches_both_edges_and_pit_lane(self):
        terrain = Terrain(self.track)
        vertices, _ = terrain.mesh()
        geometry = vertices[:, :6].copy()
        paving.coordinates(self.track, terrain, vertices)
        np.testing.assert_array_equal(vertices[:, :6], geometry)
        rows, cols = terrain.field.shape
        uv = vertices.reshape(rows + 2, cols + 2, -1)[1:-1, 1:-1, 6:9]
        road, normal, _ = cross_sections(self.track)
        for offset in (-half_widths(), half_widths(), half_widths() + pit_apron()):
            points = road + normal * offset[:, None]
            x, y = (points * (terrain.sx, terrain.sy)).astype(int).T
            # All four vertices of each cell must address this stretch of road.
            corners = uv[y[:, None] + [0, 1, 0, 1], x[:, None] + [0, 0, 1, 1]]
            angle = np.arctan2(corners[..., 1], corners[..., 0])
            s = angle * paving.LAP / (2 * np.pi) + paving.START
            delta = s - np.arange(paving.LAP)[:, None]
            delta -= np.rint(delta / paving.LAP) * paving.LAP
            self.assertLess(abs(delta).max(), 7)
            self.assertLess(abs(corners[..., 2] - paving.LEFT - offset[:, None]).max(), 4)

    def test_filter_overlap_matches_across_every_row_including_last(self):
        atlas = paving.atlas(self.track, grid(self.track))
        self.assertTrue(atlas.flags.c_contiguous)
        rows = atlas.reshape(paving.LAP // paving.ROW, paving.WIDTH * paving.PPM, -1)
        overlap = round(2 * paving.PAD * paving.PPM)
        for i, row in enumerate(rows):
            np.testing.assert_array_equal(row[:, :overlap], rows[i - 1, :, -overlap:])

    def test_start_straight_has_weathered_paving_below_paint_values(self):
        image = paving.strip()
        x0, y0 = paving._point(-180, -4)
        x1, y1 = paving._point(85, 4)
        surface = pg.surfarray.pixels2d(image)[x0:x1, y0:y1]
        self.assertGreater(np.mean(surface <= 115), 0.002)
        self.assertGreater(np.mean(surface >= 136), 0.002)
        self.assertLess(surface.max(), 166)

    def test_street_stencils_keep_left_and_leave_junctions_and_park_clear(self):
        def paint():
            image = pg.Surface((paving.LAP * paving.PPM, paving.WIDTH * paving.PPM), depth=8)
            image.fill(128)
            paving._markings(image, half_widths())
            return pg.surfarray.pixels2d(image)

        pixels = paint()

        def patch(start, end, left, right):
            x, y = paving._point(start, left)
            u, v = paving._point(end, right)
            return pixels[x:u, y:v]

        # Stop bars on the two opposing approaches to Pirie Street.
        for s, side in ((1095, -1), (1121, 1)):
            self.assertGreater(pixels[paving._point(s, side * 2)], 128)
            self.assertEqual(pixels[paving._point(s, -side * 2)], 128)
        self.assertLess(patch(1090, 1094, -5, -1).min(), 100)  # Detector cuts
        self.assertGreater(patch(1096, 1101, 1, 5).max(), 180)  # Crossing
        for a, b in ((-220, 345), (694, 702), (1102, 1114), (2950, 3510)):
            self.assertTrue((patch(a, b, -8, 20) == 128).all())

        # Chipped paint is stable from one track load to the next.
        arrow = patch(610, 627, -6, -1).copy()
        self.assertGreater(np.count_nonzero(arrow > 185), 400)
        pixels = paint()
        np.testing.assert_array_equal(arrow, patch(610, 627, -6, -1))

    def test_gutter_faces_follow_terrain_between_track_edge_and_wall(self):
        road, normal, gaps = cross_sections(self.track)
        half = half_widths()
        terrain = Terrain(self.track)
        for side, gap in zip((-1, 1), gaps, strict=True):
            mesh = _Mesh()
            _gutters(mesh, road, normal, side, half)
            faces = mesh.vertices(terrain)[:, :3].reshape(-1, 3, 3)
            centres = faces.mean(axis=1)
            height = centres[:, 2] - terrain.sample(*centres[:, :2].T)
            self.assertGreater(height.min(), 0)
            self.assertLess(height.max(), 0.08)
            # Check the collision raster as well as the continuous edges.
            corners = np.unique(faces.reshape(-1, 3)[:, :2], axis=0)
            samples = np.vstack((corners, centres[:, :2]))
            self.assertFalse((_cell(self.track, samples) == ROAD).any())
            s, y = paving._project(road, normal, samples)
            outer = side * y - np.interp(s, np.arange(len(road)), half)
            self.assertGreater(outer.min(), 0.1)
            self.assertTrue((outer < np.interp(s, np.arange(len(road)), gap) - 0.1).all())

    def test_tyre_traces_follow_fractional_offsets_without_width_steps(self):
        image = pg.Surface((32, 24), depth=8)
        x = np.arange(image.get_width())
        centre = 8 + x * 0.25
        for width in (4, 5):
            image.fill(128)
            paving._tyre_trace(image, x, centre, width, np.full(len(x), 64.0))
            ink = 128.0 - pg.surfarray.array2d(image)
            body = ink[width:-width]
            np.testing.assert_allclose(body.sum(axis=1), 64 * width)
            mid = body @ (np.arange(image.get_height()) + 0.5) / body.sum(axis=1)
            np.testing.assert_allclose(mid, centre[width:-width])
            self.assertLess(ink[0].max(), ink[width].max())
            self.assertLess(ink[-1].max(), ink[-width - 1].max())

    def test_baked_lockups_and_launches_share_the_live_rubber_tiles(self):
        slots = grid(self.track)
        paths = list(paving.tyre_paths(self.track, slots))
        marks = Trails.on_circuit(self.track, slots)
        atlas = marks.atlas
        self.assertGreater(atlas.ppm, paving.PPM)
        self.assertLessEqual(max(atlas.size), 8192)
        self.assertTrue(marks.patches())
        self.assertFalse(marks.patches())
        # A braking zone and both tyres of the final car's grid launch.
        for points, width, pressures in (paths[0], *paths[-2:]):
            self.assertGreater(width * atlas.ppm, 6)
            self.assertEqual((pressures[0], pressures[-1]), (0, 0))
            x, y = points[pressures.argmax()]
            col, u = divmod(x, atlas.metres)
            row, v = divmod(y, atlas.metres)
            tile = marks.tiles[int(col), int(row)]
            i, j = int(u * atlas.ppm) + 1, int(v * atlas.ppm) + 1
            self.assertGreater(tile[j, i], 0)
        marks.restart()
        self.assertFalse(marks.patches())
        self.assertTrue(marks.patches(restore=True))

    def test_original_grid_has_short_numbered_stop_bars_and_one_timing_stripe(self):
        from downforce.scenery import _grid_paint

        stripe, *slots = _grid_paint(self.track, False)
        self.assertTrue(stripe[2])
        self.assertEqual(len(slots), 26)
        for _, (a, b, c, d), filled in slots:
            self.assertFalse(filled)
            self.assertLess(a.distance_to(b), 0.3)
            self.assertLess(c.distance_to(d), 0.3)
            self.assertGreater(b.distance_to(c), 2)
        # Find the last stencil on the atlas immediately behind the stop bar.
        image = pg.Surface((paving.LAP * paving.PPM, paving.WIDTH * paving.PPM), depth=8)
        paving._grid(image, self.track, False)
        numbers = np.nonzero((pg.surfarray.pixels2d(image) == 203).any(axis=1))[0]
        self.assertEqual((np.diff(numbers) > 1).sum(), 25)
        self.assertLess(numbers[0], (-200 - paving.START) * paving.PPM)

    def test_grid_follows_reversed_start_across_texture_seam(self):
        track = self.track
        self.addCleanup(track.set_start, *track._base[0])
        track.set_start(*track._base[paving.START], reverse=True)
        image = paving.strip()
        paving._grid(image, track, False)
        y = paving.LEFT * paving.PPM
        for x in (4, image.get_width() - 4):
            tiles = [image.get_at_mapped((x, y + j * paving.PPM)) for j in range(-5, 6)]
            self.assertEqual(set(tiles), {33, 249})
