"""The same Wren 07 artwork fits the cockpit and pit-lane helmet moulds."""

import unittest

import numpy as np

from downforce import driver_1989_mesh as driver
from downforce import sigma_livery, wren
from tools import sigma_helmet as film


class WrenHelmetTests(unittest.TestCase):
    def test_stencils_partition_the_surface_without_extra_layers(self):
        # Include a shared diagonal, edges crossing vertices and the hole in 0.
        tri = np.zeros((2, 3, 10))
        tri[:, :, :2] = [
            [(-5, -5), (5, -5), (5, 5)],
            [(5, 5), (-5, 5), (-5, -5)],
        ]
        tri[:, :, 5] = 1
        glyph = sigma_livery._glyphs("0", 10, 10)
        art = sigma_livery._print(
            tri, tri[:, :, 0], tri[:, :, 1], [(glyph, wren.IVORY)]
        )
        mesh = sigma_livery._finish(art).reshape(-1, 3, 10)
        a, b, c = mesh[:, :, :3].transpose(1, 0, 2)
        area = np.cross(b - a, c - a)[:, 2] / 2
        self.assertTrue((area > 0).all())
        self.assertAlmostEqual(area.sum(), 100, places=4)
        # Four cut corners and the rectangular counter stay unpainted.
        left, lean, right, rake, bottom, top = glyph.T
        ink = ((right - left + rake - lean) * (top - bottom) / 2).sum()
        self.assertAlmostEqual(float(area[mesh[:, 0, 6] > 0].sum()), ink, places=4)

    def test_roundels_read_the_same_way_from_either_side(self):
        for shell, origin, scale in (
            (
                driver.sigma_helmet(),
                (0.017 + 0.027 * 0.92, 0, 0.097 + 0.776 * 0.92),
                (1000 / 0.92,) * 3,
            ),
            (film.shell(), (0.004, 0, 0.029), (1060, 1170, 1200)),
        ):
            self.assertFalse(shell.flags.writeable)
            self.assertTrue(np.isfinite(shell).all())
            np.testing.assert_allclose(
                np.linalg.norm(shell[:, 3:6], axis=1), 1, atol=2e-6
            )
            # Look straight at each temple in the mould's millimetre coordinates.
            xyz = (shell[:, :3] - origin) * scale
            for side in (-1, 1):
                x, y, z = xyz.T
                u, v = side * (x - 5), z - 45
                triangles = np.column_stack((u, v)).reshape(-1, 3, 2)
                visible = (side * y).reshape(-1, 3).min(1) > 85
                visible &= side * shell[::3, 4] > 0  # Skip the inward-facing foam.
                a, b, c = triangles[visible].transpose(1, 0, 2)
                colours = shell[::3, 6:9][visible]
                for spot, paint in (
                    ((5, 0), wren.AQUA),  # The point of the Σ faces right.
                    ((-7, 0), wren.INK),
                    ((0.3, 33), wren.GOLD),
                    ((0.3, 37.5), wren.IVORY),
                ):
                    edges = []
                    for p, q in ((a, b), (b, c), (c, a)):
                        dx, dy = (q - p).T
                        edges.append(
                            dx * (spot[1] - p[:, 1]) - dy * (spot[0] - p[:, 0])
                        )
                    inside = (np.min(edges, axis=0) > 0) | (np.max(edges, axis=0) < 0)
                    hits = np.rint(colours[inside] * 255)
                    np.testing.assert_array_equal(hits, [paint])

    def test_visor_lifts_about_the_fasteners(self):
        lens = film.visor()[:, :3]
        centre = lens[lens[:, 0].argmax()]
        heights = []
        for amount in (0, 0.5, 1):
            pose = film.visor_pose(amount)
            for side in (-1, 1):
                pin = np.r_[film.HINGE + (0, side * 0.115, 0), 1]
                np.testing.assert_allclose(pose @ pin, pin, atol=1e-8)
            heights.append((pose @ np.r_[centre, 1])[2])
        self.assertLess(heights[0], heights[1])
        self.assertLess(heights[1], heights[2])
