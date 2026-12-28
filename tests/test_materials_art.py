import unittest
from itertools import combinations

import pygame as pg

from downforce import materials_art as art


class MaterialsArtTests(unittest.TestCase):
    def test_materials_and_layups_change_the_visible_geometry(self):
        target = pg.Surface(art.SIZE)
        specimens = {}
        for material in range(4):
            for layup in range(3):
                art.draw_sample(target, target.get_rect(), material, layup)
                # Ignore the common grid and compare the specimen silhouettes.
                specimen = pg.mask.from_threshold(target, art._BG, (35, 30, 29))
                specimen.invert()
                specimens[material, layup] = specimen

        pairs = [
            ((a, layup), (b, layup))
            for layup in range(3)
            for a, b in combinations(range(4), 2)
        ]
        pairs += [
            ((material, a), (material, b))
            for material in range(4)
            for a, b in combinations(range(3), 2)
        ]
        for first_key, second_key in pairs:
            with self.subTest(first=first_key, second=second_key):
                first = specimens[first_key]
                second = specimens[second_key]
                common = first.overlap_area(second, (0, 0))
                self.assertGreater(first.count() + second.count() - 2 * common, 200)

    def test_uncached_renders_are_deterministic(self):
        target = pg.Surface(art.SIZE)
        for material in range(4):
            with self.subTest(material=material):
                art.draw_sample(target, target.get_rect(), material, 1)
                first = pg.image.tobytes(target, "RGB")
                art._render.cache_clear()
                art.draw_sample(target, target.get_rect(), material, 1)
                self.assertEqual(pg.image.tobytes(target, "RGB"), first)

    def test_plate_respects_the_rect_and_destination_clip(self):
        width, height = art.SIZE
        target = pg.Surface((width + 12, height + 16), pg.SRCALPHA)
        bounds = pg.Rect(5, 6, width, height)
        clip = pg.Rect(9, 5, width - 8, height - 7)

        for active_clip in (target.get_rect(), clip):
            with self.subTest(clip=active_clip):
                target.set_clip(None)
                target.fill((0, 0, 0, 0))
                target.set_clip(active_clip)
                art.draw_sample(target, bounds, 3, 2)

                expected = bounds.clip(active_clip)
                self.assertEqual(target.get_bounding_rect(), expected)
                self.assertEqual(
                    pg.mask.from_surface(target, 254).count(),
                    expected.width * expected.height,
                )
