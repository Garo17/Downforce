"""The wind-tunnel view follows the setup of the selected entry."""

import unittest

import pygame as pg

from downforce.aerodynamics import Wing
from downforce.ground_effect import Floor
from downforce.identity import identity
from downforce.tunnel_art import draw_section

BARE = Wing()


def section(wing=BARE, number=7, speed=200, elapsed=0.0, **options):
    image = pg.Surface((684, 250))
    draw_section(image, image.get_rect(), wing, number, speed, elapsed, **options)
    return image


def pixels(image, rect=None):
    if rect is not None:
        image = image.subsurface(rect)
    return pg.image.tobytes(image, "RGB")


class TunnelArtTests(unittest.TestCase):
    def test_draw_is_confined_to_the_inset(self):
        image = pg.Surface((718, 276))
        image.fill((240, 225, 204))
        rect = pg.Rect(17, 13, 684, 250)
        draw_section(image, rect, Wing(2, 2, 3), 7, 200, 0.0)
        area = pg.mask.from_threshold(image, (240, 225, 204), (1, 1, 1, 255))
        self.assertEqual(area.count(), image.get_width() * image.get_height() - rect.width * rect.height)
        self.assertEqual(pixels(image, rect), pixels(section(Wing(2, 2, 3))))

    def test_flow_is_deterministic_and_moves_only_while_running(self):
        wing = Wing(2, 2, 3)
        upstream = (27, 40, 90, 132)
        first = section(wing, elapsed=0.25)
        self.assertNotEqual(pixels(first, upstream), pixels(section(wing, elapsed=0.75), upstream))
        self.assertEqual(pixels(first), pixels(section(wing, elapsed=0.25)))
        self.assertEqual(
            pixels(section(wing, running=False)), pixels(section(wing, elapsed=3, running=False))
        )

    def test_air_speed_changes_the_tracers_and_the_wake(self):
        wing = Wing(2, 2, 3)
        upstream = (27, 40, 90, 132)
        slow = section(wing, speed=80, elapsed=0.5)
        fast = section(wing, speed=300, elapsed=0.5)
        self.assertNotEqual(pixels(slow, upstream), pixels(fast, upstream))
        wake = (549, 49, 105, 103)
        self.assertNotEqual(pixels(section(wing, speed=80, running=False), wake),
                            pixels(section(wing, speed=300, running=False), wake))

    def test_each_axle_has_its_own_foil(self):
        stationary = {"running": False}
        bare = section(**stationary)
        front = (132, 142, 102, 52)
        rear = (467, 65, 73, 22)
        high_front = section(Wing(2, 3, 0), **stationary)
        high_rear = section(Wing(2, 0, 3), **stationary)
        self.assertNotEqual(pixels(bare, front), pixels(high_front, front))
        self.assertEqual(pixels(bare, front), pixels(high_rear, front))
        self.assertNotEqual(pixels(bare, rear), pixels(high_rear, rear))
        self.assertEqual(pixels(bare, rear), pixels(high_front, rear))
        self.assertNotEqual(pixels(high_front, front), pixels(section(Wing(2, 1, 0), **stationary), front))
        self.assertNotEqual(pixels(high_rear, rear), pixels(section(Wing(2, 0, 1), **stationary), rear))
        # A low mount still affects the smoke up here. Only a high foil puts
        # the bright hardware itself in this part of the window.
        low_rear = section(Wing(3, 0, 3), **stationary)
        self.assertGreater(pg.surfarray.array3d(high_rear.subsurface(rear))[..., 0].max(), 95)
        self.assertLess(pg.surfarray.array3d(low_rear.subsurface(rear))[..., 0].max(), 95)
        self.assertEqual(pixels(bare), pixels(section(Wing(3), **stationary)))

    def test_floor_skirts_and_ride_height_change_the_model(self):
        wing = Wing(3, 2, 2)
        stationary = {"running": False}
        bare = section(wing, **stationary)
        self.assertEqual(pixels(bare), pixels(section(wing, floor=Floor(1983, False), **stationary)))
        sill = (272, 170, 130, 31)
        low = section(wing, floor=Floor(1979, True, 0), **stationary)
        high = section(wing, floor=Floor(1979, True, 2), **stationary)
        self.assertNotEqual(pixels(bare, sill), pixels(low, sill))
        self.assertNotEqual(pixels(low, sill), pixels(high, sill))

    def test_number_and_livery_follow_the_entry(self):
        roundel = (313, 153, 36, 33)
        numbered_seven = section(number=7)
        self.assertNotEqual(pixels(numbered_seven, roundel), pixels(section(number=8), roundel))
        with identity(paint=2):
            self.assertNotEqual(pixels(numbered_seven, roundel), pixels(section(number=7), roundel))
        self.assertEqual(pixels(numbered_seven), pixels(section(number=7)))

