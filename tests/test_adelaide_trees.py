"""Adelaide's leaf atlas and crown geometry retain their renderer contracts."""

import random
import unittest
from unittest.mock import Mock

import numpy as np

from downforce.adelaide_trees import crown, leaf_texture
from downforce.goldstone import _Mesh


class AdelaideTreesTests(unittest.TestCase):
    def test_leaf_atlas_keeps_distant_coverage_and_filtered_tone(self):
        ctx = Mock()
        texture = leaf_texture(ctx)
        size, components, data = ctx.texture_array.call_args.args
        self.assertEqual((size[:2], components), ((256, 256), 2))
        self.assertGreaterEqual(size[2], 8)
        self.assertFalse(texture.repeat_x or texture.repeat_y)
        texture.build_mipmaps.assert_called_once_with()
        repeat = Mock()
        leaf_texture(repeat)
        self.assertEqual(data, repeat.texture_array.call_args.args[2])

        layers = np.frombuffer(data, np.uint8).reshape(size[2], 256, 256, 2)[:8]
        tone, coverage = layers[..., 0], layers[..., 1]
        self.assertTrue((tone <= coverage).all())
        self.assertFalse(coverage[:, [0, -1], :].any() or coverage[:, :, [0, -1]].any())
        self.assertTrue(((coverage > 0) & (coverage < 255)).any())
        mean_coverage = coverage.mean(axis=(1, 2))
        self.assertTrue((mean_coverage / 255 > 0.34).all())
        self.assertGreater(mean_coverage[:4].mean(), mean_coverage[4:].mean())
        filtered_tone = tone.mean(axis=(1, 2)) / mean_coverage
        self.assertTrue((abs(filtered_tone - 0.5) < 0.04).all())

    def test_crowns_keep_the_existing_spray_and_random_draw_budgets(self):
        colours = (0x385438, 0x527552, 0x91AB65)
        for gum, distant, base in (
            (False, False, 6),
            (True, False, 6),
            (False, True, -0.15),
            (False, True, 6),
        ):
            with self.subTest(gum=gum, distant=distant, base=base):
                count = 4 if distant else 7
                expected = random.Random(1896)
                expected.random()
                for _ in range(count):
                    for _ in range(6):
                        expected.random()
                    expected.randrange(4)

                rng = random.Random(1896)
                mesh = _Mesh()
                crown(mesh, rng, 10, 20, 4, base, 5, colours, gum=gum, distant=distant)
                self.assertEqual(rng.getstate(), expected.getstate())
                self.assertEqual(len(mesh.sprays), count)
                self.assertEqual(len(mesh.faces), 2 * count)

                panels = np.asarray(mesh.faces).reshape(count, 6, 3)
                lower, upper = panels[:, [0, 1]], panels[:, [5, 2]]
                lower_span = np.linalg.norm(lower[:, 1] - lower[:, 0], axis=1)
                upper_span = np.linalg.norm(upper[:, 1] - upper[:, 0], axis=1)
                self.assertTrue((upper_span < lower_span).all())
                self.assertTrue(
                    (upper[:, :, 2].mean(axis=1) > lower[:, :, 2].mean(axis=1)).all()
                )
