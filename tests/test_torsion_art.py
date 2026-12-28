import unittest
from itertools import combinations

import pygame as pg

from downforce import torsion_art as art


def _draw(material=0, twist=0.0, stress=(0.4, 0.3, 0.1)):
    target = pg.Surface(art.SIZE)
    art.draw_rig(target, target.get_rect(), material, twist, stress)
    return target


class TorsionArtTests(unittest.TestCase):
    def test_twist_moves_front_geometry_and_keeps_rear_fixture_fixed(self):
        images = [_draw(twist=twist) for twist in (-1.5, 0, 1.5)]
        front_geometry = []
        for image in images:
            front = image.subsurface((35, 45, 153, 184))
            mask = pg.mask.from_threshold(front, art._BG, (57, 54, 54))
            mask.invert()
            front_geometry.append(mask)

        for first, second in combinations(front_geometry, 2):
            changed = first.count() + second.count() - 2 * first.overlap_area(second, (0, 0))
            self.assertGreater(changed, 1000)

        fixed_tower = (475, 70, 23, 60)
        rear_images = [pg.image.tobytes(image.subsurface(fixed_tower), "RGB") for image in images]
        self.assertEqual(rear_images[0], rear_images[1])
        self.assertEqual(rear_images[1], rear_images[2])

    def test_materials_and_stress_zones_change_the_monocoque(self):
        shell = (196, 75, 231, 62)
        materials = [
            pg.image.tobytes(_draw(material=i).subsurface(shell), "RGB")
            for i in range(4)
        ]
        self.assertEqual(len(set(materials)), 4)

        stress_patterns = [(0.1, 0.1, 0.1), (0.9, 0.1, 0.1), (0.1, 0.9, 0.1), (0.1, 0.1, 0.9)]
        images = [_draw(material=3, stress=pattern) for pattern in stress_patterns]
        stress_colors = [
            pg.image.tobytes(image.subsurface((148, 47, 307, 112)), "RGB")
            for image in images
        ]
        self.assertEqual(len(set(stress_colors)), len(stress_patterns))

    def test_uncached_renders_are_deterministic(self):
        settings = (3, -1.15, (0.89, 0.52, 0.31))
        first = pg.image.tobytes(_draw(*settings), "RGB")
        art._render.cache_clear()
        art._background.cache_clear()
        self.assertEqual(pg.image.tobytes(_draw(*settings), "RGB"), first)

    def test_panel_respects_rect_and_destination_clip(self):
        width, height = art.SIZE
        target = pg.Surface((width + 14, height + 17), pg.SRCALPHA)
        clip = pg.Rect(13, 9, width - 14, height - 12)

        for size in (art.SIZE, (width // 2, height // 2)):
            bounds = pg.Rect((5, 6), size)
            for active_clip in (target.get_rect(), clip):
                with self.subTest(size=size, clip=active_clip):
                    target.set_clip(None)
                    target.fill((0, 0, 0, 0))
                    target.set_clip(active_clip)
                    art.draw_rig(target, bounds, 2, 4, (0.85, 0.64, 0.44))

                    expected = bounds.clip(active_clip)
                    self.assertEqual(target.get_bounding_rect(), expected)
                    self.assertEqual(
                        pg.mask.from_surface(target, 254).count(),
                        expected.width * expected.height,
                    )
