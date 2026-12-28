"""The Adelaide seating plan should survive changes to adjacent scenery."""

import unittest
from itertools import combinations, pairwise

import numpy as np

from downforce.adelaide import CIRCUIT, cross_sections
from downforce.adelaide_grandstands import FRONT, STAIR_RUN, TREAD, plan
from downforce.adelaide_stand_mesh import build_grandstands
from downforce.goldstone import _cell, _Grounds, _Mesh, _Site
from downforce.terrain import Terrain
from downforce.track import BARRIER, ROAD, Track


class GrandstandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = Track(CIRCUIT)
        cls.banks = plan(cls.track)
        cls.terrain = Terrain(cls.track)
        mesh = _Mesh(grandstands=[], spectators=[])
        build_grandstands(_Grounds(cls.track, mesh), cls.terrain)
        cls.foundations = mesh.foundations
        cls.colours = np.asarray(mesh.colours)
        cls.vertices = mesh.vertices(cls.terrain)
        cls.fans = np.asarray(mesh.spectators)
        cls.supports = np.asarray(mesh.seats)[:, 0]

    def test_seating_inventory_uses_the_original_survey(self):
        codes = {b.code for b in self.banks}
        self.assertEqual(len(codes), 61)
        # These areas were absent or could fail the general scenery placement test.
        self.assertTrue(
            {
                "Chicane exit",
                "Wakefield 2",
                "Wakefield east",
                "Stag exit",
                "Malthouse A",
                "Brabham upgrade",
                "Brabham gold L-M",
                "Britannia inside",
                "Paddock",
                "Glen Dix",
            }
            <= codes
        )
        moved = Track(CIRCUIT)
        moved.set_start(*moved.route[900], reverse=True)
        self.assertEqual(self.banks, plan(moved))

    def test_banks_face_the_track_and_have_separate_footprints(self):
        road, _, _ = cross_sections(self.track)
        rectangles = []
        for b in self.banks:
            site = _Site(None, (b.x, b.y), (b.vx, b.vy))
            delta = road - (b.x, b.y)
            unit = delta[np.linalg.norm(delta, axis=1).argmin()]
            self.assertGreater(unit @ (b.vx, b.vy) / np.linalg.norm(unit), 0.90, b.code)
            corners = [
                site.p(x, y, 0)[:2] for x in (b.bays[0], b.bays[-1]) for y in (b.rear, FRONT)
            ]
            rectangles.append((b, np.asarray(corners)))
        for (a, p), (b, q) in combinations(rectangles, 2):
            # Two rotated rectangles overlap only if their projections
            # overlap on both local axes of both structures.
            axes = np.array(((a.vx, a.vy), (a.vy, -a.vx), (b.vx, b.vy), (b.vy, -b.vx)))
            u, v = p @ axes.T, q @ axes.T
            gap = np.maximum(u.min(0) - v.max(0), v.min(0) - u.max(0))
            self.assertGreater(gap.max(), 0.3, (a.code, b.code))

    def test_complete_mesh_clears_the_road_and_fences(self):
        self.assertTrue(np.isfinite(self.vertices).all())
        self.assertEqual(len(self.vertices), 3 * self.foundations[-1][1])
        xy = self.vertices[:, :2]
        for points in (xy, xy.reshape(-1, 3, 2).mean(axis=1)):
            self.assertFalse(np.isin(_cell(self.track, points), (ROAD, BARRIER)).any())

    def test_corporate_peaks_and_front_panels_follow_the_seating_blocks(self):
        for bank, (a, b, x, y) in zip(self.banks, self.foundations, strict=True):
            if bank.style != "corporate":
                continue
            with self.subTest(bank=bank.code):
                points = self.vertices[a * 3 : b * 3, :3]
                offsets = points[:, :2] - (x, y)
                along = offsets @ (bank.vy, -bank.vx)
                depth = offsets @ (bank.vx, bank.vy)
                tips = points[:, 2] == points[:, 2].max()
                expected = [
                    left + part * (right - left)
                    for left, right in pairwise(bank.bays)
                    for part in (0.25, 0.75)
                ]
                distance = abs(along[tips, None] - expected)
                self.assertLess(distance.min(axis=0).max(), 0.05)
                self.assertLess(distance.min(axis=1).max(), 0.05)
                np.testing.assert_allclose(depth[tips], (bank.back_eave + bank.eave) / 2, atol=0.05)
                # The vertical aprons may not span the entrance flights.
                cloth = self.colours[a:b] == bank.trim
                front = cloth & (depth.reshape(-1, 3) > FRONT).all(1)
                panels = along.reshape(-1, 3)[front]
                self.assertGreater(len(panels), 0)
                for aisle in bank.bays[1:-1]:
                    clear = (panels.max(1) < aisle - 0.5) | (panels.min(1) > aisle + 0.5)
                    self.assertTrue(clear.all())

    def test_each_deck_has_seated_fans_flags_and_clear_gangways(self):
        for bank, (a, b, x, y) in zip(self.banks, self.foundations, strict=True):
            with self.subTest(bank=bank.code):
                self.assertEqual((x, y), (bank.x, bank.y))
                start, stop = self.supports.searchsorted((a, b))
                fans = self.fans[start:stop]
                self.assertTrue((fans[:, 13] >= 0).any())
                offsets = fans[:, :2] - (x, y)
                along = offsets @ (bank.vy, -bank.vx)
                for aisle in bank.bays:
                    self.assertGreater(np.min(abs(along - aisle)), 0.8)
                depth = FRONT - offsets @ (bank.vx, bank.vy)
                rows = (depth / TREAD).astype(int)
                np.testing.assert_array_equal(np.unique(rows), np.arange(bank.rows))
                self.assertLess(np.ptp(fans[:, 2] - rows * 0.51), 0.03)

    def test_first_steps_meet_the_slope(self):
        for bank, (a, b, x, y) in zip(self.banks, self.foundations, strict=True):
            points = self.vertices[a * 3 : b * 3, :3]
            offsets = points[:, :2] - (x, y)
            along = offsets @ (bank.vy, -bank.vx)
            depth = offsets @ (bank.vx, bank.vy)
            for aisle in bank.bays[1:-1]:
                toe = points[(abs(along - aisle) < 0.55) & (abs(depth - FRONT - STAIR_RUN) < 0.003)]
                above = toe[:, 2] - self.terrain.sample(*toe[:, :2].T)
                self.assertAlmostEqual(above.min(), 0, places=4, msg=bank.code)
                self.assertTrue(0.13 < above.max() < 0.25, (bank.code, above.max()))
