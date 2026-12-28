import unittest

import pygame as pg

from downforce import research_art


class ResearchArtTest(unittest.TestCase):
    def test_each_department_renders_a_distinct_plate_within_its_panel(self):
        width, height = research_art.SIZE
        border = (255, 0, 255)
        previews = set()
        for department in range(5):
            with self.subTest(department=department):
                target = pg.Surface((width + 8, height + 10))
                target.fill(border)
                research_art.draw(target, 4, 5, department)

                unchanged = pg.mask.from_threshold(target, border, (1, 1, 1)).count()
                self.assertEqual(
                    unchanged, target.get_width() * target.get_height() - width * height
                )
                bounds = target.subsurface((4, 5, width, height))
                cyan = pg.mask.from_threshold(
                    bounds, (124, 211, 222), (18, 32, 32)
                ).count()
                brass = pg.mask.from_threshold(
                    bounds, (255, 210, 120), (28, 28, 20)
                ).count()
                self.assertGreater(cyan, 16)
                self.assertGreater(brass, 16)
                previews.add(pg.image.tobytes(bounds, "RGB"))

        self.assertEqual(len(previews), 5)

    def test_repeated_draws_reuse_the_cached_surface(self):
        target = pg.Surface(research_art.SIZE)
        research_art._render.cache_clear()
        self.addCleanup(research_art._render.cache_clear)
        research_art.draw(target, 0, 0, 2)
        first = pg.image.tobytes(target, "RGB")
        target.fill((0, 0, 0))
        research_art.draw(target, 0, 0, 2)

        self.assertEqual(pg.image.tobytes(target, "RGB"), first)
        self.assertEqual(research_art._render.cache_info().hits, 1)
