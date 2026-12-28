"""Check flag layers before the shader drapes them over moving cloth."""

import unittest

import numpy as np

from downforce.spectator_flags import FLAGS, aspect, atlas


class SpectatorFlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layers = atlas()
        cls.flags = dict(zip(FLAGS, cls.layers, strict=True))

    def test_packed_rgb_layers_without_an_active_window(self):
        self.assertEqual(self.layers.shape, (len(FLAGS), 128, 256, 3))
        self.assertEqual(self.layers.dtype, np.uint8)
        self.assertTrue(self.layers.flags.c_contiguous)
        self.assertEqual(len(self.flags), len(FLAGS))
        self.assertEqual(len({layer.tobytes() for layer in self.layers}), len(FLAGS))
        for layer in self.layers:
            self.assertGreater(np.ptp(layer, axis=(0, 1)).max(), 128)

    def test_canton_and_southern_cross_are_upright_at_the_hoist(self):
        au = self.flags["AU"]
        self.assertEqual(aspect("AU"), 2)
        # Broad white diagonal above the narrower red at the upper hoist.
        self.assertGreater(au[4, 10].min(), 240)
        self.assertGreater(au[8, 10, 0], 180)
        self.assertLess(au[8, 10, 1], 60)
        for x, y in ((64, 96), (192, 21), (160, 56), (220, 47), (205, 69), (192, 106)):
            self.assertGreater(au[y, x].min(), 240)

    def test_japanese_disc_is_round_on_the_cloth(self):
        red = self.flags["JP"][:, :, 1] < 128
        y, x = np.nonzero(red)
        diameter = red.shape[0] * 0.6
        self.assertAlmostEqual(np.ptp(y) + 1, diameter, delta=1)
        self.assertAlmostEqual((np.ptp(x) + 1) * aspect("JP") / 2, diameter, delta=1)

    def test_brazilian_sash_keeps_green_lettering_after_downsampling(self):
        flag = self.flags["BR"].astype(int)
        red, green, blue = flag[51:59, 100:150].transpose(2, 0, 1)
        text = (green > red + 20) & (green > blue + 12) & (green > 140)
        self.assertGreater(text.sum(), 30)

    def test_fan_art_keeps_its_cloth_shape_and_background_colours(self):
        # Sample broad patches at the upper hoist, away from the faces.
        for code, colour in (
            ("CAT", (30, 90, 40)),
            ("CHAD", (180, 70, 60)),
            ("VICTORY", (0, 225, 220)),
        ):
            with self.subTest(code=code):
                self.assertEqual(aspect(code), 5 / 3)
                patch = self.flags[code][:15, :30]
                np.testing.assert_allclose(patch.mean(axis=(0, 1)), colour, atol=25)

    def test_tricolours_respect_horizontal_and_vertical_layouts(self):
        for code in ("DE", "AT", "NL"):
            flag = self.flags[code]
            np.testing.assert_allclose(flag[:, 10], flag[:, -10], atol=1)
        for code in ("BE", "FR", "IT"):
            flag = self.flags[code]
            np.testing.assert_allclose(flag[10], flag[-10], atol=1)
        self.assertGreater(self.flags["IT"][64, 10, 1], 128)
        self.assertGreater(self.flags["IT"][64, -10, 0], 180)
