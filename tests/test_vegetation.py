"""Circuit vegetation uses the same ground, cutouts and seeded weather on every lap."""

import os
import random
import unittest

import numpy as np

from downforce import vegetation
from downforce.adelaide import CIRCUIT
from downforce.adelaide_ground import _verge_grass
from downforce.adelaide_trees import branch
from downforce.adelaide_tussocks import CLIPPED, RUSH, SEDGE, add_tussock, blade_layer
from downforce.goldstone import _cell, _Grounds, _Mesh
from downforce.track import RUNOFF, Track


class VegetationTests(unittest.TestCase):
    def test_mown_texture_does_not_change_weather_or_road_noise(self):
        texels = vegetation.surface_noise()
        self.assertEqual(texels.shape, (256, 256, 2))
        expected = np.random.default_rng(1967).integers(
            256, size=(256, 256), dtype="u1"
        )
        np.testing.assert_array_equal(texels[..., 0], expected)
        np.testing.assert_array_equal(texels, vegetation.surface_noise())
        self.assertAlmostEqual(texels[..., 1].mean(), 127.5, delta=1)
        self.assertGreater(texels[..., 1].std(), 25)

    def test_blade_layers_have_root_coverage_and_open_tips(self):
        for layer in (SEDGE, RUSH, CLIPPED):
            image = blade_layer(layer)
            self.assertEqual(image.shape, (256, 256, 2))
            self.assertTrue((image[..., 0] <= image[..., 1]).all())
            self.assertGreater(image[:20, :, 1].mean(), image[-45:, :, 1].mean() + 50)
            self.assertFalse(image[-1].any())

    def test_strip_bases_are_pinned_and_verges_clear_the_course(self):
        track = Track(CIRCUIT)
        cells = track.cells.copy()
        mesh = _Mesh()
        _verge_grass(_Grounds(track, mesh))
        panels = mesh.vertices().reshape(-1, 6, 10)
        self.assertGreater(len(panels), 0)
        self.assertLess(len(panels), 5000)
        self.assertTrue((panels[..., 9] < 0).all())
        # Include the full diagonal and wind allowance, not just corners.
        for t in np.linspace(0, 1, 15):
            p = (1 - t) * panels[:, 0, :2] + t * panels[:, 1, :2]
            for dx in (-0.02, 0.02):
                for dy in (-0.02, 0.02):
                    self.assertTrue((_cell(track, p + [dx, dy]) == RUNOFF).all())
        np.testing.assert_array_equal(cells, track.cells)
        tussock = _Mesh()
        add_tussock(tussock, random.Random(2), 0, 0, 1, dry=True)
        for vertices, layer in ((panels, CLIPPED), (tussock.vertices(), SEDGE)):
            codes = -vertices[..., 9].astype(int) - 1
            self.assertTrue((codes // 4 == layer).all())
            np.testing.assert_array_equal(codes % 4 // 2, vertices[..., 2] > 0)

    def test_bark_seams_share_normals_and_skip_neighbouring_metal(self):
        mesh = _Mesh()
        branch(mesh, (0, 0, 0), (0.2, 0.1, 3), 0.4, 0.22, 0x776055, 5)
        mesh.quad((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), 0xEEEEEE, 0.2)
        vertices = mesh.vertices()
        bark = vertices[:-6].reshape(2, 5, 6, 10)
        np.testing.assert_allclose(
            np.linalg.norm(bark[..., 3:6], axis=-1), 1, atol=1e-6
        )
        np.testing.assert_array_equal(
            bark[:, :, 1, 3:6], np.roll(bark[:, :, 0, 3:6], -1, axis=1)
        )
        np.testing.assert_array_equal(
            bark[:, :, 2, 3:6], np.roll(bark[:, :, 5, 3:6], -1, axis=1)
        )
        self.assertTrue((bark[..., 9] == 5 / 1024).all())
        self.assertTrue((vertices[-6:, 9] == 0.2).all())

    @unittest.skipUnless(
        os.getenv("DOWNFORCE_TEST_GL") == "1", "Graphics device required"
    )
    def test_perspective_does_not_fill_transparent_corners(self):
        from downforce.renderer3d import _GPU, _uniform

        gpu = _GPU(None, bytearray(4))
        self.addCleanup(gpu.close)
        # A sloping projection exercises interpolated material tags. A fully
        # transparent test layer must leave no specks in the reflection.
        camera = np.eye(4)
        camera[3, :2] = (0.31, 0.21)
        program = gpu.main
        program["surface"].value = 3
        program["camera"].write(_uniform(camera))
        program["model"].write(gpu.identity)
        program["plane"].value = (0, 0, 0, 1)
        target = gpu._keep(gpu.ctx.simple_framebuffer((128, 96)))
        target.use()
        atlas = np.zeros((11, 4, 4, 2), dtype="u1")
        field = gpu._keep(gpu.ctx.texture_array((4, 4, 11), 2, atlas))
        field.use(11)
        for layer in (0, 5, SEDGE, RUSH, CLIPPED, 1, 7):
            calendar = layer in (1, 7)
            program["adelaide"].value = not calendar
            mesh = _Mesh()
            mesh.spray(
                (-0.6, -0.6, 0),
                (0.6, -0.6, 0),
                (0.6, 0.6, 0),
                (-0.6, 0.6, 0),
                0x739548,
                layer,
            )
            vao = gpu._mesh(mesh.vertices(unit_materials=calendar))[0]
            for coverage in (0, 255):
                atlas.fill(0)
                atlas[layer].fill(coverage)
                field.write(atlas)
                target.clear()
                vao.render()
                self.assertEqual(gpu.ctx.error, "GL_NO_ERROR")
                pixels = np.frombuffer(target.read(), "u1")
                if coverage:
                    self.assertGreater(pixels.max(), 15)
                else:
                    self.assertFalse(pixels.any())
