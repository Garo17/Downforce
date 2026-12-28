import unittest

import pygame as pg

from downforce import production_art as art


class ProductionArtTests(unittest.TestCase):
    def setUp(self):
        art._render.cache_clear()
        self.addCleanup(art._render.cache_clear)

    def test_each_family_fills_an_opaque_distinct_plate(self):
        self.assertEqual(art.SIZE, (320, 148))
        width, height = art.SIZE
        target = pg.Surface((width + 10, height + 14), pg.SRCALPHA)
        plates = set()
        for family in range(4):
            with self.subTest(family=family):
                target.fill((0, 0, 0, 0))
                art.draw(target, 5, 7, family, 100)
                self.assertEqual(
                    pg.mask.from_surface(target, 254).count(), width * height
                )
                panel = target.subsurface((5, 7, width, height))
                self.assertEqual(
                    pg.mask.from_surface(panel, 254).count(), width * height
                )
                plates.add(pg.image.tobytes(panel, "RGB"))

        self.assertEqual(len(plates), 4)

    def test_wear_is_visible_on_every_component(self):
        target = pg.Surface(art.SIZE)
        for family in range(4):
            with self.subTest(family=family):
                frames = []
                for condition in (100, 67, 43, 0):
                    art.draw(target, 0, 0, family, condition)
                    frames.append(pg.image.tobytes(target, "RGB"))
                self.assertEqual(len(set(frames)), 4)
                self.assertGreater(
                    pg.mask.from_threshold(target, art._DAMAGE, (30, 30, 30)).count(),
                    8,
                )

    def test_condition_bands_share_a_bounded_cache(self):
        target = pg.Surface(art.SIZE)
        for family in range(4):
            for condition in range(101):
                art.draw(target, 0, 0, family, condition)
        cache = art._render.cache_info()
        self.assertEqual(cache.currsize, 16)
        self.assertEqual(cache.misses, 16)
        self.assertEqual(cache.hits, 388)
